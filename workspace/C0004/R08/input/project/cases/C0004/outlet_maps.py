"""Unfiltered C0004 overview and numerical maps. All energies are per module."""
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.lines import Line2D
from matplotlib.colors import PowerNorm

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'out/C0004'
INK = '#18344d'
GREEN = '#007568'
RED = '#ae442a'
FIELDS = [
    ('Tmax_C', 'Peak cell temperature (°C)', 'coolwarm'),
    ('spread_K', 'Peak cell spread (K)', 'viridis'),
    ('peak_W', 'Peak fan power (W)', 'PuBu'),
    ('fan_kJ', 'Fan (kJ)', 'BuGn'),
    ('propulsion_kJ', 'Extra propulsion (kJ)', 'YlOrBr'),
    ('total_kJ', 'Combined energy (kJ)', 'PuBu'),
]


def matrix(group, field):
    return group.pivot(index='V_air_m_s', columns='T_air_in_C', values=field).sort_index()


def overview(table, gaps, metric, filename):
    fig = plt.figure(figsize=(15.4, 9.7))
    grid = fig.add_gridspec(3, 3, left=.065, right=.93, bottom=.102, top=.86,
                            height_ratios=[2.15, 1, 1], hspace=.52, wspace=.39)
    energy_name = 'Combined energy' if metric == 'total_kJ' else 'Fan energy'
    fig.text(.065, .953, 'Air-cooled module    /    Two-position outlet', fontsize=19, weight='bold', color=INK)
    fig.text(.065, .918, '1764 s mission    •    All simulated points shown in each slice    •    No thermal screening',
             fontsize=11, color='#47657b')
    fig.legend([Line2D([], [], color=INK), Line2D([], [], color='#742752', ls='--')],
               ['Peak spread (K)', energy_name + ' (kJ)'], loc='upper right', bbox_to_anchor=(.94,.963),
               ncol=2, frameon=False, fontsize=11)
    levels = np.linspace(table.Tmax_C.min(), table.Tmax_C.max(), 100)
    for i, gap in enumerate(gaps):
        ax = fig.add_subplot(grid[0, i])
        group = table.loc[table.s_gap_mm == gap]
        z = matrix(group, 'Tmax_C')
        x = z.columns.to_numpy()
        y = z.index.to_numpy()
        surface = ax.contourf(x, y, z, levels=levels, cmap='coolwarm')
        ax.scatter(*np.meshgrid(x, y), s=9, facecolors='white', edgecolors=INK, linewidths=.4)
        for field, position, heights, style, color, fmt in [
                ('spread_K', 23, [0.9, 1.15, 1.4, 1.65, 1.9], '-', INK, '%.2f'),
                (metric, 36, [1, 1.25, 1.5, 1.75], '--', '#742752', '%.1f')]:
            values = matrix(group, field).to_numpy()
            profile = [np.interp(position, x, row) for row in values]
            contours = np.unique(np.interp(heights, y, profile))
            lines = ax.contour(x, y, values, levels=contours, colors=color, linestyles=style, linewidths=1.2)
            texts = ax.clabel(lines, fmt=fmt, inline=True, manual=[(position, height) for height in heights], fontsize=9)
            for label in texts:
                label.set_bbox(dict(facecolor='white', alpha=.82, edgecolor='none', pad=.8))
        ax.set(xticks=x, yticks=y, xlabel='Inlet temperature (°C)')
        if i == 0:
            ax.set_ylabel('Design velocity (m/s)')
        ax.set_title(f'({chr(65+i)})   Gap {gap:g} mm', loc='left', weight='bold', color=INK)
    bar = fig.colorbar(surface, cax=fig.add_axes([.946, ax.get_position().y0, .011, ax.get_position().height]),
                       ticks=np.arange(40, 66, 5))
    bar.ax.set_title('Peak (°C)', fontsize=10, pad=9)

    center = table.loc[table.s_gap_mm == 4.5]
    slices = [
        (center.loc[center.V_air_m_s == 1.5], 'T_air_in_C', 'Inlet temperature (°C)', '4.5 mm, 1.5 m/s'),
        (center.loc[center.T_air_in_C == 25], 'V_air_m_s', 'Design velocity (m/s)', '4.5 mm, 25 °C'),
        (table.loc[(table.V_air_m_s == 1.5) & (table.T_air_in_C == 25)], 's_gap_mm', 'Gap (mm)', '25 °C, 1.5 m/s')]
    for i, (group, key, title, fixed) in enumerate(slices):
        group = group.sort_values(key)
        x = group[key]
        top = fig.add_subplot(grid[1, i])
        top.set_title(f'({chr(68+i)})   {fixed}', loc='left', weight='bold', color=INK)
        other = top.twinx()
        top.plot(x, group.Tmax_C, 'o-', color=INK, ms=5)
        other.plot(x, group.spread_K, 's--', color=GREEN, ms=4)
        top.set_ylabel('Peak (°C)', color=INK)
        other.set_ylabel('Spread (K)', color=GREEN)
        other.tick_params(axis='y', colors=GREEN)
        top.set_xticks(x)
        top.set_ylim(group.Tmax_C.min() - 0.45 * np.ptp(group.Tmax_C.to_numpy()),
                     group.Tmax_C.max() + 0.1 * np.ptp(group.Tmax_C.to_numpy()))
        other.set_ylim(group.spread_K.min() - 0.1 * np.ptp(group.spread_K.to_numpy()),
                       group.spread_K.max() + 0.5 * np.ptp(group.spread_K.to_numpy()))
        top.set_xlabel(title)
        top.grid(alpha=.2)
        bottom = fig.add_subplot(grid[2, i])
        for field, name, color, marker in [('total_kJ','Combined',INK,'o'), ('propulsion_kJ','Extra propulsion',RED,'D'),
                                           ('fan_kJ','Fan',GREEN,'s')]:
            bottom.plot(x, group[field], marker=marker, ms=4, color=color, label=name)
        bottom.set_xticks(x)
        bottom.set_ylabel('Energy (kJ)')
        bottom.set_xlabel(title)
        bottom.set_ylim(bottom=0)
        bottom.grid(alpha=.2)
        if i == 2:
            mass = bottom.twinx()
            mass.plot(x, group.plate_kg, '^:', color='#7f4692', label='Bottom plate')
            mass.set_ylabel('Plate (kg)', color='#7f4692')
            mass.tick_params(axis='y', colors='#7f4692')
            fig.legend(bottom.lines + mass.lines, [line.get_label() for line in bottom.lines + mass.lines],
                       loc='lower center', bbox_to_anchor=(.5,.011), ncol=4, frameon=False)
    fig.savefig(OUT / (filename + '.png'), dpi=200)
    fig.savefig(OUT / (filename + '.pdf'))
    plt.close(fig)


