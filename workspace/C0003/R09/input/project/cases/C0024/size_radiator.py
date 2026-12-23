"""C0024 bounded radiator sizing and selection; equations remain in core libraries."""
from pathlib import Path
from copy import copy
from types import SimpleNamespace
import hashlib
import json
import math
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from lib.BTMS_model import radiator_geometry, radiator_step, radiator_coefficients
from lib.config_io import load_case, read_json
from lib.lc_loop_full import simulate_liquid_loop, load_liquid_loop_case
from lib.thermal_exchange import read_loop_profile
from cases.C0003.C0003_pareto import nondominated_mask


def size_radiator():
    folder = Path(__file__).parent
    profile = load_case(ROOT, 'cases/C0024/history_R01.json')
    settings = profile.settings.sizing
    limits = profile.objects.evaluation
    case = read_loop_profile(ROOT, 'cases/C0024/history_R01.json')
    reference = read_loop_profile(ROOT, settings.source_case)
    # Retain the original radiator bounds, evaluated with the current shared
    # coldplate, fluid and mission rather than an archived result's parameters.
    old = copy(case.config)
    contract = read_json(ROOT / 'config/schemas/loop_runtime.schema.json')
    for field in contract['properties']['radiator']['properties'].values():
        key = field['runtime_field']
        setattr(old, key, getattr(reference.config, key))
    old.airFlow = old.rhoAir * old.width * old.height * old.faceVelocity
    target = float(np.max(case.mission.heat[:-1]) * case.config.coldplate.numSegments
                   * case.config.coldplate.transverseCells * (1 + settings.heat_margin_fraction))
    g_old = radiator_geometry(old)
    z_old = radiator_coefficients(old.liquidFlow, old.airFlow, old)
    available = old.inletPressureRecovery * old.rhoAir * old.cruiseSpeed ** 2 / 2
    loss = z_old.airPressureDrop + old.ductLossK * old.rhoAir * old.faceVelocity ** 2 / 2
    assert available > loss
    old.exitArea = old.airFlow / (old.rhoAir * math.sqrt(2 * (available-loss) / old.rhoAir))
    old.coolantInventory = ((g_old.liquidVoid + g_old.headerLiquidVolume
                            + math.pi * old.pipeDiameter ** 2 / 4 * old.pipeLength)
                           * old.rhoLiquid + settings.inventory_offset_kg)
    baseline = copy(case)
    baseline.config = old
    candidates = []
    rows = []
    widths = np.linspace(old.width * settings.width_scale_bounds[0],
                         old.width * settings.width_scale_bounds[1], settings.width_samples)
    layers = range(math.ceil(old.layers * settings.layer_scale_bounds[0]),
                   math.floor(old.layers * settings.layer_scale_bounds[1]) + 1)
    for W in widths:
        for N in layers:
            c = copy(case.config)
            c.width = float(W)
            c.layers = N
            c.height = radiator_geometry(c).height
            c.airFlow = c.rhoAir * c.width * c.height * c.faceVelocity
            c.designHeatW = target
            lo = old.depth * settings.depth_scale_bounds[0]
            hi = old.depth * settings.depth_scale_bounds[1]

            def capacity(L):
                c.depth = L
                return radiator_step(c.designHotInlet, c.ambientTemperature,
                                     c.liquidFlow, c.airFlow, c).heatW

            try:
                if capacity(hi) < target:
                    continue
                if capacity(lo) < target:
                    for _ in range(45):
                        mid = (lo + hi) / 2
                        if capacity(mid) >= target:
                            hi = mid
                        else:
                            lo = mid
                    L = hi
                else:
                    L = lo
                c.depth = math.ceil(L / settings.depth_increment_m) * settings.depth_increment_m
                if c.depth > old.depth * settings.depth_scale_bounds[1] + 1e-12:
                    continue
                g = radiator_geometry(c)
                z = radiator_coefficients(c.liquidFlow, c.airFlow, c)
                Q = radiator_step(c.designHotInlet, c.ambientTemperature,
                                  c.liquidFlow, c.airFlow, c).heatW
                assert Q >= target - 1e-7
                if (g.wetMass > g_old.wetMass * settings.max_radiator_mass_ratio
                    or z.airPressureDrop > z_old.airPressureDrop * settings.max_air_pressure_ratio
                    or z.liquidPressureDrop > z_old.liquidPressureDrop * settings.max_liquid_pressure_ratio):
                    continue

                # Keep the same cruise design flow, with a matched small outlet.
                dp_ram = c.inletPressureRecovery * c.rhoAir * c.cruiseSpeed ** 2 / 2
                dp_loss = z.airPressureDrop + c.ductLossK * c.rhoAir * c.faceVelocity ** 2 / 2
                if dp_ram <= dp_loss:
                    continue
                v_out = math.sqrt(2 * (dp_ram - dp_loss) / c.rhoAir)
                c.exitArea = c.airFlow / (c.rhoAir * v_out)
                c.coolantInventory = ((g.liquidVoid + g.headerLiquidVolume
                                      + math.pi * c.pipeDiameter ** 2 / 4 * c.pipeLength)
                                     * c.rhoLiquid + settings.inventory_offset_kg)
                c.designSized = True
                c.modelVersion = profile.objects.system.model_context.model_version
                c.source = profile.objects.system.model_context.source
                c.assumptions = profile.objects.system.model_context.assumptions
                trial = copy(case)
                trial.config = c
                result = simulate_liquid_loop(trial)
                E = float(np.sum(result.metrics[:-1, 14] * np.diff(result.time)))
                Tmax = float(result.states[:, :20].max())
                spread = float(np.ptp(result.states[:, :20], axis=1).max())
                if Tmax > limits.maximum_temperature_C or spread > limits.maximum_spread_K:
                    continue
                candidates.append(c)
                rows.append(dict(width_m=c.width, height_m=c.height, depth_m=c.depth,
                                 layer_pairs=N, air_flow_kg_s=c.airFlow,
                                 heat_W=float(Q), wet_mass_kg=g.wetMass, dry_mass_kg=g.dryMass,
                                 air_dp_Pa=z.airPressureDrop, liquid_dp_Pa=z.liquidPressureDrop,
                                 mission_energy_J=E, Tmax_C=Tmax, spread_K=spread,
                                 exit_area_m2=c.exitArea, inventory_kg=c.coolantInventory))
            except AssertionError:
                # Correlation applicability is a feasibility condition; no extrapolation.
                continue
    if not rows:
        raise RuntimeError('No feasible design inside declared bounds.')
    F = np.array([[r['wet_mass_kg'], r['mission_energy_J']] for r in rows])
    front = nondominated_mask(F)
    indices = np.flatnonzero(front)
    span = np.ptp(F[front], axis=0)
    span[span == 0] = 1
    scores = np.max((F[front] - F[front].min(axis=0)) / span, axis=1)
    selected = int(indices[np.argmin(scores)])
    for i, row in enumerate(rows):
        row['pareto'] = bool(front[i])
        row['selected'] = i == selected
    chosen = copy(case)
    chosen.config = candidates[selected]
    chosen.caseRevision = profile.objects.system.design_id
    design_dir = ROOT / 'cases/C0024'
    # Historical sizing replay must leave the current fixed-core release intact.
    path = design_dir / 'history_R01.json'
    import csv
    out = ROOT / 'out/C0024'
    out.mkdir(parents=True, exist_ok=True)
    with (out / 'radiator_candidates.csv').open('w', newline='', encoding='utf-8') as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    summary = dict(target_heat_W=target, selected=rows[selected], feasible_candidates=len(rows),
                   pareto_candidates=int(front.sum()), selection='Normalized minimax of radiator wet mass and complete mission modeled energy on sampled Pareto front',
                   limits=f'Tmax <={limits.maximum_temperature_C:g} C, spread <={limits.maximum_spread_K:g} K; declared mass/pressure/geometric bounds',
                   case_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    summary['mission_comparison'] = compare_designs(baseline, chosen)
    (out / 'radiator_sizing_summary.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
    print(json.dumps(summary, indent=2))
    return chosen, summary


def compare_designs(original, selected):
    """Same native mission, selected coldplate and boundary; radiator-only change."""
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    rows = []
    fig, axes = plt.subplots(2, 2, figsize=(11, 7), constrained_layout=True)
    for label, case in [('Previous radiator', original), ('C0024R01 radiator', selected)]:
        result = simulate_liquid_loop(case)
        dt = np.diff(result.time)
        energy = np.r_[0, np.cumsum(result.metrics[:-1, 14] * dt)]
        g = radiator_geometry(case.config)
        z = radiator_coefficients(case.config.liquidFlow, case.config.airFlow, case.config)
        rows.append(dict(label=label, wet_mass_kg=g.wetMass, dry_mass_kg=g.dryMass,
                         air_dp_Pa=z.airPressureDrop, liquid_dp_Pa=z.liquidPressureDrop,
                         Tmax_C=float(result.states[:, :20].max()),
                         spread_K=float(np.ptp(result.states[:, :20], axis=1).max()),
                         total_energy_J=float(energy[-1]),
                         switch_times_s=result.schedule.switch_times_s.tolist()))
        axes[0, 0].plot(result.time, result.states[:, :20].max(axis=1), label=label)
        axes[0, 1].plot(result.time, np.ptp(result.states[:, :20], axis=1), label=label)
        axes[1, 0].plot(result.time, energy / 1000, label=label)
        axes[1, 1].plot(result.time, result.metrics[:, 7], label=label)
    for ax, ylabel in zip(axes.flat, ['Battery Tmax (degC)', 'Battery spread (K)',
                                     'Modeled mission energy (kJ)', 'Radiator heat transfer (W)']):
        ax.set_xlabel('Time (s)')
        ax.set_ylabel(ylabel)
        ax.grid(alpha=.2)
        ax.legend()
    fig.savefig(ROOT / 'out/C0024/radiator_mission_comparison.png', dpi=180)
    plt.close(fig)
    (ROOT / 'out/C0024/radiator_mission_comparison.json').write_text(json.dumps(rows, indent=2), encoding='utf-8')
    return rows


if __name__ == '__main__':
    size_radiator()
