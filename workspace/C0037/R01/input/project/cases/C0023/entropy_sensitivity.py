"""C0023 entropy-fit sensitivity. Does not modify production heat/configuration.

python cases/C0023/entropy_sensitivity.py
Optional --mission-state CSV requires time_s,current_A,soc,temperature_K,
q_total_W. time_s is interval start; --dt-s specifies every interval duration.
Discharge current positive; SOC fraction. All states remain prescribed.
"""
import argparse
import hashlib
import json
import sys
from types import SimpleNamespace
from copy import deepcopy
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def beta(s, a, powers):
    """Entropy coefficient V/K; fitted coefficients supplied in mV/K."""
    s = np.asarray(s, dtype=float)
    return 1e-3 * np.sum(np.asarray(a) * s[..., None] ** np.asarray(powers), axis=-1)


def sensitivity(s, powers, current_A, temperature_K):
    """d(q_rev)/d(a_i), W per numerical mV/K coefficient."""
    return -np.asarray(current_A)[..., None] * np.asarray(temperature_K)[..., None] * 1e-3 * np.asarray(s)[..., None] ** np.asarray(powers)


def verify(a, powers):
    s = np.array([0, 0.17, 0.5, 0.93, 1])
    I = np.full(5, 2.3)
    T = np.full(5, 303.15)
    exact = sensitivity(s, powers, I, T)
    for i in range(len(a)):
        delta = np.zeros(len(a))
        delta[i] = 1e-4
        numerical = -I * T * (beta(s, a + delta, powers) - beta(s, a - delta, powers)) / 2e-4
        np.testing.assert_allclose(numerical, exact[:, i], atol=2e-8, rtol=1e-6)
    np.testing.assert_allclose(beta(s, a, powers), beta(s, a, powers), atol=0)
    assert beta(0, a, powers) == 1e-3 * a[-1]


def load_state(path, dt):
    frame = pd.read_csv(path)
    required = ['time_s', 'current_A', 'soc', 'temperature_K', 'q_total_W']
    if any(x not in frame for x in required):
        raise ValueError(f'Required columns: {required}')
    if len(frame) < 2 or not np.isfinite(frame[required].to_numpy()).all():
        raise ValueError('Need >=2 finite interval samples')
    if dt <= 0 or not np.isfinite(dt):
        raise ValueError('dt must be finite and positive')
    if frame.time_s.iloc[0] != 0 or not np.allclose(np.diff(frame.time_s), dt, rtol=0, atol=1e-9):
        raise ValueError('Require uniform interval-start time from zero')
    if ((frame.soc < 0) | (frame.soc > 1)).any() or (frame.temperature_K <= 0).any():
        raise ValueError('SOC must be fraction; temperature must be kelvin')
    return frame



