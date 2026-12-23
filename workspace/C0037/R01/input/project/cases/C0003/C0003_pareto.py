"""Pareto analysis of C0003 coldplate scans, without running thermal models.

Run after the original scan notebook. Each stage/inlet-temperature group is
analysed independently. The default thermal limits are 45 degC and 5 K.
"""
from argparse import ArgumentParser
from pathlib import Path
import hashlib
import json

import numpy as np
import pandas as pd
import sys

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))
from lib.config_io import load_case

ROOT = Path(__file__).resolve().parents[2]
PREFIX = 'C0003R05_PARK25_LC_1D_SCAN'
OBJECTIVES = ['mtotal', 'E_pump_cumulative']
THERMAL_METRICS = ['Tmax_mission_C', 'DeltaT_mission_max_C']
DESIGN_COLUMNS = ['T_water_in_C', 'm_dot_total_kg_s', 'num_parallel_channels',
                  'W_channel_mm', 'H_channel_mm', 'L_channel_mm']


def nondominated_mask(F):
    """Minimisation dominance; equal points are both retained.

    A tiny, scale-aware tolerance avoids treating numerical noise as improvement.
    This is a finite-sample front, not a proof of continuous global optimality.
    """
    F = np.asarray(F, dtype=float)
    if F.ndim != 2 or not np.isfinite(F).all():
        raise ValueError('Objectives must be a finite two-dimensional array.')
    if not len(F):
        return np.zeros(0, dtype=bool)

    tol = 1e-10 * np.maximum(1.0, np.max(np.abs(F), axis=0))
    keep = np.ones(len(F), dtype=bool)
    for i in range(len(F)):
        no_worse = np.all(F <= F[i] + tol, axis=1)
        strictly_better = np.any(F < F[i] - tol, axis=1)
        keep[i] = not np.any(no_worse & strictly_better)
    return keep


def analyse_group(table, T_lim=None, dT_lim=None):
    """Thermal feasibility followed by two- and four-objective sample fronts."""
    limits = load_case(ROOT, 'cases/C0003/case.json').objects.evaluation
    T_lim = limits.maximum_temperature_C if T_lim is None else T_lim
    dT_lim = limits.maximum_spread_K if dT_lim is None else dT_lim
    table = table.copy().reset_index(drop=True)
    table['geometry_id'] = [f'G{w:g}x{h:g}x{l:g}' for w, h, l in
                            zip(table.W_channel_mm, table.H_channel_mm, table.L_channel_mm)]
    needed = DESIGN_COLUMNS + OBJECTIVES + THERMAL_METRICS
    if not set(needed).issubset(table.columns):
        raise ValueError('Missing columns: ' + str(sorted(set(needed) - set(table.columns))))
    values = table[needed].to_numpy(dtype=float)
    if not np.isfinite(values).all():
        raise ValueError('Missing or nonfinite design/performance data.')
    if 'stage' in table and table.stage.nunique() > 1:
        raise ValueError('Different scan stages cannot share a Pareto group.')
    if len(table.T_water_in_C.unique()) > 1:
        raise ValueError('Different inlet-temperature boundaries cannot share a Pareto group.')
    if (table[OBJECTIVES].to_numpy() < 0).any():
        raise ValueError('Mass and pump energy must be nonnegative.')

    # Temperature is a boundary condition; it is never an optimization objective.
    table['temperature_margin_K'] = T_lim - table.Tmax_mission_C
    table['spread_margin_K'] = dT_lim - table.DeltaT_mission_max_C
    table['feasible'] = (table.temperature_margin_K >= -1e-9) & (table.spread_margin_K >= -1e-9)
    table['pareto_mass_energy'] = False
    table['pareto_four_metrics'] = False
    table['representative'] = ''
    feasible_indices = table.index[table.feasible]
    if not len(feasible_indices):
        return table

    # Main view: wet coldplate mass vs coldplate-side pump energy.
    F = table.loc[feasible_indices, OBJECTIVES].to_numpy()
    front_indices = feasible_indices[nondominated_mask(F)]
    table.loc[front_indices, 'pareto_mass_energy'] = True

    # Supplementary view retains further thermal-performance tradeoffs.
    F_thermal = table.loc[feasible_indices, OBJECTIVES + THERMAL_METRICS].to_numpy()
    table.loc[feasible_indices[nondominated_mask(F_thermal)], 'pareto_four_metrics'] = True

    # Named examples, not a compulsory or uniquely defined final design.
    front = table.loc[front_indices]
    F = front[OBJECTIVES].to_numpy()
    span = np.ptp(F, axis=0)
    span[span == 0] = 1.0
    Z = (F - F.min(axis=0)) / span
    balanced = front.index[np.argmin(np.max(Z, axis=1))]
    selections = [('lowest_mass', front.mtotal.idxmin()),
                  ('lowest_pump_energy', front.E_pump_cumulative.idxmin()),
                  ('mass_energy_minimax', balanced)]
    # Four-metric compromise includes temperature/spread directly, not just limits.
    F4 = table.loc[feasible_indices, OBJECTIVES + THERMAL_METRICS].to_numpy()
    span4 = np.ptp(F4, axis=0)
    span4[span4 == 0] = 1.0
    Z4 = (F4 - F4.min(axis=0)) / span4
    scores4 = np.max(Z4, axis=1)
    scores4[~table.loc[feasible_indices, 'pareto_four_metrics'].to_numpy()] = np.inf
    balanced4 = feasible_indices[np.argmin(scores4)]
    selections += [('lowest_Tmax', table.loc[feasible_indices].Tmax_mission_C.idxmin()),
                   ('lowest_spread', table.loc[feasible_indices].DeltaT_mission_max_C.idxmin()),
                   ('four_metric_minimax', balanced4)]
    # The existing paper/C0009 design is a comparison reference, not a new selection.
    reference_mask = (np.isclose(table.T_water_in_C, 25)
                      & np.isclose(table.m_dot_total_kg_s, .045)
                      & (table.num_parallel_channels == 32)
                      & np.isclose(table.W_channel_mm, 10)
                      & np.isclose(table.H_channel_mm, 3)
                      & np.isclose(table.L_channel_mm, 380))
    for i in table.index[reference_mask]:
        selections.append(('paper_reference', i))

    for label, i in selections:
        previous = table.loc[i, 'representative']
        table.loc[i, 'representative'] = (previous + ';' if previous else '') + label
    return table


