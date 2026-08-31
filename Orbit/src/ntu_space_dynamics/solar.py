"""Solar geometry, eclipse, irradiance, beta angle, and SRP models."""

from __future__ import annotations

from contextlib import ExitStack
from datetime import datetime
from functools import lru_cache

import numpy as np
from astropy import units as u
from astropy.coordinates import (
    GCRS,
    PrecessedGeocentric,
    SkyCoord,
    get_body_barycentric,
)
from astropy.coordinates import CartesianRepresentation, solar_system_ephemeris
from astropy.time import Time
from astropy.utils import iers
from numpy.typing import ArrayLike, NDArray

from .constants import (
    ASTRONOMICAL_UNIT,
    R_EARTH_EQUATOR,
    R_EARTH_POLAR,
    R_SUN,
    SOLAR_CONSTANT,
    SOLAR_PRESSURE_1_AU,
)
from .time import ensure_utc, ensure_utc_sequence


def sun_position_analytical(
    epoch: datetime, *, frame: str = "GCRS"
) -> NDArray[np.float64]:
    """Analytical geocentric Sun vector in metres.

    The low-order model follows the mean-elements approach used by the supplied
    Python reference.  Its native frame is mean equator/equinox of date (``MOD``).
    ``frame='GCRS'`` applies Astropy's precession/frame transform so the result can
    be used with package orbit states.
    """

    epoch = ensure_utc(epoch)
    time = Time(epoch, scale="utc")
    centuries = (time.tt.jd - 2451545.0) / 36525.0
    eccentricity = 0.01670862 - 0.00004204 * centuries - 0.00000124 * centuries**2
    obliquity = np.deg2rad(
        23.439302 - 0.013004 * centuries - 0.16e-6 * centuries**2
    )
    perihelion = np.deg2rad(
        282.937347 + 1.719533 * centuries + 0.46e-6 * centuries**2
    )
    mean_longitude = np.deg2rad(
        280.466447 + 36000.769822 * centuries + 0.000304 * centuries**2
    )
    mean_anomaly = mean_longitude - perihelion
    true_anomaly = (
        mean_anomaly
        + eccentricity * (2.0 - 0.25 * eccentricity**2) * np.sin(mean_anomaly)
        + eccentricity**2
        * (1.25 - (11.0 / 24.0) * eccentricity**2)
        * np.sin(2.0 * mean_anomaly)
    )
    longitude = perihelion + true_anomaly
    semi_major_axis = 1.00000102 * ASTRONOMICAL_UNIT
    distance = semi_major_axis * (1.0 - eccentricity**2) / (
        1.0 + eccentricity * np.cos(true_anomaly)
    )
    mod_vector = distance * np.array(
        [
            np.cos(longitude),
            np.sin(longitude) * np.cos(obliquity),
            np.sin(longitude) * np.sin(obliquity),
        ]
    )
    if frame == "MOD":
        return mod_vector
    if frame != "GCRS":
        raise ValueError("frame must be 'MOD' or 'GCRS'")
    coordinate = SkyCoord(
        CartesianRepresentation(mod_vector * u.m),
        frame=PrecessedGeocentric(equinox=time, obstime=time),
    )
    with ExitStack() as stack:
        stack.enter_context(iers.conf.set_temp("auto_download", False))
        stack.enter_context(iers.conf.set_temp("auto_max_age", None))
        converted = coordinate.transform_to(GCRS(obstime=time))
    return converted.cartesian.xyz.to_value(u.m)


def _body_positions_ephemeris(
    body: str, epochs: tuple[datetime, ...], ephemeris: str = "builtin"
) -> NDArray[np.float64]:
    epochs = ensure_utc_sequence(epochs)
    time = Time(list(epochs), scale="utc")
    with ExitStack() as stack:
        stack.enter_context(iers.conf.set_temp("auto_download", False))
        stack.enter_context(iers.conf.set_temp("auto_max_age", None))
        stack.enter_context(solar_system_ephemeris.set(ephemeris))
        body_barycentric = get_body_barycentric(body, time)
        earth_barycentric = get_body_barycentric("earth", time)
        geometric = body_barycentric - earth_barycentric
    # GCRS is kinematically non-rotating with axes aligned to ICRS, so this
    # Earth-centred geometric vector is appropriate for force and eclipse models.
    return geometric.xyz.to_value(u.m).T


