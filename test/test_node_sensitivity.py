"""Functional checks of refinement metrics and node selection."""
import unittest
import numpy as np
from lib.node_sensitivity import TemperatureHistory, analyze_node_sensitivity


class NodeSensitivityTests(unittest.TestCase):
    def test_history_errors_not_just_final_values(self):
        def simulate(n):
            return TemperatureHistory(np.array([0., 1., 2.]),
                                      np.array([25., 30. + 1/n, 30.]),
                                      np.array([25., 25. - 2/n, 25.]))
        result = analyze_node_sensitivity(simulate, (4, 8, 16, 32, 64), 0.1)
        first = result.refinement.iloc[0]
        self.assertAlmostEqual(first.hot_end_change_K, 0.125)
        self.assertAlmostEqual(first.cold_end_change_K, 0.25)
        self.assertAlmostEqual(first.temperature_difference_change_K, 0.375)
        self.assertEqual(result.selected_nodes, 16)
        self.assertEqual(len(result.histories), 15)

    def test_reject_different_time_grids(self):
        def simulate(n):
            return TemperatureHistory(np.array([0., float(n)]),
                                      np.array([25., 30.]), np.array([25., 26.]))
        with self.assertRaisesRegex(ValueError, "identical time grid"):
            analyze_node_sensitivity(simulate, (4, 8))

    def test_no_finer_comparator_is_not_a_pass(self):
        def simulate(n):
            return TemperatureHistory(np.array([0., 1.]),
                                      np.array([25., 30. + 8/n]), np.array([25., 26.]))
        result = analyze_node_sensitivity(simulate, (4, 8), 0.1)
        self.assertIsNone(result.selected_nodes)

    def test_reject_duplicate_counts(self):
        with self.assertRaises(ValueError):
            analyze_node_sensitivity(lambda n: None, (4, 4, 8))


if __name__ == "__main__":
    unittest.main()
