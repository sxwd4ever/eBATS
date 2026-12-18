"""C0010 complete-loop reporting and MATLAB verification only; experiments remain in notebooks."""
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
sys.pycache_prefix = str(ROOT / 'out' / 'C0010' / 'cache')
import numpy as np
from scipy.io import loadmat
from lib.BTMS_model import radiator_step

PREFIX = 'C0010R08_PARK25_LC_LOOP'
INPUT = ROOT / 'data' / 'C0010' / 'reference' / 'C0010R04_inputs.json'
HISTORY = INPUT.with_name('C0010R04_MATLAB_REFERENCE.mat')
REFERENCE = HISTORY.parent / 'C0024R03' / HISTORY.name
DATA = ROOT / 'data' / 'C0010'
OUT = ROOT / 'out' / 'C0010'
METRIC_NAMES = ['NextTmax_C', 'NextSpread_K', 'MixedInlet_C', 'PlateOutlet_C',
                'RadiatorOutlet_C', 'AirOutlet_C', 'PlateHeat_W', 'RadiatorHeat_W',
                'RadiatorAirDP_Pa', 'RadiatorLiquidDP_Pa', 'Pump_W', 'Fan_W',
                'AdditionalDrag_N', 'AdditionalPropulsion_W', 'Total_W',
                'EnergyResidual_J', 'PressureResidual_Pa']


def compare_matlab(result, config, mission=None):
    path = REFERENCE if config.coldplate.designRevision.startswith('C0003R07') else HISTORY
    if path == REFERENCE and result.time[-1] == 1920:
        path = HISTORY.parent / 'C0024R02' / HISTORY.name
    reference = loadmat(path, simplify_cells=True)['reference']
    assert reference['config'] == json.loads(json.dumps(config, default=vars)), 'Input configuration differs from MATLAB reference; re-export it.'
    assert np.array_equal(result.time, reference['time'])
    if mission is not None and 'mission' in reference:
        np.testing.assert_allclose(mission.heat, reference['mission']['heat'], rtol=0, atol=1e-12)
    battery_error = result.states[:, :20] - reference['states'][:, :20]
    coolant_error = result.coolantNodes - reference['coolantNodes']
    metric_error = np.max(np.abs(result.metrics - reference['metrics']), axis=0)
    cases = []
    for point in reference['componentCases']:
        actual = radiator_step(point['hot'], point['ambient'], point['ml'], point['ma'], config)
        for key in ['heatW', 'liquidOut', 'airOut', 'UA', 'effectiveness', 'airPressureDrop', 'liquidPressureDrop']:
            cases.append(abs(getattr(actual, key) - point['result'][key]))
    summary = dict(batteryMaxError_C=float(np.max(np.abs(battery_error))),
                   coolantNodesMaxError_C=float(np.max(np.abs(coolant_error))),
                   inventoryMaxError_C=float(np.max(np.abs(result.states[:, 20] - reference['states'][:, 20]))),
                   metricMaxErrors=dict(zip(METRIC_NAMES, metric_error.tolist())),
                   scheduleMaxError=float(np.nanmax(np.abs(result.schedule.data - reference['schedule']))),
                   componentCases=12, componentMaxError=float(max(cases)))
    summary['passed'] = bool(max(summary['batteryMaxError_C'], summary['coolantNodesMaxError_C'],
                                  summary['inventoryMaxError_C']) < 1e-8
                             and metric_error.max() < 1e-6 and summary['scheduleMaxError'] < 1e-8
                             and summary['componentMaxError'] < 1e-8)
    assert summary['passed'], summary
    node_errors = np.array([[group, node + 1, np.max(np.abs(error[:, node])),
                            np.sqrt(np.mean(error[:, node]**2))]
                           for group, error in enumerate([battery_error, coolant_error]) for node in range(20)])
    return summary, node_errors


