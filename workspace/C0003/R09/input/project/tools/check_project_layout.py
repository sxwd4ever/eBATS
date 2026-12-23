"""Check project entry links, Python syntax, deliverable tracking and frozen files.

This read-only maintenance check does not approve results or assign revisions.
An optional --baseline JSON is a one-time path-to-SHA256 snapshot, not a registry.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess


ROOT = Path(__file__).resolve().parents[1]


def check(baseline=None):
    errors = []
    entries = [ROOT / name for name in (
        'README.md', 'AGENTS.md', 'doc/README.md', 'doc/shared/README.md',
        'doc/shared/历史路径映射.md', 'doc/shared/交付说明模板.md',
        'doc/shared/目录整理说明_20261222.md', 'workspace/README.md',
        'cases/C0037/C0037.md', 'cases/C0004/README.md',
        'cases/C0016/README.md', 'cases/C0026/README.md')]
    entries.extend((ROOT / 'doc/shared').glob('*.md'))
    entries.extend((ROOT / 'cases').glob('*/README.md'))
    entries = sorted(set(entries))
    for entry in entries:
        if not entry.is_file():
            errors.append(f'Missing entry: {entry.relative_to(ROOT)}')
            continue
        text = entry.read_text(encoding='utf-8-sig')
        for url in re.findall(r'!?\[[^\]]*\]\(([^\n]+?)\)', text):
            url = url.strip('<>')
            if re.match(r'^[a-zA-Z]+:', url) or url.startswith(('#', '/')):
                continue
            target = (entry.parent / url.split('#')[0]).resolve()
            if not target.exists():
                errors.append(f'Broken link: {entry.relative_to(ROOT)} -> {url}')

    count = 0
    for folder in ('cases', 'lib', 'tools', 'test'):
        for path in (ROOT / folder).rglob('*.py'):
            try:
                compile(path.read_bytes(), str(path), 'exec')
                count += 1
            except (SyntaxError, ValueError) as exc:
                errors.append(f'Invalid Python: {path.relative_to(ROOT)}: {exc}')

    notebooks = 0
    notebook_cells = 0
    for path in (ROOT / 'cases').rglob('*.ipynb'):
        try:
            document = json.loads(path.read_text(encoding='utf-8-sig'))
            notebooks += 1
            for index, cell in enumerate(document['cells']):
                if cell['cell_type'] == 'code':
                    compile(''.join(cell['source']), f'{path}:cell{index}', 'exec')
                    notebook_cells += 1
        except (SyntaxError, ValueError, KeyError) as exc:
            errors.append(f'Invalid notebook: {path.relative_to(ROOT)}: {exc}')

    # These are hypothetical paths; do not create candidate directories.
    probes = ['workspace/C0003/R00/README.md', 'workspace/C0003/R00/figure.pdf',
              'data/C0003/R00/results.csv', 'data/C0003/R00/figure.pdf',
              'doc/C0003/assets/figure.pdf']
    env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1')
    ignored = subprocess.run(['git', 'check-ignore', '--no-index', '--', *probes],
                             cwd=ROOT, env=env, capture_output=True, text=True)
    if ignored.returncode not in (0, 1):
        errors.append(f'Git ignore check failed: {ignored.stderr.strip()}')
    elif ignored.stdout.strip():
        errors.append(f'Deliverables ignored: {ignored.stdout.strip()}')

    checked = 0
    if baseline:
        records = json.loads(Path(baseline).read_text(encoding='utf8'))
        for name, expected in records.items():
            path = (ROOT / name).resolve()
            if not path.is_relative_to(ROOT) or not path.is_file():
                errors.append(f'Protected file missing or outside project: {name}')
                continue
            if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
                errors.append(f'Protected file changed: {name}')
            checked += 1

    return dict(entry_documents=len(entries), compiled_python=count,
                notebooks=notebooks, compiled_notebook_cells=notebook_cells,
                protected_files_checked=checked, errors=errors,
                scope='Links, syntax, ignore rules and optional byte hashes; no numerical or approval check')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline', type=Path)
    args = parser.parse_args()
    result = check(args.baseline)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(bool(result['errors']))
