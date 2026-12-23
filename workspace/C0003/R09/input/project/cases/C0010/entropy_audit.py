"""Audit public Samsung 30Q HPPC data; never replace the production heat source.

Run: python cases/C0010/entropy_audit.py --download
Raw files are cached in out/entropy_audit. Slopes are apparent HPPC dV/dT,
not validated thermodynamic entropy coefficients. No time is reconstructed.
"""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import argparse
import hashlib
import json
import urllib.request

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'out/entropy_audit'
REPO = 'ARTS-Laboratory/Dataset-electro-thermal-mechanical-characterization-for-Samsung-30Q'
REV = '464547e199a87e7e1266f90c02244b3d3ab83563'


def fetch(path):
    target = OUT / 'raw' / path
    if not target.exists():
        url = f'https://raw.githubusercontent.com/{REPO}/{REV}/{path}'
        target.parent.mkdir(parents=True, exist_ok=True)
        request = urllib.request.Request(url, headers={'User-Agent': 'eBATS-research-audit'})
        with urllib.request.urlopen(request, timeout=60) as response:
            content = response.read()
        target.write_bytes(content)
    return target


def rest_points(frame):
    """Tail averages of contiguous low-current rows after discharge pulses.

    Discharge sign is negative in this dataset. Row counts are NOT seconds.
    Require >=40 rows; use last 20 and compare two final blocks of 10.
    """
    quiet = frame.current.abs().to_numpy() < 0.02
    edges = np.diff(np.r_[False, quiet, False].astype(int))
    records = []
    for start, end in zip(np.flatnonzero(edges == 1), np.flatnonzero(edges == -1)):
        if end - start < 40 or start == 0:
            continue
        previous = frame.current.iloc[max(0, start - 10):start].median()
        if previous >= -0.1:
            continue
        tail = frame.iloc[end - 20:end]
        records.append({
            'soc_pct': tail.soc.mean(),
            'voltage_V': tail.voltage.mean(),
            'temperature_C': tail.temperature.mean(),
            'rest_rows': int(end - start),
            'tail_drift_mV': 1000 * (tail.voltage.iloc[-10:].mean() - tail.voltage.iloc[:10].mean()),
            'tail_temperature_change_K': tail.temperature.iloc[-10:].mean() - tail.temperature.iloc[:10].mean(),
        })
    return pd.DataFrame(records)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--download', action='store_true')
    options = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)

    names = [f'data/HPPC/dataset-2/data/DNN{cell:02d}_HPPC_{rate}_{temperature}amb_processed_scrubbed.csv'
             for cell in (1, 2, 3) for rate in ('C2', '1C', '2C') for temperature in (20, 30, 40)]
    if options.download:
        with ThreadPoolExecutor(max_workers=4) as executor:
            list(executor.map(fetch, names))

    inventory = []
    groups = {}
    for name in names:
        path = OUT / 'raw' / name
        frame = pd.read_csv(path)
        if list(frame.columns) != ['current', 'voltage', 'temperature', 'soc']:
            raise ValueError(f'Unexpected columns: {name}')
        if not np.isfinite(frame.to_numpy()).all():
            raise ValueError(f'Nonfinite data: {name}')
        points = rest_points(frame)
        # Exclude short post-pulse rests; retain long-row-count rests only.
        # 1000 rows is a selection rule, never a verified duration.
        points = points.loc[points.rest_rows >= 1000].copy()
        parts = path.stem.split('_')
        key = (parts[0], parts[2])
        groups.setdefault(key, []).append((int(parts[3][:-3]), points))
        inventory.append({
            'file': name,
            'sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
            'rows': len(frame),
            'soc_min_pct': float(frame.soc.min()),
            'soc_max_pct': float(frame.soc.max()),
            'temperature_min_C': float(frame.temperature.min()),
            'temperature_max_C': float(frame.temperature.max()),
            'rest_count': len(points),
            'max_abs_tail_drift_mV': float(points.tail_drift_mV.abs().max()) if len(points) else None,
        })
        points.to_csv(OUT / f'{path.stem}_rests.csv', index=False)

    slopes = []
    for (cell, rate), runs in groups.items():
        for soc in np.arange(5, 100, 5):
            voltage = []
            temperature = []
            for ambient, points in sorted(runs):
                points = points.sort_values('soc_pct')
                if len(points) < 2 or not points.soc_pct.min() <= soc <= points.soc_pct.max():
                    break
                voltage.append(np.interp(soc, points.soc_pct, points.voltage_V))
                temperature.append(np.interp(soc, points.soc_pct, points.temperature_C))
            if len(voltage) != 3:
                continue
            beta, intercept = np.polyfit(temperature, voltage, 1)
            residual = np.asarray(voltage) - np.polyval([beta, intercept], temperature)
            slopes.append({
                'cell': cell,
                'pulse': rate,
                'soc_pct': int(soc),
                'apparent_beta_mV_K': float(beta * 1000),
                'three_temperature_max_fit_residual_mV': float(np.max(np.abs(residual)) * 1000),
            })
    slopes = pd.DataFrame(slopes)
    slopes.to_csv(OUT / 'apparent_slopes.csv', index=False)
    pd.DataFrame(inventory).to_csv(OUT / 'source_inventory.csv', index=False)

    # Read production workbook without changing it; count exactly 1920 intervals.
    heat_file = ROOT / 'data/MD05E070207A1  data_power gen_single cell_Liu_20260421.xlsx'
    workbook = load_workbook(heat_file, read_only=True, data_only=True)
    sheet = workbook['Sheet1']
    rows = list(sheet.values)
    headers = rows[0]
    q = np.array([r[headers.index('Qbat(W)')] for r in rows[1:] if r[headers.index('Qbat(W)')] is not None], dtype=float)
    workbook.close()
    if len(q) != 1920:
        raise ValueError(f'Expected 1920 interval heat samples, got {len(q)}')

    summary = {
        'repository': REPO,
        'revision': REV,
        'downloaded_files': len(inventory),
        'processed_columns': ['current', 'voltage', 'temperature', 'soc'],
        'time_column_present': False,
        'minimum_rest_rows': 1000,
        'rest_duration_verified': False,
        'valid_for_production_replacement': False,
        'reason': 'Processed HPPC has no time; equilibrium and SOC alignment accuracy are unverified. Slopes are exploratory only.',
        'heat_source_sha256': hashlib.sha256(heat_file.read_bytes()).hexdigest(),
        'heat_source_headers': [str(x) for x in headers],
        'nominal_heat_sum_J_cell_at_1s': float(q.sum()),
        'nominal_peak_W_cell': float(q.max()),
        'apparent_beta_range_mV_K': [float(slopes.apparent_beta_mV_K.min()), float(slopes.apparent_beta_mV_K.max())],
        'max_abs_tail_drift_mV': max(x['max_abs_tail_drift_mV'] for x in inventory if x['max_abs_tail_drift_mV'] is not None),
        'interpretation': 'No confidence interval or physical entropy uncertainty inferred; do not propagate unvalidated slopes into AC/LC conclusions.',
    }
    summary['max_pulse_protocol_spread_mV_K'] = float(slopes.groupby(['cell', 'soc_pct']).apparent_beta_mV_K.agg(lambda x: x.max() - x.min()).max())
    (OUT / 'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')

    fig, axes = plt.subplots(1, 2, figsize=(12, 4.5))
    for (cell, pulse), values in slopes.groupby(['cell', 'pulse']):
        axes[0].plot(values.soc_pct, values.apparent_beta_mV_K, label=f'{cell} {pulse}', alpha=0.7)
    axes[0].set(xlabel='SOC (%)', ylabel='Apparent dV/dT (mV/K)', title='Exploratory HPPC slopes: NOT equilibrium entropy')
    axes[0].legend(fontsize=7, ncol=3)
    axes[1].hist([x['max_abs_tail_drift_mV'] for x in inventory], bins=12)
    axes[1].set(xlabel='Max voltage drift between final 10-row blocks (mV)', ylabel='Number of files', title='Rest-tail stability diagnostic (time unavailable)')
    fig.tight_layout()
    fig.savefig(OUT / 'audit.png', dpi=180)
    plt.close(fig)
    print(json.dumps(summary, ensure_ascii=True, indent=2))


if __name__ == '__main__':
    main()