def _body_position_ephemeris(
    body: str, epoch: datetime, ephemeris: str = "builtin"
) -> NDArray[np.float64]:
    return _body_positions_ephemeris(body, (ensure_utc(epoch),), ephemeris)[0]


def sun_position_ephemeris(
    epoch: datetime, *, ephemeris: str = "builtin"
) -> NDArray[np.float64]:
    """Astropy geometric Earth-to-Sun vector on GCRS-aligned axes, in metres.

    ``ephemeris='builtin'`` is offline and deterministic.  A local JPL kernel
    path or a configured JPL ephemeris name can be supplied for mission work.
    """

    return _body_position_ephemeris("sun", epoch, ephemeris)


def moon_position_ephemeris(
    epoch: datetime, *, ephemeris: str = "builtin"
) -> NDArray[np.float64]:
    return _body_position_ephemeris("moon", epoch, ephemeris)


def sun_beta_angle(
    position_m: ArrayLike,
    velocity_m_s: ArrayLike,
    sun_position_m: ArrayLike,
    *,
    degrees: bool = False,
) -> float:
    """Signed angle of the Sun above the orbital plane."""

    normal = np.cross(np.asarray(position_m, dtype=float), np.asarray(velocity_m_s, dtype=float))
    sun = np.asarray(sun_position_m, dtype=float)
    if normal.shape != (3,) or sun.shape != (3,):
        raise ValueError("all vectors must have shape (3,)")
    value = float(
        np.arcsin(np.clip(np.dot(normal, sun) / (np.linalg.norm(normal) * np.linalg.norm(sun)), -1.0, 1.0))
    )
    return float(np.rad2deg(value)) if degrees else value


@lru_cache(maxsize=1)
def _solar_disc_quadrature() -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    """Gauss-Legendre nodes used to integrate a partially occulted solar disc."""

    nodes, weights = np.polynomial.legendre.leggauss(256)
    return nodes.astype(float), weights.astype(float)


