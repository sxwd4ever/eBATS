"""Original C0008/C0009 figure styles, shared by notebook and CLI."""
import os
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.patches import Patch

def stage_c0008(baseline_c_end, baseline_h_end, cfd_c_end, cfd_h_end, delta_baseline_selected_c_end, delta_baseline_selected_h_end, delta_c_end, delta_error_high, delta_error_low, delta_h_end, figure_path, figure_path_pdf, font_size, marker_size, selected_c_end, selected_h_end, stage_labels, x, note):
    # ------------------------------------------------------------
    # plot settings
    # ------------------------------------------------------------
    plt.rcdefaults()

    plt.rcParams.update({
        'font.family': 'Times New Roman',
        'mathtext.fontset': 'stix',
        'font.size': font_size,
        'axes.labelsize': font_size,
        'axes.titlesize': font_size,
        'xtick.labelsize': font_size - 1,
        'ytick.labelsize': font_size,
        'axes.linewidth': 0.9,
        'xtick.direction': 'in',
        'ytick.direction': 'in',
        'xtick.major.width': 0.8,
        'ytick.major.width': 0.8,
        'xtick.major.size': 4,
        'ytick.major.size': 4,
        'axes.unicode_minus': False
    })

    left_axis_color = '#2166AC'
    right_axis_color = '#B2182B'

    # ------------------------------------------------------------
    # figure
    # ------------------------------------------------------------
    fig, ax = plt.subplots(figsize=(12.5, 6.2))
    fig.subplots_adjust(left=0.08, right=0.92, bottom=0.18, top=0.95)

    # ------------------------------------------------------------
    # bar positions
    # ------------------------------------------------------------
    group_offset = 0.27
    bar_w = 0.18

    x_baseline = x - group_offset
    x_selected = x
    x_cfd = x + group_offset

    # ------------------------------------------------------------
    # colors
    # ------------------------------------------------------------
    baseline_h_color = '#F28E2B'
    baseline_c_color = '#F6C28B'

    selected_h_color = '#1565C0'
    selected_c_color = '#64B5F6'

    cfd_h_color = '#666666'
    cfd_c_color = '#B0B0B0'

    error_band_color = '#D8CCCC'
    error_boundary_color = '#C76D6D'
    improvement_color = '#971B1B'

    # ------------------------------------------------------------
    # Baseline temperature bars
    # ------------------------------------------------------------
    bars_baseline_h = ax.bar(x_baseline, baseline_h_end, width=bar_w, color=baseline_h_color, edgecolor=baseline_h_color, alpha=0.95, label='Baseline-H', zorder=3)
    bars_baseline_c = ax.bar(x_baseline, baseline_c_end, width=bar_w, color=baseline_c_color, edgecolor=baseline_c_color, alpha=0.95, label='Baseline-C', zorder=4)

    # ------------------------------------------------------------
    # Selected temperature bars
    # ------------------------------------------------------------
    bars_selected_h = ax.bar(x_selected, selected_h_end, width=bar_w, color=selected_h_color, edgecolor=selected_h_color, alpha=0.95, label='Optimal-H', zorder=3)
    bars_selected_c = ax.bar(x_selected, selected_c_end, width=bar_w, color=selected_c_color, edgecolor=selected_c_color, alpha=0.95, label='Optimal-C', zorder=4)

    # ------------------------------------------------------------
    # CFD temperature bars
    # ------------------------------------------------------------
    bars_cfd_h = ax.bar(x_cfd, cfd_h_end, width=bar_w, color=cfd_h_color, edgecolor=cfd_h_color, alpha=0.90, label='CFD-H', zorder=3)
    bars_cfd_c = ax.bar(x_cfd, cfd_c_end, width=bar_w, color=cfd_c_color, edgecolor=cfd_c_color, alpha=0.90, label='CFD-C', zorder=4)

    # ------------------------------------------------------------
    # left axis: temperature
    # ------------------------------------------------------------
    ax.set_xlim(-0.62, len(stage_labels) - 0.38)
    ax.set_xticks(x)
    ax.set_xticklabels(stage_labels)
    ax.set_xlabel('Mission stage')

    ax.set_ylabel(r'Stage-end Temperature ($^\circ$C)', color=left_axis_color)
    ax.tick_params(axis='y', colors=left_axis_color)

    ax.spines['left'].set_color(left_axis_color)
    ax.spines['left'].set_linewidth(1.2)

    temperature_all = np.concatenate([baseline_h_end, baseline_c_end, selected_h_end, selected_c_end, cfd_h_end, cfd_c_end])
    y_min = np.floor(np.nanmin(temperature_all) - 1.0)

    ax.set_ylim(y_min, 58.0)
    ax.set_yticks(np.arange(25.0, 58.1, 5.0))
    ax.grid(axis='y', alpha=0.28, zorder=0)

    # ------------------------------------------------------------
    # right axis: temperature difference
    # ------------------------------------------------------------
    ax_r = ax.twinx()

    # ------------------------------------------------------------
    # 1D-CFD error band
    # ------------------------------------------------------------
    ax_r.fill_between(x, delta_error_low, delta_error_high, color=error_band_color, alpha=0.16, linewidth=0.0, zorder=4)

    # ------------------------------------------------------------
    # upper/lower error boundaries
    # line width reduced
    # ------------------------------------------------------------
    line_error_h, = ax_r.plot(
        x, 
        delta_h_end, 
        color=error_boundary_color, 
        linestyle='--', 
        linewidth=0.9, 
        marker='^', 
        markersize=4.8, 
        markerfacecolor=error_boundary_color, 
        markeredgecolor=error_boundary_color, 
        label=r'OPT-H v.s. CFD-H',
        zorder=5)

    line_error_c, = ax_r.plot(
        x, 
        delta_c_end, 
        color=error_boundary_color, 
        linestyle='--', 
        linewidth=0.9, 
        marker='v', 
        markersize=4.8, 
        markerfacecolor='white', 
        markeredgecolor=error_boundary_color, 
        markeredgewidth=1.0, 
        label=r'OPT-C v.s. CFD-C',
        zorder=5)

    # ------------------------------------------------------------
    # Baseline - Optimal Tmax reduction
    # line width reduced
    # ------------------------------------------------------------
    line_improvement, = ax_r.plot(
        x, delta_baseline_selected_h_end, 
        color=improvement_color, 
        linestyle='-', 
        linewidth=1.6, 
        marker='^', 
        markersize=marker_size, 
        markerfacecolor='white', 
        markeredgecolor=improvement_color, 
        markeredgewidth=1.0, 
        label=r'BASE-H − OPT-H', 
        zorder=7)

    line_improvement_c, = ax_r.plot(
        x, 
        delta_baseline_selected_c_end, 
        color=improvement_color, 
        linestyle='-', 
        linewidth=1.6, 
        marker='v', 
        markersize=marker_size, 
        markerfacecolor='white', 
        markeredgecolor=improvement_color, 
        markeredgewidth=1.0, 
        label=r'BASE-C − OPT-C', 
        zorder=7)

    # ------------------------------------------------------------
    # zero line
    # ------------------------------------------------------------
    ax_r.axhline(0.0, color='0.45', linestyle='--', linewidth=0.9, zorder=1)

    # ------------------------------------------------------------
    # right axis style
    # ------------------------------------------------------------
    ax_r.set_ylabel(r'Temperature Difference ($^\circ$C)', color=right_axis_color)
    ax_r.tick_params(axis='y', colors=right_axis_color)
    ax_r.spines['right'].set_color(right_axis_color)
    ax_r.spines['right'].set_linewidth(1.2)

    ax_r.set_ylim(-3, 8.0)
    ax_r.set_yticks(np.arange(-3, 8.1, 1.0))

    # ------------------------------------------------------------
    # temperature legend
    # ------------------------------------------------------------
    temperature_handles = [bars_baseline_h[0], bars_baseline_c[0], bars_selected_h[0], bars_selected_c[0], bars_cfd_h[0], bars_cfd_c[0]]
    temperature_labels = ['BASE-H', 'BASE-C', 'OPT-H', 'OPT-C', 'CFD-H', 'CFD-C']

    legend_temp = ax.legend(
        temperature_handles,
        temperature_labels,
        title=r'$\leftarrow$ Temperature',
        loc='upper left',
        bbox_to_anchor=(0.01, 1.0),
        ncol=3,
        fontsize=font_size - 1,
        title_fontsize=font_size,
        frameon=True,
        fancybox=True,
        framealpha=1.0,
        facecolor='white',
        edgecolor='0.80',
        columnspacing=1.10,
        handlelength=1.7,
        handletextpad=0.55,
        labelspacing=0.40,
        borderpad=0.55
    )

    legend_temp.get_title().set_color(left_axis_color)
    legend_temp.set_zorder(20)
    ax.add_artist(legend_temp)

    # ------------------------------------------------------------
    # temperature-difference legend
    # ------------------------------------------------------------
    # error_band_handle = Patch(facecolor=error_band_color, edgecolor=error_boundary_color, alpha=0.35)

    CFD_1D_dT_handle, CFD_1D_dT_label = ax_r.get_legend_handles_labels()

    legend_delta = ax_r.legend(
        [CFD_1D_dT_handle[2], CFD_1D_dT_handle[3], CFD_1D_dT_handle[0], CFD_1D_dT_handle[1]],
        [CFD_1D_dT_label[2], CFD_1D_dT_label[3], CFD_1D_dT_label[0], CFD_1D_dT_label[1]],
        title=r'Temperature Difference $\Delta T$ $\rightarrow$',
        loc='upper right',
        bbox_to_anchor=(0.99, 1.0),
        ncol=2,
        fontsize=font_size - 1,
        title_fontsize=font_size,
        frameon=True,
        fancybox=True,
        framealpha=1.0,
        facecolor='white',
        edgecolor='0.80',
        handlelength=2.2,
        handletextpad=0.55,
        labelspacing=0.45,
        borderpad=0.55
    )

    legend_delta.get_title().set_color(right_axis_color)
    legend_delta.set_zorder(20)

    # ------------------------------------------------------------
    # save
    # ------------------------------------------------------------
    plt.gcf().suptitle(note, fontsize=10)
    plt.savefig(figure_path, dpi=600, bbox_inches='tight')
    plt.savefig(figure_path_pdf, dpi=600, bbox_inches='tight')

    plt.show()

    # ------------------------------------------------------------
    # print values
    # ------------------------------------------------------------
    print()
    print('===== Baseline =====')
    print('Baseline-H:', np.round(baseline_h_end, 3))
    print('Baseline-C:', np.round(baseline_c_end, 3))

    print()
    print('===== Optimal 1D =====')
    print('Optimal-H:', np.round(selected_h_end, 3))
    print('Optimal-C:', np.round(selected_c_end, 3))

    print()
    print('===== CFD =====')
    print('CFD-H:', np.round(cfd_h_end, 3))
    print('CFD-C:', np.round(cfd_c_end, 3))

    print()
    print('===== 1D - CFD diagnostic difference =====')
    print('1D-CFD Delta-H:', np.round(delta_h_end, 3))
    print('1D-CFD Delta-C:', np.round(delta_c_end, 3))

    print()
    print('===== Baseline - Selected Tmax reduction =====')
    print('Baseline-Selected Delta-H:', np.round(delta_baseline_selected_h_end, 3))

    print()
    print(f'Saved figure: {figure_path}')
    print(f'Saved figure: {figure_path_pdf}')

