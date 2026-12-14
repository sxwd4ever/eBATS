"""Regression for the shared complete liquid loop, including MATLAB parity."""
from pathlib import Path
import json
import sys
import unittest
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.pycache_prefix = str(ROOT / 'out' / 'C0009' / 'cache')
from copy import copy
from types import SimpleNamespace
from lib.BTMS_model import radiator_step, air_supply, LiquidAirRadiator
from lib.lc_loop_full import (load_liquid_loop_case, simulate_liquid_loop,
    loop_step, loop_power, OutletAreaController)
from cases.C0010.C0010_loop_reporting import compare_matlab


class CompleteLiquidLoopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inputs = load_liquid_loop_case(ROOT / 'data/C0010/reference/C0010R04_inputs.json')
        cls.config = cls.inputs.config

    def test_complete_flight_against_independent_simulink(self):
        result = simulate_liquid_loop(self.inputs)
        report, nodes = compare_matlab(result, self.config)
        self.assertTrue(report['passed'])
        self.assertEqual(nodes.shape, (40, 4))
        self.assertEqual(result.schedule.switch_times_s.tolist(), [24, 1718])
        self.assertLess(np.max(abs(result.metrics[:, 15])), 1e-7)
        self.assertLess(np.max(abs(result.metrics[:, 16])), 1e-8)

    def test_isothermal_and_reverse_heat_conservation(self):
        c = self.config
        mass, air, _ = air_supply(0, 25, c)
        next_state, metrics, _ = loop_step(np.full(21, 25.0), 0, c.liquidFlow, mass, air, 0, c)
        np.testing.assert_allclose(next_state, 25, atol=1e-12)
        self.assertGreater(metrics[11], 0)
        self.assertEqual(metrics[13], 0)
        state = np.full(21, 30.0)
        state[20] = 35
        next_state, metrics, _ = loop_step(state, 0, c.liquidFlow, mass, 35, 0, c)
        self.assertTrue(np.all(next_state[:20] > state[:20]))
        self.assertLess(abs(metrics[15]), 1e-7)
        rad = radiator_step(20, 35, c.liquidFlow, mass, c)
        self.assertLess(rad.heatW, 0)
        self.assertGreater(rad.liquidOut, 20)

    def test_cruise_ram_hover_fan_and_exit_tradeoff(self):
        c = self.config
        mass, air, details = air_supply(c.cruiseSpeed, 25, c)
        self.assertEqual(details.fanSpeedFraction, 0)
        self.assertEqual(air, 25.0)
        self.assertEqual(air_supply(0, 25, c)[1], 25.0)
        rad = radiator_step(45, air, c.liquidFlow, mass, c)
        self.assertGreater(loop_power(c.liquidFlow, mass, c.cruiseSpeed, rad, c).propulsionW, 0)
        powers = []
        for area in [c.exitArea, c.width * c.height]:
            local = copy(c)
            local.exitArea = area
            mass, air, details = air_supply(0, 25, local)
            self.assertGreater(details.fanSpeedFraction, 0)
            rad = radiator_step(45, air, c.liquidFlow, mass, local)
            powers.append(loop_power(c.liquidFlow, mass, 0, rad, local).fanW)
        self.assertGreater(powers[0], powers[1])

    def test_correlation_and_timestep_guards(self):
        with self.assertRaises(AssertionError):
            radiator_step(45, 25, 0.045, 1e-6, self.config)
        local = copy(self.config)
        local.timeStep = 2
        with self.assertRaises(AssertionError):
            loop_step(np.full(21, 25.0), 1, 0.045, self.config.airFlow, 25, 0, local)


    def test_attribute_objects_and_controller_cache_isolation(self):
        self.assertTrue(isinstance(self.config, SimpleNamespace))
        self.assertTrue(isinstance(self.config.coldplate, SimpleNamespace))
        radiator = LiquidAirRadiator(self.config)
        result = radiator.evaluate(45, 25, 0.045, self.config.airFlow)
        self.assertTrue(isinstance(result, SimpleNamespace))
        self.assertGreater(result.heatW, 0)
        controller = OutletAreaController(self.config, self.inputs.outletSettings)
        point = controller.step(0, 0)
        self.assertEqual(point.outlet_area_m2, controller.large_area_m2)
        self.assertGreater(point.air_mass_flow_kg_s, 0)
        # Returned step flags must not mutate a cached steady operating point.
        point.commanded_position = 99
        self.assertEqual(controller.step(1, 0).commanded_position, 2)
        local = copy(self.config)
        local.liquidFlow = 0.03
        self.assertEqual(self.config.liquidFlow, 0.045)
        self.assertEqual(local.liquidFlow, 0.03)


if __name__ == '__main__':
    unittest.main()
