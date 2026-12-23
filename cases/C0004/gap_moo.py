"""C0004R07. Apply the C0003R05 four-metric minimax to the normal-day gap sweep."""
from pathlib import Path
import sys

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.optimize import brentq

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from cases.C0003.C0003_pareto import nondominated_mask
from lib.config_io import load_case

DATA = ROOT / 'data/C0004'
FIELDS = ['plate_kg', 'total_kJ', 'Tmax_C', 'spread_K']
NAMES = ['Mass', 'Energy', 'Peak', 'Spread']


def score(table, limits, energy='total_kJ', *, screen=True, joint=False):
    """Keep the thermal flags for reporting even when all designs are ranked."""
    if (not joint and table.V_air_m_s.nunique() != 1) or table.T_air_in_C.nunique() != 1:
        raise ValueError('Compare only one velocity and inlet temperature')
    index = ['V_air_m_s', 's_gap_mm'] if joint else 's_gap_mm'
    result = table.copy().set_index(index, verify_integrity=True).sort_index()
    columns = ['plate_kg', energy, 'Tmax_C', 'spread_K']
    valid = ((result.Tmax_C <= limits.maximum_temperature_C + 1e-9)
             & (result.spread_K <= limits.maximum_spread_K + 1e-9))
    selected = valid if screen else pd.Series(True, index=result.index)
    values = result.loc[selected, columns].to_numpy(float)
    if not len(values):
        result['feasible'] = valid
        result['pareto'] = False
        for key in ['J','rank','worst'] + ['z_' + name for name in NAMES]:
            result[key] = np.nan
        return result
    front = nondominated_mask(values)
    span = np.ptp(values, axis=0)
    span[span == 0] = 1
    z = (values - values.min(axis=0)) / span
    result['feasible'] = valid
    result['pareto'] = False
    result['J'] = np.nan
    result.loc[selected, 'pareto'] = front
    result.loc[selected, ['z_' + name for name in NAMES]] = z
    result.loc[selected, 'worst'] = np.array(NAMES)[z.argmax(axis=1)]
    result.loc[result.pareto, 'J'] = z[front].max(axis=1)
    result['rank'] = result.J.rank(method='min')
    return result


def evaluate():
    from cases.C0004.outlet_scan import sweep

    profile = load_case(ROOT, 'cases/C0004/case.json')
    limits = profile.objects.evaluation
    bank = profile.objects.air_module
    v = bank.velocity_m_s
    temp = bank.inlet_temperature_C
    assert (v, temp) == (1.5, 25)
    source = pd.read_excel(DATA / 'C0004R07_all.xlsx')
    coarse = source.loc[(source.V_air_m_s == v) & (source.T_air_in_C == temp)]
    catalogue = score(coarse, limits)
    points = np.arange(200, 701) / 100
    fine = sweep(profile, points, [v], [temp])
    dense = score(fine, limits)
    np.testing.assert_allclose(dense.loc[catalogue.index, FIELDS], catalogue[FIELDS], rtol=1e-10)
    for table, raw in [(catalogue, coarse), (dense, fine)]:
        table['J_fan_only'] = score(raw, limits, 'fan_kJ').J
    # One additional velocity step, evaluated separately from the nominal design.
    velocity = 2.25
    extension = score(sweep(profile, catalogue.index, [velocity], [temp]), limits)
    extended_dense = score(sweep(profile, points, [velocity], [temp]), limits)
    np.testing.assert_allclose(extended_dense.loc[catalogue.index, FIELDS], extension[FIELDS], rtol=1e-10)
    thresholds = []
    for gap in catalogue.index:
        def sample(speed):
            return sweep(profile, [gap], [speed], [temp]).iloc[0]

        try:
            speed = brentq(lambda v: sample(v).Tmax_C - limits.maximum_temperature_C,
                           2, 2.35 if gap == 2 else 2.5, xtol=1e-6)
            row = sample(np.ceil(speed * 1000) / 1000).to_dict()
            row['threshold_m_s'] = speed
            thresholds.append(row)
        except ValueError as exc:
            if 'No matched small outlet' not in str(exc):
                raise
            thresholds.append(dict(s_gap_mm=gap, status='No matched outlet at upper bracket'))
    required = pd.DataFrame(thresholds)
    print(extension[FIELDS + ['rank','J']])
    plot_pareto(extension, 'C0004 R07     /     1764 s     /     25 °C     /     2.25 m/s     /     Equal-weight minimax',
                ROOT / 'out/C0004/C0004R07_pareto')
    print(required[['s_gap_mm','V_air_m_s','Tmax_C','total_kJ']])
    with pd.ExcelWriter(ROOT / 'out/C0004/C0004R07_gap_MOO.xlsx', engine='openpyxl') as writer:
        required.to_excel(writer, sheet_name='Minimum velocity', index=False)
        for title, frame in [('Seven gaps', catalogue), ('Step 0.01 mm', dense), ('2.25 m_s', extension),
                             ('2.25 dense', extended_dense)]:
            if 'J_fan_only' not in frame:
                frame['J_fan_only'] = score(frame.reset_index(), limits, 'fan_kJ').J
            first = FIELDS + ['J', 'rank', 'worst', 'z_Mass', 'z_Energy', 'z_Peak', 'z_Spread', 'J_fan_only']
            ordered = frame[first + [key for key in frame if key not in first]]
            ordered.to_excel(writer, sheet_name=title, freeze_panes=(1, 1))
            sheet = writer.sheets[title]
            sheet.auto_filter.ref = sheet.dimensions
            for cells in sheet.columns:
                sheet.column_dimensions[cells[0].column_letter].width = max(13, len(cells[0].value) + 4)
                for cell in cells[1:]:
                    if isinstance(cell.value, float):
                        cell.number_format = '0.000E+00' if 'residual' in cells[0].value else '0.000000'
    return catalogue, dense