def stage_c0009(baseline_c_end, baseline_h_end, cfd_c_end, cfd_h_end, delta_baseline_selected_c_end, delta_baseline_selected_h_end, delta_c_end, delta_error_high, delta_error_low, delta_h_end, figure_path, figure_path_pdf, font_size, marker_size, selected_c_end, selected_h_end, stage_labels, status, x, note):
    # ------------------------------------------------------------
    # plot settings
    # ------------------------------------------------------------
    plt.rcdefaults()

    plt.rcParams.update({
        'font.family': 'Times New Roman',
        'mathtext.fontset': 'stix',
        'font.size': font_size,
        'axes.labelsize': font_size,
        'axes.titlesize': font_size,
        'xtick.labelsize': font_size - 1,
        'ytick.labelsize': font_size,
        'axes.linewidth': 0.9,
        'xtick.direction': 'in',
        'ytick.direction': 'in',
        'xtick.major.width': 0.8,
        'ytick.major.width': 0.8,
        'xtick.major.size': 4,
        'ytick.major.size': 4,
        'axes.unicode_minus': False
    })

    left_axis_color = '#2166AC'
    right_axis_color = '#B2182B'

    # ------------------------------------------------------------
    # figure
    # ------------------------------------------------------------
    fig, ax = plt.subplots(figsize=(12.5, 6.2))
    fig.subplots_adjust(left=0.08, right=0.92, bottom=0.18, top=0.95)

    # ------------------------------------------------------------
    # bar positions
    # ------------------------------------------------------------
    group_offset = 0.27
    bar_w = 0.18

    x_baseline = x - group_offset
    x_selected = x
    x_cfd = x + group_offset

    # ------------------------------------------------------------
    # colors
    # ------------------------------------------------------------
    baseline_h_color = '#F28E2B'
    baseline_c_color = '#F6C28B'

    selected_h_color = '#1565C0'
    selected_c_color = '#64B5F6'

    cfd_h_color = '#666666'
    cfd_c_color = '#B0B0B0'

    error_band_color = '#D8CCCC'
    error_boundary_color = '#C76D6D'
    improvement_color = '#971B1B'

    # ------------------------------------------------------------
    # Baseline temperature bars
    # ------------------------------------------------------------
    bars_baseline_h = ax.bar(x_baseline, baseline_h_end, width=bar_w, color=baseline_h_color, edgecolor=baseline_h_color, alpha=0.95, label='Baseline-H', zorder=3)
    bars_baseline_c = ax.bar(x_baseline, baseline_c_end, width=bar_w, color=baseline_c_color, edgecolor=baseline_c_color, alpha=0.95, label='Baseline-C', zorder=4)

    # ------------------------------------------------------------
    # Selected temperature bars
    # ------------------------------------------------------------
    bars_selected_h = ax.bar(x_selected, selected_h_end, width=bar_w, color=selected_h_color, edgecolor=selected_h_color, alpha=0.95, label='Selected-H', zorder=3)
    bars_selected_c = ax.bar(x_selected, selected_c_end, width=bar_w, color=selected_c_color, edgecolor=selected_c_color, alpha=0.95, label='Selected-C', zorder=4)

    # ------------------------------------------------------------
    # CFD temperature bars
    # ------------------------------------------------------------
    bars_cfd_h = ax.bar(x_cfd, cfd_h_end, width=bar_w, color=cfd_h_color, edgecolor=cfd_h_color, alpha=0.90, label='CFD-H', zorder=3)
    bars_cfd_c = ax.bar(x_cfd, cfd_c_end, width=bar_w, color=cfd_c_color, edgecolor=cfd_c_color, alpha=0.90, label='CFD-C', zorder=4)

    # ------------------------------------------------------------
    # left axis: temperature
    # ------------------------------------------------------------
    ax.set_xlim(-0.62, len(stage_labels) - 0.38)
    ax.set_xticks(x)
    ax.set_xticklabels(stage_labels)
    ax.set_xlabel('Mission stage')

    ax.set_ylabel(r'Stage-end Temperature ($^\circ$C)', color=left_axis_color)
    ax.tick_params(axis='y', colors=left_axis_color)

    ax.spines['left'].set_color(left_axis_color)
    ax.spines['left'].set_linewidth(1.2)

    # LC-PARK temperature range
    ax.set_ylim(24.0, 50.0)
    ax.set_yticks(np.arange(25.0, 50.1, 5.0))

    ax.grid(axis='y', alpha=0.28, zorder=0)

    # ------------------------------------------------------------
    # right axis: temperature difference
    # ------------------------------------------------------------
    ax_r = ax.twinx()

    # ------------------------------------------------------------
    # Selected 1D minus CFD difference band
    # ------------------------------------------------------------
    ax_r.fill_between(x, delta_error_low, delta_error_high, color=error_band_color, alpha=0.16, linewidth=0.0, zorder=4)

    # ------------------------------------------------------------
    # error-band boundaries
    # ------------------------------------------------------------
    line_error_h, = ax_r.plot(
        x, 
        delta_h_end, 
        color=error_boundary_color, 
        linestyle='--', 
        linewidth=0.9, 
        marker='^', 
        markersize=4.8, 
        markerfacecolor=error_boundary_color, 
        markeredgewidth=1.0,
        label=r'OPT-H − CFD-H',
        zorder=5)

    line_error_c, = ax_r.plot(
        x, 
        delta_c_end, 
        color=error_boundary_color, 
        linestyle='--', 
        linewidth=0.9, 
        marker='v', 
        markersize=4.8, 
        markerfacecolor='white', 
        markeredgecolor=error_boundary_color, 
        markeredgewidth=1.0, 
        label=r'OPT-C − CFD-C', 
        zorder=5)

    # ------------------------------------------------------------
    # Baseline - Selected Tmax reduction
    # ------------------------------------------------------------
    line_improvement_h, = ax_r.plot(
        x, 
        delta_baseline_selected_h_end, 
        color=improvement_color, 
        linestyle='-', 
        linewidth=1.6, 
        marker='^', 
        markersize=marker_size+2, 
        markerfacecolor='white', 
        markeredgecolor=improvement_color, 
        markeredgewidth=1.3, 
        label=r'BASE-H − OPT-H', zorder=7)

    line_improvement_c, = ax_r.plot(
        x, 
        delta_baseline_selected_c_end, 
        color=improvement_color, 
        linestyle='-', 
        linewidth=1.6, 
        marker='v', 
        markersize=marker_size+2, 
        markerfacecolor='white', 
        markeredgecolor=improvement_color, 
        markeredgewidth=1.3, 
        label=r'BASE-C − OPT-C', zorder=7)

    # ------------------------------------------------------------
    # zero line
    # ------------------------------------------------------------
    ax_r.axhline(0.0, color='0.45', linestyle='--', linewidth=0.9, zorder=1)

    # ------------------------------------------------------------
    # right axis style
    # ------------------------------------------------------------
    ax_r.set_ylabel(r'Temperature Difference ($^\circ$C)', color=right_axis_color)
    ax_r.tick_params(axis='y', colors=right_axis_color)

    ax_r.spines['right'].set_color(right_axis_color)
    ax_r.spines['right'].set_linewidth(1.2)

    differences = np.r_[delta_h_end, delta_c_end, delta_baseline_selected_h_end, delta_baseline_selected_c_end]
    lower = min(-3, np.floor(differences.min() - 0.15))
    upper = max(7, np.ceil(differences.max() + 0.15))
    ax_r.set_ylim(lower, upper)
    ax_r.set_yticks(np.arange(lower, upper + 1))

    # ------------------------------------------------------------
    # temperature legend
    # ------------------------------------------------------------
    temperature_handles = [bars_baseline_h[0], bars_baseline_c[0], bars_selected_h[0], bars_selected_c[0], bars_cfd_h[0], bars_cfd_c[0]]
    temperature_labels = ['BASE-H', 'BASE-C', 'OPT-H', 'OPT-C', 'CFD-H', 'CFD-C']

    legend_temp = ax.legend(
        temperature_handles,
        temperature_labels,
        title=r'$\leftarrow$ Temperature',
        loc='upper left',
        bbox_to_anchor=(0.01, 0.99),
        ncol=3,
        fontsize=font_size - 1,
        title_fontsize=font_size,
        frameon=True,
        fancybox=True,
        framealpha=1.0,
        facecolor='white',
        edgecolor='0.80',
        columnspacing=1.10,
        handlelength=1.7,
        handletextpad=0.55,
        labelspacing=0.40,
        borderpad=0.55
    )

    legend_temp.get_title().set_color(left_axis_color)
    legend_temp.set_zorder(20)
    ax.add_artist(legend_temp)

    # ------------------------------------------------------------
    # temperature-difference legend
    # ------------------------------------------------------------
    dT_opt_base_handle, dT_opt_base_label = ax_r.get_legend_handles_labels()

    legend_delta = ax_r.legend(
        [dT_opt_base_handle[2], dT_opt_base_handle[3], dT_opt_base_handle[0], dT_opt_base_handle[1]],
        [dT_opt_base_label[2], dT_opt_base_label[3], dT_opt_base_label[0], dT_opt_base_label[1]],
        title=r'Temperature Difference $\Delta T$ $\rightarrow$',
        loc='upper right',
        bbox_to_anchor=(0.99, 0.99),
        ncol=2,
        fontsize=font_size - 1,
        title_fontsize=font_size,
        frameon=True,
        fancybox=True,
        framealpha=1.0,
        facecolor='white',
        edgecolor='0.80',
        handlelength=2.2,
        handletextpad=0.55,
        labelspacing=0.45,
        borderpad=0.55
    )

    legend_delta.get_title().set_color(right_axis_color)
    legend_delta.set_zorder(20)

    # ------------------------------------------------------------
    # save
    # ------------------------------------------------------------
    if not status.aligned:
        plt.gcf().suptitle(note, fontsize=10)
    plt.gcf().suptitle(note, fontsize=10)
    plt.savefig(figure_path, dpi=600, bbox_inches='tight')
    plt.savefig(figure_path_pdf, dpi=600, bbox_inches='tight')

    plt.show()

    # ------------------------------------------------------------
    # print values
    # ------------------------------------------------------------
    print()
    print('===== Baseline =====')
    print('Baseline-H:', np.round(baseline_h_end, 3))
    print('Baseline-C:', np.round(baseline_c_end, 3))

    print()
    print('===== Selected 1D =====')
    print('Selected-H:', np.round(selected_h_end, 3))
    print('Selected-C:', np.round(selected_c_end, 3))

    print()
    print('===== CFD cells 3 and 79 =====')
    print('CFD-H:', np.round(cfd_h_end, 3))
    print('CFD-C:', np.round(cfd_c_end, 3))

    print()
    print('===== Selected 1D - CFD cells 3 and 79 =====')
    print('1D-CFD Delta-H:', np.round(delta_h_end, 3))
    print('1D-CFD Delta-C:', np.round(delta_c_end, 3))

    print()
    print('===== Baseline - Selected Tmax reduction =====')
    print('Baseline-Selected Delta-H:', np.round(delta_baseline_selected_h_end, 3))
    print('Baseline-Selected Delta-C:', np.round(delta_baseline_selected_c_end, 3))

    print()
    print(f'Saved figure: {figure_path}')
    print(f'Saved figure: {figure_path_pdf}')

