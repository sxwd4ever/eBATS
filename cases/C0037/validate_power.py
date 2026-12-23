"""Check physical limits, time resolution and the two documented efficiency variants."""
from dataclasses import replace
import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from cases.C0012.power_model import Aircraft, atmosphere, mission, power, replay

ROOT = Path(__file__).resolve().parents[2]


def run():
    out = ROOT/'out/C0037'
    rows = []
    stage_rows = []
    for legacy, durations in [(True,[6,30,144,1380,144,30,180,6]),
                              (False,[12,30,140,1220,140,30,180,12])]:
        for dt in [1., .5, .25, .125]:
            trace = mission(durations, dt, legacy)
            for efficiency in [.92,.95]:
                aircraft = Aircraft(lift_motor_efficiency=efficiency)
                x = replay(trace, aircraft)[:, :2].sum(axis=1)
                plus = replay(trace, replace(aircraft,mass_kg=3176))[:, :2].sum(axis=1)
                minus = replay(trace, replace(aircraft,mass_kg=3174))[:, :2].sum(axis=1)
                km = (plus-minus) @ trace.dt_s / 2
                rows.append(dict(duration_s=sum(durations),dt_s=dt,motor_efficiency=efficiency,
                                 energy_kWh=float(x @ trace.dt_s / 3600),km_kJ_kg=float(km)))
                if dt == .25:
                    for phase, value in pd.Series(x).groupby(trace.phase).mean().items():
                        stage_rows.append(dict(duration_s=sum(durations),motor_efficiency=efficiency,
                                               phase=phase,power_kW=value))
    # Cruise lift is fully wing borne. Its mass derivative is twice induced
    # drag power divided by baseline mass; parasitic power is mass independent.
    rho, _ = atmosphere(457)
    aircraft = Aircraft()
    speed = 241/3.6
    weight = aircraft.mass_kg*9.80665
    q = .5*rho*speed**2
    area = 21.114327272727273
    cl = weight/(q*area)
    induced = q*area*cl**2/(np.pi*.8*11)*speed/aircraft.propulsion_efficiency/1000
    low = power(4,speed,0,0,457,replace(aircraft,mass_kg=3174))
    high = power(4,speed,0,0,457,replace(aircraft,mass_kg=3176))
    assert low[0] == high[0] == 0
    np.testing.assert_allclose((high[1]-low[1])/2, 2*induced/aircraft.mass_kg, rtol=1e-9)
    frame = pd.DataFrame(rows)
    current = frame.query('duration_s==1764 and motor_efficiency==0.92').set_index('dt_s')
    assert abs(current.loc[.25,'km_kJ_kg']/current.loc[.125,'km_kJ_kg']-1)<1e-4
    assert abs(current.loc[.25,'energy_kWh']/current.loc[.125,'energy_kWh']-1)<1e-5
    with pd.ExcelWriter(out/'power_validation.xlsx',engine='openpyxl') as writer:
        frame.to_excel(writer,sheet_name='Convergence',index=False)
        pd.DataFrame(stage_rows).to_excel(writer,sheet_name='Stage power',index=False)
    stages = pd.read_excel(out/'sensitivity.xlsx',sheet_name='Stages')
    fig, axes = plt.subplots(1,2,figsize=(11,4.2),layout='constrained')
    idx = np.arange(8)
    axes[0].bar(idx-.19,stages.demand_kW,.38,label='Park task reference',color='#8da6b6')
    axes[0].bar(idx+.19,stages.estimate_kW,.38,label='C0012 library equations',color='#087c78')
    axes[0].set(xlabel='Mission phase',ylabel='Mean electrical power (kW)',
                title='1764 s task, 3175 kg')
    axes[0].set_xticks(idx,list('ABCDEFGH'))
    axes[0].legend(fontsize=8)
    axes[1].plot(current.index,current.km_kJ_kg,'o-',color='#087c78')
    axes[1].set(xlabel='Integration step (s)',ylabel='Mass sensitivity (kJ/kg)',
                title='Fixed trajectory and efficiencies',ylim=(126.35,126.38))
    axes[1].ticklabel_format(axis='y',style='plain',useOffset=False)
    for ax in axes:
        ax.grid(axis='y',alpha=.15)
        ax.set_axisbelow(True)
    target=ROOT/'doc/C0037/assets'
    target.mkdir(parents=True,exist_ok=True)
    fig.savefig(target/'C0037_power_validation.png',dpi=180)
    fig.savefig(out/'power_validation.pdf')
    plt.close(fig)
    print(frame.to_string(index=False))
    return frame


if __name__ == '__main__':
    run()