def export_loop_results(result, case, make_plots=True, verify=True, runtime_s=None):
    seconds = runtime_s
    state = result.states
    metrics = result.metrics
    dt = np.diff(result.time)
    energy = np.sum(metrics[:-1, [10, 11, 13]] * dt[:, None], axis=0)
    summary = dict(caseRevision='C0010R08', duration_s=float(result.time[-1]), runtime_s=seconds,
                   maxTemperature_C=float(state[:, :20].max()),
                   maxSpread_K=float(np.ptp(state[:, :20], axis=1).max()),
                   pumpEnergy_J=float(energy[0]), fanEnergy_J=float(energy[1]),
                   propulsionEnergy_J=float(energy[2]), pumpFanEnergy_J=float(energy[:2].sum()),
                   totalEnergy_J=float(energy.sum()), switchTimes_s=result.schedule.switch_times_s.tolist(),
                   maxEnergyResidual_J=float(np.max(abs(metrics[:, 15]))),
                   maxPressureResidual_Pa=float(np.max(abs(metrics[:, 16]))),
                   matlabVerified=False, installedBTMSMass_kg=None,
                   energyFeedback=False, mechanismAssessed=False,
                   sourceInputsSha256=hashlib.sha256(json.dumps(case, sort_keys=True,
                       default=lambda value: value.tolist() if hasattr(value, 'tolist') else vars(value)).encode()).hexdigest(),
                   referenceSha256=hashlib.sha256(REFERENCE.read_bytes()).hexdigest() if verify else None)
    assert summary['maxEnergyResidual_J'] < 1e-7 and summary['maxPressureResidual_Pa'] < 1e-8
    summary['paperThermalLimitsPass_45C_5K'] = summary['maxTemperature_C'] <= 45 and summary['maxSpread_K'] <= 5
    summary['controlThermalLimitsPass_45C_5K'] = summary['maxTemperature_C'] <= 45 and summary['maxSpread_K'] <= 5
    c = case.config
    first_cruise = int(np.argmax(np.asarray(case.mission.speed) == c.cruiseSpeed))
    design = radiator_step(c.designHotInlet, result.schedule.data[first_cruise, 2],
                          c.liquidFlow, c.airFlow, c)
    summary['radiatorDesignHeat_W'] = float(design.heatW)
    summary['radiatorDesignCapacityPass'] = bool(design.heatW >= c.designHeatW)
    if verify:
        summary['comparison'], node_errors = compare_matlab(result, c, case.mission)
        summary['matlabVerified'] = True
    summary['scope'] = 'Fixed-flow two-position complete loop; constant reference properties; no MPC, TIM addition or aircraft energy feedback'
    summary['exchangeManifest'] = json.loads((ROOT / 'cases/C0024/exchange/manifest.json').read_text(encoding='utf-8'))
    summary['sourceHashes'] = {str(path.relative_to(ROOT)).replace(chr(92), '/'): hashlib.sha256(path.read_bytes()).hexdigest()
                               for path in [Path(__file__), ROOT / 'lib' / 'BTMS_model.py', ROOT / 'lib' / 'lc_loop_full.py',
                                            ROOT / 'lib' / 'thermal_exchange.py',
                                            ROOT / 'lib' / 'mission_io.py', ROOT / 'lib' / 'config_io.py', ROOT / 'lib' / 'case_inputs.py',
                                            ROOT / 'data/missions/PARK25_1764s.json',
                                            ROOT / 'cases/C0024/exchange/thermal_case.json',
                                            ROOT / 'cases/C0024/exchange/thermal_case.schema.json',
                                            ROOT / 'cases/C0024/exchange/manifest.json']}
    DATA.mkdir(exist_ok=True)
    OUT.mkdir(exist_ok=True)
    np.savez_compressed(DATA / f'{PREFIX}.npz', time=result.time, states=state,
                        coolantNodes=result.coolantNodes, metrics=metrics, schedule=result.schedule.data)
    (DATA / f'{PREFIX}_SUMMARY.json').write_text(json.dumps(summary, indent=2, allow_nan=False), encoding='utf-8')
    signals = np.column_stack([result.time, state, result.coolantNodes, metrics, result.schedule.data[:, [0, 1, 2, 8]]])
    columns = ['Time_s'] + [f'Battery{i+1}_C' for i in range(20)] + ['Inventory_C']
    columns += [f'Coolant{i+1}_C' for i in range(20)] + METRIC_NAMES + ['ExitArea_m2', 'AirFlow_kg_s', 'AirInlet_C', 'FanSpeedFraction']
    np.savetxt(DATA / f'{PREFIX}_TRAJECTORY.csv', signals, delimiter=',', header=','.join(columns), comments='')
    if verify:
        np.savetxt(DATA / f'{PREFIX}_NODE_ERRORS.csv', node_errors, delimiter=',',
                   header='Group_0battery_1coolant,Node,MaxAbsError_C,RMSE_C', comments='')
    powers = np.column_stack([metrics[:, 10] + metrics[:, 11], metrics[:, 14]])
    cumulative = np.cumsum(np.vstack([np.zeros(2), powers[:-1] * dt[:, None]]), axis=0)
    np.savetxt(DATA / f'{PREFIX}_ENERGY.csv', np.column_stack([result.time, cumulative]),
               delimiter=',', header='Time_s,PumpFan_J,PumpFanPropulsion_J', comments='')
    write_report(summary)
    if make_plots:
        plot_saved_case()
    return summary



