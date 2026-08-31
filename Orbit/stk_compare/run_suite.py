"""Run the SDCTwin-to-STK comparison suite against the open Scenario6.

All STK actions are issued from Python through the STK Connect TCP server.
The suite deliberately never launches STK, never creates a scenario, and never
saves Scenario6.  Temporary test objects are added to the loaded scenario and
unloaded in ``finally`` blocks after their Data Provider reports are exported.
"""

from __future__ import annotations

import argparse
import csv
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
import importlib
import json
import math
from pathlib import Path
import sys
import traceback
from typing import Any, Callable, Iterable

import numpy as np

HERE = Path(__file__).resolve().parent
PROJECT_ROOT = HERE.parent
SRC = PROJECT_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from ntu_space_dynamics import (
    ClassicalElements,
    Ephemeris,
    GroundTarget,
    HighPrecisionPropagator,
    J2Propagator,
    NadirSensor,
    OrbitState,
    SGP4Propagator,
    SolarPanel,
    TwoBodyPropagator,
    access_interpolation,
    access_propagation,
    eci_to_ecef,
    oe_to_rv,
    power_considering_thermal,
    rv_to_oe,
    sun_beta_angle,
    sun_intensity,
    sun_position_analytical,
    sun_position_ephemeris,
    sun_radiation_pressure,
)

from stk_connect import StkConnectClient, StkConnectError


UTC = timezone.utc
START = datetime(2026, 8, 17, 4, 0, 0, tzinfo=UTC)
STOP = START + timedelta(days=1)
START_STK = "17 Aug 2026 04:00:00.000"
STOP_STK = "18 Aug 2026 04:00:00.000"
GRAVITY_FILE = Path(
    r"C:\Program Files\AGI\STK 11\STKData\CentralBodies\Earth\EGM2008.grv"
)
SOLAR_REPORT_STYLE = HERE / "styles" / "SDCTwin Solar Intensity.rst"
APPARENT_SUN_REPORT_STYLE = HERE / "styles" / "SDCTwin Apparent Sun J2000.rst"
APPARENT_SUN_PARAMETER_SET = "SDC_CMP_ApparentSun"
SOLAR_REPORT_COMPONENTS = (
    "SDC_CMP_IlluminationPercent",
    "SDC_CMP_SunRange",
    "SDC_CMP_UnobstructedIrradiance",
    "SDC_CMP_Irradiance",
)


@dataclass(frozen=True)
class CaseDefinition:
    number: int
    case_id: str
    slug: str
    function: str
    title: str
    runner: str


CASES: tuple[CaseDefinition, ...] = (
    CaseDefinition(1, "OD-001", "twobody", "TWOBODY", "Two-Body Orbit Propagation", "case_twobody"),
    CaseDefinition(2, "OD-002", "j2", "J2", "J2-Perturbed Orbit Propagation", "case_j2"),
    CaseDefinition(3, "OD-003", "sgp4", "SGP4", "SGP4 TLE Propagation", "case_sgp4"),
    CaseDefinition(4, "OD-004", "hpop", "HPOP", "High-Precision Orbit Propagation", "case_hpop"),
    CaseDefinition(5, "CV-001", "oe2rv", "OE2RV", "Orbital Elements to Position and Velocity", "case_oe2rv"),
    CaseDefinition(6, "CV-002", "rv2oe", "RV2OE", "Position and Velocity to Orbital Elements", "case_rv2oe"),
    CaseDefinition(7, "CV-003", "eci2ecef", "ECI2ECEF", "ECI to ECEF Coordinate Transformation", "case_eci2ecef"),
    CaseDefinition(8, "SE-001", "sun_position_analytical", "SUN POSITION ANALYTICAL", "Analytical Sun Position", "case_sun_analytical"),
    CaseDefinition(9, "SE-002", "sun_position_ephemeris", "SUN POSITION EPHEMERIS", "Ephemeris-Based Sun Position", "case_sun_ephemeris"),
    CaseDefinition(10, "SE-003", "sun_beta_angle", "SUN BETA ANGLE", "Sun Beta-Angle Calculation", "case_sun_beta"),
    CaseDefinition(11, "SE-004", "sun_intensity", "SUN INTENSITY", "Solar Intensity and Eclipse Factor", "case_sun_intensity"),
    CaseDefinition(12, "SE-005", "power_considering_thermal", "POWER CONSIDERING THERMAL", "Solar Power with Thermal Effects", "case_power_thermal"),
    CaseDefinition(13, "SE-006", "sun_radiation_pressure", "SUN RADIATION PRESSURE", "Solar Radiation Pressure Acceleration", "case_srp"),
    CaseDefinition(14, "AC-001", "access_propagation", "ACCESS PROPAGATION", "Access Interval Propagation", "case_access_propagation"),
    CaseDefinition(15, "AC-002", "access_interpolation", "ACCESS INTERPOLATION", "Access State and Event Interpolation", "case_access_interpolation"),
)

CASE_LOOKUP = {case.case_id: case for case in CASES}


def json_default(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, (np.floating, np.integer)):
        return value.item()
    if isinstance(value, (np.bool_,)):
        return bool(value)
    raise TypeError(f"Cannot serialize {type(value)!r}")


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, default=json_default) + "\n",
        encoding="utf-8",
    )


def parse_stk_time(value: str) -> datetime:
    return datetime.strptime(value.strip(), "%d %b %Y %H:%M:%S.%f").replace(tzinfo=UTC)


def read_provider_csv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames is None:
            raise RuntimeError(f"STK provider export has no header: {path}")
        rows = [dict(row) for row in reader if any((value or "").strip() for value in row.values())]
        return list(reader.fieldnames), rows


def numeric_columns(rows: list[dict[str, str]], start_index: int = 1) -> np.ndarray:
    if not rows:
        return np.empty((0, 0))
    fields = list(rows[0])[start_index:]
    return np.asarray([[float(row[field]) for field in fields] for row in rows], dtype=float)


def provider_times(rows: list[dict[str, str]]) -> tuple[datetime, ...]:
    if not rows:
        return ()
    first = next(iter(rows[0]))
    return tuple(parse_stk_time(row[first]) for row in rows)


def write_state_csv(path: Path, times: Iterable[datetime], position_m: np.ndarray, velocity_m_s: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["time_utc", "x_m", "y_m", "z_m", "vx_m_s", "vy_m_s", "vz_m_s"])
        for epoch, position, velocity in zip(times, position_m, velocity_m_s):
            writer.writerow([epoch.isoformat(), *position, *velocity])


def write_vector_csv(path: Path, times: Iterable[datetime], headers: list[str], values: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["time_utc", *headers])
        for epoch, row in zip(times, values):
            writer.writerow([epoch.isoformat(), *row])


def time_grid(start: datetime, stop: datetime, step_s: float) -> tuple[datetime, ...]:
    count = int(round((stop - start).total_seconds() / step_s))
    return tuple(start + timedelta(seconds=index * step_s) for index in range(count + 1))


def nominal_elements() -> ClassicalElements:
    return ClassicalElements.from_degrees(
        7_000_000.0, 0.001, 98.0, 40.0, 30.0, 10.0, START
    )


def nominal_state() -> OrbitState:
    position, velocity = oe_to_rv(nominal_elements())
    return OrbitState(START, position, velocity, "GCRS")


def true_to_mean_anomaly_deg(true_deg: float, eccentricity: float) -> float:
    true = math.radians(true_deg)
    eccentric = 2.0 * math.atan2(
        math.sqrt(1.0 - eccentricity) * math.sin(true / 2.0),
        math.sqrt(1.0 + eccentricity) * math.cos(true / 2.0),
    )
    return math.degrees((eccentric - eccentricity * math.sin(eccentric)) % (2.0 * math.pi))


def configure_connect_units(stk: StkConnectClient) -> None:
    stk.command("SetUnits / km sec UTCG Latitude Degree Longitude Degree")
    stk.configure_csv_export()


def remove_object(stk: StkConnectClient, object_path: str) -> None:
    stk.try_command(f"Unload / {object_path}")


def create_satellite_cartesian(
    stk: StkConnectClient,
    name: str,
    propagator: str,
    *,
    step_s: float,
    stop_stk: str = STOP_STK,
    state: OrbitState | None = None,
    axes: str = "ICRF",
    start_stk: str = START_STK,
) -> str:
    object_path = f"*/Satellite/{name}"
    remove_object(stk, object_path)
    stk.command(f"New / */Satellite {name} NoDefault")
    state = state or nominal_state()
    position_km = np.asarray(state.position_m) / 1000.0
    velocity_km_s = np.asarray(state.velocity_m_s) / 1000.0
    numbers = " ".join(f"{value:.15g}" for value in np.r_[position_km, velocity_km_s])
    stk.command(
        f'SetState {object_path} Cartesian {propagator} "{start_stk}" '
        f'"{stop_stk}" {step_s:.9g} {axes} "{start_stk}" {numbers}'
    )
    return object_path