def plot_pareto(table, title, path):
    """Show a single velocity's feasible front and its minimax scores."""
    front = table.loc[table.pareto].sort_values('J')
    if front.empty:
        raise ValueError('No feasible Pareto candidates')
    fig, (left, right) = plt.subplots(1, 2, figsize=(13, 5), layout='constrained')
    fig.suptitle(title, fontsize=16)
    colors = ['#c44712', '#1759ac', '#0c806f']
    for i, (gap, row) in enumerate(front.iterrows()):
        highlight = i < 3
        color = colors[i] if highlight else '#94a8b5'
        level = 5 if highlight else 2
        left.scatter(row.plate_kg, row.total_kJ, s=75, color=color)
        left.annotate(f'{gap:g} mm', (row.plate_kg, row.total_kJ),
                      xytext=(7, 6), textcoords='offset points', color=color)
        values = [row['z_' + name] for name in NAMES]
        label = f'{gap:g} mm    J = {row.J:.4f}' if highlight else None
        right.plot(range(4), values, 'o-', label=label, color=color, zorder=level,
                   lw=2 if highlight else 1, alpha=1 if highlight else .55)
    left.margins(x=.17, y=.13)
    left.set(title='Pareto designs by cell gap', xlabel='Base plate mass (kg)',
             ylabel='Fan + additional propulsion energy (kJ per module)')
    right.set_xticks(range(4), ['Mass', 'Energy', 'Peak', 'Cell spread'])
    right.set(title='Normalized objectives (lower is better)', ylim=(-.06, 1.06))
    right.legend(loc='upper center', fontsize=9, framealpha=1)
    for axis in (left, right):
        axis.grid(axis='y', alpha=.18)
    path.parent.mkdir(parents=True, exist_ok=True)
    for suffix in ['.png', '.pdf']:
        fig.savefig(path.with_suffix(suffix), dpi=175)
    plt.close(fig)


def plot(catalogue, dense):
    fig, (ax, detail) = plt.subplots(1, 2, figsize=(11, 4.6), width_ratios=[1.6, 1], layout='constrained')
    (ROOT / 'out/C0004').mkdir(parents=True, exist_ok=True)
    if not dense.feasible.any():
        ax.plot(dense.index, dense.Tmax_C)
        ax.axhline(45, color='firebrick', ls='--')
        ax.set(xlabel='Cell gap (mm)', ylabel='Peak (°C)', title='25 °C, 1.5 m/s   |   No feasible gap')
        extra = pd.read_excel(ROOT / 'out/C0004/C0004R07_gap_MOO.xlsx', sheet_name='2.25 m_s')
        fine = pd.read_excel(ROOT / 'out/C0004/C0004R07_gap_MOO.xlsx', sheet_name='2.25 dense')
        detail.plot(fine.s_gap_mm, fine.J, label='0.01 mm grid')
        detail.scatter(extra.s_gap_mm, extra.J, label='Discrete grid', color='firebrick')
        detail.legend()
        detail.set(xlabel='Cell gap (mm)', ylabel='Worst penalty J', title='25 °C, 2.25 m/s   |   Feasible gaps')
        fig.savefig(ROOT / 'out/C0004/C0004R07_minimax.png', dpi=190)
        plt.close(fig)
        return
    best = dense.J.idxmin()
    for name, color, style in zip(NAMES, ['#04776b', '#b56220', '#295eaa', '#813b89'], ['-', '-', '-', '--']):
        ax.plot(dense.index, dense['z_' + name], style, lw=1.8, color=color, label=name)
    ax.scatter(catalogue.index, catalogue.J, color='#152937', s=33, label='Seven scores', zorder=5)
    ax.axvline(4.5, color='#637483', lw=1, ls=':')
    ax.set(xlabel='Cell gap (mm)', ylabel='Normalized penalty', title='Four objectives at 25 °C and 1.5 m/s')
    ax.legend(ncol=2, loc='upper center', fontsize=9, framealpha=.95)
    detail.plot(dense.index, dense.J, color='#152937', lw=2)
    detail.set(xlim=(4.29, 4.68), ylim=(.45, .52), xlabel='Cell gap (mm)', ylabel='Worst penalty J',
               title='Minimax near the crossover')
    for gap, color, offset in [(best, '#295eaa', (-85, -8)), (4.5, '#04776b', (14, -42))]:
        point = (gap, dense.at[gap, 'J'])
        detail.scatter(*point, color=color, s=42, zorder=5)
        detail.annotate(f'{gap:.2f} mm\nJ = {point[1]:.4f}', point, xytext=offset, textcoords='offset points',
                        arrowprops=dict(arrowstyle='-', color=color), color=color, fontsize=10)
    for panel in (ax, detail):
        panel.grid(alpha=.2)
    folder = ROOT / 'out/C0004'
    folder.mkdir(parents=True, exist_ok=True)
    fig.savefig(folder / 'C0004R07_minimax.png', dpi=190)
    plt.close(fig)


if __name__ == '__main__':
    candidates, refined = evaluate()
    plot(candidates, refined)
    for group in (candidates, refined):
        print(group.nsmallest(3, 'J')[FIELDS + ['J', 'J_fan_only', 'worst']])
        print(group[['feasible', 'pareto']].sum())
