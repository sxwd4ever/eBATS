"""Verify approved archives and reproduce their reviewed Git source in out."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import zipfile


ROOT = Path(__file__).resolve().parents[1]
RESULTS = {'C0003': 'R09', 'C0004': 'R08', 'C0037': 'R01'}


def run(work):
    manifests = {}
    for case, rev in RESULTS.items():
        base = ROOT / 'data' / case / rev
        manifest = json.loads((base / 'manifest.json').read_text(encoding='utf8'))
        for name, item in manifest['files'].items():
            file = (base / name).resolve()
            if not file.is_relative_to(base.resolve()):
                raise ValueError('Invalid archived path')
            if hashlib.sha256(file.read_bytes()).hexdigest() != item['sha256']:
                raise ValueError(f'Archived file changed: {file}')
        manifests[case] = manifest
    commits = {m['review_commit'] for m in manifests.values()}
    if len(commits) != 1:
        raise ValueError('The approved results do not share one reviewed source')
    commit = commits.pop()
    work = work.resolve()
    if not work.is_relative_to((ROOT / 'out/C0037').resolve()) or work.exists():
        raise ValueError('Choose a fresh subdirectory of out/C0037')
    work.mkdir(parents=True)
    project = work / 'project'
    project.mkdir()
    env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1')
    prefix = 'workspace/C0003/R09/input/project/'
    packed = subprocess.check_output(['git', 'archive', '--format=zip', commit, prefix], cwd=ROOT, env=env)
    with zipfile.ZipFile(io.BytesIO(packed)) as archive:
        for name in archive.namelist():
            if name.endswith('/'):
                continue
            target = (project / name.removeprefix(prefix)).resolve()
            if not target.is_relative_to(project.resolve()):
                raise ValueError('Invalid Git snapshot path')
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(archive.read(name))
    import shutil
    seeds = {'LC_stage1': ROOT/'data/C0003/R09/output/LC_stage1.csv',
             'LC_stage2': ROOT/'data/C0003/R09/output/LC_stage2.csv',
             'AC_49': ROOT/'data/C0004/R08/output/AC_49.csv'}
    for name, file in seeds.items():
        target = project / f'out/C0037/equivalent_energy/{name}.csv'
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(file, target)
    first = project / 'out/C0037/fixed_radiator/stage1.csv'
    first.parent.mkdir(parents=True)
    shutil.copy2(seeds['LC_stage1'], first)
    legacy = 'workspace/C0003/R09/input/replay_tables/LC_32x70.csv'
    result = subprocess.run(['git', 'show', f'{commit}:{legacy}'], cwd=ROOT, env=env, capture_output=True)
    if result.returncode == 0:
        (project/'out/C0037/LC_32x70.csv').write_bytes(result.stdout)
    for index, module in enumerate(['mass_energy', 'validate_power', 'equivalent_energy', 'case_pareto_results']):
        command = [sys.executable, '-m', f'cases.C0037.{module}']
        if module == 'equivalent_energy':
            command.append('--rerank')
        with (work/f'{index+1:02d}.log').open('w', encoding='utf8') as log:
            subprocess.run(command, cwd=project, stdout=log, stderr=subprocess.STDOUT, check=True)
    import pandas as pd
    import numpy as np
    differences = {}
    for name, original in seeds.items():
        reference = pd.read_csv(original)
        replay = pd.read_csv(project/f'out/C0037/equivalent_energy/{name}.csv')
        if not reference.design.equals(replay.design) or not reference.rank3.equals(replay.rank3) or not reference.front3.equals(replay.front3):
            raise ValueError(f'Sample identity, membership or rank changed: {name}')
        columns = ['equivalent_kJ', 'peak_C', 'mean_spread_K', 'J3']
        differences[name] = float(np.max(np.abs(reference[columns].values-replay[columns].values)))
    report = dict(review_commit=commit, archive_manifests_verified=3,
                  max_absolute_differences=differences,
                  scope='Reviewed Git source, saved thermal tables reranked, power and reference model recomputed')
    (work/'verification.json').write_text(json.dumps(report, indent=2), encoding='utf8')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--work-dir', required=True, type=Path)
    run(parser.parse_args().work_dir)