def create_satellite_classical(stk: StkConnectClient, name: str, *, stop_stk: str) -> str:
    object_path = f"*/Satellite/{name}"
    remove_object(stk, object_path)
    stk.command(f"New / */Satellite {name} NoDefault")
    mean_deg = true_to_mean_anomaly_deg(10.0, 0.001)
    stk.command(
        f'SetState {object_path} Classical TwoBody "{START_STK}" "{stop_stk}" '
        f'60 J2000 "{START_STK}" 7000 0.001 98 30 40 {mean_deg:.15g}'
    )
    return object_path


def configure_hpop(
    stk: StkConnectClient,
    object_path: str,
    *,
    srp: bool = False,
    srp_area_to_mass_m2_kg: float = 0.02,
    integrator_max_step_s: float = 60.0,
    start_stk: str = START_STK,
    stop_stk: str = STOP_STK,
) -> None:
    stk.command(f'HPOP {object_path} Force Gravity "{GRAVITY_FILE}" 70 70')
    stk.command(f"HPOP {object_path} Drag Off")
    stk.command(f"HPOP {object_path} Force ThirdBodyGravity Sun On JPLDEFile")
    stk.command(f"HPOP {object_path} Force ThirdBodyGravity Moon On JPLDEFile")
    stk.command(f"HPOP {object_path} Options IncludeRelAccel On")
    stk.command(
        f"HPOP {object_path} Integrator IntegMethod RKF78 "
        "StepControl RelativeError 1.0e-13"
    )
    stk.command(f"HPOP {object_path} Integrator MaxStepSize {integrator_max_step_s:.9g}")
    stk.command(f"HPOP {object_path} Integrator ReportOnFixedStep On")
    if srp:
        stk.command(
            f"HPOP {object_path} Force SRP On Model Spherical 1.3 {srp_area_to_mass_m2_kg:.15g} "
            "ShadowModel DualCone BoundaryMitigation On"
        )
    else:
        stk.command(f"HPOP {object_path} Force SRP Off")
    stk.command(f'Propagate {object_path} "{start_stk}" "{stop_stk}"')


def state_provider(
    stk: StkConnectClient,
    object_path: str,
    case_dir: Path,
    *,
    style: str = "Inertial Position Velocity",
    filename: str = "state.csv",
    step_s: float = 60.0,
    start_stk: str = START_STK,
    stop_stk: str = STOP_STK,
) -> tuple[Path, tuple[datetime, ...], np.ndarray, np.ndarray]:
    path = stk.export_report(
        object_path,
        style,
        case_dir / "stk" / filename,
        start=start_stk,
        stop=stop_stk,
        step_s=step_s,
    )
    _, rows = read_provider_csv(path)
    values = numeric_columns(rows)
    if values.shape[1] < 6:
        raise RuntimeError(f"Expected position/velocity provider columns in {path}")
    return path, provider_times(rows), values[:, :3] * 1000.0, values[:, 3:6] * 1000.0


def compare_states(
    stk_position_m: np.ndarray,
    stk_velocity_m_s: np.ndarray,
    project_position_m: np.ndarray,
    project_velocity_m_s: np.ndarray,
) -> dict[str, float]:
    position_error = np.linalg.norm(project_position_m - stk_position_m, axis=1)
    velocity_error = np.linalg.norm(project_velocity_m_s - stk_velocity_m_s, axis=1)
    return {
        "sample_count": int(len(position_error)),
        "max_position_error_m": float(np.max(position_error)),
        "rms_position_error_m": float(np.sqrt(np.mean(position_error**2))),
        "final_position_error_m": float(position_error[-1]),
        "max_velocity_error_m_s": float(np.max(velocity_error)),
        "rms_velocity_error_m_s": float(np.sqrt(np.mean(velocity_error**2))),
        "final_velocity_error_m_s": float(velocity_error[-1]),
    }


def result_payload(
    case: CaseDefinition,
    *,
    status: str,
    inputs: dict[str, Any],
    stk_outputs: list[Path],
    sdtwin_outputs: list[Path],
    metrics: dict[str, Any],
    acceptance: str,
    note: str = "",
) -> dict[str, Any]:
    return {
        "number": case.number,
        "case_id": case.case_id,
        "function": case.function,
        "title": case.title,
        "status": status,
        "inputs": inputs,
        "stk_data_provider_outputs": [str(path.resolve()) for path in stk_outputs],
        "sdtwin_outputs": [str(path.resolve()) for path in sdtwin_outputs],
        "metrics": metrics,
        "acceptance": acceptance,
        "note": note,
    }


def run_orbit_case(
    case: CaseDefinition,
    stk: StkConnectClient,
    case_dir: Path,
    *,
    stk_propagator: str,
    project_propagator: Any,
    step_s: float,
    position_limit_m: float,
    velocity_limit_m_s: float,
    hpop: bool = False,
) -> dict[str, Any]:
    name = f"SDC_{case.slug.upper()}"
    path = create_satellite_cartesian(stk, name, stk_propagator, step_s=step_s)
    provider_paths: list[Path] = []
    try:
        if hpop:
            configure_hpop(stk, path, srp=False)
            provider_paths.append(
                stk.export_report(
                    path,
                    "Propagator Inputs",
                    case_dir / "stk" / "propagator_inputs.csv",
                )
            )
        state_path, times, stk_position, stk_velocity = state_provider(
            stk, path, case_dir, step_s=step_s
        )
        provider_paths.insert(0, state_path)
        ephemeris = project_propagator.propagate(nominal_state(), times)
        project_path = case_dir / "sdtwin" / "state.csv"
        write_state_csv(project_path, times, ephemeris.positions_m, ephemeris.velocities_m_s)
        metrics = compare_states(
            stk_position, stk_velocity, ephemeris.positions_m, ephemeris.velocities_m_s
        )
        passed = (
            metrics["max_position_error_m"] <= position_limit_m
            and metrics["max_velocity_error_m_s"] <= velocity_limit_m_s
        )
        inputs = {
            "scenario": "Scenario6 (already open; not recreated or saved)",
            "epoch_utc": START,
            "stop_utc": STOP,
            "output_step_s": step_s,
            "initial_elements": asdict(nominal_elements()),
            "stk_axes": "ICRF / Inertial Position Velocity provider",
            "sdtwin_frame_label": "GCRS (axes aligned with ICRF)",
            "stk_propagator": stk_propagator,
            "sdtwin_propagator": type(project_propagator).__name__,
        }
        if hpop:
            inputs.update(
                {
                    "stk_integrator": (
                        "RKF7(8), relative error tolerance 1e-13, maximum integration "
                        "step 60 s, fixed ephemeris reporting enabled"
                    ),
                    "sdtwin_integrator": (
                        "DOP853, relative tolerance 1e-11, maximum integration step 60 s"
                    ),
                    "ephemeris_output_step_s": 60.0,
                }
            )
        return result_payload(
            case,
            status="Pass" if passed else "Fail",
            inputs=inputs,
            stk_outputs=provider_paths,
            sdtwin_outputs=[project_path],
            metrics=metrics,
            acceptance=(
                f"max position error <= {position_limit_m:g} m and max velocity error "
                f"<= {velocity_limit_m_s:g} m/s"
            ),
            note=(
                "STK HPOP uses its installed EGM2008.grv and JPL planetary ephemeris; "
                "SDCTwin uses the bundled EGM2008 coefficients and Astropy offline ephemeris."
                if hpop
                else ""
            ),
        )
    finally:
        remove_object(stk, path)


def case_twobody(case: CaseDefinition, stk: StkConnectClient, case_dir: Path) -> dict[str, Any]:
    return run_orbit_case(
        case,
        stk,
        case_dir,
        stk_propagator="TwoBody",
        project_propagator=TwoBodyPropagator(),
        step_s=60.0,
        position_limit_m=10.0,
        velocity_limit_m_s=0.01,
    )


