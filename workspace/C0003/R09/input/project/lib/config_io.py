"""Shared component/case IO. Configuration is resolved before simulation.

Objects are versioned JSON records. Cases reference objects and permit only
explicit shallow parameter overrides. Candidate loads never mutate sources.
"""
from pathlib import Path
from types import SimpleNamespace
import copy
import hashlib
import json
import math
import re
import numpy as np


def to_plain(value):
    if isinstance(value, SimpleNamespace):
        return {key: to_plain(item) for key, item in vars(value).items()}
    if isinstance(value, dict):
        return {key: to_plain(item) for key, item in value.items()}
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, (list, tuple)):
        return [to_plain(item) for item in value]
    return value


def to_object(value):
    if isinstance(value, dict):
        return SimpleNamespace(**{key: to_object(item) for key, item in value.items()})
    return value


def validate_schema(value, schema, path='$'):
    """Validate the exchange schema profile; reject bool as numeric input."""
    kind = schema.get('type')
    valid = {
        'object': isinstance(value, dict),
        'array': isinstance(value, list),
        'string': isinstance(value, str),
        'boolean': isinstance(value, bool),
        'number': isinstance(value, (float, int)) and not isinstance(value, bool),
        'integer': isinstance(value, (float, int)) and not isinstance(value, bool)
                   and math.isfinite(value) and value == int(value),
    }
    if kind and not valid.get(kind, False):
        raise ValueError(f'{path}: expected {kind}')
    if 'const' in schema and value != schema['const']:
        raise ValueError(f'{path}: unsupported constant {value!r}')
    if kind == 'object':
        properties = schema.get('properties', {})
        for name in schema.get('required', []):
            if name not in value:
                raise ValueError(f'{path}.{name}: required')
        if schema.get('additionalProperties') is False and set(value) - set(properties):
            raise ValueError(f'{path}: unknown fields {set(value) - set(properties)}')
        for name, child in properties.items():
            if name in value:
                validate_schema(value[name], child, f'{path}.{name}')
    elif kind == 'array':
        if len(value) < schema.get('minItems', 0):
            raise ValueError(f'{path}: too few items')
        for index, child in enumerate(value):
            validate_schema(child, schema.get('items', {}), f'{path}[{index}]')
    elif kind in ('number', 'integer'):
        if not math.isfinite(value):
            raise ValueError(f'{path}: nonfinite number')
        for rule, passed in (
            ('minimum', value >= schema.get('minimum', -math.inf)),
            ('exclusiveMinimum', value > schema.get('exclusiveMinimum', -math.inf)),
            ('maximum', value <= schema.get('maximum', math.inf)),
        ):
            if not passed:
                raise ValueError(f'{path}: violates {rule}')
    elif kind == 'string' and len(value) < schema.get('minLength', 0):
        raise ValueError(f'{path}: empty string')



def check_schema_profile(schema):
    allowed = {'$schema', 'title', 'description', 'type', 'properties', 'required',
               'additionalProperties', 'const', 'minimum', 'exclusiveMinimum',
               'maximum', 'minLength', 'items', 'minItems', 'runtime_path',
               'runtime_field', 'unit'}
    unsupported = set(schema) - allowed
    if unsupported:
        raise ValueError(f'Unsupported schema profile keywords: {unsupported}')
    for child in schema.get('properties', {}).values():
        check_schema_profile(child)
    if 'items' in schema:
        check_schema_profile(schema['items'])


def project_root(folder):
    folder = Path(folder).resolve()
    for parent in (folder, *folder.parents):
        if (parent / '.git').exists() or (parent / 'AGENTS.md').is_file():
            return parent
    return folder.parent


def referenced_file(root, name):
    root = Path(root).resolve()
    name = Path(name)
    if name.is_absolute() or '..' in name.parts:
        raise ValueError('Configuration references must be project-relative paths')
    file = (root / name).resolve()
    if not file.is_relative_to(root):
        raise ValueError('Configuration reference escapes the project root')
    return file


def read_json(file):
    return json.loads(Path(file).read_text(encoding='utf-8'))


