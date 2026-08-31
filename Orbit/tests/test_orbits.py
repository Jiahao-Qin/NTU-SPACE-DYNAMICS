from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone

import numpy as np

from ntu_space_dynamics import (
    ClassicalElements,
    HighPrecisionPropagator,
    J2Propagator,
    OrbitState,
    SGP4Propagator,
    TwoBodyPropagator,
    oe_to_rv,
    rv_to_oe,
)
from ntu_space_dynamics.constants import MU_EARTH
from ntu_space_dynamics.orbits.forces import J2Gravity, PointMassGravity
from ntu_space_dynamics.orbits.propagation import NumericalPropagator


EPOCH = datetime(2020, 6, 27, 18, 50, 19, 734000, tzinfo=timezone.utc)


class ElementTests(unittest.TestCase):
    def test_nonsingular_round_trip(self) -> None:
        source = ClassicalElements.from_degrees(7_000_000.0, 0.01, 55.0, 40.0, 30.0, 20.0)
        position, velocity = oe_to_rv(source)
        result = rv_to_oe(position, velocity)
        self.assertAlmostEqual(result.semi_major_axis_m, source.semi_major_axis_m, places=6)
        self.assertAlmostEqual(result.eccentricity, source.eccentricity, places=13)
        np.testing.assert_allclose(result.angles_deg, source.angles_deg, atol=1e-10)

    def test_circular_equatorial_convention_round_trip(self) -> None:
        source = ClassicalElements.from_degrees(7_200_000.0, 0.0, 0.0, 0.0, 0.0, 123.0)
        position, velocity = oe_to_rv(source)
        result = rv_to_oe(position, velocity)
        self.assertAlmostEqual(result.raan_rad, 0.0)
        self.assertAlmostEqual(result.argument_of_periapsis_rad, 0.0)
        recovered_position, recovered_velocity = oe_to_rv(result)
        np.testing.assert_allclose(recovered_position, position, atol=1e-7)
        np.testing.assert_allclose(recovered_velocity, velocity, atol=1e-10)

    def test_retrograde_circular_equatorial_round_trip(self) -> None:
        source = ClassicalElements.from_degrees(7_200_000.0, 0.0, 180.0, 0.0, 0.0, 123.0)
        position, velocity = oe_to_rv(source)
        result = rv_to_oe(position, velocity)
        recovered_position, recovered_velocity = oe_to_rv(result)
        np.testing.assert_allclose(recovered_position, position, atol=1e-7)
        np.testing.assert_allclose(recovered_velocity, velocity, atol=1e-10)


class PropagatorTests(unittest.TestCase):
    def setUp(self) -> None:
        elements = ClassicalElements.from_degrees(
            7_000_000.0, 0.001, 45.0, 20.0, 10.0, 5.0, EPOCH
        )
        position, velocity = oe_to_rv(elements)
        self.state = OrbitState(EPOCH, position, velocity)

    def test_two_body_closes_after_one_period(self) -> None:
        period = 2.0 * np.pi * np.sqrt(7_000_000.0**3 / MU_EARTH)
        result = TwoBodyPropagator().propagate(
            self.state, (EPOCH, EPOCH + timedelta(seconds=float(period)))
        )
        self.assertLess(np.linalg.norm(result.positions_m[-1] - self.state.position_m), 0.01)
        self.assertLess(np.linalg.norm(result.velocities_m_s[-1] - self.state.velocity_m_s), 1e-5)

    def test_j2_preserves_mean_ellipse_shape(self) -> None:
        result = J2Propagator(max_step_s=60.0).propagate_grid(
            self.state, EPOCH + timedelta(hours=3), 60.0
        )
        elements = [
            rv_to_oe(position, velocity)
            for position, velocity in zip(result.positions_m, result.velocities_m_s)
        ]
        semi_major_axis = np.array([item.semi_major_axis_m for item in elements])
        eccentricity = np.array([item.eccentricity for item in elements])
        inclination = np.array([item.inclination_rad for item in elements])
        self.assertLess(np.ptp(semi_major_axis), 1e-6)
        self.assertLess(np.ptp(eccentricity), 1e-13)
        self.assertLess(np.ptp(inclination), 1e-13)

    def test_j2_matches_stk_first_order_secular_reference(self) -> None:
        epoch = datetime(2026, 8, 17, 4, 0, tzinfo=timezone.utc)
        elements = ClassicalElements.from_degrees(
            7_000_000.0, 0.001, 98.0, 40.0, 30.0, 10.0, epoch
        )
        position, velocity = oe_to_rv(elements)
        state = OrbitState(epoch, position, velocity)
        result = J2Propagator().propagate(state, (epoch, epoch + timedelta(days=1)))
        stk_position_m = np.array([4240.357549, 4335.742614, -3488.158741]) * 1000.0
        stk_velocity_m_s = np.array([3.460690, 1.804851, 6.463066]) * 1000.0
        self.assertLess(np.linalg.norm(result.positions_m[-1] - stk_position_m), 1.0)
        self.assertLess(np.linalg.norm(result.velocities_m_s[-1] - stk_velocity_m_s), 0.002)

    def test_hpop_legacy_j2_stack_matches_direct_numerical_model(self) -> None:
        times = (EPOCH, EPOCH + timedelta(minutes=20), EPOCH + timedelta(minutes=40))
        expected = NumericalPropagator(
            [PointMassGravity(), J2Gravity()], max_step_s=60.0
        ).propagate(self.state, times)
        actual = HighPrecisionPropagator(
            gravity_degree=None,
            include_third_body=False,
            include_relativity=False,
            max_step_s=60.0,
        ).propagate(self.state, times)
        np.testing.assert_allclose(actual.positions_m, expected.positions_m, atol=1e-6)
        np.testing.assert_allclose(actual.velocities_m_s, expected.velocities_m_s, atol=1e-9)

    def test_hpop_default_max_step_is_sixty_seconds(self) -> None:
        self.assertEqual(HighPrecisionPropagator().max_step_s, 60.0)


class SGP4Tests(unittest.TestCase):
    def test_vallado_verification_case_at_epoch(self) -> None:
        line1 = "1 00005U 58002B   00179.78495062  .00000023  00000-0  28098-4 0  4753"
        line2 = "2 00005  34.2682 348.7242 1859667 331.7664  19.3264 10.82419157413667"
        propagator = SGP4Propagator(line1, line2)
        from astropy.time import Time

        satellite = propagator._satellite
        epoch = Time(
            satellite.jdsatepoch + satellite.jdsatepochF, format="jd", scale="utc"
        ).to_datetime(timezone.utc)
        result = propagator.propagate((epoch,))
        np.testing.assert_allclose(
            result.positions_m[0] / 1000.0,
            [7022.46529266, -1400.08296755, 0.03995155],
            atol=2e-5,
        )
        np.testing.assert_allclose(
            result.velocities_m_s[0] / 1000.0,
            [1.893841015, 6.405893759, 4.534807250],
            atol=2e-8,
        )
        self.assertEqual(result.frame, "TEME")


if __name__ == "__main__":
    unittest.main()
