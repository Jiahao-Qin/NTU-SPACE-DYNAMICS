"""Two-body, J2, and configurable high-precision numerical propagators."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Iterable, Sequence

import numpy as np
from scipy.integrate import solve_ivp

from ..constants import J2_EARTH, MU_EARTH, R_EARTH_EQUATOR
from ..gravity import GravityFieldCoefficients, SphericalHarmonicGravity, load_builtin_egm2008
from ..time import ensure_utc_sequence, seconds_since, time_grid
from ..types import ClassicalElements, Ephemeris, OrbitState
from .elements import oe_to_rv, rv_to_oe
from .forces import (
    BodyEphemerisCache,
    ExponentialAtmosphericDrag,
    ForceModel,
    J2Gravity,
    PointMassGravity,
    SchwarzschildCorrection,
    SolarRadiationPressureForce,
    ThirdBodyGravity,
)


def _require_gcrs(initial_state: OrbitState) -> None:
    if initial_state.frame != "GCRS":
        raise ValueError("numerical propagation requires an initial state in the GCRS frame")


def _solve_kepler(mean_anomaly: np.ndarray, eccentricity: float) -> np.ndarray:
    anomaly = np.asarray(mean_anomaly, dtype=float)
    eccentric_anomaly = anomaly.copy()
    if eccentricity > 0.8:
        eccentric_anomaly.fill(np.pi)
        eccentric_anomaly += np.floor(anomaly / (2.0 * np.pi)) * 2.0 * np.pi
    for _ in range(30):
        correction = (
            eccentric_anomaly - eccentricity * np.sin(eccentric_anomaly) - anomaly
        ) / (1.0 - eccentricity * np.cos(eccentric_anomaly))
        eccentric_anomaly -= correction
        if np.max(np.abs(correction)) < 1e-13:
            return eccentric_anomaly
    raise RuntimeError("Kepler equation failed to converge")


class TwoBodyPropagator:
    """Exact elliptic Kepler propagation using the initial osculating state."""

    def __init__(self, mu_m3_s2: float = MU_EARTH) -> None:
        self.mu_m3_s2 = float(mu_m3_s2)

    def propagate(self, initial_state: OrbitState, times: Iterable[datetime]) -> Ephemeris:
        _require_gcrs(initial_state)
        requested_times = ensure_utc_sequence(times)
        offsets = seconds_since(requested_times, initial_state.epoch)
        initial_elements = rv_to_oe(
            initial_state.position_m,
            initial_state.velocity_m_s,
            epoch=initial_state.epoch,
            mu_m3_s2=self.mu_m3_s2,
        )
        e = initial_elements.eccentricity
        nu0 = initial_elements.anomaly_rad
        eccentric0 = 2.0 * np.arctan2(
            np.sqrt(1.0 - e) * np.sin(nu0 / 2.0),
            np.sqrt(1.0 + e) * np.cos(nu0 / 2.0),
        )
        mean0 = eccentric0 - e * np.sin(eccentric0)
        mean_motion = np.sqrt(self.mu_m3_s2 / initial_elements.semi_major_axis_m**3)
        eccentric = _solve_kepler(mean0 + mean_motion * offsets, e)
        true = 2.0 * np.arctan2(
            np.sqrt(1.0 + e) * np.sin(eccentric / 2.0),
            np.sqrt(1.0 - e) * np.cos(eccentric / 2.0),
        )
        positions = np.empty((len(requested_times), 3))
        velocities = np.empty_like(positions)
        for index, anomaly in enumerate(true):
            elements = ClassicalElements(
                initial_elements.semi_major_axis_m,
                e,
                initial_elements.inclination_rad,
                initial_elements.raan_rad,
                initial_elements.argument_of_periapsis_rad,
                float(anomaly),
            )
            positions[index], velocities[index] = oe_to_rv(elements, self.mu_m3_s2)
        return Ephemeris(requested_times, positions, velocities, "GCRS")

    def propagate_grid(
        self, initial_state: OrbitState, stop: datetime, step_s: float, start: datetime | None = None
    ) -> Ephemeris:
        return self.propagate(
            initial_state, time_grid(start or initial_state.epoch, stop, step_s)
        )


@dataclass
class NumericalPropagator:
    force_models: Sequence[ForceModel]
    relative_tolerance: float = 1e-11
    position_tolerance_m: float = 1e-3
    velocity_tolerance_m_s: float = 1e-6
    max_step_s: float = 300.0

    def propagate(self, initial_state: OrbitState, times: Iterable[datetime]) -> Ephemeris:
        _require_gcrs(initial_state)
        requested_times = ensure_utc_sequence(times)
        offsets = seconds_since(requested_times, initial_state.epoch)
        if np.any(offsets < 0.0):
            raise ValueError("numerical propagation currently requires times at or after the epoch")
        if np.any(np.diff(offsets) <= 0.0):
            raise ValueError("numerical propagation times must be strictly increasing")

        def dynamics(elapsed_s: float, state: np.ndarray) -> np.ndarray:
            acceleration = np.zeros(3)
            for model in self.force_models:
                acceleration += model.acceleration(elapsed_s, state, initial_state.epoch)
            return np.concatenate((state[3:], acceleration))

        if offsets[-1] == 0.0:
            return Ephemeris(
                requested_times,
                initial_state.position_m[None, :],
                initial_state.velocity_m_s[None, :],
                "GCRS",
            )
        for model in self.force_models:
            prepare = getattr(model, "prepare", None)
            if prepare is not None:
                prepare(initial_state.epoch, float(offsets[-1]))
        solution = solve_ivp(
            dynamics,
            (0.0, float(offsets[-1])),
            initial_state.vector,
            method="DOP853",
            t_eval=offsets,
            rtol=self.relative_tolerance,
            atol=np.array([self.position_tolerance_m] * 3 + [self.velocity_tolerance_m_s] * 3),
            max_step=self.max_step_s,
        )
        if not solution.success:
            raise RuntimeError(f"orbit integration failed: {solution.message}")
        return Ephemeris(requested_times, solution.y[:3].T, solution.y[3:].T, "GCRS")

    def propagate_grid(
        self, initial_state: OrbitState, stop: datetime, step_s: float, start: datetime | None = None
    ) -> Ephemeris:
        return self.propagate(
            initial_state, time_grid(start or initial_state.epoch, stop, step_s)
        )


class J2Propagator:
    """First-order analytical J2 propagator for secular orbit evolution.

    The model follows the same contract as STK's ``J2Perturbation``
    propagator: semi-major axis, eccentricity, and inclination remain fixed,
    while RAAN, argument of periapsis, and mean anomaly advance at their
    first-order J2 secular rates.  Short-period J2 oscillations, drag, third
    bodies, and radiation pressure are intentionally outside this model.

    The numerical-tolerance and ``max_step_s`` arguments are retained for API
    compatibility with earlier releases.  They are validated and exposed as
    attributes, but an analytical propagator has no integration step size.
    """

    def __init__(
        self,
        *,
        mu_m3_s2: float = MU_EARTH,
        equatorial_radius_m: float = R_EARTH_EQUATOR,
        j2: float = J2_EARTH,
        relative_tolerance: float = 1e-11,
        position_tolerance_m: float = 1e-3,
        velocity_tolerance_m_s: float = 1e-6,
        max_step_s: float = 300.0,
    ) -> None:
        values = {
            "mu_m3_s2": mu_m3_s2,
            "equatorial_radius_m": equatorial_radius_m,
            "j2": j2,
            "relative_tolerance": relative_tolerance,
            "position_tolerance_m": position_tolerance_m,
            "velocity_tolerance_m_s": velocity_tolerance_m_s,
            "max_step_s": max_step_s,
        }
        for name, value in values.items():
            if not np.isfinite(value) or value <= 0.0:
                raise ValueError(f"{name} must be a finite positive number")
        self.mu_m3_s2 = float(mu_m3_s2)
        self.equatorial_radius_m = float(equatorial_radius_m)
        self.j2 = float(j2)
        self.relative_tolerance = float(relative_tolerance)
        self.position_tolerance_m = float(position_tolerance_m)
        self.velocity_tolerance_m_s = float(velocity_tolerance_m_s)
        self.max_step_s = float(max_step_s)

    def propagate(self, initial_state: OrbitState, times: Iterable[datetime]) -> Ephemeris:
        _require_gcrs(initial_state)
        requested_times = ensure_utc_sequence(times)
        offsets = seconds_since(requested_times, initial_state.epoch)
        if np.any(offsets < 0.0):
            raise ValueError("J2 propagation currently requires times at or after the epoch")
        if np.any(np.diff(offsets) <= 0.0):
            raise ValueError("J2 propagation times must be strictly increasing")

        initial_elements = rv_to_oe(
            initial_state.position_m,
            initial_state.velocity_m_s,
            epoch=initial_state.epoch,
            mu_m3_s2=self.mu_m3_s2,
        )
        semi_major_axis = initial_elements.semi_major_axis_m
        eccentricity = initial_elements.eccentricity
        inclination = initial_elements.inclination_rad
        semilatus_rectum = semi_major_axis * (1.0 - eccentricity**2)
        keplerian_mean_motion = np.sqrt(self.mu_m3_s2 / semi_major_axis**3)
        base_factor = 0.75 * self.j2 * (
            self.equatorial_radius_m / semilatus_rectum
        ) ** 2

        # STK's first-order implementation uses the J2-corrected mean motion
        # in all three secular rates, not only in the mean-anomaly rate.
        secular_mean_motion = keplerian_mean_motion * (
            1.0
            + base_factor
            * np.sqrt(1.0 - eccentricity**2)
            * (3.0 * np.cos(inclination) ** 2 - 1.0)
        )
        rate_factor = base_factor * secular_mean_motion
        raan_rate = -2.0 * rate_factor * np.cos(inclination)
        periapsis_rate = rate_factor * (5.0 * np.cos(inclination) ** 2 - 1.0)

        true_anomaly0 = initial_elements.anomaly_rad
        eccentric_anomaly0 = 2.0 * np.arctan2(
            np.sqrt(1.0 - eccentricity) * np.sin(true_anomaly0 / 2.0),
            np.sqrt(1.0 + eccentricity) * np.cos(true_anomaly0 / 2.0),
        )
        mean_anomaly0 = eccentric_anomaly0 - eccentricity * np.sin(eccentric_anomaly0)
        eccentric_anomaly = _solve_kepler(
            mean_anomaly0 + secular_mean_motion * offsets,
            eccentricity,
        )
        true_anomaly = 2.0 * np.arctan2(
            np.sqrt(1.0 + eccentricity) * np.sin(eccentric_anomaly / 2.0),
            np.sqrt(1.0 - eccentricity) * np.cos(eccentric_anomaly / 2.0),
        )

        positions = np.empty((len(requested_times), 3))
        velocities = np.empty_like(positions)
        for index, anomaly in enumerate(true_anomaly):
            elements = ClassicalElements(
                semi_major_axis,
                eccentricity,
                inclination,
                initial_elements.raan_rad + raan_rate * offsets[index],
                initial_elements.argument_of_periapsis_rad
                + periapsis_rate * offsets[index],
                float(anomaly),
            )
            positions[index], velocities[index] = oe_to_rv(elements, self.mu_m3_s2)
        return Ephemeris(requested_times, positions, velocities, "GCRS")

    def propagate_grid(
        self, initial_state: OrbitState, stop: datetime, step_s: float, start: datetime | None = None
    ) -> Ephemeris:
        return self.propagate(
            initial_state, time_grid(start or initial_state.epoch, stop, step_s)
        )


class HighPrecisionPropagator(NumericalPropagator):
    """Engineering HPOP with an explicit, auditable force-model stack.

    The baseline uses the bundled EGM2008 field through degree/order 70, plus
    Sun/Moon third bodies and the Schwarzschild correction.  Drag and SRP are
    enabled when a positive area-to-mass ratio is supplied.  Set
    ``gravity_degree=None`` for the legacy point-mass-plus-J2 stack, or supply
    mission-specific ICGEM coefficients with ``gravity_coefficients``.
    """

    def __init__(
        self,
        *,
        area_to_mass_m2_kg: float = 0.0,
        drag_coefficient: float = 2.2,
        reflectivity_coefficient: float = 1.3,
        gravity_degree: int | None = 70,
        gravity_order: int | None = None,
        gravity_coefficients: GravityFieldCoefficients | None = None,
        include_third_body: bool = True,
        include_relativity: bool = True,
        extra_forces: Sequence[ForceModel] = (),
        relative_tolerance: float = 1e-11,
        position_tolerance_m: float = 1e-3,
        velocity_tolerance_m_s: float = 1e-6,
        max_step_s: float = 60.0,
    ) -> None:
        if area_to_mass_m2_kg < 0.0:
            raise ValueError("area_to_mass_m2_kg must be non-negative")
        models: list[ForceModel] = []
        if gravity_degree is None:
            models.extend((PointMassGravity(), J2Gravity()))
        else:
            coefficients = gravity_coefficients or load_builtin_egm2008(gravity_degree)
            models.extend(
                (
                    PointMassGravity(coefficients.mu_m3_s2),
                    SphericalHarmonicGravity(
                        coefficients,
                        max_degree=gravity_degree,
                        max_order=gravity_order,
                    ),
                )
            )
        body_ephemeris = BodyEphemerisCache()
        if include_third_body:
            models.extend(
                (
                    ThirdBodyGravity("sun", body_ephemeris),
                    ThirdBodyGravity("moon", body_ephemeris),
                )
            )
        if area_to_mass_m2_kg > 0.0:
            models.extend(
                (
                    ExponentialAtmosphericDrag(area_to_mass_m2_kg, drag_coefficient),
                    SolarRadiationPressureForce(
                        area_to_mass_m2_kg, reflectivity_coefficient, body_ephemeris
                    ),
                )
            )
        if include_relativity:
            models.append(SchwarzschildCorrection())
        models.extend(extra_forces)
        super().__init__(
            models,
            relative_tolerance,
            position_tolerance_m,
            velocity_tolerance_m_s,
            max_step_s,
        )
