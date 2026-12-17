"""C0024 frozen design load, manufacturing constraints and parameter parity."""
from pathlib import Path
import json
import sys
import unittest
import numpy as np
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lib.lc_loop_full import load_liquid_loop_case
from lib.config_io import load_case, to_plain
from lib.BTMS_model import radiator_step, radiator_geometry


class RadiatorDesignTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.case = load_liquid_loop_case(ROOT / 'cases/C0024/exchange')
        cls.settings = to_plain(load_case(ROOT,'cases/C0024/case.json').settings.sizing)

    def test_heat_basis_and_component_conservation(self):
        c = self.case.config
        target = np.max(self.case.mission.heat[:-1]) * c.coldplate.numSegments * c.coldplate.transverseCells * 1.2
        self.assertAlmostEqual(c.designHeatW, target, places=9)
        result = radiator_step(45, 25, c.liquidFlow, c.airFlow, c)
        self.assertGreaterEqual(result.heatW, target)
        self.assertAlmostEqual(result.heatW, c.liquidFlow*c.cpLiquid*(45-result.liquidOut), places=9)
        self.assertAlmostEqual(result.heatW, c.airFlow*c.cpAir*(result.airOut-25), places=9)

    def test_manufacturing_and_mass_bounds(self):
        c = self.case.config
        old = load_liquid_loop_case(ROOT / self.settings['source_case']).config
        self.assertEqual(c.layers, round(c.layers))
        self.assertAlmostEqual(c.depth*1000, round(c.depth*1000), places=9)
        self.assertLessEqual(radiator_geometry(c).wetMass, 1.2*radiator_geometry(old).wetMass)
        self.assertEqual(c.coldplate.channelWidth, .008)
        self.assertEqual(c.liquidFlow, .070)
        self.assertEqual(c.coldplate.channelLength, .410)
        self.assertEqual(c.coldplate.numParallelChannels, 28)
        self.assertEqual(c.faceVelocity, 1.811)
        self.assertAlmostEqual(c.exitArea, .0013878156807042245)
        lower = radiator_step(45, 25, c.liquidFlow, c.airFlow * 1.810 / c.faceVelocity, c)
        self.assertLess(lower.heatW, c.designHeatW)

    def test_matlab_frozen_config_is_identical(self):
        path = ROOT.parent / 'eBATSC/lib/matlab/config/C0024'
        if not path.is_dir():
            self.skipTest('Sibling MATLAB project is not installed.')
        python = vars(self.case.config).copy()
        matlab = vars(load_liquid_loop_case(path).config).copy()
        python['coldplate'] = vars(python['coldplate'])
        matlab['coldplate'] = vars(matlab['coldplate'])
        self.assertEqual(python, matlab)
        for name in ('thermal_case.json', 'thermal_case.schema.json', 'manifest.json'):
            self.assertEqual((ROOT / 'cases/C0024/exchange' / name).read_bytes(),
                             (path / name).read_bytes())
