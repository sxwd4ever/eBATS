"""Source alignment gate for the selected coldplate's CFD validation."""
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
from lib.config_io import load_case
from lib.mission_io import load_excel_mission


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
        for name in ('max-rfile.out', 'min-rfile.out'):
            data = path.parent / name
            if not data.is_file() or source.get('file_sha256', {}).get(name) != hashlib.sha256(data.read_bytes()).hexdigest():
                problems.append(name + ' source hash')
    aligned = not problems
    message = (f'CFD aligned: {geometry} component comparison' if aligned else
               f'CFD NOT ALIGNED: selected {geometry}; CFD source G' +
               'x'.join(str(source.get(key, '?')) for key in ('width_mm', 'height_mm', 'length_mm')))
    status = dict(aligned=aligned, message=message, differences=problems,
                  selected=expected, cfd_source=source)
    output = root / 'out/C0009'
    output.mkdir(exist_ok=True)
    (output / 'CFD_validation_status.json').write_text(json.dumps(status, indent=2), encoding='utf-8')
    (output / 'CFD_validation_status.md').write_text(
        '# CFD validation status\n\n' + message + '\n\n' +
        ('Matched CFD curves may be compared.' if aligned else
         f'Comparison is pending. Existing CFD is excluded from {geometry} validation. Replace CFD files and update CFD_source.json; rerun to clear this marker automatically.'), encoding='utf-8')
    return SimpleNamespace(**status)
