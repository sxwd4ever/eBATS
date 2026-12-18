"""Automatic CFD geometry/source alignment and temporary-marker removal."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from cases.C0009.C0009_validation import cfd_status, REPORTS
from lib.thermal_exchange import sync_exchange
from lib.case_inputs import case_inputs
from lib.mission_io import load_excel_mission
import numpy as np

ROOT = Path(__file__).resolve().parents[1]


class CFDAlignmentTests(unittest.TestCase):
    def test_validation_heat_is_separate_from_matched_design(self):
        design = case_inputs(ROOT, 'C0003')
        selected = case_inputs(ROOT, 'C0009')
        self.assertEqual(selected.SELECTED_CONDITION, design.SELECTED_CONDITION)
        self.assertEqual(selected.mission_stages, design.mission_stages)
        self.assertEqual(selected.profile.task.definition_file, case_inputs(ROOT, 'C0016').profile.task.definition_file)

        a2 = load_excel_mission(ROOT, vars(selected.profile.task))
        matched = load_excel_mission(ROOT, vars(design.profile.task))
        np.testing.assert_array_equal(a2.time, np.arange(1765))
        np.testing.assert_array_equal(a2.time, matched.time)
        np.testing.assert_array_equal(a2.speed, matched.speed)
        self.assertFalse(np.allclose(a2.heat, matched.heat))

    def test_old_geometry_and_missing_metadata_are_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sync_exchange(ROOT/'cases/C0024/exchange',root/'exchange')
            (root / 'out').mkdir()
            self.assertFalse(cfd_status(root).aligned)

    def test_aligned_source_clears_marker_and_stale_hash_blocks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sync_exchange(ROOT/'cases/C0024/exchange',root/'exchange')
            (root / 'out').mkdir()
            data = root / 'data/C0009'
            data.mkdir(parents=True,exist_ok=True)
            for name in REPORTS:
                label = name.split('-')[0]
                header = f'{label}\ncolumns\n("Time Step" "{label}" "flow-time")\n'
                (data / name).write_text(header + '0 298.15 0\n1764 310 1764\n')
            source = cfd_status(root).selected.copy()
            source['file_sha256'] = {
                name: hashlib.sha256((data / name).read_bytes()).hexdigest()
                for name in REPORTS
            }
            path = data / 'CFD_cells.json'
            source['width_mm'] = 9.
            path.write_text(json.dumps(source))
            self.assertFalse(cfd_status(root).aligned)
            source['width_mm'] = 8.
            path.write_text(json.dumps(source))
            self.assertTrue(cfd_status(root).aligned)
            self.assertNotIn('NOT ALIGNED', (root/'out/C0009/CFD_validation_status.md').read_text())

            report = data / REPORTS[0]
            report.write_text(report.read_text().replace('1764', '1920'))
            self.assertFalse(cfd_status(root).usable)
            source['file_sha256'][report.name] = hashlib.sha256(report.read_bytes()).hexdigest()
            path.write_text(json.dumps(source))
            self.assertFalse(cfd_status(root).usable)