def case_j2(case: CaseDefinition, stk: StkConnectClient, case_dir: Path) -> dict[str, Any]:
    path = create_satellite_cartesian(stk, "SDC_J2", "J2Perturbation", step_s=30.0)
    try:
        stk.command(f"SetPropSpecific {path} EllipseType Osculating")
        stk.command(f"SetPropSpecific {path} PropagationFrame Inertial")
        stk.command(f'Propagate {path} "{START_STK}" "{STOP_STK}"')
        state_path, times, position, velocity = state_provider(
            stk, path, case_dir, step_s=30.0
        )
        inputs_path = stk.export_report(
            path,
            "Propagator Inputs",
            case_dir / "stk" / "propagator_inputs.csv",
        )
        ephemeris = J2Propagator().propagate(nominal_state(), times)
        project_path = case_dir / "sdtwin" / "state.csv"
        write_state_csv(project_path, times, ephemeris.positions_m, ephemeris.velocities_m_s)
        metrics = compare_states(
            position, velocity, ephemeris.positions_m, ephemeris.velocities_m_s
        )
        passed = metrics["max_position_error_m"] <= 100.0 and metrics["max_velocity_error_m_s"] <= 0.1
        return result_payload(
            case,
            status="Pass" if passed else "Fail",
            inputs={
                "scenario": "Scenario6 (already open; not recreated or saved)",
                "epoch_utc": START,
                "stop_utc": STOP,
                "output_step_s": 30.0,
                "initial_elements": asdict(nominal_elements()),
                "initial_state_assignment": (
                    "The same Cartesian state generated from initial_elements is assigned to both models"
                ),
                "stk_propagator": "J2Perturbation",
                "stk_configuration": (
                    "Cartesian J2Perturbation; Osculating ellipse option; Inertial propagation "
                    "frame; 30 s output step"
                ),
                "sdtwin_propagator": (
                    "J2Propagator: first-order analytical secular J2 model"
                ),
                "sdtwin_constants": {
                    "mu_m3_s2": 3.986004418e14,
                    "equatorial_radius_m": 6378137.0,
                    "j2": 1.08262668e-3,
                },
                "frame": "STK ICRF and SDCTwin GCRS (axes treated as aligned)",
            },
            stk_outputs=[state_path, inputs_path],
            sdtwin_outputs=[project_path],
            metrics=metrics,
            acceptance="max position error <= 100 m and max velocity error <= 0.1 m/s",
            note=(
                "Both paths use a first-order analytical secular J2 formulation. The small "
                "residual includes the documented STK/SDCTwin central-body constant difference "
                "and six-decimal STK state-provider quantization."
            ),
        )
    finally:
        remove_object(stk, path)


def tle_checksum(base: str) -> str:
    if len(base) != 68:
        raise ValueError(f"TLE base line must contain 68 characters, got {len(base)}: {base!r}")
    checksum = sum(int(char) if char.isdigit() else 1 if char == "-" else 0 for char in base) % 10
    return base + str(checksum)


def case_sgp4(case: CaseDefinition, stk: StkConnectClient, case_dir: Path) -> dict[str, Any]:
    line1 = tle_checksum("1 99999U 26001A   26229.16666667  .00000000  00000-0  00000-0 0  999")
    line2 = tle_checksum("2 99999  51.6000  40.0000 0005000  30.0000  10.0000 15.50000000    1")
    name = "SDC_SGP4"
    path = f"*/Satellite/{name}"
    remove_object(stk, path)
    stk.command(f"New / */Satellite {name} NoDefault")
    try:
        stk.command(
            f'SetState {path} SGP4 "{START_STK}" "{STOP_STK}" 60 99999 '
            "TLESource DefineElements Source Elements OrbitEpochYYDDD 26229.16666667 "
            "ElementSet 15.5 0.0005 51.6 30 40 10 0 IntlDesignator 26001A "
            "MeanMotionDot 0 MeanMotionDotDot 0"
        )
        state_path, times, stk_position, stk_velocity = state_provider(
            stk,
            path,
            case_dir,
            style="TEMEofDate Position Velocity",
            filename="teme_state.csv",
            step_s=60.0,
        )
        ephemeris = SGP4Propagator(line1, line2).propagate(times)
        project_path = case_dir / "sdtwin" / "teme_state.csv"
        write_state_csv(project_path, times, ephemeris.positions_m, ephemeris.velocities_m_s)
        metrics = compare_states(
            stk_position, stk_velocity, ephemeris.positions_m, ephemeris.velocities_m_s
        )
        passed = metrics["max_position_error_m"] <= 1.0 and metrics["max_velocity_error_m_s"] <= 0.001
        tle_path = case_dir / "inputs" / "test.tle"
        tle_path.parent.mkdir(parents=True, exist_ok=True)
        tle_path.write_text(f"SDC TEST\n{line1}\n{line2}\n", encoding="ascii")
        return result_payload(
            case,
            status="Pass" if passed else "Fail",
            inputs={
                "scenario": "Scenario6",
                "epoch_utc": START,
                "stop_utc": STOP,
                "step_s": 60.0,
                "tle_line_1": line1,
                "tle_line_2": line2,
                "gravity_constants": "WGS-72 SGP4",
                "output_frame": "TEME of date",
            },
            stk_outputs=[state_path],
            sdtwin_outputs=[project_path, tle_path],
            metrics=metrics,
            acceptance="max position error <= 1 m and max velocity error <= 0.001 m/s",
        )
    finally:
        remove_object(stk, path)


def case_hpop(case: CaseDefinition, stk: StkConnectClient, case_dir: Path) -> dict[str, Any]:
    propagator = HighPrecisionPropagator(
        area_to_mass_m2_kg=0.0,
        gravity_degree=70,
        gravity_order=70,
        include_third_body=True,
        include_relativity=True,
        max_step_s=60.0,
    )
    return run_orbit_case(
        case,
        stk,
        case_dir,
        stk_propagator="HPOP",
        project_propagator=propagator,
        step_s=60.0,
        position_limit_m=1000.0,
        velocity_limit_m_s=1.0,
        hpop=True,
    )


def case_oe2rv(case: CaseDefinition, stk: StkConnectClient, case_dir: Path) -> dict[str, Any]:
    path = create_satellite_classical(stk, "SDC_OE2RV", stop_stk="17 Aug 2026 04:01:00.000")
    try:
        state_path, times, stk_position, stk_velocity = state_provider(
            stk,
            path,
            case_dir,
            style="J2000 Position Velocity",
            filename="j2000_state.csv",
            step_s=60.0,
            stop_stk="17 Aug 2026 04:00:00.000",
        )
        position, velocity = oe_to_rv(nominal_elements())
        project_path = case_dir / "sdtwin" / "oe2rv.csv"
        write_state_csv(project_path, (START,), position[None, :], velocity[None, :])
        metrics = compare_states(
            stk_position, stk_velocity, position[None, :], velocity[None, :]
        )
        passed = metrics["max_position_error_m"] <= 0.01 and metrics["max_velocity_error_m_s"] <= 0.001
        return result_payload(
            case,
            status="Pass" if passed else "Fail",
            inputs={
                "elements": asdict(nominal_elements()),
                "anomaly_definition": "SDCTwin true anomaly 10 deg; converted to STK mean anomaly",
                "stk_axes": "J2000",
                "units": "m, m/s, rad in SDCTwin; km, km/s, deg in STK provider",
            },
            stk_outputs=[state_path],
            sdtwin_outputs=[project_path],
            metrics=metrics,
            acceptance="position <= 0.01 m and velocity <= 0.001 m/s (STK CSV velocity precision is 1e-6 km/s)",
        )
    finally:
        remove_object(stk, path)


def angle_difference_deg(first: float, second: float) -> float:
    return abs((first - second + 180.0) % 360.0 - 180.0)


