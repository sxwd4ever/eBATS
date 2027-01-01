"""Approved selected-design diagnostics with the original case figure styles."""
import hashlib
import inspect
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

from . import validation_plot_style as style
from .config_io import load_case
from .lc_loop_full import load_liquid_loop_case, OutletAreaController
from .air_outlet import AirOutlet

ROOT = Path(__file__).resolve().parents[1]


def checked_archive(path):
    manifest = json.loads((path / 'manifest.json').read_text(encoding='utf8'))
    for name, record in manifest['files'].items():
        file = (path / name).resolve()
        if not file.is_relative_to(path.resolve()) or hashlib.sha256(file.read_bytes()).hexdigest() != record['sha256']:
            raise ValueError(f'Changed archived input: {name}')
    return manifest


def read_report(path, expected_time):
    raw = np.loadtxt(path, skiprows=3)
    if raw.shape != (len(expected_time), 3) or not np.isfinite(raw).all():
        raise ValueError(f'Invalid report: {path}')
    if not np.array_equal(raw[:, 2], expected_time):
        raise ValueError(f'Duplicate, missing or shifted CFD time: {path}')
    return raw[:, 1] - 273.15


def run(case_id, plots=True, temperature_basis='nodes'):
    if case_id not in ('C0008', 'C0009'):
        raise ValueError(case_id)
    if case_id == 'C0008':
        raise ValueError('The legacy Matched/30-cell AC comparison is retired. Use cases.C0008.compare_cfd for current A2/C0014R01, or restore the complete historical Git snapshot.')
    ac = case_id == 'C0008'
    if temperature_basis not in ('nodes', 'cell_mean') or (ac and temperature_basis != 'nodes'):
        raise ValueError('Unsupported temperature basis')
    cell_mean_mode = temperature_basis == 'cell_mean'
    rev = 'R02' if ac else 'R07'
    cfd_root = ROOT / ('data/C0014/R01' if ac else 'data/C0015/R02')
    design_root = ROOT / ('data/C0004/R08' if ac else 'data/C0003/R09')
    checked_archive(cfd_root)
    checked_archive(design_root)
    reference = pd.read_csv(cfd_root / 'input/reference_1d.csv')
    if not np.array_equal(reference.time_s, np.arange(1, 1765)):
        raise ValueError('Unexpected 1D reference time grid')
    time = np.arange(1765, dtype=float)
    high = np.r_[25., reference.peak_C]
    low = np.r_[25., reference.minimum_cell_mean_C if ac else reference.node_min_C]
    loop = load_liquid_loop_case(ROOT / 'cases/C0024/case.json')
    profile = load_case(ROOT, 'cases/C0004/case.json')
    phases = profile.objects.stages.stages
    stage_boundaries = np.array([entry['end_s'] for entry in phases], dtype=float)
    stage_labels = [entry['name'].replace('_', ' ').title() for entry in phases]
    if stage_boundaries[-1] != time[-1] or not np.isin(stage_boundaries, time).all():
        raise ValueError('Mission phase endpoints do not match the archived time grid')
    if ac:
        cfd_h = read_report(cfd_root / 'results/max.out', time)
        cfd_c = read_report(cfd_root / 'results/min.out', time)
        csv = pd.read_csv(cfd_root / 'results/cell_mean_temperatures_bat1_bat30.csv').pivot(index='time_s', columns='cell_id', values='volume_mean_C')
        np.testing.assert_allclose(csv['bat.30'], cfd_h, rtol=0, atol=1e-8)
        np.testing.assert_allclose(csv['bat.1'], cfd_c, rtol=0, atol=1e-8)
        heat = pd.read_excel(ROOT / 'data/missions/PARK25_1764s.xlsx', sheet_name='Matched').q_W.to_numpy()
        baseline = AirOutlet(profile.objects, loop, 1.5, .005, 25).simulate(loop.mission.speed[:-1], heat)
        baseline_high = np.r_[25., baseline.Tmax_end_C]
        baseline_low = np.r_[25., baseline.Tmax_end_C-baseline.spread_end_K]
        labels = dict(one_d_high='1D hot-row mean', one_d_low='1D cold-row mean', cfd_high='CFD bat.30 volume mean', cfd_low='CFD bat.1 volume mean')
        note = 'Diagnostic: variable-inlet 1D vs fixed-inlet CFD; H/C = row means / two cell volume means'
        baseline_identity = 'Park speed/gap reference replay: 1.5 m/s, 5 mm; same Matched heat and mission'
    else:
        all_faces = {}
        for cell in (3, 79):
            for name in ('max', 'min'):
                all_faces[f'bat{cell}{name}'] = read_report(cfd_root / f'results/bat{cell}{name}-rfile.out', time)
        cfd_h = np.max(list(all_faces.values()), axis=0)
        cfd_c = np.min(list(all_faces.values()), axis=0)
        csv = pd.read_csv(cfd_root / 'results/cell_endface_temperatures_bat3_bat79.csv')
        for cell in (3, 79):
            for name, column in [('max', 'top_face_area_mean_C'), ('min', 'bottom_face_area_mean_C')]:
                np.testing.assert_allclose(csv[csv.cell_id.eq(cell)][column], all_faces[f'bat{cell}{name}'], rtol=0, atol=1e-8)
        from cases.C0024.review_radiator import axial_trace
        settings = load_case(ROOT, 'cases/C0003/case.json').settings.BASELINE_CASE
        c = loop.config
        c.liquidFlow = float(settings.m_dot_total)
        b = c.coldplate
        b.nominalFlow = c.liquidFlow
        b.numParallelChannels = int(settings.num_channel)
        b.channelWidth, b.channelHeight, b.channelLength = .008, .003, .380
        schedule = OutletAreaController(c, loop.outletSettings).schedule(loop.mission)
        if cell_mean_mode:
            baseline, baseline_means = axial_trace(loop, schedule, return_cell_means=True)
        else:
            baseline = axial_trace(loop, schedule)
        baseline_high = np.r_[25., baseline[:, 0]]
        baseline_low = np.r_[25., baseline[:, 0]-baseline[:, 2]]
        labels = dict(one_d_high='1D global node maximum', one_d_low='1D global node minimum', cfd_high='CFD highest face mean', cfd_low='CFD lowest face mean')
        note = 'Diagnostic: H/C = 1D global nodes / four CFD face means; BASE = EPS-NTU reference replay'
        baseline_identity = f'EPS-NTU replay: G8x3x380, {b.numParallelChannels} channels, {c.liquidFlow:g} kg/s; same A2 mission and radiator'
        if cell_mean_mode:
            columns = [f'row_{j:02d}_mean_C' for j in range(1, 21)]
            means = reference[columns].to_numpy(float)
            np.testing.assert_allclose(np.ptp(means, axis=1), reference.cell_mean_spread_K, atol=1e-12, rtol=0)
            high = np.r_[25., means.max(axis=1)]
            low = np.r_[25., means.min(axis=1)]
            cfd_mean_3 = (all_faces['bat3max']+all_faces['bat3min'])/2
            cfd_mean_79 = (all_faces['bat79max']+all_faces['bat79min'])/2
            cfd_h = np.maximum(cfd_mean_3, cfd_mean_79)
            cfd_c = np.minimum(cfd_mean_3, cfd_mean_79)
            baseline_high = np.r_[25., baseline_means.max(axis=1)]
            baseline_low = np.r_[25., baseline_means.min(axis=1)]
            labels = dict(one_d_high='1D hottest cell mean', one_d_low='1D coldest cell mean',
                          cfd_high='CFD higher end-face estimate', cfd_low='CFD lower end-face estimate')
            note = 'Cell means: 1D all axial nodes; CFD (top + bottom)/2 for two monitored cells'
    folder = ROOT / 'out' / case_id
    folder.mkdir(parents=True, exist_ok=True)
    basename = f'{case_id}{rev}_PARK25_{"AC" if ac else "LC"}_THERM_1D_EVAL'
    if cell_mean_mode:
        basename += '_CELL_MEAN'
    aligned = pd.DataFrame(dict(time_s=time, one_d_high_C=high, one_d_low_C=low,
                               cfd_observed_high_C=cfd_h, cfd_observed_low_C=cfd_c,
                               baseline_high_C=baseline_high, baseline_low_C=baseline_low,
                               difference_high_K=high-cfd_h, difference_low_K=low-cfd_c))
    if cell_mean_mode:
        aligned['one_d_delta_T_bar_K'] = high-low
        aligned['cfd_estimated_delta_T_bar_K'] = cfd_h-cfd_c
        aligned['cfd_bat3_estimated_mean_C'] = cfd_mean_3
        aligned['cfd_bat79_estimated_mean_C'] = cfd_mean_79
    aligned.to_csv(folder / f'{basename}_aligned.csv', index=False)
    metrics = []
    for side, a, b in [('high', high, cfd_h), ('low', low, cfd_c)]:
        delta = a-b
        metrics.append(dict(side=side, mean_bias_K=float(delta.mean()), MAE_K=float(abs(delta).mean()),
                            RMSE_K=float(np.sqrt(np.mean(delta**2))), max_absolute_difference_K=float(abs(delta).max()),
                            peak_difference_K=float(a.max()-b.max()), comparison_level='diagnostic_only'))
    pd.DataFrame(metrics).to_csv(folder / f'{basename}_metrics.csv', index=False)
    stage = pd.DataFrame(dict(end_s=stage_boundaries, phase=stage_labels))
    for name in aligned.columns[1:]:
        stage[name] = np.interp(stage_boundaries, time, aligned[name])
    stage.to_csv(folder / f'{basename}_stage_end.csv', index=False)
    metadata = dict(CaseID=case_id, TargetRevID=rev, source_results=[str(design_root.relative_to(ROOT)), str(cfd_root.relative_to(ROOT))],
                    baseline=baseline_identity, observable_labels=labels, validation_status='diagnostic_only',
                    source_manifest_sha256={str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in [design_root/'manifest.json', cfd_root/'manifest.json']},
                    matched_CFD_inputs_confirmed=False, note=note,
                    temperature_basis=temperature_basis,
                    mean_definition=('1D: arithmetic mean of all axial nodes per cell; CFD: arithmetic mean of top/bottom face area means per monitored cell' if cell_mean_mode else None),
                    CFD_monitored_cells=([3, 79] if not ac else [1, 30]),
                    style='Original case stage bars, twin axes, colors, typography, markers and 600 dpi PNG/PDF')
    (folder / f'{basename}_sources.json').write_text(json.dumps(metadata, indent=2), encoding='utf8')
    if plots:
        context = dict(baseline_h_end=stage.baseline_high_C.to_numpy(), baseline_c_end=stage.baseline_low_C.to_numpy(),
            selected_h_end=stage.one_d_high_C.to_numpy(), selected_c_end=stage.one_d_low_C.to_numpy(),
            cfd_h_end=stage.cfd_observed_high_C.to_numpy(), cfd_c_end=stage.cfd_observed_low_C.to_numpy(),
            delta_h_end=stage.difference_high_K.to_numpy(), delta_c_end=stage.difference_low_K.to_numpy(),
            delta_error_low=np.minimum(stage.difference_high_K, stage.difference_low_K),
            delta_error_high=np.maximum(stage.difference_high_K, stage.difference_low_K),
            delta_baseline_selected_h_end=(stage.baseline_high_C-stage.one_d_high_C).to_numpy(),
            delta_baseline_selected_c_end=(stage.baseline_low_C-stage.one_d_low_C).to_numpy(),
            x=np.arange(len(stage)), stage_labels=stage_labels, font_size=14, marker_size=8. if ac else 6.,
            figure_path=str(folder/f'{basename}_COMBINED_COMPARE.png'), figure_path_pdf=str(folder/f'{basename}_COMBINED_COMPARE.pdf'),
            status=SimpleNamespace(aligned=True), note=note)
        renderer = style.stage_c0008 if ac else style.stage_c0009
        renderer(**{key: context[key] for key in inspect.signature(renderer).parameters})
        results = dict(time_s=time, Tmax_C=high, Tmin_C=low)
        observed = {key: pd.DataFrame(dict(time_s=time, temperature_C=values)) for key, values in [('CFD_max', cfd_h), ('CFD_min', cfd_c)]}
        style.temperature_history(str(folder), basename+'.png', results, observed, stage_boundaries,
                                  [f'{chr(65+i)}: {name}' for i, name in enumerate(stage_labels)], labels, note,
                                  spread_curves=(time, high-low, cfd_h-cfd_c) if cell_mean_mode else None)
    if not ac and not cell_mean_mode:
        metadata['cell_mean_comparison'] = run(case_id, plots=plots, temperature_basis='cell_mean')
    return metadata
