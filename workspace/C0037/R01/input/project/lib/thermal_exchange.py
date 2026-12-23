"""Versioned thermal parameter exchange, independent of component equations.

The schema uses a documented subset of JSON Schema 2020-12. Runtime mappings
are annotations, shared byte-for-byte with MATLAB. No optional dependency.
"""
from pathlib import Path
from types import SimpleNamespace
import hashlib
import json
import math
import shutil
import numpy as np
from .mission_io import project_root, referenced_file, mission_files, load_excel_mission


PACKAGE_FILES = ('thermal_case.schema.json', 'thermal_case.json', 'manifest.json')
VERSION = '3.0.0'
MODEL = 'LC20_PLATE_FIN_V1'


from .config_io import (to_plain as _plain, to_object as _object,
    validate_schema, check_schema_profile as _check_profile,
    load_case, loop_document, read_json, write_json, write_object)


def _decode(data, schema, root):
    if data['schema_version'] != VERSION or data['model_id'] != MODEL:
        raise ValueError('Unsupported exchange version/model')
    _check_profile(schema)
    validate_schema(data, schema)
    cfg = {}
    policy = {}
    for name, spec in schema['properties'].items():
        if 'runtime_path' not in spec:
            continue
        fields = {child['runtime_field']: data[name][key]
                  for key, child in spec['properties'].items()}
        target = spec['runtime_path']
        if target == 'outletSettings':
            policy = fields
        elif target:
            cfg[target] = fields
        else:
            cfg.update(fields)
    task = data['task']
    result = dict(data['provenance'])
    result.update(config=cfg, outletSettings=policy, caseRevision=data['design_id'])
    result['mission'] = _plain(load_excel_mission(root, task))
    case = _object(result)
    for key in ('time', 'heat', 'speed'):
        setattr(case.mission, key, np.asarray(getattr(case.mission, key), dtype=float))
    _validate_physics(case)
    return case


def _validate_physics(case):
    c = case.config
    plate = c.coldplate
    expected_height = c.layers * (c.airFinHeight + c.liquidFinHeight + 2 * c.wallThickness) + c.wallThickness
    pairs = (
        (c.height, expected_height, 'core height/layers'),
        (c.airFlow, c.rhoAir * c.width * c.height * c.faceVelocity, 'nominal air flow'),
        (c.liquidFlow, plate.nominalFlow, 'nominal liquid flow'),
        (c.cpLiquid, plate.coolantSpecificHeat, 'liquid specific heat'),
        (c.kLiquid, plate.coolantConductivity, 'liquid conductivity'),
    )
    for actual, expected, label in pairs:
        if not math.isclose(actual, expected, rel_tol=1e-10, abs_tol=1e-12):
            raise ValueError(f'Inconsistent {label}: {actual} != {expected}')
    if c.airFinPitch <= c.airFinThickness or c.liquidFinPitch <= c.liquidFinThickness:
        raise ValueError('Fin pitch must exceed fin thickness')
    mission = case.mission
    if not (len(mission.time) == len(mission.heat) == len(mission.speed)):
        raise ValueError('Task array lengths differ')
    if mission.time[0] != 0 or not np.allclose(np.diff(mission.time), c.timeStep, rtol=0, atol=1e-12):
        raise ValueError('Task must start at zero and use the model time step')