def case_rv2oe(case: CaseDefinition, stk: StkConnectClient, case_dir: Path) -> dict[str, Any]:
    path = create_satellite_cartesian(
        stk,
        "SDC_RV2OE",
        "TwoBody",
        step_s=60.0,
        stop_stk="17 Aug 2026 04:01:00.000",
        axes="J2000",
    )
    try:
        state_path, _, _, _ = state_provider(
            stk,
            path,
            case_dir,
            style="J2000 Position Velocity",
            filename="j2000_input_state.csv",
            step_s=60.0,
            stop_stk="17 Aug 2026 04:00:00.000",
        )
        elements_path = stk.export_report(
            path,
            "Classical Orbit Elements",
            case_dir / "stk" / "classical_elements.csv",
            start=START_STK,
            stop=START_STK,
            step_s=60.0,
        )
        headers, rows = read_provider_csv(elements_path)
        stk_values = numeric_columns(rows)[0]
        position, velocity = oe_to_rv(nominal_elements())
        project = rv_to_oe(position, velocity, epoch=START)
        project_values = np.array(
            [
                project.semi_major_axis_m / 1000.0,
                project.eccentricity,
                *project.angles_deg,
            ]
        )
        project_path = case_dir / "sdtwin" / "classical_elements.csv"
        write_vector_csv(
            project_path,
            (START,),
            ["semi_major_axis_km", "eccentricity", "inclination_deg", "raan_deg", "argument_of_periapsis_deg", "true_anomaly_deg"],
            project_values[None, :],
        )
        # Locate columns by their semantic names, because STK includes mean and true anomaly.
        header_map = {name.lower(): index for index, name in enumerate(headers[1:])}
        def find_column(*terms: str) -> int:
            for key, index in header_map.items():
                if all(term in key for term in terms):
                    return index
            raise RuntimeError(f"Could not find {terms} in STK headers: {headers}")
        indices = {
            "a": find_column("semi-major"),
            "e": find_column("eccentricity"),
            "i": find_column("inclination"),
            "raan": find_column("raan"),
            "argp": find_column("arg", "perigee"),
            "nu": find_column("true anomaly"),
        }
        diffs = {
            "semi_major_axis_error_m": abs(stk_values[indices["a"]] - project_values[0]) * 1000.0,
            "eccentricity_error": abs(stk_values[indices["e"]] - project_values[1]),
            "inclination_error_deg": angle_difference_deg(stk_values[indices["i"]], project_values[2]),
            "raan_error_deg": angle_difference_deg(stk_values[indices["raan"]], project_values[3]),
            "argument_of_periapsis_error_deg": angle_difference_deg(stk_values[indices["argp"]], project_values[4]),
            "true_anomaly_error_deg": angle_difference_deg(stk_values[indices["nu"]], project_values[5]),
        }
        passed = (
            diffs["semi_major_axis_error_m"] <= 0.01
            and diffs["eccentricity_error"] <= 1e-10
            and max(value for key, value in diffs.items() if key.endswith("_deg")) <= 1e-8
        )
        return result_payload(
            case,
            status="Pass" if passed else "Fail",
            inputs={
                "epoch_utc": START,
                "position_m": position,
                "velocity_m_s": velocity,
                "stk_axes": "J2000",
                "stk_provider_headers": headers,
            },
            stk_outputs=[state_path, elements_path],
            sdtwin_outputs=[project_path],
            metrics=diffs,
            acceptance="a <= 0.01 m, e <= 1e-10, each nonsingular angle <= 1e-8 deg",
        )
    finally:
        remove_object(stk, path)


def case_eci2ecef(case: CaseDefinition, stk: StkConnectClient, case_dir: Path) -> dict[str, Any]:
    path = create_satellite_cartesian(
        stk,
        "SDC_ECI2ECEF",
        "TwoBody",
        step_s=60.0,
        stop_stk="17 Aug 2026 04:01:00.000",
        axes="ICRF",
    )
    try:
        inertial_path, times, inertial_position, inertial_velocity = state_provider(
            stk,
            path,
            case_dir,
            style="Inertial Position Velocity",
            filename="inertial.csv",
            step_s=60.0,
            stop_stk=START_STK,
        )
        fixed_path, fixed_times, fixed_position, fixed_velocity = state_provider(
            stk,
            path,
            case_dir,
            style="Fixed Position Velocity",
            filename="fixed.csv",
            step_s=60.0,
            stop_stk=START_STK,
        )
        source = OrbitState(times[0], inertial_position[0], inertial_velocity[0], "GCRS")
        converted = eci_to_ecef(source)
        project_path = case_dir / "sdtwin" / "itrs.csv"
        write_state_csv(
            project_path,
            fixed_times,
            converted.position_m[None, :],
            converted.velocity_m_s[None, :],
        )
        metrics = compare_states(
            fixed_position,
            fixed_velocity,
            converted.position_m[None, :],
            converted.velocity_m_s[None, :],
        )
        passed = metrics["max_position_error_m"] <= 10.0 and metrics["max_velocity_error_m_s"] <= 0.01
        return result_payload(
            case,
            status="Pass" if passed else "Fail",
            inputs={
                "epoch_utc": START,
                "source": "STK Inertial/ICRF state exported at the same epoch",
                "target": "STK Fixed versus SDCTwin ITRS",
                "earth_orientation": "Scenario6 EOP-v1.1.txt versus Astropy bundled IERS table",
                "velocity_transport": "included by both paths",
            },
            stk_outputs=[inertial_path, fixed_path],
            sdtwin_outputs=[project_path],
            metrics=metrics,
            acceptance="position <= 10 m and velocity <= 0.01 m/s",
        )
    finally:
        remove_object(stk, path)


def solar_reference(
    stk: StkConnectClient, case_dir: Path, *, step_s: float = 300.0
) -> tuple[list[Path], tuple[datetime, ...], np.ndarray, np.ndarray, np.ndarray]:
    object_path = "*/Satellite/Satellite1"
    state_path, times, position, velocity = state_provider(
        stk,
        object_path,
        case_dir,
        style="J2000 Position Velocity",
        filename="satellite_j2000.csv",
        step_s=step_s,
    )
    sun_path = stk.export_report(
        object_path,
        "Sun Vector J2000",
        case_dir / "stk" / "sun_vector_j2000.csv",
        start=START_STK,
        stop=STOP_STK,
        step_s=step_s,
    )
    _, sun_rows = read_provider_csv(sun_path)
    satellite_to_sun_m = numeric_columns(sun_rows)[:, :3] * 1000.0
    geocentric_sun_m = satellite_to_sun_m + position
    return [state_path, sun_path], times, position, velocity, geocentric_sun_m


def export_custom_solar_intensity_report(
    stk: StkConnectClient,
    case_dir: Path,
    *,
    step_s: float = 300.0,
) -> tuple[Path, Path]:
    """Build temporary STK Calculation Scalars and export the four-column report.

    STK 11.2's native Solar Intensity provider exposes only the visible-disc
    percentage.  The two irradiance columns are therefore Calculation Tool
    scalars evaluated inside STK from its apparent Sun range and intensity.
    The suite-owned scalars are removed after ReportCreate completes; Scenario6
    is never saved.
    """

    object_path = "*/Satellite/Satellite1"
    component_parent = "Satellite/Satellite1"

    def component_spec(name: str) -> str:
        return f"{component_parent} {name} Scalar Calculation"

    def component_exists(name: str) -> bool:
        response = stk.query_single(
            f'CalculationTool_R * Exists "{component_spec(name)}"'
        )
        return response.strip() == "1"

    def delete_component(name: str) -> None:
        if component_exists(name):
            stk.command(
                f'CalculationTool * {component_parent} Delete '
                f'"Scalar Calculation" {name}'
            )

    parameter_spec = f"{component_parent} {APPARENT_SUN_PARAMETER_SET} Parameter Set"

    def parameter_exists() -> bool:
        response = stk.query_single(
            f'CalculationTool_R * Exists "{parameter_spec}"'
        )
        return response.strip() == "1"

    def delete_parameter() -> None:
        if parameter_exists():
            stk.command(
                f'CalculationTool * {component_parent} Delete '
                f'"Parameter Set" {APPARENT_SUN_PARAMETER_SET}'
            )

    for style_path in (SOLAR_REPORT_STYLE, APPARENT_SUN_REPORT_STYLE):
        if not style_path.exists():
            raise FileNotFoundError(f"STK solar report style is missing: {style_path}")

    for name in reversed(SOLAR_REPORT_COMPONENTS):
        delete_component(name)
    delete_parameter()

    try:
        stk.command(
            f'CalculationTool * {component_parent} Create "Parameter Set" '
            f'{APPARENT_SUN_PARAMETER_SET} "Vector" '
            f'Vector "{component_parent} Sun" '
            f'ReferenceAxes "{component_parent} J2000"'
        )
        stk.command(
            f'CalculationTool * {component_parent} Create "Scalar Calculation" '
            'SDC_CMP_IlluminationPercent "Data Element" '
            'DataElement "Solar Intensity-Intensity"'
        )
        stk.command(
            f'CalculationTool * {component_parent} Create "Scalar Calculation" '
            'SDC_CMP_SunRange "Vector Magnitude" '
            f'InputVector "{component_parent} Sun"'
        )
        stk.command(
            f'CalculationTool * {component_parent} Create "Scalar Calculation" '
            'SDC_CMP_UnobstructedIrradiance "Custom Inline Script" '
            'ScriptType JScript '
            'ValueFunction "1361.0*(149597870700.0/x1)*(149597870700.0/x1)" '
            f'Arguments Add 1 "{component_parent} SDC_CMP_SunRange" '
            'Dimension Custom'
        )
        stk.command(
            f'CalculationTool * {component_parent} Create "Scalar Calculation" '
            'SDC_CMP_Irradiance "Custom Inline Script" ScriptType JScript '
            'ValueFunction "x1*x2/100.0" Arguments Add 2 '
            f'"{component_parent} SDC_CMP_IlluminationPercent" '
            f'"{component_parent} SDC_CMP_UnobstructedIrradiance" '
            'Dimension Custom'
        )
        stk.command(f'ReportStyle * Load "{SOLAR_REPORT_STYLE.resolve()}"')
        stk.command(f'ReportStyle * Load "{APPARENT_SUN_REPORT_STYLE.resolve()}"')
        apparent_sun_path = stk.export_report(
            object_path,
            "SDCTwin Apparent Sun J2000",
            case_dir / "stk" / "apparent_sun_vector_j2000.csv",
            start=START_STK,
            stop=STOP_STK,
            step_s=step_s,
        )
        solar_report_path = stk.export_report(
            object_path,
            "SDCTwin Solar Intensity",
            case_dir / "stk" / "solar_intensity_custom.csv",
            start=START_STK,
            stop=STOP_STK,
            step_s=step_s,
        )
        return solar_report_path, apparent_sun_path
    finally:
        for name in reversed(SOLAR_REPORT_COMPONENTS):
            delete_component(name)
        delete_parameter()