def scheduled_sensitivity(config, out):
    """Exact piecewise-current/SOC reconstruction; prescribed reference T only."""
    schedule = config['mission_schedule']
    dt = schedule['sample_period_s']
    time = np.arange(0, schedule['duration_s'] + dt, dt, dtype=float)
    crate = np.zeros_like(time)
    discharged = np.zeros_like(time)
    previous_end = 0.0
    for start, end, rate in schedule['segments']:
        if start != previous_end or end <= start or rate < 0:
            raise ValueError('Schedule must be contiguous with nonnegative discharge')
        crate[(time >= start) & (time < end)] = rate
        discharged += rate * np.clip(time - start, 0, end - start)
        previous_end = end
    soc = schedule['soc_initial'] - discharged / 3600
    if np.min(soc) < 0 or np.max(soc) > 1:
        raise ValueError('Schedule exceeds SOC bounds')
    I = crate * schedule['capacity_Ah']
    np.testing.assert_allclose(np.diff(soc), -I[:-1] * dt / (3600 * schedule['capacity_Ah']), atol=1e-12)
    frame = pd.DataFrame({'time_s': time, 'crate': crate, 'current_A': I, 'soc': soc})
    frame.to_csv(out / 'mission_current_soc.csv', index=False)
    # Use only interval starts for sums. Terminal point is diagnostic, never integrated.
    interval_soc = soc[:-1]
    interval_I = I[:-1]
    T = config['reference_temperature_K']
    a = np.array(config['coefficients_mV_K'])
    powers = config['models'][config['baseline_model']]
    b0 = beta(interval_soc, a, powers)
    qrev = -interval_I * T * b0
    frame = frame.iloc[:-1].copy()
    frame['reference_temperature_K'] = T
    frame['reference_qrev_W'] = qrev
    frame.to_csv(out / 'reference_reversible_heat.csv', index=False)
    rows = []
    for amplitude in config['amplitudes']:
        for offset in config['offsets_mV_K']:
            dq = -interval_I * T * ((amplitude - 1) * b0 + offset * 1e-3)
            rows.append({'amplitude': amplitude, 'offset_mV_K': offset, 'reference_delta_heat_J_cell': float(dq.sum() * dt),
                         'max_abs_reference_delta_heat_W_cell': float(np.max(np.abs(dq)))})
    pd.DataFrame(rows).to_csv(out / 'scheduled_reference_scenarios.csv', index=False)
    J = sensitivity(interval_soc, powers, interval_I, np.full_like(interval_I, T))
    rows = []
    for i, name in enumerate(config['terms']):
        for step in config['coefficient_relative_steps']:
            dq = J[:, i] * a[i] * step
            rows.append({'term': name, 'relative_step': step, 'reference_delta_heat_J_cell': float(dq.sum() * dt),
                         'max_abs_reference_delta_heat_W_cell': float(np.max(np.abs(dq)))})
    pd.DataFrame(rows).to_csv(out / 'scheduled_reference_coefficients.csv', index=False)
    return {'final_soc': float(soc[-1]), 'discharged_Ah': float((I[:-1] * dt).sum()/3600),
            'intervals': len(interval_soc), 'reference_reversible_heat_J_cell': float(qrev.sum() * dt),
            'reference_temperature_K': T, 'actual_CFD_temperature_used': False,
            'udf_sha256': schedule['source_sha256']}