def _ellipsoid_occulted_disc_fraction(
    satellite: NDArray[np.float64],
    satellite_to_sun: NDArray[np.float64],
    *,
    equatorial_radius_m: float,
    polar_radius_m: float,
    sun_radius_m: float,
) -> float:
    """Fraction of the apparent solar disc hidden by an oblate ellipsoid.

    Rays through the circular solar image are written in a gnomonic image
    plane.  Substitution into the ray/ellipsoid discriminant gives the exact
    apparent limb conic.  Its intersection length with each solar-disc chord
    is integrated by Gauss-Legendre quadrature.
    """

    sun_distance = float(np.linalg.norm(satellite_to_sun))
    sun_direction = satellite_to_sun / sun_distance
    solar_image_radius = float(
        np.tan(np.arcsin(np.clip(sun_radius_m / sun_distance, 0.0, 1.0)))
    )

    reference = (
        np.array([0.0, 0.0, 1.0])
        if abs(sun_direction[2]) < 0.9
        else np.array([1.0, 0.0, 0.0])
    )
    image_x = np.cross(sun_direction, reference)
    image_x /= np.linalg.norm(image_x)
    image_y = np.cross(sun_direction, image_x)

    inverse_axes_squared = np.array(
        [
            1.0 / equatorial_radius_m**2,
            1.0 / equatorial_radius_m**2,
            1.0 / polar_radius_m**2,
        ]
    )

    def quadratic_form(left: NDArray[np.float64], right: NDArray[np.float64]) -> float:
        return float(np.dot(left * inverse_axes_squared, right))

    basis_0 = sun_direction
    basis_x = solar_image_radius * image_x
    basis_y = solar_image_radius * image_y
    observer_q = satellite * inverse_axes_squared
    ellipsoid_constant = quadratic_form(satellite, satellite) - 1.0
    b0 = 2.0 * float(np.dot(observer_q, basis_0))
    bx = 2.0 * float(np.dot(observer_q, basis_x))
    by = 2.0 * float(np.dot(observer_q, basis_y))

    nodes, weights = _solar_disc_quadrature()
    half_chord = np.sqrt(np.maximum(0.0, 1.0 - nodes**2))
    b_base = b0 + bx * nodes
    a0 = (
        quadratic_form(basis_0, basis_0)
        + 2.0 * nodes * quadratic_form(basis_0, basis_x)
        + nodes**2 * quadratic_form(basis_x, basis_x)
    )
    a1 = 2.0 * (
        quadratic_form(basis_0, basis_y)
        + nodes * quadratic_form(basis_x, basis_y)
    )
    a2 = quadratic_form(basis_y, basis_y)
    discriminant_2 = by**2 - 4.0 * ellipsoid_constant * a2
    discriminant_1 = 2.0 * b_base * by - 4.0 * ellipsoid_constant * a1
    discriminant_0 = b_base**2 - 4.0 * ellipsoid_constant * a0

    # D(v) >= 0 identifies rays that meet the infinite ellipsoid.  B(v) < 0
    # then restricts the solution to intersections in front of the spacecraft.
    root_discriminant = discriminant_1**2 - 4.0 * discriminant_2 * discriminant_0
    has_roots = root_discriminant >= 0.0
    square_root = np.sqrt(np.maximum(0.0, root_discriminant))

    discriminant_2_scale = abs(by**2) + abs(4.0 * ellipsoid_constant * a2)
    if abs(discriminant_2) <= np.finfo(float).eps * discriminant_2_scale:
        # This degenerate orientation is extraordinarily rare.  A dense
        # one-dimensional mask retains deterministic behaviour at the limit.
        image_y_nodes = nodes
        total = 0.0
        for image_x_node, image_x_weight, y_limit in zip(nodes, weights, half_chord):
            scaled_y = y_limit * image_y_nodes
            ray = (
                basis_0[None, :]
                + image_x_node * basis_x[None, :]
                + scaled_y[:, None] * basis_y[None, :]
            )
            a_value = np.sum(ray * inverse_axes_squared[None, :] * ray, axis=1)
            b_value = 2.0 * (ray @ observer_q)
            ray_discriminant = b_value**2 - 4.0 * a_value * ellipsoid_constant
            hidden = (ray_discriminant >= 0.0) & (b_value < 0.0)
            total += image_x_weight * y_limit * float(np.dot(weights, hidden))
        return float(np.clip(total / np.pi, 0.0, 1.0))

    first_root = (-discriminant_1 - square_root) / (2.0 * discriminant_2)
    second_root = (-discriminant_1 + square_root) / (2.0 * discriminant_2)
    lower_root = np.minimum(first_root, second_root)
    upper_root = np.maximum(first_root, second_root)

    def forward_interval_length(
        lower: NDArray[np.float64], upper: NDArray[np.float64]
    ) -> NDArray[np.float64]:
        clipped_lower = np.maximum(lower, -half_chord)
        clipped_upper = np.minimum(upper, half_chord)
        if abs(by) > np.finfo(float).tiny:
            forward_limit = -b_base / by
            if by > 0.0:
                clipped_upper = np.minimum(clipped_upper, forward_limit)
            else:
                clipped_lower = np.maximum(clipped_lower, forward_limit)
        else:
            clipped_upper = np.where(b_base < 0.0, clipped_upper, clipped_lower)
        return np.maximum(0.0, clipped_upper - clipped_lower)

    if discriminant_2 < 0.0:
        hidden_length = np.where(
            has_roots,
            forward_interval_length(lower_root, upper_root),
            0.0,
        )
    else:
        below = forward_interval_length(-half_chord, lower_root)
        above = forward_interval_length(upper_root, half_chord)
        all_forward = forward_interval_length(-half_chord, half_chord)
        hidden_length = np.where(has_roots, below + above, all_forward)

    occulted_area = float(np.dot(weights, hidden_length))
    return float(np.clip(occulted_area / np.pi, 0.0, 1.0))