def sun_comparison(
    case: CaseDefinition,
    stk: StkConnectClient,
    case_dir: Path,
    model: Callable[[datetime], np.ndarray],
    *,
    angular_limit_deg: float,
    model_name: str,
) -> dict[str, Any]:
    outputs, times, position, _, stk_sun = solar_reference(stk, case_dir)
    project_sun = np.asarray([model(epoch) for epoch in times])
    dot = np.sum(project_sun * stk_sun, axis=1)
    angles = np.degrees(
        np.arccos(
            np.clip(
                dot / (np.linalg.norm(project_sun, axis=1) * np.linalg.norm(stk_sun, axis=1)),
                -1.0,
                1.0,
            )
        )
    )
    distance_error = np.abs(np.linalg.norm(project_sun, axis=1) - np.linalg.norm(stk_sun, axis=1))
    project_path = case_dir / "sdtwin" / "geocentric_sun.csv"
    write_vector_csv(project_path, times, ["x_m", "y_m", "z_m"], project_sun)
    metrics = {
        "sample_count": len(times),
        "max_direction_error_deg": float(np.max(angles)),
        "rms_direction_error_deg": float(np.sqrt(np.mean(angles**2))),
        "max_distance_error_km": float(np.max(distance_error) / 1000.0),
        "rms_distance_error_km": float(np.sqrt(np.mean(distance_error**2)) / 1000.0),
    }
    passed = metrics["max_direction_error_deg"] <= angular_limit_deg
    return result_payload(
        case,
        status="Pass" if passed else "Fail",
        inputs={
            "scenario": "Scenario6",
            "reference_object": "Satellite1",
            "epoch_utc": START,
            "stop_utc": STOP,
            "step_s": 300.0,
            "stk_sun_vector": "Satellite-to-Sun J2000 Data Provider; satellite J2000 position added to obtain geocentric vector",
            "sdtwin_model": model_name,
        },
        stk_outputs=outputs,
        sdtwin_outputs=[project_path],
        metrics=metrics,
        acceptance=f"max Sun direction error <= {angular_limit_deg:g} deg",
        note="Distance is reported diagnostically; direction is the operational acceptance metric.",
    )


def case_sun_analytical(case: CaseDefinition, stk: StkConnectClient, case_dir: Path) -> dict[str, Any]:
    return sun_comparison(
        case,
        stk,
        case_dir,
        lambda epoch: sun_position_analytical(epoch, frame="GCRS"),
        angular_limit_deg=0.1,
        model_name="low-order analytical MOD model transformed to GCRS",
    )


def case_sun_ephemeris(case: CaseDefinition, stk: StkConnectClient, case_dir: Path) -> dict[str, Any]:
    return sun_comparison(
        case,
        stk,
        case_dir,
        lambda epoch: sun_position_ephemeris(epoch, ephemeris="builtin"),
        angular_limit_deg=0.01,
        model_name="Astropy offline builtin ephemeris (geometric Earth-to-Sun)",
    )


def case_sun_beta(case: CaseDefinition, stk: StkConnectClient, case_dir: Path) -> dict[str, Any]:
    outputs, times, position, velocity, sun = solar_reference(stk, case_dir)
    beta_path = stk.export_report(
        "*/Satellite/Satellite1",
        "Beta Angle",
        case_dir / "stk" / "beta_angle.csv",
        start=START_STK,
        stop=STOP_STK,
        step_s=300.0,
    )
    _, beta_rows = read_provider_csv(beta_path)
    stk_beta = numeric_columns(beta_rows)[:, 0]
    project_beta = np.asarray(
        [sun_beta_angle(r, v, s, degrees=True) for r, v, s in zip(position, velocity, sun)]
    )
    signed_error = project_beta - stk_beta
    project_path = case_dir / "sdtwin" / "beta_angle.csv"
    write_vector_csv(project_path, times, ["beta_deg"], project_beta[:, None])
    metrics = {
        "sample_count": len(times),
        "max_absolute_error_deg": float(np.max(np.abs(signed_error))),
        "rms_error_deg": float(np.sqrt(np.mean(signed_error**2))),
        "stk_beta_range_deg": [float(np.min(stk_beta)), float(np.max(stk_beta))],
        "sdtwin_beta_range_deg": [float(np.min(project_beta)), float(np.max(project_beta))],
    }
    passed = metrics["max_absolute_error_deg"] <= 0.01
    return result_payload(
        case,
        status="Pass" if passed else "Fail",
        inputs={
            "orbit_state": "Satellite1 J2000 position and velocity from STK Data Provider",
            "sun_vector": "STK geocentric J2000 vector reconstructed from providers",
            "formula": "asin(h_hat dot s_hat), h = r cross v",
            "step_s": 300.0,
        },
        stk_outputs=[*outputs, beta_path],
        sdtwin_outputs=[project_path],
        metrics=metrics,
        acceptance="max signed beta-angle error <= 0.01 deg",
    )


def solar_intensity_reference(
    stk: StkConnectClient, case_dir: Path
) -> tuple[
    list[Path],
    tuple[datetime, ...],
    np.ndarray,
    np.ndarray,
    np.ndarray,
    np.ndarray,
    np.ndarray,
]:
    outputs, times, position, _, _ = solar_reference(stk, case_dir)
    native_intensity_path = stk.export_report(
        "*/Satellite/Satellite1",
        "Solar Intensity",
        case_dir / "stk" / "solar_intensity_native.csv",
        start=START_STK,
        stop=STOP_STK,
        step_s=300.0,
    )
    custom_path, apparent_sun_path = export_custom_solar_intensity_report(
        stk, case_dir, step_s=300.0
    )
    _, native_rows = read_provider_csv(native_intensity_path)
    _, custom_rows = read_provider_csv(custom_path)
    _, apparent_sun_rows = read_provider_csv(apparent_sun_path)
    custom_times = provider_times(custom_rows)
    if custom_times != times:
        raise RuntimeError("STK custom solar report epochs do not match the state provider")
    custom_values = numeric_columns(custom_rows)
    if custom_values.shape != (len(times), 3):
        raise RuntimeError(
            "STK custom solar report must contain illumination, irradiance, "
            f"and unobstructed irradiance; received {custom_values.shape}"
        )
    native_illumination_percent = numeric_columns(native_rows)[:, 0]
    if not np.allclose(custom_values[:, 0], native_illumination_percent, atol=1e-7):
        raise RuntimeError("custom-report illumination does not match STK Solar Intensity")
    if provider_times(apparent_sun_rows) != times:
        raise RuntimeError("STK apparent-Sun epochs do not match the state provider")
    apparent_satellite_to_sun_m = numeric_columns(apparent_sun_rows)[:, :3] * 1000.0
    apparent_geocentric_sun_m = apparent_satellite_to_sun_m + position
    return (
        [*outputs, apparent_sun_path, native_intensity_path, custom_path],
        times,
        position,
        apparent_geocentric_sun_m,
        custom_values[:, 0],
        custom_values[:, 1],
        custom_values[:, 2],
    )


