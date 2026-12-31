"""Replot the current AC Pareto result directly from an explicit table."""
import argparse
import json
from pathlib import Path

import pandas as pd

from cases.C0004.evaluate import ROOT, SOURCE, OUT, sha256
from lib.design_pareto_plot import highlights, plot, design_groups


def load_data(source=SOURCE):
    # Read only the requested AC table; no scoring, CFD or liquid-loop run.
    source = Path(source).resolve()
    data = pd.read_csv(source, float_precision='round_trip')
    if len(data) != 49 or not data.design.is_unique:
        raise ValueError('Expected the declared 49 distinct AC designs.')
    return data


def export_figure(fig, data, points, source=SOURCE, dpi=180, entry='python -m cases.C0004.plot'):
    # One export path for the command-line entry and the interactive notebook.
    OUT.mkdir(parents=True, exist_ok=True)
    source = Path(source).resolve()
    fig.savefig(OUT / 'equivalent_energy_air.png', dpi=dpi)
    fig.savefig(OUT / 'equivalent_energy_air.pdf')
    design_groups(data, 'air')[1].to_csv(OUT / 'equivalent_energy_air_groups.csv', index=False)
    points.to_csv(OUT / 'equivalent_energy_air_highlights.csv', index=False)
    record = dict(source=str(source), source_sha256=sha256(source),
                  entry=entry,
                  renderer='lib/design_pareto_plot.py::plot',
                  renderer_sha256=sha256(ROOT / 'lib/design_pareto_plot.py'),
                  scope='Plot only; input ranking and numerical results unchanged.')
    (OUT / 'plot_sources.json').write_text(json.dumps(record, indent=2), encoding='utf8')


def run(source=SOURCE):
    import matplotlib.pyplot as plt
    data = load_data(source)
    points = highlights(data, 'air', None, None)
    fig, _, _ = plot(data, 'C0004', 'air',
                     'C0004 / 49 joint designs / Three-objective minimax', points,
                     save=False, close=False)
    export_figure(fig, data, points, source)
    plt.close(fig)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, default=SOURCE,
                        help='Explicit scored CSV; defaults to archived R08, never latest out.')
    run(parser.parse_args().input)
