"""C0010R08. Replay both controlled outlets over nine paired missions."""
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


from cases.C0023.current_sensitivity import simulate, simulation_inputs, P
from cases.C0026.flight_profile import DT, V


def mission_profiles(base, history, folder):
    inputs = pd.read_excel(ROOT / 'data/missions/PARK25_1764s.xlsx', sheet_name='Stages')
    profiles = {}
    records = []
    for key in ['short', 'baseline', 'long']:
        settings = getattr(history.settings.MISSIONS, key)
        durations = DT.copy()
        durations[3] += settings.cruise_s - history.settings.MISSIONS.baseline.cruise_s
        durations[6] = settings.hover_s
        phase = np.repeat(np.arange(8), durations)
        time = np.arange(len(phase)+1)
        speed = np.interp(time, np.r_[0, durations.cumsum()], V/3.6)
        args = (*simulation_inputs(time, speed)[:3], phase)
        cp = simulate(*args, demand=inputs.demand_kW.to_numpy()[phase])
        amps = cp.groupby('stage', sort=False).I_A.transform('mean').to_numpy()
        matched = simulate(*args, prescribed=amps)
        ends = durations.cumsum()-1
        np.testing.assert_allclose(matched.SOC_end.iloc[ends], cp.SOC_end.iloc[ends], atol=1e-12, rtol=0)
        heat = matched.q_W.to_numpy()
        if key == 'baseline':
            np.testing.assert_allclose(speed, base.mission.speed)
            np.testing.assert_allclose(heat, base.mission.heat[:-1], rtol=0, atol=1e-11)
        profiles[key] = time, speed, heat
        records.append(pd.DataFrame(dict(mission=key, time_s=time[:-1], speed_m_s=speed[:-1],
                                         stage=matched.stage, demand_kW=cp.power_kW, CP_A=cp.I_A,
                                         matched_A=amps, rate_C=amps/P.capacity_Ah,
                                         SOC_end=matched.SOC_end, heat_W=heat)))
    pd.concat(records).to_csv(folder / 'C0010R08_missions.csv', index=False)
    return profiles


def compare_systems():
    base = load_liquid_loop_case(ROOT / 'cases/C0024/exchange')
    objects = load_case(ROOT, 'cases/C0004/case.json').objects
    limits = objects.evaluation
    module = objects.air_module
    history = load_case(ROOT, 'cases/C0010/history_R02.json')
    folder = ROOT / 'out/C0010'
    folder.mkdir(parents=True, exist_ok=True)
    profiles = mission_profiles(base, history, folder)
    candidates = pd.read_excel(ROOT / 'data/C0004/C0004R07_gap_MOO.xlsx', sheet_name='2.25 m_s')
    selected = candidates.loc[candidates['rank'].eq(1)].squeeze()
    variants = [('reference', module.gap_m*1000, module.velocity_m_s),
                ('extended', selected.s_gap_mm, selected.V_air_m_s)]
    rows = []
    for key, (time, speed, heat) in profiles.items():
        for ambient in (20, 25, 35):
            for variant, mm, velocity in variants:
                gap = mm / 1000
                design = AirOutlet(objects, base, velocity, gap, module.inlet_temperature_C)
                model = AirOutlet(objects, base, velocity, gap, ambient, design.small_area_m2)
                ac = summarize(model, model.simulate(speed[:-1], heat))
                ac.update(gap_mm=mm, pump_J=0., velocity_m_s=velocity)
                ac['heat_residual_J'] *= model.bank.transverse
                append(rows, key, ambient, time[-1], 'AC', variant, ac, limits)
            lc = liquid(base, time, speed, heat, ambient)
            append(rows, key, ambient, time[-1], 'LC', 'fixed_core', lc, limits)
    table = pd.DataFrame(rows)
    assert len(table) == 27 and not table.duplicated(['mission','ambient_C','variant']).any()
    table.to_csv(folder / 'C0010R08_outlet.csv', index=False)
    return table


def append(rows, key, ambient, duration, system, variant, item, limits):
    np.testing.assert_allclose(item['total_J'], item['pump_J'] + item['fan_J'] + item['propulsion_J'])
    feasible = item['Tmax_C'] <= limits.maximum_temperature_C and item['spread_K'] <= limits.maximum_spread_K
    rows.append(dict(mission=key, ambient_C=ambient, duration_s=duration,
                     system=system, variant=variant, feasible=feasible, **item))


def liquid(base, time, speed, heat, ambient):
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
    return lc


if __name__ == '__main__':
    print(compare_systems()[['mission', 'ambient_C', 'system', 'feasible', 'fan_on_s', 'total_J']].to_string(index=False))
