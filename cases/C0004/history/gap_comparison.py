"""Run python -m cases.C0004.history.gap_comparison on the archived R06/R07 scans."""
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from cases.C0004.history.gap_moo import DATA, ROOT, FIELDS, load_case, plot_pareto, score

OUT = ROOT / 'out/C0004'
PREFIX = OUT / 'C0004R07_unscreened'
COLS = ['V_air_m_s', 'T_air_in_C', 's_gap_mm', *FIELDS, 'fan_kJ', 'propulsion_kJ']
LABELS = ['1920 s   /   1.50 m/s', '1764 s   /   1.50 m/s', '1764 s   /   2.25 m/s']
COLORS = ['#59718a', '#126399', '#bd4416']


def save(fig, name):
    for ext in ['png', 'pdf']:
        fig.savefig(f'{PREFIX}_{name}.{ext}', dpi=175)
    plt.close(fig)


def performance(groups, limits):
    fig, axes = plt.subplots(2, 2, figsize=(11, 7), layout='constrained')
    fig.suptitle('Mission performance at 25 °C   /   All gaps retained', fontsize=16)
    for ax, key, title in zip(axes.flat, ['Tmax_C', 'spread_K', 'total_kJ', 'J'],
                              ['Peak temperature (°C)', 'Maximum cell spread (K)',
                               'Energy per module (kJ, log scale)', 'Worst normalized objective J']):
        for d, label, color, style in zip(groups, LABELS, COLORS, ['-', '--', ':']):
            ax.plot(d.index, d[key], style, color=color, lw=2.3, label=label)
            points = d.loc[[2, 3, 4, 4.5, 5, 6, 7]]
            ax.scatter(points.index, points[key], color=color, s=15)
        ax.set(title=title, xlabel='Cell gap (mm)', xlim=(1.9, 7.1))
        ax.axvline(4.5, color='#777777', lw=.9, ls=':')
        ax.grid(alpha=.15)
    axes[0, 0].axhline(limits.maximum_temperature_C, color='#953451', ls='--', lw=1)
    axes[0, 1].axhline(limits.maximum_spread_K, color='#953451', ls='--', lw=1)
    axes[1, 0].set_yscale('log')
    axes[1, 0].legend(fontsize=9)
    axes[1, 1].annotate('All three minima at 4.46 mm', (4.46, groups[0].J.min()),
                        xytext=(3.15, .78), arrowprops=dict(arrowstyle='->'))
    save(fig, 'performance')


def joint_pareto(joint):
    """Plot the full joint scan using one normalization across all speeds."""
    if len(joint) != 49 or not joint.pareto.all() or not joint.index.is_unique:
        raise ValueError('Expected 49 distinct non-dominated R07 designs')
    objectives = ['z_Mass', 'z_Energy', 'z_Peak', 'z_Spread']
    np.testing.assert_allclose(joint[objectives].max(axis=1), joint.J)
    from matplotlib.lines import Line2D

    minima = {key: joint.index[joint[key] == joint[key].min()] for key in FIELDS}
    if not minima['Tmax_C'].equals(minima['spread_K']):
        raise ValueError('Peak and spread minima need separate labels')
    groups = [
        (minima['plate_kg'], 'v', '#747f91', 'Min. mass'),
        (minima['total_kJ'], 'D', '#9553a4', 'Min. energy'),
        (minima['Tmax_C'], '^', '#008276', 'Min. peak & spread'),
        ([(1.5, 5)], 's', '#946000', 'Park baseline speed'),
        ([(2, 5)], 'o', '#1654a5', 'Park optimal speed'),
        ([joint.J.idxmin()], '*', '#d3400b', 'Joint minimax'),
    ]
    fig, (left, right) = plt.subplots(1, 2, figsize=(14, 6.7))
    fig.subplots_adjust(left=.055, right=.975, top=.85, bottom=.29, wspace=.23)
    fig.suptitle('1764 s   /   25 °C   /   49 non-dominated designs', fontsize=16, y=.97)
    for speed, group in joint.groupby(level=0):
        d = group.sort_index()
        left.plot(d.total_kJ, d.Tmax_C, lw=1, color='#a4b1bc', zorder=1)
        left.annotate(f'{speed:.2f}', (d.total_kJ.iloc[0], d.Tmax_C.iloc[0]),
                      xytext=(9, 0), textcoords='offset points', va='center', fontsize=9)
    dots = left.scatter(joint.total_kJ, joint.Tmax_C, c=joint.spread_K, cmap='viridis', s=28, zorder=2)
    left.set(xscale='log', xlim=(joint.total_kJ.min()*.8, joint.total_kJ.max()*1.75),
             xlabel='Energy per module (kJ, log scale)', ylabel='Peak temperature (°C)',
             title='(a)  Energy and peak temperature by design speed (m/s)')
    ticks = [20, 50, 100, 200, 500]
    left.set_xticks(ticks, labels=ticks)
    fig.colorbar(dots, ax=left, label='Maximum cell spread (K)', shrink=.93, pad=.025)
    featured = {idx for indices, *_ in groups for idx in indices}
    for idx, row in joint.iterrows():
        if idx not in featured:
            right.plot(range(4), row[objectives].to_numpy(float), 'o-', lw=.9,
                       ms=3, color='#8ba3b3', alpha=.29)
    handles = []
    for indices, marker, color, title in groups:
        tied = len(indices) > 1
        for idx in indices:
            row = joint.loc[idx]
            left.scatter(row.total_kJ, row.Tmax_C, marker=marker, s=245 if marker == '*' else 125,
                         lw=1.6, edgecolors=color, facecolors='none', zorder=4)
            right.plot(range(4), row[objectives].to_numpy(float), marker=marker, color=color,
                       ms=11 if marker == '*' else 4 if tied else 6, lw=1 if tied else 1.85,
                       alpha=.65 if tied else 1, ls='--' if tied else '-', zorder=4)
        if tied:
            label = f'{title} ({len(indices)} ties)\n{indices[0][1]:g} mm, all speeds'
        else:
            speed, gap = indices[0]
            label = f'{title}\n{speed:.2f} m/s, {gap:g} mm    J = {row.J:.4f}'
        handles.append(Line2D([], [], marker=marker, color=color, label=label,
                              ls='--' if tied else '-', ms=9 if marker == '*' else 6))
    right.set_xticks(range(4), ['Plate mass', 'Energy', 'Peak temperature', 'Cell spread'])
    right.set(ylim=(-.06, 1.06), xlim=(-.22, 3.22),
              title='(b)  Normalized objectives (lower is better)')
    fig.legend(handles=[handles[i] for i in [0, 3, 1, 4, 2, 5]], ncol=3,
               loc='lower center', bbox_to_anchor=(.5, .035), frameon=False,
               columnspacing=2.4, labelspacing=1, fontsize=9.5)
    for ax in (left, right):
        ax.grid(alpha=.15)
        ax.set_axisbelow(True)
    save(fig, 'surface')