def write_json(file, data):
    """Replace one validated configuration file without partial JSON writes."""
    file = Path(file)
    file.parent.mkdir(parents=True, exist_ok=True)
    pending = file.with_name(file.name + '.pending')
    pending.write_text(json.dumps(to_plain(data), indent=2, allow_nan=False) + '\n', encoding='utf-8')
    pending.replace(file)


def _schema(root, name, files):
    file = referenced_file(root, name)
    files.add(file)
    schema = read_json(file)
    check_schema_profile(schema)
    return schema


def load_object(root, name, files=None):
    files = set() if files is None else files
    file = referenced_file(root, name)
    record = read_json(file)
    kind = record['object_type']
    if not isinstance(kind, str) or not re.fullmatch('[a-z][a-z0-9_]*', kind):
        raise ValueError('Invalid object type')
    schema = _schema(root, f'config/schemas/{kind}.schema.json', files)
    validate_schema(record, schema, str(name))
    files.add(file)
    return record, schema


def _resolve_case(root, data, files, overrides=None):
    schema = _schema(root, 'config/schemas/case.schema.json', files)
    validate_schema(data, schema)
    settings_schema = _schema(root, data['settings_schema'], files)
    validate_schema(data['settings'], settings_schema, 'settings')
    objects = {}
    records = {}
    schemas = {}
    for role, name in data['objects'].items():
        if not re.fullmatch('[a-z][a-z0-9_]*', role) or not isinstance(name, str):
            raise ValueError('Invalid component role/reference')
        record, spec = load_object(root, name, files)
        expected = {'layout':'module_layout','water':'fluid_reference','air':'fluid_reference',
                    'system':'liquid_loop','model':'lc_model','stages':'mission_stages','pump':'liquid_pump'}.get(role,role)
        if record['object_type'] != expected:
            raise ValueError(f'Object type does not match role: {role}')
        objects[role] = copy.deepcopy(record['parameters'])
        records[role] = record['object_id']
        schemas[role] = spec['properties']['parameters']
    applied = copy.deepcopy(data['overrides'])
    for role, values in (overrides or {}).items():
        applied.setdefault(role, {}).update(values)
    for role, values in applied.items():
        if role not in objects or not isinstance(values, dict):
            raise ValueError('Unknown override object')
        permitted = data['allowed_overrides'].get(role, [])
        if set(values) - set(permitted) or set(values) - set(objects[role]):
            raise ValueError(f'Undeclared/unknown overrides: {role}')
        objects[role].update(values)
        validate_schema(objects[role], schemas[role], role)
    for role, names in data['allowed_overrides'].items():
        if role not in objects or not isinstance(names, list) or set(names)-set(objects[role]):
            raise ValueError('Invalid override declaration')
    if 'coldplate' in objects:
        if objects['layout']['flow_segments'] != 20 or objects['boundary']['time_step_s'] != objects['model']['time_step_s']:
            raise ValueError('LC20 requires 20 flow segments and the declared one-second step')
    inputs = [dict(file=file.relative_to(root).as_posix(),
                   sha256=hashlib.sha256(file.read_bytes()).hexdigest())
              for file in sorted(files)]
    identity = hashlib.sha256(json.dumps(dict(objects=objects, settings=data['settings'],
                task=data['task'], overrides=applied), sort_keys=True).encode()).hexdigest()
    return to_object(dict(case_id=data['case_id'], objects=objects, settings=data['settings'],
        task=data['task'], overrides=applied, object_ids=records, sources=inputs,
        signature=identity))


def load_case(root, name, overrides=None):
    root = Path(root).resolve()
    file = referenced_file(root, name)
    files = {file}
    return _resolve_case(root, read_json(file), files, to_plain(overrides))


def write_object(root, name, parameters, *, object_type=None, object_id=None):
    file = referenced_file(root, name)
    if file.exists():
        record, schema = load_object(root, name)
    else:
        if not object_type or not object_id or not re.fullmatch('[a-z][a-z0-9_]*', object_type):
            raise ValueError('New objects require an explicit type and identity')
        record = dict(schema_version='1.0.0',object_type=object_type,object_id=object_id)
        schema = _schema(root,f'config/schemas/{object_type}.schema.json',set())
    record['parameters'] = to_plain(parameters)
    validate_schema(record, schema)
    write_json(referenced_file(root, name), record)