def thermal_analysis(config, out):
    """C0003 selected component, fixed inlet; paired model-form sensitivity.

    Freeze reference node T in delta q=-I*T_ref*delta beta. Each cell-node
    receives its own delta q. Existing Excel nominal heat is not reconstructed.
    """
    from lib.config_io import load_case, coldplate_parameters
    from lib.mission_io import load_excel_mission
    from lib.BTMS_model import coldplate_step

    profile = load_case(ROOT, config['thermal_case'])
    case = SimpleNamespace(coldplate=SimpleNamespace(**coldplate_parameters(profile)))
    mission = load_excel_mission(ROOT, {'definition_file': profile.task.definition_file})
    if profile.objects.boundary.time_step_s != 1:
        raise ValueError('Thermal recurrence requires 1 s intervals')
    N = case.coldplate.numSegments
    flow = case.coldplate.nominalFlow
    inlet = case.coldplate.inletTemperature
    initial = profile.objects.boundary.initial_temperature_C
    n = len(mission.time) - 1
    base = np.full((n + 1, N), initial, dtype=float)
    for k in range(n):
        base[k + 1], _ = coldplate_step(base[k], mission.heat[k], flow, inlet, case)

    # Existing scalar solver as a one-segment component. L/N keeps original UA.
    local = deepcopy(case)
    local.coldplate.numSegments = 1
    local.coldplate.channelLength /= N

    def advance(T, q):
        next_T = np.empty(N)
        Tin = inlet
        for j in range(N):
            result, coolant = coldplate_step(T[j:j+1], float(q[j]), flow, Tin, local)
            next_T[j] = result[0]
            Tin = coolant[0]
        stored = case.coldplate.cellMass * case.coldplate.cellSpecificHeat * case.coldplate.transverseCells * np.sum(next_T - T)
        rejected = flow * case.coldplate.coolantSpecificHeat * (Tin - inlet)
        generated = case.coldplate.transverseCells * np.sum(q)
        residual = stored + rejected - generated
        return next_T, residual

    check, _ = advance(base[0], np.full(N, mission.heat[0]))
    np.testing.assert_allclose(check, base[1], atol=1e-12, rtol=0)
    states = pd.read_csv(out / 'mission_current_soc.csv')
    np.testing.assert_allclose(states.time_s, mission.time, atol=0, rtol=0)
    I = states.current_A.to_numpy()[:-1]
    soc = states.soc.to_numpy()[:-1]
    a = np.array(config['coefficients_mV_K'])
    powers = config['models'][config['baseline_model']]
    b0 = beta(soc, a, powers)
    scenarios = [('nominal', np.zeros(n))]
    for i, term in enumerate(config['terms']):
        for step in config['coefficient_relative_steps']:
            scenarios.append((f'{term}_{step:+g}', 1e-3 * a[i] * step * soc ** powers[i]))
    for amplitude in config['amplitudes']:
        for offset in config['offsets_mV_K']:
            scenarios.append((f'amp{amplitude}_offset{offset}', (amplitude - 1) * b0 + 1e-3 * offset))

    summaries = []
    node_rows = []
    histories = []
    Tmax_limit = profile.objects.evaluation.maximum_temperature_C
    spread_limit = profile.objects.evaluation.maximum_spread_K
    residual_max = 0.0
    for name, db in scenarios:
        trajectory = np.full_like(base, initial)
        dq = -I[:, None] * (base[:-1] + 273.15) * db[:, None]
        heat = mission.heat[:-1, None] + dq
        for k in range(n):
            trajectory[k + 1], residual = advance(trajectory[k], heat[k])
            residual_max = max(residual_max, abs(residual))
        if not np.any(db):
            np.testing.assert_allclose(trajectory, base, atol=1e-11, rtol=0)
        spread = np.ptp(trajectory, axis=1)
        peak = float(trajectory.max())
        maximum_spread = float(spread.max())
        difference = trajectory - base
        summaries.append({'scenario': name, 'peak_temperature_C': peak, 'peak_spread_K': maximum_spread,
                          'delta_peak_temperature_K': peak - float(base.max()),
                          'delta_peak_spread_K': maximum_spread - float(np.ptp(base, axis=1).max()),
                          'max_abs_node_temperature_difference_K': float(np.max(np.abs(difference))),
                          'mean_delta_heat_J_cell': float(dq.mean(axis=1).sum()),
                          'minimum_heat_W_cell': float(heat.min()),
                          'temperature_margin_K': Tmax_limit - peak,
                          'spread_margin_K': spread_limit - maximum_spread,
                          'feasible': peak <= Tmax_limit and maximum_spread <= spread_limit})
        for j in range(N):
            node_rows.append({'scenario': name, 'node': j + 1,
                             'max_abs_difference_K': float(np.abs(difference[:, j]).max()),
                             'rmse_difference_K': float(np.sqrt(np.mean(difference[:, j]**2))),
                             'final_difference_K': float(difference[-1, j])})
        histories.append(trajectory)

    table = pd.DataFrame(summaries)
    masks = {
        'amplitude_20pct': table.scenario.isin(['amp0.8_offset0', 'amp0.9_offset0', 'amp1_offset0', 'amp1.1_offset0', 'amp1.2_offset0']),
        'offset_only': table.scenario.isin(['amp1_offset-0.05', 'amp1_offset0', 'amp1_offset0.05']),
        'joint_amplitude_offset': table.scenario.str.startswith(('amp0.8_', 'amp0.9_', 'amp1_', 'amp1.1_', 'amp1.2_')),
        'coefficient_1pct': table.scenario.str.startswith('a') & ~table.scenario.str.startswith('amp'),
        'omission_stress': table.scenario == 'amp0_offset0',
        'all_tested': np.ones(len(table), dtype=bool),
    }
    envelopes = []
    for group, mask in masks.items():
        values = table.loc[mask]
        envelopes.append({'group': group, 'count': len(values),
                          'delta_peak_T_min_K': float(values.delta_peak_temperature_K.min()),
                          'delta_peak_T_max_K': float(values.delta_peak_temperature_K.max()),
                          'delta_peak_spread_min_K': float(values.delta_peak_spread_K.min()),
                          'delta_peak_spread_max_K': float(values.delta_peak_spread_K.max()),
                          'max_abs_curve_difference_K': float(values.max_abs_node_temperature_difference_K.max()),
                          'all_feasible': bool(values.feasible.all())})
    pd.DataFrame(envelopes).to_csv(out / 'sensitivity_envelopes.csv', index=False)
    table.to_csv(out / 'thermal_scenarios.csv', index=False)
    pd.DataFrame(node_rows).to_csv(out / 'thermal_node_differences.csv', index=False)
    np.savez_compressed(out / 'thermal_histories.npz', time_s=mission.time, scenario_names=np.array([x[0] for x in scenarios]),
                        temperature_C=np.stack(histories), nominal_C=base)
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.5))
    for name in ['nominal', 'amp0_offset0', 'amp0.8_offset0', 'amp1.2_offset0']:
        index = [x[0] for x in scenarios].index(name)
        T = histories[index]
        axes[0].plot(mission.time, T.max(axis=1), label=name)
        axes[1].plot(mission.time, np.ptp(T, axis=1), label=name)
    omitted = histories[[x[0] for x in scenarios].index('amp0_offset0')]
    for j in range(N):
        axes[2].plot(mission.time, omitted[:, j] - base[:, j], alpha=0.6)
    axes[0].set(xlabel='Time (s)', ylabel='Maximum cell temperature (C)', title='Selected C0003 coldplate; fixed inlet')
    axes[1].set(xlabel='Time (s)', ylabel='Cell-to-cell spread (K)', title='Paired frozen-T entropy perturbation')
    axes[2].set(xlabel='Time (s)', ylabel='Node temperature difference (K)', title='Entropy omitted minus nominal: 20 nodes')
    for ax in axes:
        ax.grid(alpha=0.25)
    axes[0].legend(fontsize=7)
    axes[1].legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(out / 'thermal_sensitivity.png', dpi=180)
    plt.close(fig)
    if residual_max > 1e-7:
        raise AssertionError(f'Energy residual: {residual_max}')
    inputs = {x['file'] for x in profile.sources}
    inputs.update(['lib/BTMS_model.py', 'lib/config_io.py', 'lib/mission_io.py', profile.task.definition_file])
    task = json.loads((ROOT / profile.task.definition_file).read_text(encoding='utf-8'))
    inputs.add(task['heat_source']['file'])
    provenance = {x: hashlib.sha256((ROOT / x).read_bytes()).hexdigest() for x in sorted(inputs)}
    (out / 'thermal_sources.json').write_text(json.dumps(provenance, indent=2), encoding='utf-8')
    return {'case': config['thermal_case'], 'scenario_count': len(scenarios), 'conditional_envelopes': envelopes, 'nominal': summaries[0],
            'entropy_omitted': summaries[[x[0] for x in scenarios].index('amp0_offset0')],
            'max_energy_residual_J': residual_max, 'all_scenarios_feasible': bool(table.feasible.all()),
            'paired_temperature_policy': 'freeze nominal node temperatures in delta q; no electrical feedback',
            'system_boundary': 'coldplate only, fixed inlet; no TIM or liquid-air loop added'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--settings', type=Path, default=Path(__file__).with_name('settings.json'))
    parser.add_argument('--mission-state', type=Path)
    parser.add_argument('--mission-model', choices=['park_lee_cubic'])
    parser.add_argument('--dt-s', type=float, default=1)
    parser.add_argument('--output', type=Path, default=ROOT / 'out/C0023')
    args = parser.parse_args()
    if bool(args.mission_state) != bool(args.mission_model):
        parser.error('Mission propagation requires both --mission-state and --mission-model; choose the polynomial explicitly')
    config = json.loads(args.settings.read_text(encoding='utf-8-sig'))
    out = args.output
    out.mkdir(parents=True, exist_ok=True)
    a = np.array(config['coefficients_mV_K'])
    s = np.linspace(0, 1, config['soc_points'])
    curves = pd.DataFrame({'soc': s})
    rows = []
    functional = []
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.5))
    for model, powers in config['models'].items():
        verify(a, powers)
        b0 = beta(s, a, powers)
        curves[f'{model}_beta_V_K'] = b0
        axes[0].plot(s, b0 * 1000, label=model)
        if model != config['baseline_model']:
            continue
        for i, name in enumerate(config['terms']):
            J = sensitivity(s, powers, config['reference_discharge_A'], config['reference_temperature_K'])[:, i]
            for step in config['coefficient_relative_steps']:
                da = a[i] * step
                db = da * 1e-3 * s ** powers[i]
                rows.append({'model': model, 'term': name, 'power': powers[i], 'relative_step': step,
                             'delta_coefficient_mV_K': da, 'max_abs_delta_beta_mV_K': float(np.max(np.abs(db)) * 1000),
                             'max_abs_delta_q_W_reference': float(np.max(np.abs(J * da)))})
            if model == 'park_lee_cubic':
                axes[1].plot(s, np.abs(J * a[i] * 0.01), label=name)
        for amplitude in config['amplitudes']:
            for offset in config['offsets_mV_K']:
                b = amplitude * b0 + offset * 1e-3
                name = f'{model}_a{amplitude}_b{offset}'
                curves[name + '_beta_V_K'] = b
                functional.append({'model': model, 'amplitude': amplitude, 'offset_mV_K': offset,
                                   'max_abs_delta_beta_mV_K': float(np.max(np.abs(b - b0)) * 1000)})
                if model == 'park_lee_cubic' and offset == 0:
                    axes[2].plot(s, b * 1000, label=f'a={amplitude}')
    pd.DataFrame(rows).to_csv(out / 'coefficient_sensitivity.csv', index=False)
    pd.DataFrame(functional).to_csv(out / 'functional_scenarios.csv', index=False)
    curves.to_csv(out / 'soc_curves.csv', index=False)
    axes[0].set(xlabel='SOC (fraction)', ylabel='beta (mV/K)', title='Printed equation vs confirmed cubic baseline')
    axes[1].set(xlabel='SOC (fraction)', ylabel='|delta q_rev| (W), 1 A, 298.15 K', title='Independent 1% coefficient perturbation\nConfirmed cubic baseline; not a joint uncertainty band')
    axes[2].set(xlabel='SOC (fraction)', ylabel='beta (mV/K)', title='Amplitude scenarios: confirmed cubic baseline')
    for ax in axes:
        ax.legend(fontsize=7)
        ax.grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig(out / 'sensitivity.png', dpi=180)
    plt.close(fig)
    summary = {'status': 'coefficient_and_curve_analysis_completed', 'statistical_confidence_interval': False,
               'baseline_model': config['baseline_model'], 'baseline_confirmation': config['baseline_confirmation'],
               'mission_propagated': False, 'thermal_propagated': False, 'checks': 'analytic Jacobian agrees with central difference for both equations',
               'settings_sha256': hashlib.sha256(args.settings.read_bytes()).hexdigest(),
               'script_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
               'warning': config['interpretation']}
    summary['equation_difference_max_mV_K'] = float(np.max(np.abs(beta(s, a, config['models']['printed_equation12']) - beta(s, a, config['models']['park_lee_cubic']))) * 1000)
    if 'mission_schedule' in config:
        summary['scheduled_reference_analysis'] = scheduled_sensitivity(config, out)
    if 'thermal_case' in config:
        summary['thermal_analysis'] = thermal_analysis(config, out)
        summary['thermal_propagated'] = True
        summary['mission_propagated'] = True
        summary['status'] = 'paired_coldplate_temperature_sensitivity_completed'
    if args.mission_state:
        frame = load_state(args.mission_state, args.dt_s)
        powers = config['models'][args.mission_model]
        b0 = beta(frame.soc.to_numpy(), a, powers)
        I = frame.current_A.to_numpy()
        T = frame.temperature_K.to_numpy()
        q0 = frame.q_total_W.to_numpy()
        mission_rows = []
        for amplitude in config['amplitudes']:
            for offset in config['offsets_mV_K']:
                dq = -I * T * ((amplitude - 1) * b0 + offset * 1e-3)
                q = q0 + dq
                name = f'a{amplitude}_b{offset}'
                pd.DataFrame({'time_s': frame.time_s, 'q_total_W': q, 'delta_q_W': dq}).to_csv(out / f'mission_{name}.csv', index=False)
                mission_rows.append({'amplitude': amplitude, 'offset_mV_K': offset,
                                     'total_J_cell': float(q.sum() * args.dt_s), 'delta_J_cell': float(dq.sum() * args.dt_s),
                                     'peak_W_cell': float(q.max()), 'minimum_W_cell': float(q.min())})
        pd.DataFrame(mission_rows).to_csv(out / 'mission_sensitivity.csv', index=False)
        summary['mission_propagated'] = True
        summary['mission_state_sha256'] = hashlib.sha256(args.mission_state.read_bytes()).hexdigest()
        summary['mission_model'] = args.mission_model
    (out / 'summary.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()

