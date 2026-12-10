"""C0024 frozen design load, manufacturing constraints and parameter parity."""
from pathlib import Path
import json
import sys
import unittest
import numpy as np
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lib.lc_loop_full import load_liquid_loop_case
from lib.BTMS_model import radiator_step, radiator_geometry


class RadiatorDesignTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.case = load_liquid_loop_case(ROOT / 'cases/C0024/selected_loop_case.json')
        cls.settings = json.loads((ROOT / 'cases/C0024/review_settings.json').read_text())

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
        self.assertEqual(c.coldplate.channelWidth, .009)
        self.assertEqual(c.liquidFlow, .045)

    def test_matlab_frozen_config_is_identical(self):
        path = ROOT.parent / 'eBATSC/lib/matlab/config/C0024R01_selected.json'
        if not path.is_file():
            self.skipTest('Sibling MATLAB project is not installed.')
        python = json.loads((ROOT / 'cases/C0024/selected_loop_case.json').read_text())['config']
        matlab = json.loads(path.read_text())['config']
        self.assertEqual(python, matlab)