def write_case(root, name, data):
    root = Path(root).resolve()
    _resolve_case(root, to_plain(data), set())
    write_json(referenced_file(root, name), data)


def coldplate_parameters(case):
    b = case.objects.battery
    layout = case.objects.layout
    p = case.objects.coldplate
    w = case.objects.water
    boundary = case.objects.boundary
    model = case.objects.model
    if case.settings.fluid_evaluation == 'at_inlet' and boundary.coolant_inlet_temperature_C != w.reference_temperature_C:
        raise ValueError('Supply an evaluated water reference at this inlet temperature for the frozen component interface')
    return dict(designRevision=p.design_revision, nominalFlow=p.nominal_flow_kg_s,
        numSegments=layout.flow_segments, numParallelChannels=p.parallel_channels,
        transverseCells=layout.transverse_cells, cellMass=b.mass_kg,
        cellSpecificHeat=b.specific_heat_J_kg_K, channelWidth=p.channel_width_m,
        channelHeight=p.channel_height_m, channelLength=p.channel_length_m,
        plateThickness=p.plate_thickness_m, plateConductivity=p.plate_conductivity_W_m_K,
        coolantSpecificHeat=w.specific_heat_J_kg_K, coolantConductivity=w.conductivity_W_m_K,
        inletTemperature=boundary.coolant_inlet_temperature_C,
        temperatureRiseLimit=model.temperature_rise_limit_K)


def loop_document(case):
    """Assemble the existing loop contract from independent component records."""
    o = case.objects
    system = to_plain(o.system)
    system['loop_installation']['pump_efficiency'] = o.pump.efficiency
    water = o.water
    air = o.air
    boundary = o.boundary
    operating = system['operating_point']
    operating.update(air_inlet_temperature_C=boundary.air_inlet_temperature_C,
        initial_temperature_C=boundary.initial_temperature_C, time_step_s=boundary.time_step_s,
        liquid_mass_flow_kg_s=o.coldplate.nominal_flow_kg_s,
        pressure_Pa=boundary.pressure_Pa)
    p = coldplate_parameters(case)
    coldplate = dict(design_revision=p['designRevision'], nominal_flow_kg_s=p['nominalFlow'],
        num_segments=p['numSegments'], num_parallel_channels=p['numParallelChannels'],
        transverse_cells=p['transverseCells'], cell_mass_kg=p['cellMass'],
        cell_specific_heat_J_kg_K=p['cellSpecificHeat'], channel_width_m=p['channelWidth'],
        channel_height_m=p['channelHeight'], channel_length_m=p['channelLength'],
        plate_thickness_m=p['plateThickness'], plate_conductivity_W_m_K=p['plateConductivity'],
        coolant_specific_heat_J_kg_K=p['coolantSpecificHeat'],
        coolant_conductivity_W_m_K=p['coolantConductivity'], inlet_temperature_C=p['inletTemperature'],
        temperature_rise_limit_K=p['temperatureRiseLimit'])
    fluid = dict(rho_liquid_kg_m3=water.density_kg_m3, mu_liquid_Pa_s=water.viscosity_Pa_s,
        cp_liquid_J_kg_K=water.specific_heat_J_kg_K, k_liquid_W_m_K=water.conductivity_W_m_K,
        rho_air_kg_m3=air.density_kg_m3, mu_air_Pa_s=air.viscosity_Pa_s,
        cp_air_J_kg_K=air.specific_heat_J_kg_K, k_air_W_m_K=air.conductivity_W_m_K)
    return dict(schema_version='3.0.0', model_id='LC20_PLATE_FIN_V1', authority='eBATS',
        design_id=system.pop('design_id'), units=system.pop('units'), coldplate=coldplate,
        radiator=to_plain(o.radiator), fluid_properties=fluid, task=to_plain(case.task), **system)
