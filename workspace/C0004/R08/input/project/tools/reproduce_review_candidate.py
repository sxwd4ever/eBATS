"""Verify a review snapshot and replay it in a fresh out directory.

No candidate, formal input, approval record or downstream project is modified.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]


def inside(base, name):
    path = (base / name).resolve()
    if not path.is_relative_to(base.resolve()):
        raise ValueError(f'Path escapes its root: {name}')
    return path


def run(candidate, work):
    candidate = candidate.resolve()
    manifest = json.loads((candidate / 'manifest.json').read_text(encoding='utf8'))
    for name, record in manifest['files'].items():
        source = inside(candidate, name)
        if not source.is_file() or source.stat().st_size != record['bytes']:
            raise ValueError(f'Missing or changed file: {name}')
        if hashlib.sha256(source.read_bytes()).hexdigest() != record['sha256']:
            raise ValueError(f'Hash mismatch: {name}')

    permitted = ROOT / 'out' / manifest['CaseID']
    work = work.resolve()
    if not work.is_relative_to(permitted.resolve()) or work == permitted.resolve():
        raise ValueError(f'Replay must use a fresh subdirectory of {permitted}')
    if work.exists():
        raise FileExistsError(f'Replay directory already exists: {work}')
    work.mkdir(parents=True)
    project = work / 'project'
    shutil.copytree(candidate / 'input/project', project)
    for seed in manifest['replay_seeds']:
        target = inside(project, seed['project_path'])
        if not target.is_relative_to((project / 'out').resolve()):
            raise ValueError('A replay seed must be a temporary output')
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(inside(candidate, seed['candidate_path']), target)
    for index, command in enumerate(manifest['replay_commands']):
        with (work / f'{index + 1:02d}.log').open('w', encoding='utf8') as log:
            result = subprocess.run([sys.executable, *command], cwd=project,
                                    stdout=log, stderr=subprocess.STDOUT)
        if result.returncode:
            raise RuntimeError(f'Replay failed: {command}; see {work}')

    import pandas as pd
    import numpy as np
    actual = json.loads((project / 'out/C0037/equivalent_energy/summary.json').read_text())
    differences = {}
    for group in ('LC_stage1', 'LC_stage2', 'AC_49'):
        reference = pd.read_csv(candidate / f'input/replay_tables/equivalent_energy/{group}.csv')
        replay = pd.read_csv(project / f'out/C0037/equivalent_energy/{group}.csv')
        if reference.design.tolist() != replay.design.tolist():
            raise ValueError(f'Sample identity changed: {group}')
        columns = ['mass_kg', 'total_kJ', 'peak_C', 'mean_spread_K',
                   'equivalent_kJ', 'z_Eeq', 'z_T', 'z_dT', 'J3']
        differences[group] = float(np.max(np.abs(reference[columns].values - replay[columns].values)))
        if not reference.front3.equals(replay.front3) or not reference.rank3.equals(replay.rank3):
            raise ValueError(f'Pareto membership or ranking changed: {group}')
        wanted = manifest['expected_choices'][group]
        choice = actual['choices'][group]
        for key, value in wanted.items():
            if choice[key] != value:
                raise ValueError(f'Selected design changed: {group}.{key}')
    if actual['km_kJ_kg'] != manifest['expected_km_kJ_kg']:
        raise ValueError('Mass sensitivity changed')
    report = dict(candidate=str(candidate), verified_files=len(manifest['files']),
                  replay_project=str(project), max_absolute_table_differences=differences,
                  selected_designs_unchanged=True, km_kJ_kg=actual['km_kJ_kg'],
                  scope='Saved thermal tables reranked; power and EPS-NTU reference recomputed. Not a full thermal sweep.')
    (work / 'verification.json').write_text(json.dumps(report, indent=2), encoding='utf8')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('candidate', type=Path)
    parser.add_argument('--work-dir', required=True, type=Path)
    args = parser.parse_args()
    run(args.candidate, args.work_dir)
