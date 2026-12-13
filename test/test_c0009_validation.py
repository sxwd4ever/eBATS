"""Automatic CFD geometry/source alignment and temporary-marker removal."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from cases.C0009.C0009_validation import cfd_status
from lib.thermal_exchange import sync_exchange

ROOT = Path(__file__).resolve().parents[1]


class CFDAlignmentTests(unittest.TestCase):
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
            for name in ('max-rfile.out', 'min-rfile.out'):
                (data / name).write_text('0 298.15 0')
            source = dict(width_mm=10., height_mm=3., length_mm=380., channels=32,
                          flow_kg_s=.045, inlet_C=25., initial_C=25., duration_s=1920,
                          file_sha256={name:hashlib.sha256((data/name).read_bytes()).hexdigest()
                                       for name in ('max-rfile.out','min-rfile.out')})
            path = data / 'CFD_source.json'
            path.write_text(json.dumps(source))
            self.assertFalse(cfd_status(root).aligned)
            source['width_mm'] = 9.
            path.write_text(json.dumps(source))
            self.assertTrue(cfd_status(root).aligned)
            self.assertNotIn('NOT ALIGNED', (root/'out/C0009/CFD_validation_status.md').read_text())
            (data/'max-rfile.out').write_text('changed source')
            self.assertFalse(cfd_status(root).aligned)