def load_scan(path):
    tables = []
    for stage, sheet in [('SCAN1', 'Parameter scan'), ('SCAN2', 'Geometry scan_stage2')]:
        table = pd.read_excel(path, sheet_name=sheet)
        table['stage'] = stage
        tables.append(table)
    return pd.concat(tables, ignore_index=True)


def plot_fronts(table, output):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.colors import Normalize

    groups = list(table.groupby(['stage', 'T_water_in_C'], sort=True))
    rows = (len(groups) + 3) // 3
    fig, axes = plt.subplots(rows, 3, figsize=(13, 4 * rows),
                             constrained_layout=True, squeeze=False)
    norm = Normalize(table.DeltaT_mission_max_C.min(), table.DeltaT_mission_max_C.max())
    color_plot = None
    for ax, ((stage, T_in), group) in zip(axes.flat, groups):
        feasible = group[group.feasible]
        excluded = group[~group.feasible]
        front = group[group.pareto_mass_energy]
        ax.scatter(excluded.mtotal, excluded.E_pump_cumulative, marker='x',
                   color='0.7', s=22, label='Thermally infeasible')
        color_plot = ax.scatter(feasible.mtotal, feasible.E_pump_cumulative,
                                c=feasible.DeltaT_mission_max_C, norm=norm,
                                cmap='viridis', s=24, label='Feasible samples')
        ax.scatter(front.mtotal, front.E_pump_cumulative, marker='o', facecolors='none',
                   edgecolors='crimson', linewidths=1.2, s=95, label='Sample Pareto front')
        if not len(feasible):
            ax.text(.5, .5, 'No thermally feasible samples', transform=ax.transAxes,
                    ha='center', va='center', fontsize=9)
        title = f'{stage}: inlet / initial {T_in:g} degC'
        if stage == 'SCAN2':
            title += f'\n{group.m_dot_total_kg_s.iloc[0]:g} kg/s, {group.num_parallel_channels.iloc[0]} channels'
        ax.set_title(title)
        ax.set_xlabel('Wet coldplate mass (kg)')
        ax.set_ylabel('Coldplate pump energy (J)')
        if stage == 'SCAN2':
            selected = group[group.representative != '']
            for j, (_, point) in enumerate(selected.iterrows()):
                ax.annotate(point.geometry_id,
                            (point.mtotal, point.E_pump_cumulative),
                            xytext=(6, 6 + 9 * (j % 2)), textcoords='offset points', fontsize=7)
        ax.grid(alpha=.2)
    for ax in list(axes.flat)[len(groups):]:
        ax.axis('off')
    handles, labels = axes.flat[0].get_legend_handles_labels()
    axes.flat[-1].legend(handles, labels, loc='center', frameon=False)
    if color_plot is not None:
        fig.colorbar(color_plot, ax=list(axes.flat)[:len(groups)],
                     label='Maximum within-battery temperature spread (K)', shrink=.8)
    fig.savefig(output / f'{PREFIX}_PARETO.png', dpi=180)
    fig.savefig(output / f'{PREFIX}_PARETO.pdf')
    plt.close(fig)