def write_report(summary):
    comparison = summary.get('comparison', {})
    lines = ['# C0010R08 lumped parity full-loop evaluation', '',
             'Fixed-flow C0003R07 coldplate + nominal liquid-air radiator + two-position outlet.',
             'The Python thermal states and outlet schedule are calculated independently.', '',
             '| Metric | Python |', '|---|---:|',
             f"| Maximum temperature (degC) | {summary['maxTemperature_C']:.9f} |",
             f"| Maximum spread (K) | {summary['maxSpread_K']:.9f} |",
             f"| Pump energy (kJ) | {summary['pumpEnergy_J']/1000:.9f} |",
             f"| Fan energy (kJ) | {summary['fanEnergy_J']/1000:.9f} |",
             f"| Additional propulsion energy (kJ) | {summary['propulsionEnergy_J']/1000:.9f} |",
             f"| Pump + fan energy (kJ) | {summary['pumpFanEnergy_J']/1000:.9f} |",
             f"| Complete modeled energy (kJ) | {summary['totalEnergy_J']/1000:.9f} |",
             f"| Radiator design heat (W) | {summary['radiatorDesignHeat_W']:.6f} |", '',
             f"MATLAB implementation comparison passed: {summary['matlabVerified']}.",
             f"Maximum battery-node error (K): {comparison.get('batteryMaxError_C', 'not assessed')}.",
             f"Maximum coolant-node error (K): {comparison.get('coolantNodesMaxError_C', 'not assessed')}.", '',
             'This is numerical implementation consistency, not experimental validation.',
             'Approved design/control limits are 45 degC / 5 K; the MPC spread penalty also starts at 5 K.',
             f"Radiator capacity at the prescribed air inlet: {summary['radiatorDesignHeat_W']:.3f} W; design-target pass: {summary['radiatorDesignCapacityPass']}.",
             'Properties remain frozen at 25 degC. TIM resistance, installed mass, mechanism costs and energy feedback are not newly modeled.',
             'The original Excel heat is retained. The old MATLAB reference applies to the original geometry; a new selected-geometry replay is not claimed unless matlabVerified is true.', '',
             'States are logged at integer times. Coolant nodes and NextTmax are same-interval quasi-steady/next-state diagnostics.',
             'The terminal diagnostic row is excluded from task-energy integration.', '',
             f'![Comparison]({PREFIX}_COMPARE.png)',
             f'![Battery nodes]({PREFIX}_BATTERY_NODES.png)',
             f'![Node differences]({PREFIX}_NODE_ERRORS.png)']
    (OUT / 'C0010R08_loop_validation.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')