def temperature_history(OUTPUT_DIR, RESULT_FIGURE_NAME, results, cfd_temperature_data, mission_stage_boundaries, mission_stage_names, curve_labels, note, spread_curves=None):
    # plot and save the 1D and CFD maximum/minimum battery-temperature curves in the same style as C0016
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle
    from matplotlib.transforms import blended_transform_factory

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    figure_path = os.path.join(OUTPUT_DIR, RESULT_FIGURE_NAME)
    figure_path_pdf = os.path.splitext(figure_path)[0] + '.pdf'

    font_size = 12
    stage_boundaries = mission_stage_boundaries
    stage_names = mission_stage_names
    stages_bgcolors = ['#E45756', '#F58518', '#87c1eb', '#FFFFFF', '#CBCBDD', '#87c1eb', '#E45756', '#F58518']

    plt.rcdefaults()
    plt.rcParams.update({'font.family': 'Times New Roman', 'mathtext.fontset': 'stix', 'font.size': font_size, 'axes.labelsize': font_size, 'axes.titlesize': font_size, 'xtick.labelsize': font_size, 'ytick.labelsize': font_size, 'axes.linewidth': 0.9, 'xtick.direction': 'in', 'ytick.direction': 'in', 'xtick.major.width': 0.8, 'ytick.major.width': 0.8, 'xtick.major.size': 4, 'ytick.major.size': 4, 'axes.unicode_minus': False})

    fig, ax1 = plt.subplots(figsize=(10, 6))
    ax1.set_xlim(-20, 2000)
    all_temp_min = min(np.min(results['Tmin_C']), np.min(cfd_temperature_data['CFD_min']['temperature_C']), np.min(cfd_temperature_data['CFD_max']['temperature_C']))
    all_temp_max = max(np.max(results['Tmax_C']), np.max(cfd_temperature_data['CFD_min']['temperature_C']), np.max(cfd_temperature_data['CFD_max']['temperature_C']))
    y_min = min(22.0, np.floor(all_temp_min) - 1.0)
    y_max = max(50.0, np.ceil(all_temp_max) + 1.0)
    ax1.set_ylim(y_min, y_max)

    alpha_band = 0.18
    for i in range(len(stage_boundaries)):
        t_start = 0.0 if i == 0 else stage_boundaries[i - 1]
        t_end = stage_boundaries[i]
        ax1.axvspan(t_start, t_end, color=stages_bgcolors[i], alpha=alpha_band, zorder=0)

    for boundary in stage_boundaries[1:-1]:
        ax1.axvline(boundary, color='0.65', linewidth=0.7, linestyle='--', alpha=0.7, zorder=1)

    trans = blended_transform_factory(ax1.transData, ax1.transAxes)
    bar_bottom = 0.01
    bar_height = 0.055

    for i, name in enumerate(stage_names):
        t_start = 0.0 if i == 0 else stage_boundaries[i - 1]
        t_end = stage_boundaries[i]
        t_mid = 0.5 * (t_start + t_end)
        duration = t_end - t_start
        offset = 5.0 if i == 0 else 0.0
        rect = Rectangle((t_start, bar_bottom), duration, bar_height, transform=trans, facecolor=stages_bgcolors[i], edgecolor='0.45', linewidth=0.6, linestyle='--', clip_on=False, zorder=10, alpha=1.0)
        ax1.add_patch(rect)
        ax1.text(t_mid - offset, bar_bottom + 0.5 * bar_height, name.split(':')[0], transform=trans, ha='center', va='center', rotation=0, fontsize=font_size - 2, fontweight='bold', color='black', clip_on=False, zorder=11)

    left_style = {
        '1D_MIN': dict(label=curve_labels['one_d_low'], color='#0066CC', ls='-', marker='v'),
        '1D_MAX': dict(label=curve_labels['one_d_high'], color='#0066CC', ls='-', marker='^'),
        'CFD_MIN': dict(label=curve_labels['cfd_low'], color='#707070', ls='-', marker='v', markerfacecolor='white'),
        'CFD_MAX': dict(label=curve_labels['cfd_high'], color='#707070', ls='-', marker='^', markerfacecolor='white')
    }
    left_color = '#2166AC'
    mark_number = 10
    mark_spacing_1d = max(1, len(results['time_s']) // mark_number)
    mark_spacing_cfd_max = max(1, len(cfd_temperature_data['CFD_max']) // mark_number)
    mark_spacing_cfd_min = max(1, len(cfd_temperature_data['CFD_min']) // mark_number)

    ax1.plot(results['time_s'], results['Tmax_C'], markevery=mark_spacing_1d, **left_style['1D_MAX'])
    ax1.plot(results['time_s'], results['Tmin_C'], markevery=mark_spacing_1d, **left_style['1D_MIN'])
    ax1.plot(cfd_temperature_data['CFD_max']['time_s'], cfd_temperature_data['CFD_max']['temperature_C'], markevery=mark_spacing_cfd_max, **left_style['CFD_MAX'])
    ax1.plot(cfd_temperature_data['CFD_min']['time_s'], cfd_temperature_data['CFD_min']['temperature_C'], markevery=mark_spacing_cfd_min, **left_style['CFD_MIN'])

    ax1.set_xlabel('Time (s)', fontsize=font_size + 2)
    ax1.set_ylabel(r'Temperature ($^\circ\mathrm{C}$)', color=left_color, fontsize=font_size + 2)
    ax1.tick_params(axis='y', colors=left_color)
    ax1.spines['left'].set_color(left_color)
    ax1.spines['left'].set_linewidth(1.3)
    ax1.set_title(note, fontsize=font_size)

    handles_left, labels_left = ax1.get_legend_handles_labels()
    handle_order = [0, 1, 2, 3]
    handles_left = [handles_left[i] for i in handle_order]
    labels_left = [labels_left[i] for i in handle_order]

    leg1 = ax1.legend(handles_left, labels_left, loc='upper left', bbox_to_anchor=(0.01, 0.99), ncol=2, fontsize=font_size, alignment='left')
    leg1.set_title(r'Temperature', prop={'size': font_size + 2})
    leg1.get_title().set_color(left_color)

    if spread_curves is not None:
        spread_time, one_d_spread, cfd_spread = spread_curves
        ax2 = ax1.twinx()
        spread_color = '#B2182B'
        spacing = max(1, len(spread_time) // mark_number)
        ax2.plot(spread_time, one_d_spread, color=spread_color, marker='^',
                 markevery=spacing, markerfacecolor='white', label=r'1D $\Delta\bar{T}$')
        ax2.plot(spread_time, cfd_spread, color=spread_color, linestyle='--', marker='v',
                 markevery=spacing, markerfacecolor='white', label=r'CFD estimated $\Delta\bar{T}$')
        ax2.set_ylabel(r'Inter-cell spread $\Delta\bar{T}$ (K)', color=spread_color, fontsize=font_size + 2)
        ax2.tick_params(axis='y', colors=spread_color)
        ax2.spines['right'].set_color(spread_color)
        ax2.set_ylim(0, max(1., np.ceil(max(np.max(one_d_spread), np.max(cfd_spread))+.1)))
        ax2.legend(loc='upper right', bbox_to_anchor=(.99,.99), fontsize=font_size-2)
    ax1.grid()
    plt.tight_layout()
    plt.savefig(figure_path, dpi=600, bbox_inches='tight')
    plt.savefig(figure_path_pdf, dpi=600, bbox_inches='tight')
    plt.show()

    print(f'Saved temperature-curve figure: {figure_path}')
    print(f'Saved temperature-curve figure: {figure_path_pdf}')
