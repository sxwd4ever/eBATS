"""Cross-project package integrity, semantic validation and numerical regression."""
from pathlib import Path
import hashlib
import json
import shutil
import tempfile
import unittest
import numpy as np

from lib.thermal_exchange import (
    read_exchange_case, write_exchange_case, publish_exchange, sync_exchange, _plain,
)
from lib.lc_loop_full import load_liquid_loop_case, simulate_liquid_loop
from cases.C0010.C0010_loop_reporting import compare_matlab

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / 'cases/C0024/exchange'


class ThermalExchangeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / 'project'
        self.folder = self.root / 'cases/C0024/exchange'
        shutil.copytree(PACKAGE, self.folder)
        (self.root/'AGENTS.md').write_text('Test project root')
        manifest = json.loads((PACKAGE/'manifest.json').read_text())
        for entry in manifest['inputs']:
            target = self.root/entry['file']
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT/entry['file'], target)

    def edit(self, mutate, refresh_hash=True):
        file = self.folder / 'thermal_case.json'
        data = json.loads(file.read_text(encoding='utf-8'))
        mutate(data)
        file.write_text(json.dumps(data, allow_nan=False), encoding='utf-8')
        if refresh_hash:
            manifest_file = self.folder / 'manifest.json'
            manifest = json.loads(manifest_file.read_text(encoding='utf-8'))
            manifest['sha256']['thermal_case.json'] = hashlib.sha256(file.read_bytes()).hexdigest()
            manifest_file.write_text(json.dumps(manifest), encoding='utf-8')

    def test_roundtrip_and_portable_copy(self):
        original = read_exchange_case(PACKAGE)
        write_exchange_case(original, self.folder)
        self.assertEqual(_plain(original), _plain(read_exchange_case(self.folder)))
        destination = Path(self.temp.name) / 'standalone'
        sync_exchange(self.folder, destination)
        for name in ('thermal_case.json', 'thermal_case.schema.json', 'manifest.json'):
            self.assertEqual((self.folder/name).read_bytes(), (destination/name).read_bytes())

    def test_deliberate_data_edit_changes_runtime_without_code_edit(self):
        from lib.config_io import load_object, write_object
        name = 'config/components/liquid_pump_concept.json'
        record, _ = load_object(self.root,name)
        record['parameters']['efficiency'] = 0.4
        write_object(self.root,name,record['parameters'])
        with self.assertRaisesRegex(ValueError,'SHA-256'):
            read_exchange_case(self.folder)
        publish_exchange(self.folder)
        self.assertEqual(read_exchange_case(self.folder).config.pumpEfficiency,0.4)

    def test_invalid_inputs_are_rejected_even_after_publish(self):
        from lib.config_io import read_json, write_json
        mutations = (
            ('config/components/radiator_C0024R01.json', lambda p: p.update(width_m=True)),
            ('config/components/radiator_C0024R01.json', lambda p: p.pop('width_m')),
            ('config/components/radiator_C0024R01.json', lambda p: p.update(layer_pairs=20.5)),
            ('config/components/radiator_C0024R01.json', lambda p: p.update(height_m=0.2)),
            ('config/components/liquid_pump_concept.json', lambda p: p.update(efficiency=1.2)),
        )
        for name, mutate in mutations:
            file = self.root/name
            original = file.read_bytes()
            record = read_json(file)
            mutate(record['parameters'])
            write_json(file,record)
            with self.assertRaises((ValueError,KeyError)):
                publish_exchange(self.folder)
            file.write_bytes(original)
        for mutate in (
            lambda d: d.update(schema_version='99.0.0'),
            lambda d: d.update(case_file='../outside.json'),
            lambda d: d.update(case_file='cases/missing/case.json'),
        ):
            original = (self.folder/'thermal_case.json').read_bytes()
            self.edit(mutate)
            with self.assertRaises((ValueError,KeyError,FileNotFoundError)):
                read_exchange_case(self.folder)
            (self.folder/'thermal_case.json').write_bytes(original)
        (self.folder/'manifest.json').unlink()
        with self.assertRaises(FileNotFoundError):
            read_exchange_case(self.folder)

    def test_full_mission_matches_existing_simulink_reference(self):
        case = read_exchange_case(PACKAGE)
        legacy = load_liquid_loop_case(ROOT/'data/C0010/reference/C0024R03/C0010R04_inputs.json')
        self.assertEqual(_plain(case.config), _plain(legacy.config))
        self.assertEqual(_plain(case.outletSettings), _plain(legacy.outletSettings))
        for name in ('time', 'heat', 'speed'):
            np.testing.assert_allclose(getattr(case.mission,name), getattr(legacy.mission,name), rtol=0, atol=1e-12)
        result = simulate_liquid_loop(case)
        report, _ = compare_matlab(result, case.config)
        self.assertTrue(report['passed'])
        self.assertEqual(result.schedule.switch_times_s.tolist(), [29, 1556])

    def test_original_excel_integrity_and_portable_mission_copy(self):
        destination = Path(self.temp.name) / 'standalone/exchange'
        sync_exchange(self.folder, destination)
        # No dependency on the original project after delivery.
        source = read_exchange_case(self.folder)
        shutil.rmtree(self.root)
        delivered = read_exchange_case(destination)
        np.testing.assert_array_equal(source.mission.heat, delivered.mission.heat)
        definition = destination.parent/'data/missions/PARK25_1764s.json'
        d = json.loads(definition.read_text())
        excel = destination.parent/d['heat_source']['file']
        with excel.open('ab') as stream:
            stream.write(b'changed')
        with self.assertRaisesRegex(ValueError,'SHA-256'):
            read_exchange_case(destination)

    def test_mission_definition_sampling_and_speed_validation(self):
        file = self.root/'data/missions/PARK25_1764s.json'
        original = file.read_text()
        for mutate in (
            lambda d: d.update(duration_s=1763),
            lambda d: d['heat_source'].update(column='missing'),
            lambda d: d['heat_source'].update(sample_period_s=0),
            lambda d: d['speed_profile']['time_s'].__setitem__(1,0),
        ):
            d = json.loads(original)
            mutate(d)
            file.write_text(json.dumps(d))
            with self.assertRaises((ValueError,KeyError)):
                publish_exchange(self.folder)