def atlas(table):
    with PdfPages(OUT / 'C0004R07_maps.pdf') as pdf:
        for gap, group in table.groupby('s_gap_mm'):
            fig, axes = plt.subplots(2, 3, figsize=(15, 8.3))
            fig.subplots_adjust(top=.82, bottom=.11, left=.065, right=.98, hspace=.35, wspace=.24)
            fig.text(.065,.923,f'Cell gap   {gap:g} mm     /     30 operating points', fontsize=20, weight='bold', color=INK)
            fig.text(.065,.874, f'Bottom plate {group.plate_kg.iloc[0]:.4f} kg     •     Pitch coefficient {group.pitch_method.iloc[0]}'
                     '     •     Each metric uses the same colour scale across all seven gaps', color=INK, fontsize=12)
            for i, (ax, (field, title, palette)) in enumerate(zip(axes.flat, FIELDS)):
                z = matrix(group, field)
                norm = PowerNorm(.5 if field.endswith('_kJ') else 1, table[field].min(), table[field].max())
                surface = ax.imshow(z, origin='lower', aspect='auto', cmap=palette, norm=norm)
                for (r, c), value in np.ndenumerate(z.to_numpy()):
                    rgb = surface.to_rgba(value)[:3]
                    color = 'white' if np.dot(rgb, [.299,.587,.114]) < .52 else '#102334'
                    ax.text(c, r, f'{value:.2f}', ha='center', va='center', color=color, fontsize=10)
                ax.set_xticks(range(len(z.columns)), z.columns)
                ax.set_yticks(range(len(z.index)), [f'{v:.2f}' for v in z.index])
                ax.set_title(title, loc='left', weight='bold', color=INK, pad=9)
                if i % 3 == 0:
                    ax.set_ylabel('Design velocity (m/s)')
                if i >= 3:
                    ax.set_xlabel('Inlet temperature (°C)')
            pdf.savefig(fig)
            if gap == 4.5:
                fig.savefig(OUT / 'C0004R07_4p5.png', dpi=175)
            plt.close(fig)


def plot_all():
    OUT.mkdir(parents=True, exist_ok=True)
    table = pd.read_excel(ROOT / 'data/C0004/C0004R07_all.xlsx')
    overview(table, [4, 4.5, 5], 'total_kJ', 'C0004R07_combined')
    overview(table, [3, 5, 7], 'fan_kJ', 'C0004R07_fan')
    atlas(table)


if __name__ == '__main__':
    plot_all()
