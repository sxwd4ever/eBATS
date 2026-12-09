"""C0003 scan fidelity, original-solver parity and Pareto boundary tests."""
from pathlib import Path
import contextlib
import io
import json
import sys
import unittest

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.pycache_prefix = str(ROOT / 'out/C0003/cache')
from cases.C0003.C0003_pareto import nondominated_mask, analyse_group


class ParetoTests(unittest.TestCase):
    def test_dominance_ties_and_tradeoffs(self):
        F = [[2, 80], [2.2, 90], [2.4, 65], [2, 80]]
        self.assertEqual(nondominated_mask(F).tolist(), [True, False, True, True])
        self.assertEqual(nondominated_mask(np.empty((0, 2))).tolist(), [])
        with self.assertRaises(ValueError):
            nondominated_mask([[1, np.nan]])

    def table(self):
        return pd.DataFrame(dict(
            T_water_in_C=[25., 25., 25.], m_dot_total_kg_s=[.045]*3,
            num_parallel_channels=[32]*3, W_channel_mm=[8, 9, 10],
            H_channel_mm=[3]*3, L_channel_mm=[380]*3,
            mtotal=[2, 2.2, 2.4], E_pump_cumulative=[80, 90, 65],
            Tmax_mission_C=[45, 40, 44], DeltaT_mission_max_C=[5, 3, 4]))

    def test_limits_and_thermal_tradeoff(self):
        t = analyse_group(self.table())
        self.assertTrue(t.feasible.all())
        self.assertEqual(t.pareto_mass_energy.tolist(), [True, False, True])
        self.assertTrue(t.pareto_four_metrics.all())
        self.assertEqual(t.representative.str.contains('four_metric_minimax').sum(), 1)
        self.assertTrue(t.loc[t.representative.str.contains('four_metric_minimax'), 'pareto_four_metrics'].all())
        t = analyse_group(self.table(), dT_lim=2)
        self.assertFalse(t.feasible.any())
        self.assertFalse(t.pareto_mass_energy.any())
        self.assertTrue((t.representative == '').all())

    def test_reject_mixed_boundaries_and_missing_values(self):
        table = self.table()
        table.loc[1, 'T_water_in_C'] = 20
        with self.assertRaises(ValueError):
            analyse_group(table)
        table = self.table()
        table['stage'] = ['SCAN1', 'SCAN2', 'SCAN1']
        with self.assertRaises(ValueError):
            analyse_group(table)
        table = self.table()
        table.loc[1, 'mtotal'] = np.nan
        with self.assertRaises(ValueError):
            analyse_group(table)


class ScanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = ROOT / 'cases/C0003/C0003_PARK25_LC_1D_SCAN.ipynb'
        nb = json.loads(path.read_text(encoding='utf-8'))
        cls.scope = {'__name__': '__main__'}
        with contextlib.redirect_stdout(io.StringIO()):
            for cell in nb['cells']:
                if cell['cell_type'] != 'code':
                    continue
                code = ''.join(cell['source'])
                exec(compile(code, str(path), 'exec'), cls.scope)
                if 'def run_one_case' in code:
                    break

    def test_original_scan_ranges(self):
        s = self.scope
        np.testing.assert_array_equal(s['T_water_list'], [20, 25, 30, 35])
        np.testing.assert_allclose(s['m_dot_total_list'], [.045, .050, .055, .060, .065, .070])
        np.testing.assert_allclose(16 / s['num_cell_seg_list'], [12, 16, 20, 24, 28, 32])
        self.assertEqual(len(s['scan_cases']), 144)
        nb = json.loads((ROOT / 'cases/C0003/C0003_PARK25_LC_1D_SCAN.ipynb').read_text(encoding='utf-8'))
        stage2 = dict(s)
        stage2['parameter_scan_table'] = pd.DataFrame([dict(T_water_in_C=25., m_dot_total_kg_s=.045, num_parallel_channels=32)])
        code = next(''.join(c['source']) for c in nb['cells']
                    if 'Second-Stage Geometric Parameter-Scan Settings' in ''.join(c['source']))
        with contextlib.redirect_stdout(io.StringIO()):
            exec(code, stage2)
        np.testing.assert_allclose(stage2['W_channel_list'] * 1e3, [6, 7, 8, 9, 10])
        np.testing.assert_allclose(stage2['H_channel_list'] * 1e3, [2, 3, 4, 5])
        np.testing.assert_allclose(stage2['L_channel_list'] * 1e3, [380, 390, 400, 410, 420])
        self.assertEqual(stage2['m_dot_total'], .045)
        self.assertEqual(stage2['num_parallel_channels'], 32)


    def test_full_flight_against_original_least_squares(self):
        run = self.scope['run_one_case']
        direct, T_b, T_l = run('check', 25, .045, 16/32, return_history=True)
        original, T_b_ref, T_l_ref = run('check', 25, .045, 16/32,
                                        solver='least_squares', return_history=True)
        np.testing.assert_allclose(T_b, T_b_ref, rtol=0, atol=1e-7)
        np.testing.assert_allclose(T_l, T_l_ref, rtol=0, atol=1e-7)
        for metric in ['P_pump', 'E_pump_cumulative', 'mtotal']:
            self.assertAlmostEqual(direct[metric], original[metric], places=12)
        self.assertEqual(T_b.shape, (1921, 20))

    def test_geometry_overrides_are_local(self):
        run = self.scope['run_one_case']
        reference = run('reference', 25, .070, 16/32)
        other = run('other', 25, .070, 16/32, W=.010, H=.005, L=.420)
        repeated = run('repeated', 25, .070, 16/32)
        self.assertNotEqual(reference['mtotal'], other['mtotal'])
        self.assertEqual(reference['Tmax_mission_C'], repeated['Tmax_mission_C'])
        self.assertEqual(repeated['W_channel_mm'], 8)


if __name__ == '__main__':
    unittest.main()