def _hash(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()



def _input_hashes(entry, root):
    files = {referenced_file(root, 'config/schemas/loop_runtime.schema.json')}
    for name in [entry['case_file'], *entry['shared_cases']]:
        case = load_case(root, name)
        files.update(referenced_file(root, item['file']) for item in case.sources)
        files.update(mission_files(root, _plain(case.task)))
    return [dict(file=file.relative_to(root).as_posix(), sha256=_hash(file))
            for file in sorted(files)]


def _resolved(entry, root):
    if entry['schema_version'] != VERSION or entry['model_id'] != MODEL:
        raise ValueError('Unsupported exchange version/model')
    document = loop_document(load_case(root, entry['case_file']))
    if document['design_id'] != entry['design_id']:
        raise ValueError('Case design identity differs from exchange entry')
    return document


def _verify_inputs(data, manifest, root):
    expected = _input_hashes(data, root)
    if manifest.get('inputs') != expected:
        raise ValueError('Mission definition/Excel SHA-256 mismatch')

def read_loop_profile(root, name):
    """Resolve a named design/experiment profile without requiring the release."""
    root = Path(root).resolve()
    profile = load_case(root, name)
    schema = read_json(root / 'config/schemas/loop_runtime.schema.json')
    return _decode(loop_document(profile), schema, root)


def read_exchange_case(folder):
    """Fail closed on incomplete, modified or unsupported exchange packages."""
    folder = Path(folder)
    manifest = json.loads((folder / 'manifest.json').read_text(encoding='utf-8'))
    if manifest['schema_version'] != VERSION:
        raise ValueError('Unsupported manifest version')
    for name in PACKAGE_FILES[:2]:
        if _hash(folder / name) != manifest['sha256'][name]:
            raise ValueError(f'Exchange SHA-256 mismatch: {name}')
    schema = json.loads((folder / PACKAGE_FILES[0]).read_text(encoding='utf-8'))
    data = json.loads((folder / PACKAGE_FILES[1]).read_text(encoding='utf-8'))
    if data['design_id'] != manifest['design_id']:
        raise ValueError('Manifest design identity mismatch')
    _check_profile(schema)
    validate_schema(data, schema)
    root = project_root(folder)
    _verify_inputs(data, manifest, root)
    runtime_schema = read_json(root / 'config/schemas/loop_runtime.schema.json')
    return _decode(_resolved(data, root), runtime_schema, root)


def _publish(folder):
    folder = Path(folder)
    entry = read_json(folder / 'thermal_case.json')
    schema = read_json(folder / 'thermal_case.schema.json')
    _check_profile(schema)
    validate_schema(entry, schema)
    root = project_root(folder)
    runtime_schema = read_json(root / 'config/schemas/loop_runtime.schema.json')
    _decode(_resolved(entry, root), runtime_schema, root)
    manifest = dict(schema_version=VERSION, design_id=entry['design_id'],
        sha256={name: _hash(folder/name) for name in PACKAGE_FILES[:2]},
        inputs=_input_hashes(entry, root))
    write_json(folder / 'manifest.json', manifest)
    read_exchange_case(folder)
    return manifest


def write_exchange_case(case, folder):
    """Publish radiator sizing into its owned objects, not a duplicate snapshot."""
    folder = Path(folder)
    root = project_root(folder)
    entry = read_json(folder / 'thermal_case.json')
    profile = load_case(root, entry['case_file'])
    document = loop_document(profile)
    runtime_schema = read_json(root / 'config/schemas/loop_runtime.schema.json')
    plain = _plain(case)
    for name, spec in runtime_schema['properties'].items():
        if 'runtime_path' not in spec:
            continue
        target = spec['runtime_path']
        source = plain['outletSettings'] if target == 'outletSettings' else plain['config']
        if target and target != 'outletSettings':
            source = source[target]
        document[name] = {key: source[child['runtime_field']]
                          for key, child in spec['properties'].items()}
    loaded = _decode(document, runtime_schema, root)
    for key in ('time', 'heat', 'speed'):
        if not np.allclose(getattr(loaded.mission,key), plain['mission'][key], rtol=0, atol=1e-12):
            raise ValueError('Runtime mission differs from referenced Excel definition')
    baseline = loop_document(profile)
    for key in ('coldplate', 'fluid_properties'):
        if document[key] != baseline[key]:
            raise ValueError('Publish shared coldplate/fluid changes through their component objects')
    descriptor = read_json(root / entry['case_file'])
    system = _plain(profile.objects.system)
    for key in ('operating_point','loop_installation','outlet_policy','model_context'):
        system[key] = document[key]
    for key in ('air_inlet_temperature_C','initial_temperature_C','time_step_s',
                'liquid_mass_flow_kg_s','pressure_Pa'):
        system['operating_point'].pop(key)
    if system['loop_installation'].pop('pump_efficiency') != profile.objects.pump.efficiency:
        raise ValueError('Change shared pump efficiency through its component object')
    write_object(root, descriptor['objects']['radiator'], document['radiator'])
    write_object(root, descriptor['objects']['system'], system)
    return _publish(folder)


def sync_exchange(source, destination):
    """Copy a validated package, publishing its manifest last."""
    source = Path(source)
    destination = Path(destination)
    read_exchange_case(source)
    destination.mkdir(parents=True, exist_ok=True)
    manifest = read_json(source / 'manifest.json')
    for entry in manifest['inputs']:
        file = referenced_file(project_root(source), entry['file'])
        target = referenced_file(project_root(destination), entry['file'])
        target.parent.mkdir(parents=True, exist_ok=True)
        if file.resolve() != target.resolve():
            shutil.copyfile(file, target)
    for name in PACKAGE_FILES:
        pending = destination / (name + '.pending')
        shutil.copyfile(source / name, pending)
        pending.replace(destination / name)
    read_exchange_case(destination)


def publish_exchange(folder):
    """Validate deliberate data edits, then regenerate the content manifest."""
    return _publish(folder)


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('validate', 'publish', 'sync'))
    parser.add_argument('source', type=Path)
    parser.add_argument('destination', type=Path, nargs='?')
    args = parser.parse_args()
    if args.action == 'sync':
        if args.destination is None:
            parser.error('sync requires destination')
        sync_exchange(args.source, args.destination)
    elif args.action == 'publish':
        publish_exchange(args.source)
    else:
        read_exchange_case(args.source)
    print(f'Exchange {args.action}: OK')