def case_sun_intensity(case: CaseDefinition, stk: StkConnectClient, case_dir: Path) -> dict[str, Any]:
    (
        outputs,
        times,
        position,
        sun,
        stk_illumination_percent,
        stk_irradiance,
        stk_unobstructed_irradiance,
    ) = solar_intensity_reference(stk, case_dir)
    project_irradiance = np.asarray(
        [sun_intensity(r, s, include_eclipse=True) for r, s in zip(position, sun)]
    )
    unobstructed_irradiance = np.asarray(
        [sun_intensity(r, s, include_eclipse=False) for r, s in zip(position, sun)]
    )
    project_illumination_percent = 100.0 * project_irradiance / unobstructed_irradiance
    illumination_error = project_illumination_percent - stk_illumination_percent
    irradiance_error = project_irradiance - stk_irradiance
    unobstructed_error = unobstructed_irradiance - stk_unobstructed_irradiance
    project_path = case_dir / "sdtwin" / "solar_intensity.csv"
    write_vector_csv(
        project_path,
        times,
        ["illumination_percent", "irradiance_w_m2", "unobstructed_irradiance_w_m2"],
        np.c_[project_illumination_percent, project_irradiance, unobstructed_irradiance],
    )
    metrics = {
        "sample_count": len(times),
        "max_illumination_error_percentage_points": float(
            np.max(np.abs(illumination_error))
        ),
        "rms_illumination_error_percentage_points": float(
            np.sqrt(np.mean(illumination_error**2))
        ),
        "max_irradiance_error_w_m2": float(np.max(np.abs(irradiance_error))),
        "max_unobstructed_irradiance_error_w_m2": float(
            np.max(np.abs(unobstructed_error))
        ),
        "stk_umbra_samples": int(np.sum(stk_illumination_percent <= 1e-9)),
        "sdtwin_umbra_samples": int(np.sum(project_illumination_percent <= 1e-9)),
        "stk_penumbra_samples": int(
            np.sum(
                (stk_illumination_percent > 1e-9)
                & (stk_illumination_percent < 100.0 - 1e-9)
            )
        ),
        "sdtwin_penumbra_samples": int(
            np.sum(
                (project_illumination_percent > 1e-9)
                & (project_illumination_percent < 100.0 - 1e-9)
            )
        ),
        "sdtwin_irradiance_range_w_m2": [float(np.min(project_irradiance)), float(np.max(project_irradiance))],
        "stk_irradiance_range_w_m2": [float(np.min(stk_irradiance)), float(np.max(stk_irradiance))],
    }
    passed = (
        metrics["max_illumination_error_percentage_points"] <= 0.25
        and metrics["max_irradiance_error_w_m2"] <= 2.0
        and metrics["max_unobstructed_irradiance_error_w_m2"] <= 0.05
        and metrics["stk_umbra_samples"] == metrics["sdtwin_umbra_samples"]
        and metrics["stk_penumbra_samples"] == metrics["sdtwin_penumbra_samples"]
    )
    return result_payload(
        case,
        status="Pass" if passed else "Fail",
        inputs={
            "satellite": "Satellite1",
            "step_s": 300.0,
            "solar_constant_sdtwin_w_m2": 1361.0,
            "distance_scaling": "inverse square",
            "eclipse_model_sdtwin": "solar disc occulted by WGS-84 oblate ellipsoid",
            "stk_native_provider": "Solar Intensity (illumination percentage, 0 to 100)",
            "stk_custom_report": "SDCTwin Solar Intensity",
            "stk_unobstructed_formula": "1361 * (149597870700 / apparent_sun_range_m)^2",
            "stk_irradiance_formula": "illumination_percent * unobstructed_irradiance / 100",
        },
        stk_outputs=outputs,
        sdtwin_outputs=[project_path],
        metrics=metrics,
        acceptance=(
            "illumination <= 0.25 percentage point, irradiance <= 2 W/m^2, "
            "unobstructed irradiance <= 0.05 W/m^2, and identical sampled "
            "umbra/penumbra counts"
        ),
    )


def case_power_thermal(case: CaseDefinition, stk: StkConnectClient, case_dir: Path) -> dict[str, Any]:
    (
        outputs,
        times,
        _,
        _,
        _,
        stk_driven_irradiance,
        _,
    ) = solar_intensity_reference(stk, case_dir)
    elapsed = np.asarray([(epoch - times[0]).total_seconds() for epoch in times])
    panel = SolarPanel(
        area_m2=2.0,
        efficiency_reference=0.30,
        temperature_reference_k=298.15,
        efficiency_temperature_coefficient_per_k=-0.004,
        absorptivity=0.90,
        emissivity=0.85,
        radiating_area_m2=2.0,
        heat_capacity_j_k=5000.0,
        space_temperature_k=3.0,
    )
    thermal = power_considering_thermal(
        elapsed,
        stk_driven_irradiance,
        np.ones_like(stk_driven_irradiance),
        panel,
        initial_temperature_k=300.0,
    )
    project_path = case_dir / "sdtwin" / "thermal_power.csv"
    write_vector_csv(
        project_path,
        times,
        ["stk_irradiance_w_m2", "incidence_cosine", "incident_power_w", "electrical_power_w", "temperature_k"],
        np.c_[
            stk_driven_irradiance,
            np.ones_like(stk_driven_irradiance),
            thermal.incident_power_w,
            thermal.electrical_power_w,
            thermal.temperature_k,
        ],
    )
    first_expected = panel.efficiency(300.0).item() * panel.area_m2 * stk_driven_irradiance[0]
    first_error = abs(thermal.electrical_power_w[0] - first_expected)
    metrics = {
        "sample_count": len(times),
        "initial_temperature_k": float(thermal.temperature_k[0]),
        "minimum_temperature_k": float(np.min(thermal.temperature_k)),
        "maximum_temperature_k": float(np.max(thermal.temperature_k)),
        "final_temperature_k": float(thermal.temperature_k[-1]),
        "initial_power_identity_error_w": float(first_error),
        "maximum_electrical_power_w": float(np.max(thermal.electrical_power_w)),
        "all_outputs_finite": bool(
            np.all(np.isfinite(thermal.temperature_k))
            and np.all(np.isfinite(thermal.electrical_power_w))
        ),
    }
    passed = metrics["all_outputs_finite"] and first_error <= 1e-9 and metrics["minimum_temperature_k"] > 0.0
    return result_payload(
        case,
        status="Pass" if passed else "Fail",
        inputs={
            "irradiance_source": "STK illumination percentage multiplied by inverse-square solar irradiance",
            "incidence_cosine": 1.0,
            "initial_temperature_k": 300.0,
            "panel": asdict(panel),
            "model_boundary": "STK 11.2 supplies illumination; SDCTwin uniquely integrates the one-node thermal balance",
        },
        stk_outputs=outputs,
        sdtwin_outputs=[project_path],
        metrics=metrics,
        acceptance="STK-fed boundary data, exact initial power identity, positive finite temperature and power",
        note=(
            "STK 11.2 has no equivalent transient one-node thermal Data Provider. This is a "
            "hybrid validation: STK is the real irradiance/eclipse source; thermal integration "
            "is checked by physical identities and boundedness, not claimed as a native STK temperature comparison."
        ),
    )


