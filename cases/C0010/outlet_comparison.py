"""C0010R07. Replay both controlled outlets over nine paired missions."""
from copy import deepcopy
from pathlib import Path
import sys

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from cases.C0024.review_radiator import axial_trace
from lib.air_outlet import AirOutlet, intervals, summarize
from lib.config_io import load_case
from lib.lc_loop_full import load_liquid_loop_case, simulate_liquid_loop


def compare_systems():
    base = load_liquid_loop_case(ROOT / 'cases/C0024/exchange')
    objects = load_case(ROOT, 'cases/C0004/case.json').objects
    limits = objects.evaluation
    module = objects.air_module
    history = load_case(ROOT, 'cases/C0010/history_R02.json')
    folder = ROOT / 'data/C0010'
    source = pd.read_excel(folder / 'C0010R02_PARK25_ACLC_INTG_1D_EVAL.xlsx', sheet_name='Heat_generation')
    previous = pd.read_csv(folder / 'C0010R05_AC_LC_components.csv')
    candidates = pd.read_excel(ROOT / 'data/C0004/C0004R06_gap_MOO.xlsx', sheet_name='Seven gaps')
    gap = candidates.loc[candidates['rank'].eq(1), 's_gap_mm'].item() / 1000
    design = AirOutlet(objects, base, module.velocity_m_s, gap, module.inlet_temperature_C)
    rows = []
    for pair in previous.itertuples(index=False):
        key = pair.Mission_key
        ambient = pair.Ambient_C
        mission = getattr(history.settings.MISSIONS, key)
        samples = source.loc[(source.Mission_key == key) & (source.used_for_integration == 1)]
        heat = samples.Q_cell_W.to_numpy()
        np.testing.assert_array_equal(samples.time_s, np.arange(pair.Duration_s))
        bounds = np.cumsum([0, 6, 30, 144, mission.cruise_s, 144, 30, mission.hover_s + 6])
        assert bounds[-1] == pair.Duration_s
        time = np.arange(pair.Duration_s + 1)
        speed = np.interp(time, bounds, [0, 0, 190/3.6, 241/3.6, 241/3.6, 190/3.6, 0, 0])
        if key == 'baseline':
            np.testing.assert_allclose(speed, base.mission.speed, atol=1e-9)
            np.testing.assert_allclose(heat, base.mission.heat[:-1], atol=1e-9)

        model = AirOutlet(objects, base, module.velocity_m_s, gap, ambient, design.small_area_m2)
        ac = summarize(model, model.simulate(speed[:-1], heat))
        case = deepcopy(base)
        case.config.ambientTemperature = ambient
        case.config.initialTemperature = ambient
        case.mission.time = time
        case.mission.speed = speed
        case.mission.heat = np.r_[heat, 0.]
        result = simulate_liquid_loop(case)
        metrics = result.metrics[:-1]
        assert np.max(np.abs(metrics[:, 15:17])) < 1e-6
        schedule = result.schedule
        fan_on = schedule.fan_speed_fraction[:-1] > 0
        face_area = case.config.width * case.config.height
        peak, mean, global_spread = axial_trace(case, schedule).max(axis=0)
        lc = dict(plate=case.config.coldplate.designRevision, small_m2=case.config.exitArea, large_m2=face_area, pitch_method='not_applicable',
                  max_fraction=schedule.fan_speed_fraction[:-1].max(),
                  max_velocity=schedule.air_mass_flow_kg_s[:-1].max() / (case.config.rhoAir * face_area),
                  pressure_residual_Pa=np.abs(metrics[:, 16]).max(),
                  heat_residual_J=np.abs(metrics[:, 15]).max(),
                  pump_J=metrics[:, 10].sum(), fan_J=metrics[:, 11].sum(),
                  propulsion_J=metrics[:, 13].sum(), total_J=metrics[:, 14].sum(),
                  fan_intervals_s=intervals(fan_on),
                  fan_on_s=int(fan_on.sum()),
                  switch_s=' '.join(str(int(t)) for t in schedule.switch_times_s),
                  peak_Pa=schedule.fan_pressure_Pa[:-1].max(), peak_W=metrics[:, 11].max(),
                  Tmax_C=peak, spread_K=mean, global_spread_K=global_spread)
        ac['gap_mm'] = gap * 1000
        ac['pump_J'] = 0.
        ac['heat_residual_J'] *= model.bank.transverse
        for system, item in [('AC', ac), ('LC', lc)]:
            np.testing.assert_allclose(item['total_J'], item['pump_J'] + item['fan_J'] + item['propulsion_J'])
            feasible = item['Tmax_C'] <= limits.maximum_temperature_C and item['spread_K'] <= limits.maximum_spread_K
            rows.append(dict(mission=key, ambient_C=ambient, duration_s=pair.Duration_s,
                             system=system, feasible=feasible, **item))
    table = pd.DataFrame(rows)
    assert len(table) == 18 and not table.duplicated(['mission', 'ambient_C', 'system']).any()
    table.to_csv(folder / 'C0010R07_outlet.csv', index=False)
    return table


if __name__ == '__main__':
    print(compare_systems()[['mission', 'ambient_C', 'system', 'feasible', 'fan_on_s', 'total_J']].to_string(index=False))
