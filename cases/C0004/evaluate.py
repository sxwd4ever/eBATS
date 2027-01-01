"""C0004R08: score an explicitly identified scan; no archived-input fallback."""
import argparse
import hashlib
import json
import math
from pathlib import Path

import pandas as pd

from lib.design_selection import rank

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'out/C0004/R08'
ARCHIVE = ROOT / 'data/C0004/R08/output'
SOURCE = ARCHIVE / 'AC_49.csv'
SCAN_SOURCE = ARCHIVE / 'AC_49_scanned.csv'


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def evaluate(km_kJ_kg=None, source=SCAN_SOURCE):
    # Use the archived sensitivity, not a fresh aircraft or liquid-loop run.
    provenance = ROOT / 'data/C0004/R08/output/equivalent_energy_plot_sources.json'
    frozen = json.loads(provenance.read_text(encoding='utf8'))
    km = frozen['mass_sensitivity']['km_kJ_kg'] if km_kJ_kg is None else km_kJ_kg
    if not math.isfinite(km) or km < 0:
        raise ValueError('Mass sensitivity must be finite and nonnegative (kJ/kg).')
    source = Path(source).resolve()
    samples = pd.read_csv(source, float_precision='round_trip')
    result = rank(samples, km)

    OUT.mkdir(parents=True, exist_ok=True)
    result.to_csv(OUT / 'AC_49_evaluated.csv', index=False)
    record = dict(source=str(source), source_sha256=sha256(source),
                  sensitivity_source=str(provenance.relative_to(ROOT)),
                  sensitivity_sha256=sha256(provenance), km_kJ_kg=km,
                  implementation_sha256=sha256(ROOT / 'lib/design_selection.py'),
                  scope='Ranking only; thermal and operating-energy data from the explicitly selected input retained.')
    (OUT / 'evaluation_sources.json').write_text(
        json.dumps(record, indent=2), encoding='utf8')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--km-kj-kg', type=float, help='Explicit sensitivity trial; default: archived value.')
    parser.add_argument('--input', type=Path, default=SCAN_SOURCE)
    args = parser.parse_args()
    result = evaluate(args.km_kj_kg, args.input)
    print(result.loc[result.rank3.eq(1), ['design', 'J3']].to_string(index=False))
