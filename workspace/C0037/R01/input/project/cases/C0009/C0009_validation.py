"""Source alignment gate for the selected coldplate's CFD validation."""
import hashlib
import json
import numpy as np
from pathlib import Path
from types import SimpleNamespace
from lib.config_io import load_case
from lib.mission_io import load_excel_mission


REPORTS = tuple(f'bat{cell}{bound}-rfile.out' for cell in (3, 79) for bound in ('min', 'max'))


def read_reports(folder, time):
    """Reject incompatible missions before interpolating finer CFD samples."""
    curves = {}
    for name in REPORTS:
        path = Path(folder) / name
        with path.open(encoding='utf-8-sig') as stream:
            next(stream)
            next(stream)
            label = name.split('-')[0]
            if next(stream).split('"')[1::2] != ['Time Step', label, 'flow-time']:
                raise ValueError(f'{name}: unexpected Fluent monitor or column order')
            values = np.loadtxt(stream, ndmin=2)
        if values.shape[1] != 3 or not np.isfinite(values).all():
            raise ValueError(f'{name}: invalid report')
        step, temperature, t = values.T
        if not np.array_equal(t[[0, -1]], time[[0, -1]]) or not np.all(np.diff(t) > 0):
            raise ValueError(f'{name}: wrong mission interval')
        curves[label] = np.interp(time, t, temperature - 273.15)

    for cell in (3, 79):
        if np.any(curves[f'bat{cell}min'] > curves[f'bat{cell}max'] + 1e-6):
            raise ValueError(f'Inverted extrema for CFD cell {cell}')
    return curves


def cfd_status(project_root):
    root = Path(project_root)
    case = load_case(root, 'cases/C0009/case.json')
    p = case.objects.coldplate
    boundary = case.objects.boundary
    mission = load_excel_mission(root, vars(case.task))
    geometry = f'G{p.channel_width_m*1000:g}x{p.channel_height_m*1000:g}x{p.channel_length_m*1000:g}'
    expected = dict(width_mm=p.channel_width_m*1000, height_mm=p.channel_height_m*1000,
                    length_mm=p.channel_length_m*1000, channels=p.parallel_channels,
                    flow_kg_s=p.nominal_flow_kg_s, inlet_C=boundary.coolant_inlet_temperature_C,
                    initial_C=boundary.initial_temperature_C, duration_s=float(mission.time[-1]))
    axial = case.settings.AXIAL_SETTINGS
    expected.update(tim_thickness_m=axial.tim_thickness_m, tim_conductivity_W_m_K=axial.tim_conductivity_W_m_K)
    path = root / case.settings.cfd_source_file
    problems = []
    if not path.is_file():
        source = {}
        problems.append('missing CFD source metadata')
    else:
        source = json.loads(path.read_text(encoding='utf-8'))
        for key, value in expected.items():
            if source.get(key) != value:
                problems.append(key)
        for name in REPORTS:
            data = path.parent / name
            if not data.is_file() or source.get('file_sha256', {}).get(name) != hashlib.sha256(data.read_bytes()).hexdigest():
                problems.append(name + ' source hash')
    try:
        reports = read_reports(path.parent, mission.time)
        if any(abs(curve[0] - expected['initial_C']) > 1e-5 for curve in reports.values()):
            problems.append('initial temperature')
    except (OSError, ValueError, StopIteration):
        problems.append('report format or interval')

    usable = not any(key not in expected or key in ('initial_C', 'duration_s') for key in problems)
    aligned = not problems
    message = f'CFD aligned: {geometry}, cells 3 and 79' if aligned else (
        f'CFD NOT ALIGNED: {geometry}, cells 3 and 79. Check ' + ', '.join(problems))
    status = dict(aligned=aligned, usable=usable, message=message, differences=problems,
                  selected=expected, cfd_source=source)
    output = root / 'out/C0009'
    output.mkdir(parents=True, exist_ok=True)
    (output / 'CFD_validation_status.json').write_text(json.dumps(status, indent=2), encoding='utf-8')
    (output / 'CFD_validation_status.md').write_text(
        '# CFD validation status\n\n' + message + '\n\n' +
        ('Matched CFD curves may be compared.' if aligned else
         'Only exploratory overlays are allowed until the source conditions are confirmed.' if usable else
         'Reports cannot be compared. Check the source files and metadata.'), encoding='utf-8')
    return SimpleNamespace(**status)
