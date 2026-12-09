"""Source alignment gate for the selected coldplate's CFD validation."""
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace


def cfd_status(project_root):
    root = Path(project_root)
    expected = dict(width_mm=9.0, height_mm=3.0, length_mm=380.0,
                    channels=32, flow_kg_s=.045, inlet_C=25.0,
                    initial_C=25.0, duration_s=1920)
    path = root / 'data/C0009/CFD_source.json'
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
    message = ('CFD aligned: G9x3x380 component comparison' if aligned else
               'CFD NOT ALIGNED: selected G9x3x380; CFD source G' +
               'x'.join(str(source.get(key, '?')) for key in ('width_mm', 'height_mm', 'length_mm')))
    status = dict(aligned=aligned, message=message, differences=problems,
                  selected=expected, cfd_source=source)
    output = root / 'out/C0009'
    output.mkdir(exist_ok=True)
    (output / 'CFD_validation_status.json').write_text(json.dumps(status, indent=2), encoding='utf-8')
    (output / 'CFD_validation_status.md').write_text(
        '# CFD validation status\n\n' + message + '\n\n' +
        ('Matched CFD curves may be compared.' if aligned else
         'Comparison is pending. Existing 10 mm CFD is excluded from the selected 9 mm validation. Replace CFD files and update CFD_source.json; rerun to clear this marker automatically.'), encoding='utf-8')
    return SimpleNamespace(**status)
