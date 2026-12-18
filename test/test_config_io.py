"""Object references, allowed experiments, old CFD identity, and backend parity."""
from pathlib import Path
from copy import deepcopy
import json
import sys
import tempfile
import unittest
import numpy as np

from lib.config_io import load_case, load_object, write_case, write_object, to_plain, coldplate_parameters
from lib.case_inputs import case_inputs
from lib.thermal_exchange import sync_exchange, read_exchange_case
from lib.BTMS_model import coldplate_step
from cases.C0009.C0009_validation import cfd_status

ROOT = Path(__file__).resolve().parents[1]


class SharedConfigTests(unittest.TestCase):
    def test_scan_overrides_are_explicit_and_isolated(self):
        a = load_case(ROOT,'cases/C0003/case.json')
        b = load_case(ROOT,'cases/C0003/case.json', {'coldplate':{'channel_width_m':.009}})
        self.assertEqual(a.objects.coldplate.channel_width_m,.008)
        self.assertEqual(b.objects.coldplate.channel_width_m,.009)
        self.assertEqual(load_case(ROOT,'cases/C0003/case.json').objects.coldplate.channel_width_m,.008)
        self.assertNotEqual(a.signature,b.signature)
        with self.assertRaises(ValueError):
            load_case(ROOT,'cases/C0009/case.json', {'coldplate':{'channel_width_m':.008}})
        with self.assertRaises(ValueError):
            load_case(ROOT,'cases/C0003/case.json', {'coldplate':{'unknown':3}})

    def test_cross_case_components_and_historical_identities(self):
        cases = [load_case(ROOT,f'cases/{name}/case.json') for name in ('C0003','C0024','C0010')]
        for c in cases:
            self.assertEqual(c.objects.coldplate.channel_width_m,.008)
            self.assertEqual(c.objects.battery.mass_kg,.048)
            self.assertEqual(c.objects.evaluation.maximum_spread_K,5)
        old = load_case(ROOT,'cases/LC_G10_history/case.json')
        self.assertEqual(old.objects.coldplate.channel_width_m,.010)
        status = cfd_status(ROOT)
        self.assertTrue(status.aligned, status.differences)
        self.assertEqual(status.selected['width_mm'],8)
        self.assertEqual(status.cfd_source['duration_s'],1764)
        self.assertTrue(status.usable)

    def test_case_interfaces_preserve_scan_and_air_boundaries(self):
        scan = case_inputs(ROOT,'C0003')
        selected = case_inputs(ROOT,'C0009')
        self.assertEqual(scan.LIQUID_SETTINGS['W_channel'],.008)
        self.assertEqual(scan.settings.BASELINE_CASE['m_dot_total'] if isinstance(scan.settings.BASELINE_CASE,dict) else scan.settings.BASELINE_CASE.m_dot_total,.06106836)
        self.assertEqual(selected.LIQUID_SETTINGS['W_channel'],.008)
        np.testing.assert_array_equal(scan.settings.SCAN_VALUES.m_dot_total_list,[.045,.05,.055,.06,.065,.07])
        air = case_inputs(ROOT,'C0008')
        validation = case_inputs(ROOT,'C0016')
        self.assertEqual(air.EVALUATION_CASE['s_gap_mm'],2)
        self.assertEqual(validation.profile.objects.air_module.pitch_ratio,1.25)
        self.assertEqual(validation.profile.settings.cooling_mode,'cruise_only')
        self.assertEqual(air.MODULE_LAYOUT,dict(N_r=16,N_c=20,num_cell_seg=1.))

    def test_write_validation_and_shared_reader_updates(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root/'AGENTS.md').write_text('Test project')
            package = root/'cases/C0024/exchange'
            sync_exchange(ROOT/'cases/C0024/exchange',package)
            name = 'config/components/battery_INR18650_30Q.json'
            record,_ = load_object(root,name)
            good = record['parameters']
            bad = dict(good,mass_kg=-1)
            original = (root/name).read_bytes()
            with self.assertRaises(ValueError):
                write_object(root,name,bad)
            self.assertEqual((root/name).read_bytes(),original)
            write_object(root,name,dict(good,mass_kg=.05))
            for case in ('C0003','C0009','C0024'):
                self.assertEqual(load_case(root,f'cases/{case}/case.json').objects.battery.mass_kg,.05)
            name='cases/C0009/case.json'
            document=json.loads((root/name).read_text())
            document['settings']['unknown']=1
            with self.assertRaises(ValueError):
                write_case(root,name,document)

    def test_new_versioned_object_and_case_creation(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            (root/'AGENTS.md').write_text('Test project')
            sync_exchange(ROOT/'cases/C0024/exchange',root/'exchange')
            profile=json.loads((root/'cases/C0009/case.json').read_text())
            record,_=load_object(root,profile['objects']['coldplate'])
            parameters=dict(record['parameters'],channel_width_m=.0095)
            name='config/components/coldplate_trial.json'
            write_object(root,name,parameters,object_type='coldplate',object_id='TRIAL-9.5')
            profile['objects']['coldplate']=name
            profile['case_id']='TRIAL'
            write_case(root,'cases/TRIAL/case.json',profile)
            self.assertEqual(load_case(root,'cases/TRIAL/case.json').objects.coldplate.channel_width_m,.0095)
            self.assertEqual(load_case(root,'cases/C0009/case.json').objects.coldplate.channel_width_m,.008)

    def test_b4_selected_and_historical_backend_parameters(self):
        folder=ROOT.parent/'eBATSC/lib/python'
        if not folder.exists():
            self.skipTest('Sibling MATLAB project unavailable')
        sys.path.insert(0,str(folder))
        import B4
        B4.configure_case()
        self.assertEqual(B4.W_CHANNEL,case_inputs(ROOT,'C0009').LIQUID_SETTINGS['W_channel'])
        B4.configure_case('cases/C0024/case.json')
        self.assertEqual(B4.W_CHANNEL,.008)
        c=read_exchange_case(ROOT/'cases/C0024/exchange').config
        for flow in (.02,.045,.07,.10):
            state=np.linspace(26,34,20)
            expected,nodes=coldplate_step(state,3.,flow,25.,c)
            actual=B4.directSolver(state,3.,flow,1.)
            np.testing.assert_allclose(np.asarray(actual[20:]),expected,rtol=0,atol=1e-12)
            np.testing.assert_allclose(np.asarray(actual[:20]),nodes,rtol=0,atol=1e-12)
        B4.configure_case('cases/LC_G10_history/case.json')
        self.assertEqual(B4.W_CHANNEL,.010)
        B4.configure_case()