def plot_saved_case():
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    with np.load(DATA / f'{PREFIX}.npz') as saved:
        data = {key: saved[key] for key in saved.files}
    time = data['time']
    state = data['states']
    metrics = data['metrics']
    status = json.loads((DATA / f'{PREFIX}_SUMMARY.json').read_text(encoding='utf-8'))
    reference = loadmat(REFERENCE, simplify_cells=True)['reference'] if status['matlabVerified'] else None
    fig, axes = plt.subplots(2, 2, figsize=(12, 8), constrained_layout=True)
    axes[0, 0].plot(time, state[:, :20].max(axis=1), label='Python full loop')
    axes[0, 1].plot(time, np.ptp(state[:, :20], axis=1), label='Python full loop')
    if reference is not None:
        axes[0, 0].plot(time, reference['states'][:, :20].max(axis=1), '--', label='MATLAB/Simulink')
        axes[0, 1].plot(time, np.ptp(reference['states'][:, :20], axis=1), '--', label='MATLAB/Simulink')
    axes[0, 0].axhline(45, color='k', linestyle=':', label='45 C limit')
    axes[0, 1].axhline(2, color='k', linestyle=':', label='MPC 2 K reference')
    axes[0, 1].axhline(5, color='gray', linestyle=':', label='Paper 5 K limit')
    axes[0, 0].set_ylabel('Battery maximum temperature (degC)')
    axes[0, 1].set_ylabel('Battery temperature spread (K)')
    axes[1, 0].plot(time, state[:, 20], label='Actual mixed inlet')
    axes[1, 0].plot(time, metrics[:, 3], label='Coldplate outlet')
    axes[1, 0].plot(time, metrics[:, 4], label='Radiator outlet')
    axes[1, 0].set_ylabel('Liquid temperature (degC)')
    powers = np.column_stack([metrics[:, 10] + metrics[:, 11], metrics[:, 14]])
    cumulative = np.cumsum(np.vstack([np.zeros(2), powers[:-1] * np.diff(time)[:, None]]), axis=0)
    axes[1, 1].plot(time, cumulative / 1000)
    axes[1, 1].legend(['Pump + fan', 'Pump + fan + additional propulsion'])
    axes[1, 1].set_ylabel('Cumulative battery-side energy (kJ)')
    for ax in axes.flat:
        ax.grid(alpha=0.3)
        ax.set_xlabel('Time (s)')
    for ax in [axes[0, 0], axes[0, 1], axes[1, 0]]:
        ax.legend()
    fig.savefig(OUT / f'{PREFIX}_COMPARE.png', dpi=160)
    plt.close(fig)
    fig, axes = plt.subplots(4, 5, figsize=(15, 10), sharex=True, constrained_layout=True)
    for node, ax in enumerate(axes.flat):
        ax.plot(time, state[:, node], label='Python')
        if reference is not None:
            ax.plot(time, reference['states'][:, node], '--', label='MATLAB')
        ax.set_title(f'Battery node {node+1}')
        ax.grid(alpha=0.3)
    axes[0, 0].legend()
    fig.supxlabel('Time (s)')
    fig.supylabel('Temperature (degC)')
    fig.savefig(OUT / f'{PREFIX}_BATTERY_NODES.png', dpi=150)
    plt.close(fig)
    if reference is not None:
        fig, axes = plt.subplots(2, 1, figsize=(12, 7), constrained_layout=True)
        errors = [state[:, :20] - reference['states'][:, :20], data['coolantNodes'] - reference['coolantNodes']]
        for ax, error, label in zip(axes, errors, ['Battery', 'Coolant']):
            scale = max(1e-14, abs(error).max())
            image = ax.imshow(error.T, origin='lower', aspect='auto', extent=[0, time[-1], 1, 20],
                              cmap='coolwarm', vmin=-scale, vmax=scale)
            ax.set_title(f'{label}: Python minus MATLAB (K), floating-point scale')
            ax.set_ylabel('Node')
            fig.colorbar(image, ax=ax)
        axes[-1].set_xlabel('Time (s)')
        fig.savefig(OUT / f'{PREFIX}_NODE_ERRORS.png', dpi=160)
        plt.close(fig)
    return str(OUT)


