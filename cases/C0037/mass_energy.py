"""Independent mass sensitivity using the existing C0012 Power equations."""
from cases.C0012.power_model import Aircraft, mission, replay
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent


def calculate_sensitivity():
    """Compute k_m from pinned model inputs, independently of ranking tables."""
    p = SimpleNamespace(**json.loads((HERE / 'case.json').read_text()))
    source = ROOT / 'data/C0012/power_source.json'
    stages = pd.read_excel(ROOT / 'data/missions/PARK25_1764s.xlsx', sheet_name='Stages')
    assert stages.duration_s.sum() == 1764
    trace = mission(stages.duration_s, p.integration_step_s, legacy=False)

    def powers(mass):
        aircraft = Aircraft(mass, p.lift_motor_efficiency, p.lift_esc_efficiency, p.propulsion_efficiency)
        return replay(trace, aircraft)[:, :2].sum(axis=1)

    baseline = powers(p.mass_kg)
    stages['estimate_kW'] = pd.Series(baseline).groupby(trace.phase).mean().to_numpy()
    stages['estimate_kWh'] = stages.estimate_kW * stages.duration_s / 3600
    trace['estimate_kW'] = baseline
    checks = []
    for step in p.perturbation_kg:
        derivative = (powers(p.mass_kg + step) - powers(p.mass_kg - step)) / (2 * step)
        km = derivative @ trace.dt_s
        checks.append(dict(step_kg=step,km_kJ_kg=km))
    km = checks[1]['km_kJ_kg']
    np.testing.assert_allclose([c['km_kJ_kg'] for c in checks], km, rtol=1e-4)
    summary = dict(km_kJ_kg=km, approximate_energy_kWh=float(stages.estimate_kWh.sum()),
                   park_demand_kWh=float(stages.demand_kWh.sum()),
                   reference_scaled_km_kJ_kg=float(stages.demand_kWh.sum()*3600/p.mass_kg),
                   model="C0012 source-reviewed Python replay, no MATLAB time-history comparison",
                   trajectory="1764 s fixed stage-linear horizontal speed and integrated vertical speed",
                   source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                   input_sha256={str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
                                 for path in [HERE/'case.json', ROOT/'cases/C0012/power_model.py',
                                              source, ROOT/'data/missions/PARK25_1764s.xlsx', Path(__file__)]})
    return summary, stages, trace, checks


def sensitivity_summary():
    """Recompute instead of treating an ignored out/summary.json as an input."""
    return calculate_sensitivity()[0]


def run():
    summary, stages, trace, checks = calculate_sensitivity()
    km = summary['km_kJ_kg']
    p = SimpleNamespace(**json.loads((HERE / 'case.json').read_text()))
    sources = ROOT / 'doc/shared/C0003R08_C0004R07_objectives.xlsx'
    groups = {'AC_49': ['plate_kg', 'total_kJ', 'peak_C', 'cell_spread_K'],
              'LC_stage1': ['mass_kg', 'pump_J', 'peak_C', 'mean_spread_K'],
              'LC_28x70': ['mass_kg', 'pump_J', 'peak_C', 'mean_spread_K'],
              'LC_24x65': ['mass_kg', 'pump_J', 'peak_C', 'mean_spread_K']}
    out = ROOT / 'out/C0037'
    out.mkdir(parents=True, exist_ok=True)
    liquid_rescan = out / 'LC_32x70.csv'
    if liquid_rescan.exists():
        groups['LC_32x70'] = groups['LC_28x70']
    summaries = []
    with pd.ExcelWriter(out / 'sensitivity.xlsx', engine='openpyxl') as writer:
        stages.to_excel(writer, sheet_name='Stages', index=False)
        trace.to_excel(writer, sheet_name='Trajectory', index=False)
        pd.DataFrame(checks).to_excel(writer, sheet_name='Derivative', index=False)
        for name, columns in groups.items():
            data = pd.read_csv(liquid_rescan) if name == 'LC_32x70' else pd.read_excel(sources, sheet_name=name)
            values = data[columns].to_numpy(float)
            span = np.ptp(values, axis=0)
            energy_factor = 1 if name == 'AC_49' else 1000
            coefficient = km * span[0] / (span[1] / energy_factor)
            reference_km = stages.demand_kWh.sum() * 3600 / p.mass_kg
            reference_coefficient = reference_km * span[0] / (span[1] / energy_factor)
            z = (values - values.min(axis=0)) / span
            data['lambda_m'] = coefficient
            data['J_weighted'] = np.maximum(z[:, 0] * coefficient, z[:, 1:].max(axis=1))
            data['rank_weighted'] = data.J_weighted.rank(method='min')
            data['lambda_reference'] = reference_coefficient
            data['J_reference'] = np.maximum(z[:, 0] * reference_coefficient, z[:, 1:].max(axis=1))
            data['rank_reference'] = data.J_reference.rank(method='min')
            data = data.sort_values('J_weighted')
            data.to_excel(writer, sheet_name=name, index=False)
            summaries.append(dict(group=name,lambda_m=coefficient,
                                  winner=str(data.iloc[0,0]),J=float(data.iloc[0].J_weighted),
                                  reference_lambda=reference_coefficient,
                                  reference_winner=str(data.loc[data.J_reference.idxmin()].iloc[0])))
    summary['input_sha256'][str(sources.relative_to(ROOT))] = hashlib.sha256(sources.read_bytes()).hexdigest()
    summary['groups'] = summaries
    (out / 'summary.json').write_text(json.dumps(summary, indent=2), encoding='utf8')
    print(json.dumps(summary, indent=2))
    return summary


if __name__ == '__main__':
    run()