def case_srp(case: CaseDefinition, stk: StkConnectClient, case_dir: Path) -> dict[str, Any]:
    srp_epoch = START + timedelta(minutes=20)
    srp_start_stk = "17 Aug 2026 04:20:00.000"
    srp_stop_stk = "17 Aug 2026 04:21:00.000"
    srp_initial = TwoBodyPropagator().propagate(nominal_state(), (srp_epoch,)).state(0)
    provider_area_to_mass = 9999.0
    target_area_to_mass = 0.02
    paths: list[str] = []
    provider_paths: list[Path] = []
    try:
        for name, enabled in (("SDC_SRP_OFF", False), ("SDC_SRP_ON", True)):
            path = create_satellite_cartesian(
                stk,
                name,
                "HPOP",
                step_s=60.0,
                state=srp_initial,
                start_stk=srp_start_stk,
                stop_stk=srp_stop_stk,
            )
            paths.append(path)
            configure_hpop(
                stk,
                path,
                srp=enabled,
                srp_area_to_mass_m2_kg=provider_area_to_mass,
                start_stk=srp_start_stk,
                stop_stk=srp_stop_stk,
            )
            accel_path = stk.export_report(
                path,
                "J2000 Acceleration",
                case_dir / "stk" / f"{'on' if enabled else 'off'}_j2000_acceleration.csv",
                start=srp_start_stk,
                stop=srp_start_stk,
                step_s=60.0,
            )
            provider_paths.append(accel_path)
        # Use the SRP-on satellite for matching J2000 state and Sun providers.
        on_path = paths[1]
        state_path, times, position, _ = state_provider(
            stk,
            on_path,
            case_dir,
            style="J2000 Position Velocity",
            filename="on_j2000_state.csv",
            step_s=60.0,
            start_stk=srp_start_stk,
            stop_stk=srp_start_stk,
        )
        sun_path = stk.export_report(
            on_path,
            "Sun Vector J2000",
            case_dir / "stk" / "on_sun_vector_j2000.csv",
            start=srp_start_stk,
            stop=srp_start_stk,
            step_s=60.0,
        )
        provider_paths.extend([state_path, sun_path])
        acceleration_values = []
        for accel_path in provider_paths[:2]:
            _, rows = read_provider_csv(accel_path)
            acceleration_values.append(numeric_columns(rows)[0, :3] * 1000.0)
        stk_srp = acceleration_values[1] - acceleration_values[0]
        _, sun_rows = read_provider_csv(sun_path)
        satellite_to_sun = numeric_columns(sun_rows)[0, :3] * 1000.0
        sun_geocentric = satellite_to_sun + position[0]
        project_srp_amplified = sun_radiation_pressure(
            position[0],
            sun_geocentric,
            area_to_mass_m2_kg=provider_area_to_mass,
            reflectivity_coefficient=1.3,
            include_eclipse=True,
        )
        scale_to_target = target_area_to_mass / provider_area_to_mass
        project_srp = project_srp_amplified * scale_to_target
        stk_srp_target = stk_srp * scale_to_target
        magnitude_stk = float(np.linalg.norm(stk_srp))
        magnitude_project = float(np.linalg.norm(project_srp_amplified))
        relative_error = abs(magnitude_project - magnitude_stk) / max(magnitude_stk, 1e-30)
        # The acceleration CSV is deliberately amplified to overcome six-decimal
        # formatting, which is sufficient for magnitude but too coarse for a
        # microradian direction test.  For the STK spherical model, direction is
        # exactly away from the Sun, so use its Sun Vector Data Provider as the
        # independent direction oracle.
        stk_direction = -satellite_to_sun / np.linalg.norm(satellite_to_sun)
        project_direction = project_srp_amplified / magnitude_project
        direction_error = (
            float(
                np.arccos(
                    np.clip(
                        np.dot(stk_direction, project_direction),
                        -1.0,
                        1.0,
                    )
                )
            )
            if magnitude_project > 0.0
            else float("inf")
        )
        project_path = case_dir / "sdtwin" / "srp_acceleration.csv"
        write_vector_csv(project_path, times, ["ax_m_s2", "ay_m_s2", "az_m_s2"], project_srp[None, :])
        metrics = {
            "provider_amplified_stk_srp_m_s2": stk_srp,
            "provider_amplified_sdtwin_srp_m_s2": project_srp_amplified,
            "target_stk_srp_acceleration_m_s2": stk_srp_target,
            "target_sdtwin_srp_acceleration_m_s2": project_srp,
            "stk_direction_from_sun_vector": stk_direction,
            "provider_amplified_stk_magnitude_m_s2": magnitude_stk,
            "provider_amplified_sdtwin_magnitude_m_s2": magnitude_project,
            "magnitude_relative_error": relative_error,
            "direction_error_rad": direction_error,
        }
        passed = relative_error <= 0.001 and direction_error <= 1e-6
        return result_payload(
            case,
            status="Pass" if passed else "Fail",
            inputs={
                "epoch_utc": srp_epoch,
                "stk_method": "difference of matched HPOP acceleration providers with spherical SRP on/off",
                "target_area_to_mass_m2_kg": target_area_to_mass,
                "provider_amplification_area_to_mass_m2_kg": provider_area_to_mass,
                "provider_amplification_reason": "six-decimal acceleration CSV quantization; normalized linearly back to target A/m",
                "reflectivity_coefficient": 1.3,
                "shadow_model": "STK DualCone; SDCTwin WGS-84 ellipsoidal visible-disc fraction",
                "sun_direction": "STK J2000 Sun Vector provider",
            },
            stk_outputs=provider_paths,
            sdtwin_outputs=[project_path],
            metrics=metrics,
            acceptance="magnitude relative error <= 0.1% and direction error <= 1e-6 rad",
        )
    finally:
        for path in reversed(paths):
            remove_object(stk, path)


def create_access_objects(stk: StkConnectClient, satellite_name: str) -> tuple[str, str]:
    satellite_path = create_satellite_cartesian(
        stk, satellite_name, "TwoBody", step_s=60.0, axes="ICRF"
    )
    facility_path = "*/Facility/SDC_GROUND"
    remove_object(stk, facility_path)
    stk.command("New / */Facility SDC_GROUND NoDefault")
    stk.command(f"SetPosition {facility_path} Geodetic 1.3521 103.8198 0.0")
    stk.command(f"SetConstraint {facility_path} ElevationAngle Min 10.0")
    return satellite_path, facility_path


def export_access_reference(
    stk: StkConnectClient,
    satellite_path: str,
    facility_path: str,
    case_dir: Path,
) -> list[Path]:
    # Access returns a length-prefixed payload in addition to ACK.  Consume it
    # here so the socket remains synchronized before ReportCreate commands.
    stk.query_single(
        f'Access {satellite_path} {facility_path} TimePeriod "{START_STK}" "{STOP_STK}" '
        "MaxStepSize 60 MinStepSize 0.01 TimeConvergence 0.01 EventsBasedOnSamples Off "
        "Mode Transpond AberrationType None"
    )
    access_path = stk.export_report(
        satellite_path,
        "Access",
        case_dir / "stk" / "access_intervals.csv",
        access_object=facility_path,
    )
    aer_path = stk.export_report(
        satellite_path,
        "AER",
        case_dir / "stk" / "aer_during_access.csv",
        time_period="UseAccessTimes",
        step_s=10.0,
        access_object=facility_path,
    )
    return [access_path, aer_path]


def parse_access_windows(path: Path) -> list[tuple[datetime, datetime, float]]:
    headers, rows = read_provider_csv(path)
    if not rows:
        return []
    lower = [header.lower() for header in headers]
    start_index = next(index for index, value in enumerate(lower) if "start" in value and "time" in value)
    stop_index = next(index for index, value in enumerate(lower) if ("stop" in value or "end" in value) and "time" in value)
    duration_index = next(index for index, value in enumerate(lower) if "duration" in value)
    windows = []
    for row in rows:
        values = [row[header] for header in headers]
        windows.append(
            (
                parse_stk_time(values[start_index]),
                parse_stk_time(values[stop_index]),
                float(values[duration_index]),
            )
        )
    return windows