def compare(surface_only=False):
    OUT.mkdir(parents=True, exist_ok=True)
    limits = load_case(ROOT, 'cases/C0004/case.json').objects.evaluation
    tables = {}
    for rev, sheet, tag in [(6, 'Seven gaps', 'old'), (7, 'Seven gaps', 'new'),
                            (7, '2.25 m_s', 'fast')]:
        book = DATA / f'C0004R0{rev}_gap_MOO.xlsx'
        for name, suffix in [(sheet, ''), ('2.25 dense' if tag == 'fast' else 'Step 0.01 mm', '_fine')]:
            raw = pd.read_excel(book, sheet_name=name)[COLS]
            assert raw.T_air_in_C.eq(25).all()
            tables[tag + suffix] = score(raw, limits, screen=False)
        np.testing.assert_allclose(tables[tag][FIELDS], tables[tag + '_fine'].loc[tables[tag].index, FIELDS])
    grid = pd.read_excel(DATA / 'C0004R07_all.xlsx')
    data = pd.concat([grid.loc[grid.T_air_in_C == 25, COLS], tables['fast'].reset_index()[COLS]])
    tables['joint'] = score(data, limits, screen=False, joint=True)
    if surface_only:
        joint_pareto(tables['joint'])
        return
    with pd.ExcelWriter(PREFIX.with_suffix('.xlsx'), engine='openpyxl') as writer:
        for name, frame in tables.items():
            ranked = frame.reset_index().sort_values(['rank', 's_gap_mm'])
            ranked.to_excel(writer, sheet_name=name, index=False, freeze_panes=(1, 1))
            ws = writer.sheets[name]
            ws.auto_filter.ref = ws.dimensions
            for col in ws.columns:
                ws.column_dimensions[col[0].column_letter].width = max(14, len(col[0].value) + 3)
                for cell in col[1:]:
                    if isinstance(cell.value, float):
                        cell.number_format = '0.0000'
            print(name, frame.pareto.sum(), frame.J.idxmin(), frame.J.min())
    plot_pareto(tables['fast'], '1764 s   /   25 °C   /   2.25 m/s   /   All seven gaps',
                OUT / 'C0004R07_unscreened_front')
    performance([tables[name + '_fine'] for name in ['old', 'new', 'fast']], limits)
    joint_pareto(tables['joint'])


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--surface-only', action='store_true',
                        help='Write only the historical joint Pareto PDF and PNG.')
    compare(surface_only=parser.parse_args().surface_only)