def eclipse_fraction(
    satellite_position_m: ArrayLike,
    sun_position_m: ArrayLike,
    *,
    earth_radius_m: float = R_EARTH_EQUATOR,
    earth_polar_radius_m: float = R_EARTH_POLAR,
    sun_radius_m: float = R_SUN,
) -> float:
    """Visible fraction of the solar disc using WGS-84 ellipsoidal occultation.

    The ellipsoid polar axis is the input frame's positive z-axis, which is the
    convention used by the package's GCRS/J2000 and ITRS states.  Setting
    ``earth_polar_radius_m`` equal to ``earth_radius_m`` recovers a spherical
    occulting body.
    """

    satellite = np.asarray(satellite_position_m, dtype=float)
    sun = np.asarray(sun_position_m, dtype=float)
    if satellite.shape != (3,) or sun.shape != (3,):
        raise ValueError("satellite_position_m and sun_position_m must have shape (3,)")
    satellite_to_sun = sun - satellite
    satellite_to_earth = -satellite
    sun_distance = float(np.linalg.norm(satellite_to_sun))
    earth_distance = float(np.linalg.norm(satellite_to_earth))
    if earth_radius_m <= 0.0 or earth_polar_radius_m <= 0.0 or sun_radius_m <= 0.0:
        raise ValueError("body radii must be positive")
    if earth_polar_radius_m > earth_radius_m:
        raise ValueError("earth_polar_radius_m must not exceed earth_radius_m")
    if earth_distance <= earth_radius_m:
        raise ValueError("satellite must lie outside the Earth")
    sun_angle = float(np.arcsin(np.clip(sun_radius_m / sun_distance, 0.0, 1.0)))
    separation = float(
        np.arccos(
            np.clip(
                np.dot(satellite_to_sun, satellite_to_earth)
                / (sun_distance * earth_distance),
                -1.0,
                1.0,
            )
        )
    )

    # Bounding spheres avoid numerical integration except in the narrow band
    # where the solar image can meet the oblate Earth's apparent limb.
    maximum_earth_angle = float(
        np.arcsin(np.clip(earth_radius_m / earth_distance, 0.0, 1.0))
    )
    minimum_earth_angle = float(
        np.arcsin(np.clip(earth_polar_radius_m / earth_distance, 0.0, 1.0))
    )
    if separation >= sun_angle + maximum_earth_angle:
        return 1.0
    if minimum_earth_angle >= separation + sun_angle:
        return 0.0

    occulted = _ellipsoid_occulted_disc_fraction(
        satellite,
        satellite_to_sun,
        equatorial_radius_m=earth_radius_m,
        polar_radius_m=earth_polar_radius_m,
        sun_radius_m=sun_radius_m,
    )
    return float(np.clip(1.0 - occulted, 0.0, 1.0))


def sun_intensity(
    satellite_position_m: ArrayLike,
    sun_position_m: ArrayLike,
    *,
    include_eclipse: bool = True,
) -> float:
    """Direct solar irradiance at the spacecraft in W/m^2."""

    satellite = np.asarray(satellite_position_m, dtype=float)
    sun = np.asarray(sun_position_m, dtype=float)
    distance = np.linalg.norm(sun - satellite)
    illumination = eclipse_fraction(satellite, sun) if include_eclipse else 1.0
    return float(illumination * SOLAR_CONSTANT * (ASTRONOMICAL_UNIT / distance) ** 2)


def sun_radiation_pressure(
    satellite_position_m: ArrayLike,
    sun_position_m: ArrayLike,
    *,
    area_to_mass_m2_kg: float,
    reflectivity_coefficient: float = 1.3,
    include_eclipse: bool = True,
) -> NDArray[np.float64]:
    """Cannonball solar-radiation-pressure acceleration in m/s^2."""

    if area_to_mass_m2_kg < 0.0:
        raise ValueError("area_to_mass_m2_kg must be non-negative")
    satellite = np.asarray(satellite_position_m, dtype=float)
    sun = np.asarray(sun_position_m, dtype=float)
    direction = satellite - sun
    distance = np.linalg.norm(direction)
    illumination = eclipse_fraction(satellite, sun) if include_eclipse else 1.0
    return (
        illumination
        * SOLAR_PRESSURE_1_AU
        * (ASTRONOMICAL_UNIT / distance) ** 2
        * reflectivity_coefficient
        * area_to_mass_m2_kg
        * direction
        / distance
    )