def run_analysis(input_path=None, output_dir=None, T_lim=None, dT_lim=None, plots=True):
    limits = load_case(ROOT, 'cases/C0003/case.json').objects.evaluation
    T_lim = limits.maximum_temperature_C if T_lim is None else T_lim
    dT_lim = limits.maximum_spread_K if dT_lim is None else dT_lim
    if not np.isfinite([T_lim, dT_lim]).all() or dT_lim <= 0:
        raise ValueError('Use finite thermal limits and a positive spread limit.')
    input_path = Path(input_path) if input_path else ROOT / 'data/C0003' / f'{PREFIX}.xlsx'
    output = Path(output_dir) if output_dir else ROOT / 'out/C0003'
    if output_dir is None and (T_lim != 45.0 or dT_lim != 5.0):
        output = output / f'T{T_lim:g}_dT{dT_lim:g}'
    if not input_path.is_file():
        raise FileNotFoundError(f'Run the C0003R05 scan notebook first: {input_path}')
    output.mkdir(parents=True, exist_ok=True)
    raw = load_scan(input_path)
    analysed = []
    summaries = []
    for (stage, T_in), group in raw.groupby(['stage', 'T_water_in_C'], sort=True):
        table = analyse_group(group, T_lim, dT_lim)
        analysed.append(table)
        summaries.append(dict(stage=stage, inlet_temperature_C=float(T_in),
                              samples=len(table), feasible=int(table.feasible.sum()),
                              pareto_mass_energy=int(table.pareto_mass_energy.sum()),
                              pareto_four_metrics=int(table.pareto_four_metrics.sum())))
    table = pd.concat(analysed, ignore_index=True)
    table.to_csv(output / f'{PREFIX}_PARETO_ALL.csv', index=False)
    table[table.pareto_mass_energy].to_csv(output / f'{PREFIX}_PARETO_FRONT.csv', index=False)
    table[table.representative != ''].to_csv(output / f'{PREFIX}_PARETO_REPRESENTATIVES.csv', index=False)

    metadata = dict(input=str(input_path), input_sha256=hashlib.sha256(input_path.read_bytes()).hexdigest(),
                    analysis_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                    temperature_limit_C=T_lim, spread_limit_K=dT_lim, objectives=OBJECTIVES,
                    groups=summaries, optimizer='enumerated-sample Pareto filtering; no NSGA-II',
                    scope='wet coldplate mass and coldplate-side pump energy; no complete-loop accounting')
    (output / f'{PREFIX}_PARETO_SUMMARY.json').write_text(json.dumps(metadata, indent=2), encoding='utf-8')
    lines = ['# C0003R05 coldplate Pareto analysis', '',
             f'Thermal limits: {T_lim:g} degC and {dT_lim:g} K.',
             'Each stage and inlet temperature is analysed separately.', '',
             '| Stage | Inlet / initial (degC) | Samples | Feasible | Mass-energy front | Four-metric front |',
             '|---|---:|---:|---:|---:|---:|']
    for item in summaries:
        lines.append('| {stage} | {inlet_temperature_C:g} | {samples} | {feasible} | {pareto_mass_energy} | {pareto_four_metrics} |'.format(**item))
    lines += ['', 'Main front: minimize wet coldplate mass and pump energy among thermally feasible samples.',
              'Supplementary front: also minimize maximum temperature and temperature spread.',
              'Representative selections include minimum mass, minimum energy and normalized minimax.',
              'These selections are examples; no unique final engineering design is implied.', '',
              'SCAN1: 8 x 3 x 380 mm; inlet/initial temperature, flow and channel count vary.',
              'SCAN2: 25 degC, 0.045 kg/s, 32 channels; width, height and length vary.',
              'Coldplate width may grow to satisfy the 1 mm minimum spacing; W_plate_mm is recorded.',
              'Cover plate mass is omitted, as in the original calculation. Pump/pipe mass additions are zero.',
              'No radiator, fan, duct, added propulsion, aircraft mass penalty or energy feedback is included.',
              'Inlet temperature and initial battery temperature change together in SCAN1.', '',
              'This is a finite, staged grid. It does not cover all joint geometry/flow combinations.',
              'No NSGA-II has been introduced. Continuous/joint search is a later option if grid resolution or interactions require it.', '',
              f'Input workbook SHA256: `{metadata["input_sha256"]}`.',
              f'![Sample Pareto fronts]({PREFIX}_PARETO.png)']
    lines += ['', '## Identified SCAN2 designs', '',
              '| ID | Role | W x H x L (mm) | Tmax (degC) | Spread (K) | Pump energy (J) | Wet mass (kg) |',
              '|---|---|---|---:|---:|---:|---:|']
    for _, point in table[(table.stage == 'SCAN2') & (table.representative != '')].iterrows():
        lines.append(f'| {point.geometry_id} | {point.representative} | {point.W_channel_mm:g} x {point.H_channel_mm:g} x {point.L_channel_mm:g} | {point.Tmax_mission_C:.4f} | {point.DeltaT_mission_max_C:.4f} | {point.E_pump_cumulative:.4f} | {point.mtotal:.4f} |')
    lines += ['', 'The mass-energy compromise and four-metric compromise are distinct selections.',
              'Four-metric minimax uses equal normalized ranges of mass, energy, Tmax and spread.',
              'It is one explicit decision rule, not a unique Pareto optimum or a prescribed final design.', '',
              f'[Interactive design explorer]({PREFIX}_DESIGN_EXPLORER.html)',
              f'![Identified designs]({PREFIX}_DESIGNS.png)',
              f'![Conditional geometry heatmaps]({PREFIX}_GEOMETRY_HEATMAPS.png)',
              f'![Rank associations]({PREFIX}_ASSOCIATIONS.png)']
    (output / f'{PREFIX}_PARETO_REPORT.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    export_design_review(table, output)
    if plots:
        plot_fronts(table, output)
        plot_design_review(table, output)
        plot_stage1_review(table, output)
    return table, metadata


def export_design_review(table, output):
    """Identified design table, rank associations and self-contained point explorer."""
    geometry = table[table.stage == 'SCAN2'].copy()
    geometry['design_mm'] = [f'{w:g} x {h:g} x {l:g}' for w, h, l in
                             zip(geometry.W_channel_mm, geometry.H_channel_mm, geometry.L_channel_mm)]
    geometry.to_csv(output / f'{PREFIX}_DESIGN_CATALOGUE.csv', index=False)

    # Rank correlations summarize the sampled space, not causation or local derivatives.
    associations = []
    for (stage, T_in), group in table.groupby(['stage', 'T_water_in_C']):
        variables = ['m_dot_total_kg_s', 'num_parallel_channels'] if stage == 'SCAN1' else [
            'W_channel_mm', 'H_channel_mm', 'L_channel_mm']
        correlations = group[variables + OBJECTIVES + THERMAL_METRICS].corr(method='spearman')
        for variable in variables:
            for metric in OBJECTIVES + THERMAL_METRICS:
                value = correlations.loc[variable, metric]
                associations.append(dict(stage=stage, inlet_temperature_C=T_in,
                                         variable=variable, metric=metric,
                                         spearman_rho=value if np.isfinite(value) else None))
    pd.DataFrame(associations).to_csv(output / f'{PREFIX}_ASSOCIATIONS.csv', index=False)

    # All 100 points can be inspected; IDs are stable across the R04/R05 flow change.
    data = geometry.replace({np.nan: None}).to_dict(orient='records')
    html = r"""<!doctype html>
<html lang="zh-CN"><meta charset="utf-8"><title>C0003 coldplate design explorer</title>
<style>body{font:15px system-ui;margin:24px;color:#182b40}select{margin:8px;padding:5px}svg{width:100%;max-width:1050px;border:1px solid #ddd}table{border-collapse:collapse;font-size:13px}td,th{padding:6px;border-bottom:1px solid #ddd;text-align:right}tr:hover{background:#eaf4ff;cursor:pointer}#details{white-space:pre-wrap;padding:12px;background:#f1f6fa;min-height:100px}circle{cursor:pointer}h1{font-size:24px}</style>
<h1>C0003R05 冷板几何设计筛选</h1>
<p>第二轮继承第一轮：25°C入口与初温，0.045 kg/s，32流道。W为流道宽度，H为高度（深度），L为长度。点击图中点或表格行查看完整设计。</p>
<label>横轴<select id="x"></select></label><label>纵轴<select id="y"></select></label>
<label>L / mm<select id="length"><option value="all">全部</option></select></label>
<label>显示<select id="subset"><option value="all">全部样本</option><option value="front">质量—泵耗前沿</option><option value="four">四指标前沿</option><option value="rep">代表及原论文设计</option></select></label>
<p>红圈：质量—泵耗前沿。紫色：代表设计。橙色：原论文设计。灰色：热约束不可行。鼠标悬停显示编号及几何。</p>
<svg id="plot" viewBox="0 0 1000 510" role="img" aria-label="交互设计散点图"></svg>
<div id="details">选择一个设计以查看四项指标、实际板宽和相对原论文设计的变化。</div>
<table><thead id="head"></thead><tbody id="body"></tbody></table>
<script>
const data=__DATA__;
const metrics={mtotal:'湿冷板质量 / kg',E_pump_cumulative:'泵耗 / J',Tmax_mission_C:'最高温度 / °C',DeltaT_mission_max_C:'最大温差 / K'};
const x=document.getElementById('x'),y=document.getElementById('y'),length=document.getElementById('length'),subset=document.getElementById('subset'),plot=document.getElementById('plot');
for(const key of Object.keys(metrics)){x.add(new Option(metrics[key],key));y.add(new Option(metrics[key],key));}
y.value='E_pump_cumulative';
for(const l of [...new Set(data.map(p=>p.L_channel_mm))])length.add(new Option(l,l));
const ref=data.find(p=>p.representative.includes('paper_reference'));
function details(p){let text=`${p.geometry_id}   W×H×L = ${p.design_mm} mm\n角色：${p.representative||'普通样本'}\n`;
for(const k of Object.keys(metrics)){text+=`${metrics[k]}：${p[k].toFixed(6)}`;if(ref)text+=`；相对原设计差值：${(p[k]-ref[k]).toFixed(6)}`;text+='\n';}
text+=`实际冷板宽度：${p.W_plate_mm} mm；流道间距：${p.S_channel_mm} mm\n热约束可行：${p.feasible}；质量—泵耗前沿：${p.pareto_mass_energy}；四指标前沿：${p.pareto_four_metrics}`;
document.getElementById('details').textContent=text;}
function element(tag,attrs,text){const e=document.createElementNS('http://www.w3.org/2000/svg',tag);for(const [k,v]of Object.entries(attrs))e.setAttribute(k,v);if(text!==undefined)e.textContent=text;plot.append(e);return e;}
function draw(){let points=data.filter(p=>(length.value==='all'||p.L_channel_mm===Number(length.value))&&(subset.value==='all'||subset.value==='front'&&p.pareto_mass_energy||subset.value==='four'&&p.pareto_four_metrics||subset.value==='rep'&&p.representative));
plot.replaceChildren();const X=x.value,Y=y.value;let xmin=Math.min(...data.map(p=>p[X])),xmax=Math.max(...data.map(p=>p[X])),ymin=Math.min(...data.map(p=>p[Y])),ymax=Math.max(...data.map(p=>p[Y]));let dx=xmax-xmin||1,dy=ymax-ymin||1;xmin-=dx*.05;xmax+=dx*.05;ymin-=dy*.05;ymax+=dy*.05;
const sx=v=>85+(v-xmin)/(xmax-xmin)*855,sy=v=>435-(v-ymin)/(ymax-ymin)*390;
for(let i=0;i<=5;i++){let vx=xmin+(xmax-xmin)*i/5,vy=ymin+(ymax-ymin)*i/5;element('line',{x1:sx(vx),x2:sx(vx),y1:45,y2:435,stroke:'#eee'});element('line',{x1:85,x2:940,y1:sy(vy),y2:sy(vy),stroke:'#eee'});element('text',{x:sx(vx),y:457,'text-anchor':'middle','font-size':12},vx.toFixed(2));element('text',{x:75,y:sy(vy)+4,'text-anchor':'end','font-size':12},vy.toFixed(2));}
element('text',{x:510,y:492,'text-anchor':'middle'},metrics[X]);element('text',{x:12,y:24},metrics[Y]);
for(const p of points){const color=!p.feasible?'#999':p.representative.includes('paper_reference')?'#d96a00':p.representative?'#7f3fbf':'#2386b8';const e=element('circle',{cx:sx(p[X]),cy:sy(p[Y]),r:p.representative?7:4,fill:color,stroke:p.pareto_mass_energy?'crimson':'white','stroke-width':p.pareto_mass_energy?2:1});const t=document.createElementNS('http://www.w3.org/2000/svg','title');t.textContent=`${p.geometry_id}: ${p.design_mm} mm, Tmax=${p.Tmax_mission_C.toFixed(3)}, ΔT=${p.DeltaT_mission_max_C.toFixed(3)}`;e.append(t);e.addEventListener('click',()=>details(p));}
const columns=['geometry_id','design_mm',...Object.keys(metrics),'representative'];const head=document.getElementById('head');head.replaceChildren();const h=document.createElement('tr');for(const k of columns){let th=document.createElement('th');th.textContent=metrics[k]||k;h.append(th);}head.append(h);const body=document.getElementById('body');body.replaceChildren();for(const p of points){const row=document.createElement('tr');for(const k of columns){const td=document.createElement('td');td.textContent=typeof p[k]==='number'?p[k].toFixed(5):p[k];row.append(td);}row.addEventListener('click',()=>details(p));body.append(row);}}
for(const e of [x,y,length,subset])e.addEventListener('change',draw);draw();if(ref)details(ref);
</script></html>"""
    html = html.replace('__DATA__', json.dumps(data, ensure_ascii=False).replace('<', r'\u003c'))
    (output / f'{PREFIX}_DESIGN_EXPLORER.html').write_text(html, encoding='utf-8')


def plot_stage1_review(table, output):
    """One-variable slices and boundary-stratified Pareto views for SCAN1."""
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    g = table[table.stage == 'SCAN1']
    metrics = ['Tmax_mission_C', 'DeltaT_mission_max_C', 'E_pump_cumulative', 'mtotal']
    labels = ['Maximum temperature (degC)', 'Maximum spread (K)', 'Pump energy (J)', 'Wet coldplate mass (kg)']
    slices = [
        ('T_water_in_C', 'Inlet and initial temperature (degC)', 25,
         g[np.isclose(g.m_dot_total_kg_s, .045) & (g.num_parallel_channels == 32)]),
        ('m_dot_total_kg_s', 'Total liquid flow (kg/s)', .045,
         g[np.isclose(g.T_water_in_C, 25) & (g.num_parallel_channels == 32)]),
        ('num_parallel_channels', 'Parallel channel count', 32,
         g[np.isclose(g.T_water_in_C, 25) & np.isclose(g.m_dot_total_kg_s, .045)]),
    ]
    fig, axes = plt.subplots(3, 4, figsize=(15, 9), constrained_layout=True)
    for row, (variable, xlabel, chosen, points) in enumerate(slices):
        points = points.sort_values(variable)
        for column, (metric, ylabel) in enumerate(zip(metrics, labels)):
            ax = axes[row, column]
            ax.plot(points[variable], points[metric], marker='o', linewidth=1.2)
            ax.axvline(chosen, color='darkorange', linestyle='--', linewidth=1)
            ax.set_xlabel(xlabel)
            ax.set_ylabel(ylabel)
            ax.grid(alpha=.2)
    fig.suptitle('SCAN1: 8 x 3 x 380 mm. Other inputs fixed at 25 degC, 0.045 kg/s, 32 channels. Orange: chosen value.')
    fig.savefig(output / f'{PREFIX}_STAGE1_EFFECTS.png', dpi=180)
    plt.close(fig)

    fig, axes = plt.subplots(2, 2, figsize=(10, 8), constrained_layout=True)
    for ax, (T_in, points) in zip(axes.flat, g.groupby('T_water_in_C')):
        feasible = points[points.feasible]
        front = points[points.pareto_mass_energy]
        excluded = points[~points.feasible]
        ax.scatter(excluded.mtotal, excluded.E_pump_cumulative, marker='x', color='.65', label='Thermally infeasible')
        ax.scatter(feasible.mtotal, feasible.E_pump_cumulative, color='steelblue', s=22, label='Feasible')
        ax.scatter(front.mtotal, front.E_pump_cumulative, facecolors='none', edgecolors='crimson', s=100, label='Mass-energy front')
        if len(front):
            ax.annotate('32 channels, 0.045 kg/s', (front.mtotal.iloc[0], front.E_pump_cumulative.iloc[0]),
                        xytext=(8, 8), textcoords='offset points', fontsize=8)
        else:
            ax.text(.5, .5, 'No feasible samples', transform=ax.transAxes, ha='center')
        ax.set_title(f'Inlet / initial {T_in:g} degC: {len(feasible)}/36 feasible')
        ax.set_xlabel('Wet coldplate mass (kg)')
        ax.set_ylabel('Pump energy (J)')
        ax.grid(alpha=.2)
    axes[0, 0].legend(fontsize=8)
    fig.savefig(output / f'{PREFIX}_STAGE1_PARETO.png', dpi=180)
    plt.close(fig)


def plot_design_review(table, output):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.colors import Normalize

    group = table[table.stage == 'SCAN2']
    selected = group[group.representative != '']
    fig, axes = plt.subplots(1, 2, figsize=(13, 5), constrained_layout=True)
    for ax, x, y, color in [
        (axes[0], 'mtotal', 'E_pump_cumulative', 'Tmax_mission_C'),
    ]:
        dots = ax.scatter(group[x], group[y], c=group[color], cmap='viridis', s=32)
        for j, (_, point) in enumerate(selected.iterrows()):
            reference = 'paper_reference' in point.representative
            ax.scatter(point[x], point[y], marker='*' if reference else 'o',
                       facecolors='none', edgecolors='darkorange' if reference else 'crimson', s=160)
            label = point.geometry_id
            ax.annotate(label, (point[x], point[y]), xytext=(5, 8 + 9 * (j % 2)),
                        textcoords='offset points', fontsize=8)
        labels = {
            'mtotal': 'Wet coldplate mass (kg)',
            'E_pump_cumulative': 'Pump energy (J)',
            'Tmax_mission_C': 'Maximum temperature (degC)',
            'DeltaT_mission_max_C': 'Maximum spread (K)',
        }
        ax.set_xlabel(labels[x])
        ax.set_ylabel(labels[y])
        ax.grid(alpha=.2)
        fig.colorbar(dots, ax=ax, label=labels[color], shrink=.8)
    # Use four-metric profiles for selection rather than nearly redundant thermal axes.
    ax = axes[1]
    metrics4 = ['mtotal', 'E_pump_cumulative', 'Tmax_mission_C', 'DeltaT_mission_max_C']
    F4 = group[metrics4].to_numpy()
    lo = F4.min(axis=0)
    span = np.ptp(F4, axis=0)
    span[span == 0] = 1.0
    Z = (F4 - lo) / span
    for profile in Z:
        ax.plot(range(4), profile, color='0.65', alpha=.08, linewidth=.8)
    palette = plt.get_cmap('tab10')
    for j, (_, point) in enumerate(selected.iterrows()):
        reference = 'paper_reference' in point.representative
        accepted = 'four_metric_minimax' in point.representative
        color = 'darkorange' if reference else 'royalblue' if accepted else ['#6b7280', '#b91c1c', '#15803d', '#7e22ce', '#0f766e', '#a21caf', '#854d0e'][j % 7]
        profile = (point[metrics4].to_numpy(dtype=float) - lo) / span
        ax.plot(range(4), profile, marker='*' if reference else 'o', color=color,
                linewidth=2.8 if reference or accepted else 1.2,
                label=point.geometry_id + (' (selected)' if accepted else ' (original)' if reference else ''))
    ax.set_xticks(range(4), ['Wet mass', 'Pump energy', 'Tmax', 'Spread'])
    ax.set_ylabel('Normalized metric (0 = sampled best, 1 = sampled worst)')
    ax.set_ylim(-.05, 1.05)
    ax.set_title('Four-metric tradeoffs; grey profiles are all 100 designs')
    ax.grid(alpha=.2)
    ax.legend(fontsize=7, loc='upper center', bbox_to_anchor=(.5, -.10), ncol=2)
    fig.suptitle('SCAN2: 25 degC, 0.045 kg/s, 32 channels. Original and selected designs are highlighted.')
    fig.savefig(output / f'{PREFIX}_DESIGNS.png', dpi=180)
    plt.close(fig)

    # Diagnostic relationship, not a design-ranking plot.
    Tmax = group.Tmax_mission_C.to_numpy()
    spread = group.DeltaT_mission_max_C.to_numpy()
    a, b = np.polyfit(Tmax, spread, 1)
    residual = spread - (a * Tmax + b)
    r2 = 1 - np.sum(residual ** 2) / np.sum((spread - spread.mean()) ** 2)
    UA = (group.U_W_m2_K * (group.W_channel_mm + 2 * group.H_channel_mm)
          / 1000 * group.L_channel_mm / 1000 / 20)
    fig, axes = plt.subplots(1, 2, figsize=(12, 4), constrained_layout=True)
    axes[0].scatter(Tmax, spread, c=group.H_channel_mm, cmap='viridis', s=22)
    order = np.argsort(Tmax)
    axes[0].plot(Tmax[order], (a * Tmax + b)[order], color='black', linestyle='--',
                 label=f'Linear diagnostic fit, R2={r2:.5f}')
    axes[0].set_xlabel('Maximum temperature (degC)')
    axes[0].set_ylabel('Maximum spread (K)')
    axes[0].legend(fontsize=8)
    dots = axes[1].scatter(UA, residual, c=group.H_channel_mm, cmap='viridis', s=22)
    axes[1].axhline(0, color='black', linewidth=.8)
    axes[1].set_xlabel('Per-segment UA (W/K)')
    axes[1].set_ylabel('Spread minus linear fit (K)')
    fig.colorbar(dots, ax=list(axes), label='Channel height H (mm)', shrink=.8)
    for ax in axes:
        ax.grid(alpha=.2)
    fig.savefig(output / f'{PREFIX}_THERMAL_RELATION.png', dpi=180)
    plt.close(fig)
    diagnostic = dict(slope=float(a), intercept=float(b), R_squared=float(r2),
                      residual_min_K=float(residual.min()), residual_max_K=float(residual.max()),
                      interpretation='Conditional on fixed flow/channel count/mission; not a universal BTMS law')
    (output / f'{PREFIX}_THERMAL_RELATION.json').write_text(json.dumps(diagnostic, indent=2), encoding='utf-8')

    # Conditional W/H response maps: one column per length, shared scale per metric.
    metrics = ['Tmax_mission_C', 'DeltaT_mission_max_C', 'E_pump_cumulative', 'mtotal']
    units = ['Tmax (degC)', 'Maximum spread (K)', 'Pump energy (J)', 'Wet mass (kg)']
    lengths = sorted(group.L_channel_mm.unique())
    fig, axes = plt.subplots(4, len(lengths), figsize=(17, 11), constrained_layout=True)
    for row, (metric, unit) in enumerate(zip(metrics, units)):
        for column, length in enumerate(lengths):
            ax = axes[row, column]
            matrix = group[np.isclose(group.L_channel_mm, length)].pivot(
                index='H_channel_mm', columns='W_channel_mm', values=metric).sort_index()
            dots = ax.imshow(matrix.to_numpy(), origin='lower', aspect='auto',
                             vmin=group[metric].min(), vmax=group[metric].max(), cmap='viridis')
            ax.set_xticks(range(len(matrix.columns)), [f'{v:g}' for v in matrix.columns])
            ax.set_yticks(range(len(matrix.index)), [f'{v:g}' for v in matrix.index])
            if row == 0:
                ax.set_title(f'L = {length:g} mm')
            if column == 0:
                ax.set_ylabel(unit + '\nH (mm)')
            if row == 3:
                ax.set_xlabel('W (mm)')
            for i in range(matrix.shape[0]):
                for j in range(matrix.shape[1]):
                    value = matrix.iloc[i, j]
                    relative = (value - group[metric].min()) / max(np.ptp(group[metric]), 1e-12)
                    ax.text(j, i, f'{value:.2f}', ha='center', va='center', fontsize=7,
                            color='black' if relative > .55 else 'white')
        fig.colorbar(dots, ax=list(axes[row]), label=unit, shrink=.8)
    fig.suptitle('Conditional geometry maps: 25 degC, 0.045 kg/s, 32 channels; each cell is a simulated design')
    fig.savefig(output / f'{PREFIX}_GEOMETRY_HEATMAPS.png', dpi=180)
    plt.close(fig)

    # SCAN1 is stratified by inlet temperature; no cross-temperature pooled correlation.
    associations = pd.read_csv(output / f'{PREFIX}_ASSOCIATIONS.csv')
    groups = list(associations.groupby(['stage', 'inlet_temperature_C']))
    fig, axes = plt.subplots(2, 3, figsize=(14, 8), constrained_layout=True)
    labels = ['Mass', 'Pump energy', 'Tmax', 'Spread']
    for ax, ((stage, T_in), rows) in zip(axes.flat, groups):
        matrix = rows.pivot(index='variable', columns='metric', values='spearman_rho')[OBJECTIVES + THERMAL_METRICS]
        dots = ax.imshow(matrix, vmin=-1, vmax=1, cmap='coolwarm', aspect='auto')
        ax.set_xticks(range(4), labels, rotation=25, ha='right')
        ax.set_yticks(range(len(matrix)), matrix.index, fontsize=8)
        ax.set_title(f'{stage}, inlet {T_in:g} degC')
        for i in range(len(matrix)):
            for j in range(4):
                value = matrix.iloc[i, j]
                ax.text(j, i, 'n/a' if pd.isna(value) else f'{value:.2f}', ha='center', va='center', fontsize=9)
    for ax in list(axes.flat)[len(groups):]:
        ax.axis('off')
    fig.colorbar(dots, ax=list(axes.flat)[:len(groups)], label='Spearman rank correlation', shrink=.8)
    fig.suptitle('Associations within each sampled group; not causal or global sensitivity indices')
    fig.savefig(output / f'{PREFIX}_ASSOCIATIONS.png', dpi=180)
    plt.close(fig)


FIELDS = ['mass_kg', 'pump_J', 'peak_C', 'mean_spread_K']



def rank_group(group, limits):
    data = group.copy()
    allowed = data.peak_C <= limits.maximum_temperature_C
    data['cell_pass'] = allowed & (data.mean_spread_K <= limits.maximum_spread_K)
    data['global_pass'] = allowed & (data.spread_K <= limits.maximum_spread_K)
    data['front'] = False
    data['J'] = np.nan
    feasible = data.loc[data.cell_pass, FIELDS]
    if len(feasible):
        data.loc[feasible.index, 'front'] = nondominated_mask(feasible.to_numpy())
        span = (feasible.max() - feasible.min()).replace(0, 1)
        z = (feasible - feasible.min()) / span
        data.loc[feasible.index, ['z_' + name for name in FIELDS]] = z.to_numpy()
        data.loc[data.front, 'J'] = z.max(axis=1)
    data['rank'] = data.J.rank(method='min')
    return data


def representatives(group):
    """R05 front scaling for two objectives, feasible-set scaling for four."""
    data = group.loc[group.cell_pass].copy()
    subset = data[['mass_kg', 'pump_J']]
    front = subset.loc[nondominated_mask(subset.to_numpy())]
    span = (front.max() - front.min()).replace(0, 1)
    data['J2'] = ((front - front.min()) / span).max(axis=1)
    roles = {'mass_kg': 'Lightest', 'pump_J': 'Least pump energy',
             'peak_C': 'Lowest peak', 'mean_spread_K': 'Cell-mean spread',
             'internal_K': 'Axial spread', 'spread_K': 'Global spread',
             'J2': '2D minimax', 'J': '4D minimax'}
    names = {}
    for field, label in roles.items():
        for key in data.index[np.isclose(data[field], data[field].min(), atol=1e-10, rtol=0)]:
            names.setdefault(key, []).append(label)
    if 'G10x3x380' in data.index:
        names.setdefault('G10x3x380', []).append('Paper geometry')
    data['role'] = pd.Series({k: ' / '.join(v) for k, v in names.items()})
    return data


def plot_representatives(group, number, file, show=False):
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D

    data = representatives(group)
    front = data.dropna(subset=['J2']).sort_values('mass_kg')
    fig, axes = plt.subplots(1, 2, figsize=(13, 6.6))
    fig.subplots_adjust(left=.075, right=.98, bottom=.34, top=.81, wspace=.23)
    title = 'Stage 2    /    G25x28x70' if number == 2 else 'Stage 1    /    25 °C   ·   G8x3x380'
    fig.text(.075, .928, title, size=17, weight='bold', color='#19304a')
    fig.text(.075, .865, f'{len(data)} designs    ·    {len(front)} mass–energy Pareto points    ·    {data.front.sum()} four-objective Pareto points', size=11)
    left, right = axes
    left.plot(front.mass_kg, front.pump_J, color='#778b9c', lw=1.3, ls='--')
    for ax, x, y, xlabel, ylabel in [
        (left, 'mass_kg', 'pump_J', 'Wet coldplate mass (kg)', 'Coldplate pump energy (J)'),
        (right, 'peak_C', 'mean_spread_K', 'Peak node temperature (°C)', 'Peak cell-mean spread (K)')]:
        ax.scatter(data[x], data[y], color='#a9b9c9', s=24)
        ax.scatter(data.loc[data.mass_kg.eq(data.mass_kg.min()), x],
                   data.loc[data.mass_kg.eq(data.mass_kg.min()), y],
                   edgecolor='#9353ad', facecolor='none', s=100, lw=1.5)
        ax.set(xlabel=xlabel, ylabel=ylabel)
        ax.grid(color='#e6ebf1')
        ax.set_axisbelow(True)
        ax.spines[['top','right']].set_visible(False)
        ax.margins(.09)
    styles = [('#9353ad','o'), ('#007f79','s'), ('#c65b11','^'), ('#1863a9','D'),
              ('#936013','v'), ('#d62e51','*'), ('#36425a','P')]
    zoom = None
    if number == 2:
        zoom = right.inset_axes([.61, .625, .35, .31])
        zoom.set(xlim=(40.668, 40.682), ylim=(.924, .928))
        zoom.set_xticks([40.67, 40.68], ['40.67', '40.68'])
        zoom.set_yticks([.925, .927])
        zoom.tick_params(labelsize=8)
        zoom.set_title('Two compromises', fontsize=9)
        zoom.grid(alpha=.2)
        zoom.scatter(data.peak_C, data.mean_spread_K, color='#a9b9c9', s=24)
    labels = []
    for key, row in data.dropna(subset=['role']).iterrows():
        role = row.role
        if number == 1 and role == 'Lightest':
            continue
        if '4D minimax' in role:
            i = 5
        elif '2D minimax' in role:
            i = 4
        elif 'Lowest peak' in role:
            i = 2
        elif 'Cell-mean' in role:
            i = 3
            role = 'All three spreads' if number == 2 else 'Mean + global spreads'
        elif 'Axial' in role:
            i = 1
        elif 'Paper' in role:
            i = 6
        elif 'Least pump' in role:
            i = 1
        else:
            i = 0
        if number == 1:
            role = role.replace('Lightest / ', '').replace('Least pump energy / ', 'Pump + ')
        color, marker = styles[i]
        if zoom is not None:
            zoom.scatter(row.peak_C, row.mean_spread_K, marker=marker, color=color, s=95)
        for ax, x, y in [(left, row.mass_kg, row.pump_J), (right, row.peak_C, row.mean_spread_K)]:
            ax.scatter(x, y, color=color, marker=marker, s=245 if i==5 else 102,
                       edgecolor='white', linewidth=.9, zorder=5)
        labels.append(Line2D([], [], color=color, marker=marker, ls='', ms=12 if i==5 else 9,
                             label=f'{key}   {role}'))
    if number == 1:
        labels.append(Line2D([], [], color=styles[0][0], marker='o', mfc='none', ls='', ms=10,
                             label='All six 32-channel designs   Lightest'))
    fig.legend(handles=labels, loc='lower center', bbox_to_anchor=(.5,.067), ncol=3,
               frameon=False, fontsize=10, labelspacing=1.1, columnspacing=2)
    note = 'Dashed line: mass–energy front' if number == 2 else 'Purple rings: tied minimum mass'
    fig.text(.075,.033,note + '     /     Lower is better on both axes.     /     Spreads are minimized independently.',color='#485c74',size=9)
    fig.savefig(file, dpi=180)
    if show:
        plt.show()
    plt.close(fig)
    if number == 2:
        fields = FIELDS + ['internal_K', 'spread_K', 'J']
        points = data.dropna(subset=['role']).sort_values('J')[fields]
        values = data[fields]
        norm = (points - values.min()) / (values.max() - values.min()).replace(0, 1)
        fig, ax = plt.subplots(figsize=(12, 5.5))
        fig.subplots_adjust(left=.145, right=.98, top=.75, bottom=.13)
        ax.imshow(norm, cmap='Blues_r', vmin=0, vmax=1, aspect='auto')
        ax.set_xticks(range(7), ['Mass\nkg', 'Pump\nJ', 'Peak\n°C', 'Cell means\nK',
                                'Axial\nK', 'Global\nK', '4D score\nJ'])
        ax.set_yticks(range(len(points)), points.index)
        ax.tick_params(length=0, pad=8)
        ax.xaxis.tick_top()
        for (i, j), value in np.ndenumerate(points.values):
            best = norm.iloc[i, j] < 1e-10
            ax.text(j, i, f'{value:.4f}' if j in (0, 3, 6) else f'{value:.3f}',
                    color='white' if norm.iloc[i, j] < .47 else '#132838',
                    weight='bold' if best else 'normal', ha='center', va='center')
        ax.axvline(3.5, color='white', lw=3)
        ax.axvline(5.5, color='white', lw=3)
        fig.text(.04,.91,'Stage 2    /    Selected geometries at G25x28x70', size=16, weight='bold', color='#19304a')
        fig.text(.04,.05,'Darker = lower within each column across 100 designs.   Bold = minimum.   Only the first four columns enter J.', color='#485c74')
        fig.savefig(file.with_name(file.stem.split('_')[0] + '_metrics.png'), dpi=180)
        if show:
            plt.show()
        plt.close(fig)
    return data.dropna(subset=['role'])


def review_r07(show=False, revision="C0003R07"):
    book = ROOT / f'data/C0003/{revision}_geometry.xlsx'
    tables = pd.read_excel(book, sheet_name=None, index_col=0)
    output = ROOT / 'out/C0003'
    output.mkdir(exist_ok=True, parents=True)
    first = tables['operating']
    group = first[first.inlet_C.eq(25)]
    selected = group.loc[group['rank'].eq(1)].index.item()
    for number, group in enumerate([group, tables[selected]], start=1):
        points = plot_representatives(group, number, output / f'{revision}_stage{number}.png', show=show)
        points.to_csv(output / f'{revision}_stage{number}.csv', encoding='utf-8-sig')


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--r08', action='store_true')
    parser.add_argument('--r07', action='store_true', help='Plot R07 single-objective and compromise designs')
    parser.add_argument('--input', type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--temperature-limit', type=float, default=None)
    parser.add_argument('--spread-limit', type=float, default=None)
    parser.add_argument('--no-plots', action='store_true')
    args = parser.parse_args()
    if args.r08:
        return review_r07(revision='C0003R08')
    if args.r07:
        return review_r07()
    _, metadata = run_analysis(args.input, args.output, args.temperature_limit,
                               args.spread_limit, not args.no_plots)
    print(json.dumps(metadata, indent=2))


if __name__ == '__main__':
    main()
