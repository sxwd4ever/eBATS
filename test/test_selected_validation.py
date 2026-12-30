"""Time-grid, temperature-unit and approved-signal regression checks."""
from pathlib import Path
import tempfile
import unittest
import numpy as np
import pandas as pd
from lib.selected_validation import ROOT, read_report, run


class ReportTests(unittest.TestCase):
    def test_kelvin_conversion_and_reject_duplicate_time(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'report.out'
            path.write_text('header\nheader\nheader\n0 298.15 0\n1 299.15 1\n')
            np.testing.assert_allclose(read_report(path, np.arange(2)), [25., 26.])
            path.write_text('header\nheader\nheader\n0 298.15 0\n1 299.15 0\n')
            with self.assertRaises(ValueError):
                read_report(path, np.arange(2))


class SelectedSignalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.metadata = {case: run(case, plots=False) for case in ['C0008', 'C0009']}

    def test_selected_design_and_cfd_observations_are_preserved(self):
        for case, rev, cfd, cfdrev in [('C0008', 'R02', 'C0014', 'R01'), ('C0009', 'R07', 'C0015', 'R02')]:
            kind = 'AC' if case == 'C0008' else 'LC'
            base = f'{case}{rev}_PARK25_{kind}_THERM_1D_EVAL'
            aligned = pd.read_csv(ROOT / 'out' / case / f'{base}_aligned.csv')
            reference = pd.read_csv(ROOT / 'data' / cfd / cfdrev / 'input/reference_1d.csv')
            np.testing.assert_array_equal(aligned.time_s, np.arange(1765))
            np.testing.assert_allclose(aligned.one_d_high_C.iloc[1:], reference.peak_C)
            np.testing.assert_allclose(aligned.difference_high_K, aligned.one_d_high_C-aligned.cfd_observed_high_C, atol=1e-12)  # CSV float round-trip/cancellation, not a model-error tolerance.
            stage = pd.read_csv(ROOT / 'out' / case / f'{base}_stage_end.csv')
            np.testing.assert_array_equal(stage.end_s, [12, 42, 182, 1402, 1542, 1572, 1752, 1764])

    def test_different_observables_do_not_claim_matched_validation(self):
        for metadata in self.metadata.values():
            self.assertEqual(metadata['validation_status'], 'diagnostic_only')
            self.assertFalse(metadata['matched_CFD_inputs_confirmed'])
        self.assertIn('volume mean', self.metadata['C0008']['observable_labels']['cfd_high'])
        self.assertIn('face mean', self.metadata['C0009']['observable_labels']['cfd_high'])

    def test_cell_mean_spread_uses_cells_instead_of_global_nodes(self):
        folder = ROOT / 'out/C0009'
        prefix = 'C0009R07_PARK25_LC_THERM_1D_EVAL'
        means = pd.read_csv(folder / f'{prefix}_CELL_MEAN_aligned.csv')
        nodes = pd.read_csv(folder / f'{prefix}_aligned.csv')
        reference = pd.read_csv(ROOT / 'data/C0015/R02/input/reference_1d.csv')
        np.testing.assert_allclose(means.one_d_delta_T_bar_K.iloc[1:], reference.cell_mean_spread_K, atol=1e-12)
        self.assertTrue((means.one_d_high_C <= nodes.one_d_high_C+1e-12).all())
        self.assertTrue((means.one_d_low_C >= nodes.one_d_low_C-1e-12).all())
        self.assertGreater((nodes.one_d_high_C-nodes.one_d_low_C).max(), means.one_d_delta_T_bar_K.max())

    def test_cfd_estimate_keeps_the_two_cell_identities(self):
        folder = ROOT / 'out/C0009'
        result = pd.read_csv(folder / 'C0009R07_PARK25_LC_THERM_1D_EVAL_CELL_MEAN_aligned.csv')
        faces = pd.read_csv(ROOT / 'data/C0015/R02/results/cell_endface_temperatures_bat3_bat79.csv')
        for cell in (3, 79):
            group = faces[faces.cell_id.eq(cell)]
            estimate = (group.top_face_area_mean_C+group.bottom_face_area_mean_C)/2
            np.testing.assert_allclose(result[f'cfd_bat{cell}_estimated_mean_C'], estimate, rtol=0, atol=1e-8)
        np.testing.assert_allclose(result.cfd_estimated_delta_T_bar_K,
                                  abs(result.cfd_bat79_estimated_mean_C-result.cfd_bat3_estimated_mean_C), atol=1e-12)


if __name__ == '__main__':
    unittest.main()