def write_access_csv(path: Path, windows: Iterable[Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["start_utc", "stop_utc", "duration_s"])
        for window in windows:
            writer.writerow([window.start.isoformat(), window.end.isoformat(), window.duration_s])


def compare_access_windows(
    stk_windows: list[tuple[datetime, datetime, float]], project_windows: Iterable[Any]
) -> dict[str, Any]:
    project = list(project_windows)
    count_match = len(stk_windows) == len(project)
    boundary_errors: list[float] = []
    duration_errors: list[float] = []
    for stk_window, project_window in zip(stk_windows, project):
        boundary_errors.extend(
            [
                abs((project_window.start - stk_window[0]).total_seconds()),
                abs((project_window.end - stk_window[1]).total_seconds()),
            ]
        )
        duration_errors.append(abs(project_window.duration_s - stk_window[2]))
    return {
        "stk_interval_count": len(stk_windows),
        "sdtwin_interval_count": len(project),
        "interval_count_match": count_match,
        "max_boundary_error_s": max(boundary_errors, default=float("inf") if not count_match else 0.0),
        "max_duration_error_s": max(duration_errors, default=float("inf") if not count_match else 0.0),
    }


def access_inputs() -> dict[str, Any]:
    return {
        "scenario": "Scenario6",
        "epoch_utc": START,
        "stop_utc": STOP,
        "satellite_initial_elements": asdict(nominal_elements()),
        "propagator": "TwoBody",
        "ground_station_geodetic_deg_m": [1.3521, 103.8198, 0.0],
        "minimum_elevation_deg": 10.0,
        "sensor_half_angle_deg": 180.0,
        "stk_access": {
            "max_step_s": 60.0,
            "min_step_s": 0.01,
            "time_convergence_s": 0.01,
            "events_based_on_samples": False,
            "aberration": "None",
            "light_time": "Off/Transpond",
        },
    }


def case_access_propagation(case: CaseDefinition, stk: StkConnectClient, case_dir: Path) -> dict[str, Any]:
    satellite_path, facility_path = create_access_objects(stk, "SDC_ACCESS_PROP")
    try:
        outputs = export_access_reference(stk, satellite_path, facility_path, case_dir)
        stk_windows = parse_access_windows(outputs[0])
        project = access_propagation(
            TwoBodyPropagator(),
            nominal_state(),
            GroundTarget.from_degrees(1.3521, 103.8198, 0.0, "SDC_GROUND"),
            NadirSensor.from_degrees(180.0, minimum_elevation_deg=10.0),
            start=START,
            stop=STOP,
            propagation_step_s=60.0,
            scan_step_s=20.0,
            boundary_tolerance_s=0.01,
        )
        project_path = case_dir / "sdtwin" / "access_intervals.csv"
        write_access_csv(project_path, project.windows)
        metrics = compare_access_windows(stk_windows, project.windows)
        passed = (
            metrics["interval_count_match"]
            and metrics["max_boundary_error_s"] <= 1.0
            and metrics["max_duration_error_s"] <= 2.0
        )
        inputs = access_inputs()
        inputs["sdtwin"] = {
            "propagation_step_s": 60.0,
            "scan_step_s": 20.0,
            "boundary_tolerance_s": 0.01,
        }
        return result_payload(
            case,
            status="Pass" if passed else "Fail",
            inputs=inputs,
            stk_outputs=outputs,
            sdtwin_outputs=[project_path],
            metrics=metrics,
            acceptance="same interval count, each boundary <= 1 s, duration <= 2 s",
        )
    finally:
        remove_object(stk, facility_path)
        remove_object(stk, satellite_path)


def case_access_interpolation(case: CaseDefinition, stk: StkConnectClient, case_dir: Path) -> dict[str, Any]:
    satellite_path, facility_path = create_access_objects(stk, "SDC_ACCESS_INT")
    try:
        outputs = export_access_reference(stk, satellite_path, facility_path, case_dir)
        stk_windows = parse_access_windows(outputs[0])
        coarse_times = time_grid(START, STOP, 300.0)
        coarse_ephemeris = TwoBodyPropagator().propagate(nominal_state(), coarse_times)
        coarse_path = case_dir / "sdtwin" / "coarse_ephemeris.csv"
        write_state_csv(
            coarse_path,
            coarse_times,
            coarse_ephemeris.positions_m,
            coarse_ephemeris.velocities_m_s,
        )
        project = access_interpolation(
            coarse_ephemeris,
            GroundTarget.from_degrees(1.3521, 103.8198, 0.0, "SDC_GROUND"),
            NadirSensor.from_degrees(180.0, minimum_elevation_deg=10.0),
            scan_step_s=20.0,
            boundary_tolerance_s=0.01,
        )
        project_path = case_dir / "sdtwin" / "access_intervals.csv"
        write_access_csv(project_path, project.windows)
        metrics = compare_access_windows(stk_windows, project.windows)
        passed = (
            metrics["interval_count_match"]
            and metrics["max_boundary_error_s"] <= 0.2
            and metrics["max_duration_error_s"] <= 0.4
        )
        inputs = access_inputs()
        inputs["sdtwin"] = {
            "coarse_ephemeris_step_s": 300.0,
            "interpolator": "CubicHermiteSpline using position and velocity",
            "scan_step_s": 20.0,
            "boundary_tolerance_s": 0.01,
        }
        return result_payload(
            case,
            status="Pass" if passed else "Fail",
            inputs=inputs,
            stk_outputs=outputs,
            sdtwin_outputs=[coarse_path, project_path],
            metrics=metrics,
            acceptance="same interval count and each interpolated boundary <= 0.2 s from STK",
        )
    finally:
        remove_object(stk, facility_path)
        remove_object(stk, satellite_path)


def case_directory(run_dir: Path, case: CaseDefinition) -> Path:
    return run_dir / f"{case.number:02d}_{case.slug}"


def run_case(
    case: CaseDefinition, stk: StkConnectClient, run_dir: Path
) -> dict[str, Any]:
    directory = case_directory(run_dir, case)
    directory.mkdir(parents=True, exist_ok=True)
    before = len(stk.command_log)
    try:
        runner = globals()[case.runner]
        result = runner(case, stk, directory)
    except Exception as exc:
        error_path = directory / "error.txt"
        error_path.write_text(traceback.format_exc(), encoding="utf-8")
        result = result_payload(
            case,
            status="Blocked",
            inputs={},
            stk_outputs=[],
            sdtwin_outputs=[error_path],
            metrics={"error_type": type(exc).__name__, "error": str(exc)},
            acceptance="case must execute without infrastructure or provider error",
            note="Execution was blocked; see error.txt.",
        )
    commands = stk.command_log[before:]
    (directory / "stk_commands.txt").write_text("\n".join(commands) + "\n", encoding="utf-8")
    result["stk_commands_file"] = str((directory / "stk_commands.txt").resolve())
    result["result_file"] = str((directory / "comparison.json").resolve())
    write_json(directory / "inputs.json", result.get("inputs", {}))
    write_json(directory / "comparison.json", result)
    return result


def write_summary(run_dir: Path, results: list[dict[str, Any]], context: dict[str, Any]) -> None:
    with (run_dir / "summary.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["No.", "Case ID", "Function", "Status", "Primary metrics", "Comparison file"])
        for result in results:
            writer.writerow(
                [
                    result["number"],
                    result["case_id"],
                    result["function"],
                    result["status"],
                    json.dumps(result["metrics"], ensure_ascii=False, default=json_default),
                    result["result_file"],
                ]
            )
    counts = {status: sum(result["status"] == status for result in results) for status in ("Pass", "Fail", "Blocked")}
    lines = [
        "# STK Comparison Run",
        "",
        f"- Run ID: `{run_dir.name}`",
        f"- STK: `{context['stk_version']}`",
        "- Scenario: `Scenario6` (pre-existing, not recreated, not saved)",
        "- STK control: Python TCP Connect only; one connection for the full run",
        f"- Result: {counts['Pass']} pass, {counts['Fail']} fail, {counts['Blocked']} blocked",
        "",
        "| No. | Case ID | Function | Status |",
        "|---:|---|---|---|",
    ]
    for result in results:
        lines.append(
            f"| {result['number']} | {result['case_id']} | {result['function']} | {result['status']} |"
        )
    lines.extend(
        [
            "",
            "Each case directory contains `inputs.json`, raw STK Data Provider CSV files, "
            "SDCTwin CSV output, `stk_commands.txt`, and `comparison.json`.",
            "",
        ]
    )
    (run_dir / "summary.md").write_text("\n".join(lines), encoding="utf-8")
    write_json(run_dir / "run_context.json", {**context, "counts": counts})


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--case",
        action="append",
        dest="case_ids",
        choices=sorted(CASE_LOOKUP),
        help="Run one case ID. Repeat to select multiple cases. Default: all 15 cases.",
    )
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=5001)
    parser.add_argument("--run-id", help="Optional output run ID; default is the current UTC timestamp")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    selected = [CASE_LOOKUP[case_id] for case_id in args.case_ids] if args.case_ids else list(CASES)
    run_id = args.run_id or datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    run_dir = HERE / "results" / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    results: list[dict[str, Any]] = []
    with StkConnectClient(args.host, args.port, timeout_s=120.0) as stk:
        configure_connect_units(stk)
        version = stk.query_single("GetSTKVersion /").strip()
        satellites = stk.query_single("ShowNames * Class Satellite").strip()
        if "/Scenario/Scenario6/" not in satellites:
            raise RuntimeError(
                "The open STK scenario is not Scenario6 from STKFile; refusing to run against a different scenario."
            )
        context = {
            "run_id": run_id,
            "created_utc": datetime.now(UTC),
            "stk_version": version,
            "stk_connect_host": args.host,
            "stk_connect_port": args.port,
            "scenario": "Scenario6",
            "scenario_file": str((PROJECT_ROOT / "STKFile" / "Scenario6.sc").resolve()),
            "scenario_start_utc": START,
            "scenario_stop_utc": STOP,
            "preexisting_satellites": satellites,
            "selected_cases": [case.case_id for case in selected],
            "stk_started_by_suite": False,
            "scenario_created_by_suite": False,
            "scenario_saved_by_suite": False,
            "control_method": "Python socket to STK Connect; Data Provider exports via ReportCreate Type Export",
        }
        for case in selected:
            print(f"[{case.number:02d}/15] {case.case_id} {case.function}", flush=True)
            result = run_case(case, stk, run_dir)
            results.append(result)
            print(f"  -> {result['status']}", flush=True)
    write_summary(run_dir, results, context)
    (HERE / "results" / "LATEST.txt").write_text(run_id + "\n", encoding="ascii")
    print(f"Results: {run_dir}")
    return 0 if all(result["status"] == "Pass" for result in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
