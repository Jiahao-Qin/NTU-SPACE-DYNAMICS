"""Code-aligned detailed functional-design content for the design report."""

from __future__ import annotations

from docx.oxml.ns import qn

from design_report_principles import FORMULA_PRINCIPLES


def add_current_detailed_function_design(document, report: dict) -> None:
    add_heading = report["add_heading"]
    add_table = report["add_table"]
    add_detailed_function_table = report["add_detailed_function_table"]

    def detail(number, title, definition, inputs, outputs, api, working_principle):
        if number not in {5, 8, 13, 14, 17}:
            add_heading(document, title, 3)
        add_detailed_function_table(
            document,
            f"Table DFD-{number:02d}  Detailed design of {title}",
            definition,
            inputs,
            outputs,
            api,
            FORMULA_PRINCIPLES.get(number, working_principle),
        )

    add_heading(document, "Common data models", 2)
    add_table(
        document,
        "Table DFD-00  Core data objects",
        ["Object", "Stored data", "Invariant or behavior"],
        [
            ["OrbitState", "epoch; position_m[3]; velocity_m_s[3]; frame", "Aware UTC epoch; SI units; frame is GCRS, ITRS, or TEME."],
            ["Ephemeris", "times[N]; positions_m[N,3]; velocities_m_s[N,3]; frame", "Aligned arrays; strictly ordered epochs where required; state(i) reconstructs OrbitState."],
            ["ClassicalElements", "a; e; i; RAAN; argument of periapsis; true anomaly; optional epoch", "Elliptic osculating elements; metres and radians."],
            ["GravityFieldCoefficients", "GM; reference radius; C/S matrices; tide system; source", "Finite, square, fully normalized static field with C00 = 1."],
            ["ThermalPowerResult", "times_s; temperature_k; electrical_power_w; incident_power_w", "One-dimensional arrays aligned to the input time history."],
            ["AccessResult", "windows; sample times; margins; elevation; off-boresight; range", "Traceable event-search output in UTC, radians, and metres."],
        ],
        [1.45, 2.35, 1.97],
        font_size=8.2,
    )

    add_heading(document, "Orbit propagation", 2)
    add_table(
        document,
        "Table DFD-P  Propagator selection and model semantics",
        ["Propagator", "Implemented model", "Frame", "Primary use"],
        [
            ["TwoBodyPropagator", "Exact elliptic Kepler solution from the initial osculating state", "GCRS", "Baseline, initialization, tests, and short ideal arcs"],
            ["J2Propagator", "First-order analytical J2 secular evolution; fixed a, e, and i", "GCRS", "Fast node/perigee drift and STK J2Perturbation-class trends"],
            ["SGP4Propagator", "Vallado SGP4/SDP4 applied to TLE mean elements", "TEME", "Catalog/TLE propagation and operational screening"],
            ["HighPrecisionPropagator", "DOP853 Cowell integration with a composable force stack", "GCRS", "Engineering high-fidelity prediction and sensitivity studies"],
        ],
        [1.35, 2.45, 0.70, 1.27],
        font_size=8.2,
    )

    detail(
        1,
        "Two-body propagator",
        "TwoBodyPropagator analytically advances an elliptic GCRS orbit under point-mass Earth gravity. It converts the initial Cartesian state to osculating classical elements, advances mean anomaly, solves Kepler's equation, and reconstructs position and velocity. Perturbations are intentionally excluded.",
        [
            "mu_m3_s2: positive float gravitational parameter [m^3/s^2]; default MU_EARTH.",
            "initial_state: OrbitState with aware UTC epoch, position_m float[3], velocity_m_s float[3], frame='GCRS'.",
            "times: Iterable[datetime] of aware UTC output epochs; or stop/start datetime plus step_s float [s] for propagate_grid.",
        ],
        [
            "Ephemeris: times tuple[N], positions_m float[N,3], velocities_m_s float[N,3], frame='GCRS'.",
            "Errors: ValueError for a non-GCRS input or a non-elliptic/degenerate state; RuntimeError if Kepler iteration does not converge.",
        ],
        [
            "TwoBodyPropagator(mu_m3_s2=MU_EARTH)",
            ".propagate(initial_state: OrbitState, times: Iterable[datetime]) -> Ephemeris",
            ".propagate_grid(initial_state, stop, step_s, start=None) -> Ephemeris",
        ],
        [
            "Convert r0,v0 with rv_to_oe. For eccentricity e and true anomaly nu0, compute E0 and M0 = E0 - e sin(E0).",
            "Use n = sqrt(mu/a^3) and M(t) = M0 + n(t-t0). Newton iteration solves E - e sin(E) = M to 1e-13 correction tolerance.",
            "Convert E to true anomaly and call oe_to_rv while retaining a, e, i, RAAN, and argument of periapsis. This is exact for the implemented ideal two-body model.",
        ],
    )

    detail(
        2,
        "J2 propagator",
        "J2Propagator implements the same first-order secular model class as STK J2Perturbation. Semi-major axis, eccentricity, and inclination remain fixed, while RAAN, argument of periapsis, and mean anomaly advance at J2-corrected long-term rates. It is analytical and contains no short-period J2 terms.",
        [
            "initial_state: GCRS OrbitState; the osculating state must define an elliptic orbit.",
            "times: strictly increasing aware UTC datetimes at or after initial_state.epoch; grid form accepts stop/start and step_s [s].",
            "model constants: positive mu_m3_s2, equatorial_radius_m, and j2; defaults use package Earth constants.",
            "compatibility controls: relative_tolerance, position_tolerance_m, velocity_tolerance_m_s, max_step_s are validated/exposed but not used by the analytical calculation.",
        ],
        [
            "Ephemeris: GCRS position_m float[N,3] and velocity_m_s float[N,3] at requested epochs.",
            "Model boundary: no J2 short-period oscillations, drag, third bodies, SRP, higher harmonics, or numerical-integration error controls.",
        ],
        [
            "J2Propagator(mu_m3_s2=..., equatorial_radius_m=..., j2=...,",
            "             relative_tolerance=1e-11, position_tolerance_m=1e-3,",
            "             velocity_tolerance_m_s=1e-6, max_step_s=300.0)",
            ".propagate(initial_state, times) -> Ephemeris",
            ".propagate_grid(initial_state, stop, step_s, start=None) -> Ephemeris",
        ],
        [
            "From the initial state compute a, e, i and p = a(1-e^2). The code forms the first-order J2 factor 0.75 J2 (Re/p)^2 and the J2-corrected mean motion.",
            "The corrected mean motion drives the secular RAAN and periapsis rates used by the current STK-aligned implementation. Mean anomaly is advanced and Kepler's equation is solved analytically at every output epoch.",
            "The evolved elements are converted with oe_to_rv. Fixed a, e, and i make the result a mean secular ellipse rather than a numerically integrated J2 trajectory.",
        ],
    )

    detail(
        3,
        "SGP4 propagator",
        "SGP4Propagator is a frame-explicit wrapper around the Vallado python-sgp4 implementation. It parses a two-line element set and propagates its mean elements with SGP4/SDP4, returning raw TEME states in SI units.",
        [
            "line1, line2: str containing a valid TLE record; line endings are stripped before parsing.",
            "times: Iterable[datetime] of aware UTC epochs; converted to two-part Julian dates for sgp4_array.",
        ],
        [
            "Ephemeris: position_m float[N,3], velocity_m_s float[N,3], frame='TEME'.",
            "satellite_number: int property parsed from the TLE.",
            "Errors: ImportError when python-sgp4 is absent; RuntimeError with indexed Vallado error descriptions when propagation fails.",
        ],
        [
            "SGP4Propagator(line1: str, line2: str)",
            ".satellite_number -> int",
            ".propagate(times: Iterable[datetime]) -> Ephemeris",
        ],
        [
            "Satrec.twoline2rv interprets the TLE under SGP4 mean-element semantics. Astropy Time supplies jd1/jd2 arrays to Satrec.sgp4_array.",
            "The library returns kilometres and kilometres per second; the wrapper multiplies both by 1000 and labels the result TEME.",
            "TEME is not relabelled as GCRS or ITRS. Call transform_ephemeris explicitly before inertial comparisons or Earth-fixed geometry.",
        ],
    )

    detail(
        4,
        "High-precision propagator",
        "HighPrecisionPropagator is the configurable Cowell numerical propagator. The default stack combines point-mass Earth gravity, EGM2008 degree/order 70 non-central gravity, Sun and Moon third-body gravity, and the Schwarzschild correction. Positive area-to-mass ratio additionally enables exponential drag and cannonball SRP.",
        [
            "initial_state: GCRS OrbitState; times must be strictly increasing and at/after the initial epoch.",
            "force configuration: gravity_degree int 2..120 or None, gravity_order int|None, optional GravityFieldCoefficients, include_third_body bool, include_relativity bool, extra_forces Sequence[ForceModel].",
            "vehicle configuration: area_to_mass_m2_kg float >=0, drag_coefficient float (default 2.2), reflectivity_coefficient float (default 1.3).",
            "integrator controls: relative_tolerance=1e-11, position_tolerance_m=1e-3, velocity_tolerance_m_s=1e-6, max_step_s=60.0.",
        ],
        [
            "Ephemeris: GCRS states at requested UTC epochs with SI position and velocity arrays.",
            "force_models: ordered Sequence[ForceModel] assembled by the constructor and auditable by the caller.",
            "Errors: validation errors for incompatible inputs; RuntimeError when solve_ivp reports an unsuccessful integration.",
        ],
        [
            "HighPrecisionPropagator(*, area_to_mass_m2_kg=0.0, drag_coefficient=2.2,",
            "    reflectivity_coefficient=1.3, gravity_degree=70, gravity_order=None,",
            "    gravity_coefficients=None, include_third_body=True, include_relativity=True,",
            "    extra_forces=(), relative_tolerance=1e-11, position_tolerance_m=1e-3,",
            "    velocity_tolerance_m_s=1e-6, max_step_s=60.0)",
            ".propagate(initial_state, times) / .propagate_grid(...) -> Ephemeris",
        ],
        [
            "The six-state Cowell equations are dr/dt = v and dv/dt = sum(a_k). Each force model implements acceleration(elapsed_s, state, epoch); optional prepare methods precompute arc data.",
            "solve_ivp uses DOP853, component absolute tolerances [1 mm x3, 1 micrometre/s x3] by default, relative tolerance 1e-11, requested t_eval epochs, and a 60 s maximum step.",
            "gravity_degree=None selects the legacy point-mass plus J2 numerical stack. Otherwise the point-mass term and non-central spherical harmonics are separate, preventing double counting of degree zero.",
        ],
    )

    add_heading(document, "High-order Earth gravity", 2)
    detail(
        5,
        "high-order Earth gravity",
        "The gravity subsystem loads fully normalized static ICGEM fields, provides the packaged tide-free EGM2008 subset through degree/order 120, and evaluates non-central geopotential and acceleration. HPOP uses the field in ITRS and rotates the resulting physical acceleration back to GCRS.",
        [
            "from_icgem path: str|Path to UTF-8 ICGEM text with header and static gfc records; optional max_degree and max_order integers.",
            "load_builtin_egm2008 max_degree: int in [2,120], default 70.",
            "SphericalHarmonicGravity: GravityFieldCoefficients plus max_degree/max_order and EarthOrientationCache.",
            "evaluation position_itrs_m: finite float[3] [m] outside the model reference sphere; acceleration(elapsed_s, state[6], epoch) accepts a GCRS integration state.",
        ],
        [
            "GravityFieldCoefficients: model name, GM [m^3/s^2], reference radius [m], cosine/sine float[D+1,D+1], tide system, source.",
            "potential_fixed: float non-central potential [m^2/s^2].",
            "acceleration_fixed / acceleration: float[3] non-central acceleration [m/s^2] in ITRS / GCRS.",
        ],
        [
            "GravityFieldCoefficients.from_icgem(path, max_degree=None, max_order=None)",
            "load_builtin_egm2008(max_degree=70) -> GravityFieldCoefficients",
            "SphericalHarmonicGravity(coefficients, max_degree=None, max_order=None)",
            ".potential_fixed(position_itrs_m) / .acceleration_fixed(position_itrs_m)",
            ".prepare(epoch, duration_s); .acceleration(elapsed_s, state, epoch)",
        ],
        [
            "The static field uses fully normalized Cnm/Snm coefficients. Harmonics begin at degree 2; degree-zero point-mass gravity is deliberately excluded because HPOP adds it separately.",
            "Potential and its spherical-coordinate derivatives are summed through the selected degree/order using normalized associated Legendre functions. A Cartesian finite-difference fallback handles the exact-pole longitude singularity.",
            "EarthOrientationCache samples GCRS-to-ITRS matrices and interpolates rotations with SLERP. Positions are rotated into ITRS for synthesis and the physical acceleration vector is rotated back without a velocity transport term.",
        ],
    )

    add_heading(document, "Element and Cartesian-state conversion", 2)
    detail(
        6,
        "OE-to-RV conversion",
        "oe_to_rv converts one elliptic osculating ClassicalElements object to an inertial Cartesian position and velocity under a specified gravitational parameter.",
        [
            "elements: ClassicalElements(a [m], e dimensionless, i/RAAN/argument_of_periapsis/true_anomaly [rad], optional epoch).",
            "mu_m3_s2: positive float gravitational parameter [m^3/s^2]; default MU_EARTH.",
        ],
        [
            "position_m: numpy float64[3] inertial Cartesian position [m].",
            "velocity_m_s: numpy float64[3] inertial Cartesian velocity [m/s].",
        ],
        [
            "oe_to_rv(elements: ClassicalElements, mu_m3_s2=MU_EARTH)",
            "    -> tuple[NDArray[float64], NDArray[float64]]",
        ],
        [
            "For p=a(1-e^2), construct perifocal r = p/(1+e cos(nu))[cos(nu),sin(nu),0] and v = sqrt(mu/p)[-sin(nu),e+cos(nu),0].",
            "Rotate both vectors by R3(RAAN) R1(i) R3(argument of periapsis) into the inertial axes.",
            "The current contract supports elliptic elements only and rejects non-positive mu or a true anomaly producing an invalid elliptic radius.",
        ],
    )
    detail(
        7,
        "RV-to-OE conversion",
        "rv_to_oe converts a finite inertial Cartesian state to elliptic osculating classical elements and applies deterministic angular conventions for circular and/or equatorial singularities.",
        [
            "position_m, velocity_m_s: ArrayLike finite vectors with shape (3,), in metres and metres per second.",
            "epoch: optional datetime retained in the returned elements.",
            "mu_m3_s2: positive float [m^3/s^2]; singularity_tolerance: float, default 1e-10.",
        ],
        [
            "ClassicalElements: a [m], e, i [rad], RAAN [rad], argument of periapsis [rad], anomaly [rad], optional epoch.",
            "Errors: zero/radial state, non-finite input, or non-elliptic energy/eccentricity raises ValueError.",
        ],
        [
            "rv_to_oe(position_m, velocity_m_s, *, epoch=None,",
            "         mu_m3_s2=MU_EARTH, singularity_tolerance=1e-10)",
            "    -> ClassicalElements",
        ],
        [
            "Compute specific angular momentum, node vector, eccentricity vector, and specific orbital energy; derive a, e, and i from their norms and dot products.",
            "For circular inclined orbits set argument of periapsis to zero and return argument of latitude as anomaly. For eccentric equatorial orbits set RAAN to zero and use longitude of periapsis.",
            "For circular equatorial orbits set both RAAN and argument of periapsis to zero and return true longitude. These conventions preserve OE-to-RV round-trip reconstruction.",
        ],
    )

    add_heading(document, "Coordinate and frame transformations", 2)
    detail(
        8,
        "coordinate and frame transformations",
        "The coordinate subsystem transforms OrbitState and Ephemeris data among GCRS, ITRS, and TEME with position and velocity transport, and converts WGS-84 geodetic coordinates to/from ITRS/ECEF Cartesian coordinates.",
        [
            "state: OrbitState with source frame and aware UTC epoch; eci_to_ecef requires GCRS and ecef_to_eci requires ITRS.",
            "ephemeris: Ephemeris in GCRS, ITRS, or TEME; target_frame: one of 'GCRS', 'ITRS', 'TEME'.",
            "geodetic input: latitude_rad, longitude_rad floats [rad], altitude_m float [m].",
            "ECEF input: position_m ArrayLike shape (3,) [m].",
        ],
        [
            "OrbitState / Ephemeris: same epochs and SI arrays in the requested frame, including transformed velocities.",
            "geodetic_to_ecef: numpy float64[3] [m].",
            "ecef_to_geodetic: tuple(latitude_rad, longitude_rad, altitude_m).",
        ],
        [
            "eci_to_ecef(state: OrbitState) -> OrbitState",
            "ecef_to_eci(state: OrbitState) -> OrbitState",
            "transform_ephemeris(ephemeris: Ephemeris, target_frame: str) -> Ephemeris",
            "geodetic_to_ecef(latitude_rad, longitude_rad, altitude_m=0.0) -> NDArray[3]",
            "ecef_to_geodetic(position_m) -> tuple[float, float, float]",
        ],
        [
            "Astropy/ERFA performs time-dependent GCRS/ITRS/TEME transformations with bundled IERS data and network access disabled. CartesianDifferential carries velocity so rotational transport terms are included.",
            "A frame label is part of the numeric contract: TEME output from SGP4 is transformed, never merely renamed. Precision runs must archive the IERS table used for UT1-UTC, polar motion, and leap seconds.",
            "Geodetic conversion uses the WGS-84 ellipsoid. The forward path uses the prime-vertical radius; the inverse path iterates latitude and altitude, with an explicit polar-axis case.",
        ],
    )

    add_heading(document, "Solar environment and radiation pressure", 2)
    detail(
        9,
        "analytical Sun position",
        "sun_position_analytical returns a low-order geocentric Earth-to-Sun vector. The native result is mean equator/equinox of date (MOD); the default GCRS option applies the required Astropy frame transformation before use with orbit states.",
        [
            "epoch: timezone-aware datetime; normalized to UTC.",
            "frame: str 'GCRS' (default) or 'MOD'.",
        ],
        ["numpy float64[3]: Earth-to-Sun position vector [m] in the selected frame."],
        ["sun_position_analytical(epoch: datetime, *, frame='GCRS') -> NDArray[float64]"],
        [
            "Convert UTC to TT centuries from J2000; evaluate low-order solar eccentricity, obliquity, perihelion, mean longitude, and mean anomaly polynomials.",
            "Apply the equation-of-centre approximation, inverse-square ellipse geometry, and form the MOD Cartesian vector.",
            "For GCRS, represent the vector in PrecessedGeocentric at the epoch and transform to GCRS with offline IERS configuration.",
        ],
    )
    detail(
        10,
        "ephemeris Sun position",
        "sun_position_ephemeris returns the geometric Earth-to-Sun vector on GCRS-aligned axes using Astropy's offline built-in solar-system ephemeris or a caller-controlled JPL ephemeris/kernel.",
        [
            "epoch: timezone-aware datetime, normalized to UTC.",
            "ephemeris: str, default 'builtin'; may be a supported Astropy ephemeris name or local JPL kernel path when configured.",
        ],
        ["numpy float64[3]: geometric Earth-to-Sun vector [m] on GCRS/ICRS-aligned axes."],
        [
            "sun_position_ephemeris(epoch: datetime, *, ephemeris='builtin')",
            "    -> NDArray[float64]",
        ],
        [
            "Astropy Time constructs the UTC epoch. get_body_barycentric evaluates Sun and Earth barycentric positions under solar_system_ephemeris.set(ephemeris).",
            "Subtract Earth from Sun to obtain the Earth-centred geometric vector, then convert Astropy distance units to metres. The current code does not apply apparent-place or light-time correction.",
            "The built-in path is offline and deterministic; mission work can select a version-controlled local JPL kernel for higher fidelity.",
        ],
    )
    detail(
        11,
        "Sun beta angle",
        "sun_beta_angle computes the signed elevation of the Sun vector above the instantaneous spacecraft orbital plane.",
        [
            "position_m, velocity_m_s, sun_position_m: ArrayLike vectors with shape (3,), expressed in one common inertial frame.",
            "degrees: bool; False returns radians and True returns degrees.",
        ],
        ["float: signed beta angle in radians or degrees according to the flag."],
        [
            "sun_beta_angle(position_m, velocity_m_s, sun_position_m, *, degrees=False)",
            "    -> float",
        ],
        [
            "Form the orbit normal h = r x v and compute beta = asin(clip((h dot s)/(|h||s|), -1, 1)).",
            "The cross-product orientation supplies the sign. Inputs must use the same inertial frame; the function validates vector shapes but does not transform frames.",
        ],
    )
    detail(
        12,
        "eclipse fraction and Sun intensity",
        "eclipse_fraction evaluates the visible fraction of the apparent solar disc after occultation by a WGS-84 oblate Earth. sun_intensity then scales the one-AU solar constant by Sun-spacecraft distance and, optionally, this illumination fraction.",
        [
            "satellite_position_m, sun_position_m: ArrayLike vectors shape (3,) [m] in a common Earth-centred frame.",
            "eclipse radii: positive earth_radius_m, earth_polar_radius_m, sun_radius_m; WGS-84/default Sun constants are supplied.",
            "include_eclipse: bool for sun_intensity, default True.",
        ],
        [
            "eclipse_fraction: float in [0,1], where 0 is full occultation and 1 is full visibility.",
            "sun_intensity: float direct irradiance [W/m^2].",
        ],
        [
            "eclipse_fraction(satellite_position_m, sun_position_m, *,",
            "                 earth_radius_m=..., earth_polar_radius_m=..., sun_radius_m=...) -> float",
            "sun_intensity(satellite_position_m, sun_position_m, *, include_eclipse=True) -> float",
        ],
        [
            "Bounding angular spheres identify full light and full occultation. In the partial band, ray/ellipsoid intersection produces the apparent Earth-limb conic and 256-point Gauss-Legendre quadrature integrates the occulted solar-disc area.",
            "The irradiance uses I = f_eclipse S0 (AU/|r_sun-r_sat|)^2. Setting include_eclipse=False forces f_eclipse=1 while retaining distance scaling.",
        ],
    )
    add_heading(document, "Power considering panel temperature", 2)
    detail(
        13,
        "power considering panel temperature",
        "power_considering_thermal integrates a one-node solar-panel temperature model and evaluates temperature-dependent electrical conversion efficiency on the same input time grid.",
        [
            "times_s: non-empty strictly increasing float[N] elapsed times [s].",
            "irradiance_w_m2: non-negative float[N] [W/m^2], already including eclipse if required.",
            "incidence_cosine: float[N], clipped to [0,1].",
            "panel: SolarPanel(area_m2, efficiency_reference, Tref, temperature coefficient, absorptivity, emissivity, radiating area, heat capacity, space temperature).",
            "initial_temperature_k: positive float [K], default 298.15.",
        ],
        [
            "ThermalPowerResult.times_s: float[N] [s].",
            "temperature_k: float[N] [K]; electrical_power_w and incident_power_w: float[N] [W].",
        ],
        [
            "power_considering_thermal(times_s, irradiance_w_m2, incidence_cosine, panel,",
            "                            *, initial_temperature_k=298.15) -> ThermalPowerResult",
            "SolarPanel.efficiency(temperature_k) -> ndarray clipped to [0,1]",
        ],
        [
            "Incident power is Pinc=A I max(0,cos(theta)); electrical power is eta(T)Pinc with eta(T)=clip(eta_ref[1+k(T-Tref)],0,1).",
            "The energy balance is C dT/dt = alpha Pinc - Pelec - epsilon sigma Arad (T^4-Tspace^4). Inputs are linearly interpolated inside the integrator.",
            "DOP853 integrates the scalar temperature state with rtol 1e-9, atol 1e-8, and a step no larger than 60 s. The model excludes structural conduction, Earth IR/albedo, storage, and MPPT dynamics.",
        ],
    )
    add_heading(document, "Solar radiation pressure", 2)
    detail(
        14,
        "solar radiation pressure",
        "sun_radiation_pressure implements an eclipsed cannonball solar-radiation-pressure model and returns acceleration directed away from the Sun.",
        [
            "satellite_position_m, sun_position_m: ArrayLike vectors shape (3,) [m] in a common frame.",
            "area_to_mass_m2_kg: required non-negative float [m^2/kg].",
            "reflectivity_coefficient: float, default 1.3; include_eclipse: bool, default True.",
        ],
        ["numpy float64[3]: SRP acceleration [m/s^2] in the input frame."],
        [
            "sun_radiation_pressure(satellite_position_m, sun_position_m, *,",
            "                       area_to_mass_m2_kg, reflectivity_coefficient=1.3,",
            "                       include_eclipse=True) -> NDArray[float64]",
        ],
        [
            "Let d = r_sat-r_sun. The direction d/|d| points away from the Sun. Pressure scales from the one-AU constant as P=P_1AU(AU/|d|)^2.",
            "The acceleration is f_eclipse P Cr (A/m) d/|d|. eclipse_fraction supplies f_eclipse when enabled; zero area-to-mass returns a zero vector.",
        ],
    )

    add_heading(document, "Access propagation and interpolation", 2)
    detail(
        15,
        "access propagation",
        "access_propagation samples any propagator that satisfies the OrbitPropagator protocol and then delegates the sampled GCRS ephemeris to the common interpolation-based target-access solver.",
        [
            "propagator: object exposing propagate(initial_state, times) -> Ephemeris.",
            "initial_state: OrbitState compatible with the selected propagator.",
            "target: GroundTarget(latitude_rad, longitude_rad, altitude_m, name); sensor: NadirSensor(half-angle, pitch, roll, minimum elevation, optional maximum range).",
            "start, stop: aware datetime bounds; propagation_step_s=60.0, scan_step_s=20.0, boundary_tolerance_s=0.01 [s].",
        ],
        [
            "AccessResult: target; tuple[AccessWindow]; scan sample_times; combined_margin_rad; elevation_rad; off_boresight_rad; slant_range_m.",
        ],
        [
            "access_propagation(propagator, initial_state, target, sensor, *, start, stop,",
            "                   propagation_step_s=60.0, scan_step_s=20.0,",
            "                   boundary_tolerance_s=0.01) -> AccessResult",
        ],
        [
            "time_grid generates the propagation epochs and propagator.propagate creates the source ephemeris.",
            "The result is passed unchanged to access_interpolation, so all frame, interpolation, geometry, scanning, and boundary-refinement rules are shared between the two access entry points.",
        ],
    )
    detail(
        16,
        "access interpolation",
        "access_interpolation finds target/sensor access windows from an existing sampled GCRS Ephemeris. It uses piecewise cubic Hermite position interpolation constrained by stored velocities, evaluates geometric margins on a dense scan, and refines every detected boundary.",
        [
            "ephemeris: GCRS Ephemeris with at least two strictly increasing samples; positions_m [N,3], velocities_m_s [N,3].",
            "target: GroundTarget; sensor: NadirSensor using the package VVLH convention (+Z nadir, +Y orbit normal).",
            "scan_step_s: positive float [s], default 20.0; boundary_tolerance_s: positive float [s], default 0.01.",
        ],
        [
            "AccessResult.windows: tuple of aware-UTC AccessWindow(start,end) with duration_s.",
            "Diagnostics: sample_times tuple[M], combined_margin_rad float[M], elevation_rad float[M], off_boresight_rad float[M], slant_range_m float[M].",
        ],
        [
            "access_interpolation(ephemeris, target, sensor, *, scan_step_s=20.0,",
            "                     boundary_tolerance_s=0.01) -> AccessResult",
            "EphemerisInterpolator(ephemeris).evaluate_seconds(t) -> (position, velocity)",
        ],
        [
            "CubicHermiteSpline uses ephemeris position as node values and velocity as first derivatives, preserving both at every source epoch.",
            "The dense scan transforms the spacecraft to ITRS for WGS-84 elevation/range and transforms the fixed target to GCRS for sensor off-boresight. The combined margin is the minimum of elevation, half-cone, and optional range margins.",
            "Sign changes define candidate AOS/LOS brackets. scipy.optimize.brentq calls the continuous single-margin evaluator until boundary_tolerance_s is met; midpoint classification converts ordered roots into access windows.",
            "scan_step_s controls event discoverability: a complete window shorter than the scan interval can be missed even though detected boundaries are refined more accurately than the original ephemeris spacing.",
        ],
    )

    add_heading(document, "End-to-end diagnostics", 2)
    detail(
        17,
        "end-to-end diagnostic workflow",
        "examples/end_to_end.py composes the public orbit, gravity, solar, eclipse, thermal-power, and access interfaces into one reproducible engineering workflow and exports aligned summary plots. It is an executable example rather than an additional library API.",
        [
            "CLI --hours: positive float, default 3.0; --step-s: positive float [s], default 60.0.",
            "--gravity-degree: int 2..120, default 70; --output-dir: pathlib.Path; --dpi: positive int, default 300.",
            "embedded scenario: UTC epoch, 7,000 km-class elements, HPOP configuration, Sun-tracking panel, Shanghai GroundTarget, and nadir sensor.",
        ],
        [
            "stdout summaries: forecast interval, state count, radius/speed/beta/illumination/power/temperature ranges, and access windows.",
            "files: end_to_end_timeseries.png, .pdf, .svg, and .tiff in output-dir.",
        ],
        [
            "python examples/end_to_end.py [--hours H] [--step-s S]",
            "       [--gravity-degree D] [--output-dir PATH] [--dpi DPI]",
        ],
        [
            "Build ClassicalElements and convert to a GCRS OrbitState; propagate with HighPrecisionPropagator; evaluate ephemeris Sun vectors, beta angle, WGS-84 eclipse fraction, and distance-scaled irradiance at the same epochs.",
            "Assume ideal Sun tracking for incidence cosine, integrate SolarPanel thermal power, compute access_interpolation, then derive ranges and render the aligned time-series panels.",
            "The plots expose discontinuities, shadow transitions, unexpected saturation, and thermal divergence, but they are engineering diagnostics rather than an orbit-determination validation product.",
        ],
    )


def replace_detailed_function_design(document, report: dict) -> None:
    """Replace the legacy detailed section while preserving report packaging."""

    body = document.element.body
    start = None
    end = None
    for paragraph in document.paragraphs:
        text = " ".join(paragraph.text.split())
        if text == "Detailed Functional Design":
            start = paragraph._p
        elif text == "Public Interface Design":
            end = paragraph._p
            break
    if start is None or end is None:
        raise RuntimeError("cannot locate the detailed functional design section")

    children = list(body)
    start_index = children.index(start)
    end_index = children.index(end)
    for child in children[start_index + 1 : end_index]:
        body.remove(child)

    existing = {id(child) for child in body}
    add_current_detailed_function_design(document, report)
    new_children = [
        child
        for child in list(body)
        if id(child) not in existing and child.tag != qn("w:sectPr")
    ]
    for child in new_children:
        body.remove(child)
    insertion_index = list(body).index(end)
    for child in new_children:
        body.insert(insertion_index, child)
        insertion_index += 1
