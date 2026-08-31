"""Orbital-dynamics background retained for readers of the design report."""

from __future__ import annotations


def add_orbital_dynamics_background(document, report: dict) -> None:
    """Explain the mathematical foundation used by the implemented orbit models."""

    add_heading = report["add_heading"]
    add_body = report["add_body"]
    add_equation = report["add_equation"]
    add_table = report["add_table"]
    add_note = report["add_note"]

    add_heading(document, "Orbital Dynamics Background", 1)
    add_body(
        document,
        "This section establishes the orbit-modeling concepts used by the software before the individual "
        "interfaces are specified. It is intentionally implementation-oriented: every equation below either "
        "appears directly in the current code or defines the state, elements, frame, or perturbation semantics "
        "needed to interpret a code result. Detailed input/output contracts and algorithm steps remain in the "
        "Detailed Functional Design section.",
    )

    add_heading(document, "Cartesian state and equations of motion", 2)
    add_body(
        document,
        "The fundamental numerical state is a six-component Cartesian vector. Position and velocity must share "
        "one declared reference frame, and all public orbit states use SI units. Numerical propagation advances "
        "the first-order state equation formed from the kinematic relation and the sum of configured accelerations.",
    )
    add_equation(document, "x(t) = [r(t); v(t)],    dx/dt = [v; a_total]")
    add_equation(document, "a_total = a_pm + a_harmonic + a_3body + a_drag + a_SRP + a_rel + a_extra")
    add_body(
        document,
        "An analytical propagator does not integrate this equation numerically; it solves a reduced orbit model "
        "in orbital elements. HPOP instead uses Cowell's formulation and integrates the Cartesian state directly. "
        "The distinction is important because model error and numerical-integration error are different quantities.",
    )
    add_note(
        document,
        "State contract",
        "GCRS is the inertial-frame contract for TwoBodyPropagator, J2Propagator, and HighPrecisionPropagator. SGP4 returns TEME by definition. Ground geometry and spherical-harmonic gravity use ITRS/ECEF after a real time-dependent transformation.",
    )

    add_heading(document, "Two-body motion and the osculating ellipse", 2)
    add_body(
        document,
        "With a spherical point-mass Earth, acceleration is central and the specific angular momentum and "
        "specific mechanical energy are conserved. For a bound orbit the instantaneous Cartesian state defines "
        "an osculating ellipse: the Keplerian ellipse that has the same position and velocity at that epoch.",
    )
    add_equation(document, "a_pm = -mu r / |r|^3")
    add_equation(document, "h = r x v,    epsilon = |v|^2/2 - mu/|r|,    a = -mu/(2 epsilon)")
    add_equation(document, "e_vec = (v x h)/mu - r/|r|,    e = |e_vec|,    p = a(1-e^2)")
    add_equation(document, "n = sqrt(mu/a^3),    T_orbit = 2 pi/n = 2 pi sqrt(a^3/mu)")
    add_table(
        document,
        "Table BKG-1  Classical-element interpretation",
        ["Element", "Symbol", "Role in the implemented elliptic orbit"],
        [
            ["Semi-major axis", "a", "Sets orbital energy and period."],
            ["Eccentricity", "e", "Sets ellipse shape; the public converter requires 0 <= e < 1."],
            ["Inclination", "i", "Angle between orbit normal and inertial +Z."],
            ["Right ascension of ascending node", "Omega", "Orients the line of nodes in the inertial equatorial plane."],
            ["Argument of periapsis", "omega", "Orients periapsis within the orbital plane."],
            ["True anomaly", "nu", "Locates the spacecraft on the osculating ellipse."],
        ],
        [1.78, 0.75, 3.24],
        font_size=8.6,
    )
    add_body(
        document,
        "Classical elements are singular for circular and/or equatorial orbits because periapsis or the line of "
        "nodes is undefined. The software therefore applies deterministic conventions documented in DFD-07 so "
        "that conversion back to Cartesian position and velocity remains reproducible.",
    )

    add_heading(document, "Anomalies and time propagation", 2)
    add_body(
        document,
        "True anomaly is geometrically intuitive, but time advances uniformly in mean anomaly for an ideal "
        "two-body ellipse. Eccentric anomaly connects those quantities. The current two-body and analytical J2 "
        "propagators use the following elliptic relations.",
    )
    add_equation(document, "E = 2 atan2(sqrt(1-e) sin(nu/2), sqrt(1+e) cos(nu/2))")
    add_equation(document, "M = E - e sin E,    M(t) = M0 + n Delta t")
    add_equation(document, "E_(k+1) = E_k - [E_k - e sin E_k - M]/[1 - e cos E_k]")
    add_equation(document, "nu = 2 atan2(sqrt(1+e) sin(E/2), sqrt(1-e) cos(E/2))")
    add_body(
        document,
        "The Newton solve terminates when the correction is below 1e-13 and raises an error after 30 iterations. "
        "Once true anomaly is recovered, the perifocal position and velocity are rotated by R3(Omega) R1(i) "
        "R3(omega) into the inertial frame.",
    )

    add_heading(document, "Earth oblateness and J2 model semantics", 2)
    add_body(
        document,
        "Earth's equatorial bulge makes the gravity field non-spherical. The largest zonal correction is J2. "
        "The software contains two distinct uses of J2: an instantaneous Cartesian acceleration for the legacy "
        "numerical force stack, and a first-order analytical secular model in J2Propagator. These outputs should "
        "not be expected to contain identical short-period behavior.",
    )
    add_equation(document, "a_J2 = (3 J2 mu Re^2)/(2 r^5) [x(5z^2/r^2-1), y(5z^2/r^2-1), z(5z^2/r^2-3)]")
    add_body(
        document,
        "For the analytical propagator, a, e, and i remain fixed. The code uses p=a(1-e^2), the Keplerian mean "
        "motion nK, and a J2-corrected mean motion nbar in all three secular rates.",
    )
    add_equation(document, "q = (3/4) J2 (Re/p)^2")
    add_equation(document, "nbar = nK [1 + q sqrt(1-e^2)(3 cos^2 i - 1)]")
    add_equation(document, "dOmega/dt = -2 q nbar cos i,    domega/dt = q nbar(5 cos^2 i - 1),    dM/dt = nbar")
    add_body(
        document,
        "This first-order secular solution captures the dominant nodal regression and apsidal rotation efficiently. "
        "It deliberately omits short-period J2 oscillations, higher harmonics, atmosphere, third bodies, and radiation pressure.",
    )

    add_heading(document, "Perturbation models used by Cowell propagation", 2)
    add_body(
        document,
        "HPOP forms a declared acceleration stack and integrates the Cartesian equations with DOP853. The "
        "default stack separates central gravity from the non-central EGM2008 series, preventing degree-zero "
        "double counting. Sun and Moon states are shared across forces through sampled cubic ephemeris interpolation.",
    )
    add_equation(document, "a_3b = mu_b [(r_b-r)/|r_b-r|^3 - r_b/|r_b|^3]")
    add_equation(document, "a_drag = -(1/2) Cd (A/m) rho(h) |v-omega_E x r| (v-omega_E x r)")
    add_equation(document, "a_SRP = f_eclipse P_1AU (AU/d)^2 Cr (A/m) u_away")
    add_equation(document, "a_rel = mu/(c^2 r^3) { [4mu/r-|v|^2]r + 4(r dot v)v }")
    add_body(
        document,
        "The drag density is a piecewise exponential engineering atmosphere. The SRP model is a cannonball model "
        "and uses the WGS-84 solar-disc visibility calculation. The Schwarzschild term is the first relativistic "
        "correction implemented by the current force stack. Each approximation and its exclusion boundary is repeated "
        "in the corresponding Detailed Functional Design table.",
    )

    add_heading(document, "Reference frames, epochs, and model interpretation", 2)
    add_body(
        document,
        "A state vector is meaningful only together with its epoch and frame. GCRS, ITRS, and TEME differ in both "
        "orientation and time dependence. Position transforms require rotation; velocity transforms also require "
        "the derivative of that rotation. The module delegates these standards-based transforms to Astropy/ERFA.",
    )
    add_equation(document, "r_B = R_BA(t) r_A,    v_B = R_BA(t) v_A + dR_BA(t)/dt r_A")
    add_table(
        document,
        "Table BKG-2  Orbit-model frame and time context",
        ["Item", "Meaning for this module"],
        [
            ["Aware UTC datetime", "Public epoch contract and requested output grid."],
            ["TT", "Used internally by the analytical Sun polynomial epoch variable."],
            ["UT1 and polar motion", "IERS inputs required for GCRS/ITRS Earth-orientation transformations."],
            ["GCRS", "Inertial-frame contract for analytical and numerical Cartesian orbit propagation."],
            ["ITRS/ECEF", "Earth-fixed frame for WGS-84 ground geometry and gravity synthesis."],
            ["TEME", "Native SGP4 output frame; it must be transformed, not relabelled."],
        ],
        [1.60, 4.17],
        font_size=8.7,
    )
    add_note(
        document,
        "Interpretation rule",
        "Two-body and J2 results are model-specific analytical trajectories; SGP4 is meaningful with TLE mean-element semantics; HPOP accuracy depends on the declared force stack, gravity data, Earth-orientation data, ephemeris source, and numerical tolerances. The word 'high precision' does not remove the need to record those inputs.",
    )

    add_heading(document, "Model hierarchy used in the software", 2)
    add_table(
        document,
        "Table BKG-3  From simplified to composable orbit dynamics",
        ["Model", "Solved quantity", "Included physics", "Primary interpretation"],
        [
            ["Two-body", "Kepler anomaly", "Point-mass Earth", "Exact reference ellipse"],
            ["Analytical J2", "Mean secular elements", "Point mass plus first-order J2 drift", "Fast long-term trend"],
            ["SGP4/SDP4", "TLE mean-element model", "Vallado near/deep-space analytical model", "Catalog/TLE prediction in TEME"],
            ["HPOP", "Cartesian state", "Declared numerical force stack", "Engineering prediction and sensitivity"],
        ],
        [1.02, 1.35, 2.10, 1.30],
        font_size=8.2,
    )

