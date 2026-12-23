"""Independent Park 2025 Fig. 10 audit. Never writes shared inputs."""
from pathlib import Path
import sys

import CoolProp.CoolProp as CP
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from cases.C0023.current_sensitivity import P, ENTROPY, resistances
from cases.C0026.flight_profile import DT, DOC, NAME, OUT
from lib.config_io import load_case
from lib.lc_loop_full import load_liquid_loop_case
from lib.air_outlet import AirOutlet
from lib.BTMS_model import select_correction_factor, zukauskas_nusellet

objects = load_case(ROOT, 'cases/C0004/case.json').objects
loop = load_liquid_loop_case(ROOT/'cases/C0024/case.json')
air = AirOutlet(objects, loop, 1.5, .0045, 25)
b = objects.battery
D = b.diameter_m
A = np.pi*D*b.height_m
C = b.mass_kg*b.specific_heat_J_kg_K
N = air.bank.rows
cells = N*air.bank.transverse*P.modules
mdot = air.rho*air.large_area_m2*1.5/air.bank.transverse
power = pd.read_excel(ROOT/'data/missions'/f'{NAME}.xlsx', sheet_name='Stages').demand_kW.to_numpy()
heat = loop.mission.heat[:-1]
grid = np.linspace(20, 65, 451)
properties = [CP.PropsSI(key, 'T', grid+273.15, 'P', objects.boundary.pressure_Pa, objects.air.fluid)
              for key in ('D','V','L','C','Prandtl')]


def cooling(temp, velocity, park, inlet_C=25., lane_mdot=mdot):
    if not park:
        re = air.rho*velocity*D/air.mu
        pr = air.cp*air.mu/air.k
        h = zukauskas_nusellet(re, pr, select_correction_factor(N, re), pr)*air.k/D
        return h, re

    # Eq. 21, ST = SD = 1.25 D. Per-column correction from Table 3.
    assert temp.min() >= grid[0] and temp.max() <= grid[-1]
    surface_pr = np.interp(temp, grid, properties[-1])
    inlet = inlet_C
    duties = []
    coeff = []
    reynolds = []
    for wall, ps in zip(temp, surface_pr):
        outlet = inlet
        for _ in range(16):
            tm = (outlet+inlet)/2
            rho, mu, k, cp, pr = [np.interp(tm, grid, prop) for prop in properties]
            re = rho*velocity*5*D/mu
            assert 1000 < re < 2e5
            nu = .619*.35*re**.6*pr**.36*(pr/ps)**.25*(2/np.sqrt(3))**.2
            h = nu*k/D
            # Eq. 23-24 for an isothermal wall, including zero temperature approach.
            capacity_rate = lane_mdot*(velocity/1.5)*cp
            next_out = inlet + (wall-inlet)*(-np.expm1(-h*A/capacity_rate))
            if abs(next_out-outlet) < 1e-10:
                break
            outlet = next_out
        else:
            raise ArithmeticError('Air outlet did not converge')
        duties.append(capacity_rate*(next_out-inlet))
        coeff.append(h)
        reynolds.append(re)
        inlet = next_out
    return np.array(duties), np.mean(coeff), np.mean(reynolds)


def replay(label, coupled=True, park=True, steps=None, all_stages=False, demand=power,
           correction=0, park_inlet_C=25.):
    temp = np.full(N, 25.)
    soc = np.ones(N)
    vp = np.zeros(N)
    log = []
    columns = []
    speeds = air.simulate(loop.mission.speed[:-1], heat).face_m_s.to_numpy()
    inlet_rho = CP.PropsSI('D','T',park_inlet_C+273.15,'P',objects.boundary.pressure_Pa,objects.air.fluid)
    lane_mdot = mdot*inlet_rho/air.rho
    offset = 0
    for j, length in enumerate(DT):
        count = steps or length
        dt = length/count
        for i in range(count):
            tick = offset+i
            h = re = 0.
            qcool = np.zeros(N)
            before = temp.copy()
            if coupled:
                r, rp = np.array([resistances(x, t) for x, t in zip(soc, temp)]).T
                voc = 3.43*np.exp(.1938*soc) - .5517*np.exp(-5.0321*soc)
                u = voc-vp-P.alpha_ohm*P.capacity_Ah
                target = 1000*demand[j]/cells
                amps = 2*target/(u+np.sqrt(u*u-4*r*target))
                volts = u-r*amps
                rate = amps/P.capacity_Ah
                np.testing.assert_allclose(amps*volts, target, atol=1e-11, rtol=0)
                irr = amps*(voc-volts)
                rev = -amps*(temp+273.15)*np.polyval(ENTROPY,soc)*1e-3
                q = irr+rev
                rp *= np.exp(P.beta*rate)
                decay = np.exp(-dt/(P.polarization_F*rp))
                vp = vp*decay+amps*rp*(1-decay)
                soc -= dt*rate/3600
                assert 0 <= soc.min() <= soc.max() <= 1
                electric = dict(V=volts.mean(), efficiency=(target/(target+q)).mean(),
                                C_rate=rate.mean(), max_C_rate=rate.max(), DoD=1-soc.mean(),
                                irr_J=irr.mean()*dt, rev_J=rev.mean()*dt)
            else:
                assert dt == 1
                q = np.full(N, heat[tick])
                electric = {}

            if j == 3 or all_stages:
                if park:
                    velocity = speeds[tick] if all_stages else 1.5
                    qcool, h, re = cooling(temp, velocity, True, park_inlet_C, lane_mdot)
                else:
                    assert dt == 1
                    v = speeds[tick]
                    h, re = cooling(temp, v, False)
                    if correction:
                        re *= 5
                        pr = air.cp*air.mu/air.k
                        eps = select_correction_factor(1 if correction >= 2 else N, re)
                        nu = zukauskas_nusellet(re, pr, eps, pr)
                        if correction == 3:
                            nu = eps*.35*re**.6*pr**.36*(2/np.sqrt(3))**.2
                        h = nu*air.k/D
                    rate_air = mdot*v/1.5*air.cp
                    inlet = 25.
                    for n in range(N):
                        qcool[n] = (temp[n]+q[n]/C-inlet)/(1/(h*A)+1/C+.5/rate_air)
                        inlet += qcool[n]/rate_air
            temp += (q-qcool)*dt/C
            residual = C*(temp-before)-(q-qcool)*dt
            assert np.abs(residual).max() < 1e-9
            log.append(dict(case=label, phase=P.phase[j], end_s=offset+(i+1)*dt, dt_s=dt,
                            heat_J=q.mean()*dt, removed_J=qcool.mean()*dt, mean_C=temp.mean(),
                            peak_C=temp.max(), low_C=temp.min(), spread_K=np.ptp(temp),
                            h_W_m2K=h, Re=re, **electric))
        offset += length
        columns.extend(dict(case=label, phase=P.phase[j], column=n+1, T_C=t)
                       for n,t in enumerate(temp))
    return pd.DataFrame(log), pd.DataFrame(columns)


def run():
    cases = [replay('A', False, False, all_stages=True), replay('B', False, False),
             replay('C', True, False), replay('D', True, True), replay('E', True, True, 20),
             replay('F', True, True, 20, demand=np.array(P.power_kW)),
             replay('G', False, True), replay('H', False, True, all_stages=True),
             replay('I', True, False, correction=1), replay('J', True, False, correction=2),
             replay('K', True, False, correction=3), replay('L', True, True, all_stages=True)]
    original = air.simulate(loop.mission.speed[:-1], heat)
    np.testing.assert_allclose(cases[0][0].peak_C, original.Tmax_end_C, atol=1e-10, rtol=0)
    np.testing.assert_allclose(cases[0][0].spread_K, original.spread_end_K, atol=1e-10, rtol=0)
    traces = pd.concat([pair[0] for pair in cases], ignore_index=True)
    columns = pd.concat([pair[1] for pair in cases], ignore_index=True)
    rows = []
    for (label, phase), d in traces.groupby(['case','phase'], sort=False):
        row = dict(case=label, phase=phase, end_s=d.end_s.iloc[-1], mean_step_C=d.mean_C.mean(),
                   heat_J=d.heat_J.sum(), removed_J=d.removed_J.sum(), h=d.h_W_m2K.mean(), Re=d.Re.mean())
        for name in ['peak_C','mean_C','low_C','spread_K','DoD']:
            row[name] = d[name].iloc[-1]
        for name in ['V','efficiency','C_rate']:
            row[name] = d[name].mean()
        rows.append(row)
    stages = pd.DataFrame(rows)
    # Approximate marker centres in Fig. 10b, not measured time histories.
    ref = pd.DataFrame(dict(phase=P.phase, V=[3.84,3.87,3.95,3.80,3.69,3.54,3.30,3.16],
                            efficiency=[.925,.937,.962,.965,.982,.945,.906,.902],
                            C_rate=[3.61,2.96,1.47,1.10,.41,1.99,4.08,4.07],
                            DoD=[.01,.03,.07,.28,.47,.48,.60,.71],
                            mean_step_C=[25.6,27.3,29.3,26.8,26.2,26.6,37.4,47.1]))
    compare = stages.query("case=='E'").reset_index(drop=True).copy()
    for key in ['V','efficiency','C_rate','mean_step_C','DoD']:
        model = compare[key] if key != 'DoD' else traces.query("case=='E'").groupby('phase',sort=False).DoD.mean().to_numpy()
        compare['avg_'+key] = model
        compare['fig_'+key] = ref[key]
        compare['delta_'+key] = model-ref[key]
    summary = []
    for label,d in traces.groupby('case',sort=False):
        total = d.heat_J.sum()
        loss = d.removed_J.sum()
        np.testing.assert_allclose(total-loss,C*(d.mean_C.iloc[-1]-25),atol=1e-8,rtol=0)
        summary.append(dict(case=label, Q_J=total, removed_J=loss, peak=d.peak_C.max(),
                            end_spread=d.spread_K.iloc[-1], peak_s=d.end_s.iloc[d.peak_C.argmax()],
                            spread_s=d.end_s.iloc[d.spread_K.argmax()],
                            end_mean=d.mean_C.iloc[-1], end_low=d.low_C.iloc[-1],
                            spread=d.spread_K.max(), DoD=d.DoD.iloc[-1], Cmax=d.max_C_rate.max(),
                            h=d.loc[d.phase=='Cruise','h_W_m2K'].mean(),
                            Re=d.loc[d.phase=='Cruise','Re'].mean()))
    summary = pd.DataFrame(summary)
    print(summary.round(5).to_string(index=False))
    print(compare[['phase','avg_V','avg_efficiency','avg_C_rate','avg_DoD','avg_mean_step_C','mean_C','heat_J']].round(4).to_string(index=False))
    print(stages.query("phase=='Cruise'")[['case','mean_C','heat_J','removed_J']])
    OUT.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(OUT/'C0026R02_coupling.xlsx',engine='openpyxl') as writer:
        for name, data in [('Summary',summary),('Fig10b',compare),('Stages',stages),('Columns',columns),('History',traces)]:
            data.to_excel(writer,sheet_name=name,index=False,freeze_panes=(1,2))
            sheet = writer.sheets[name]
            sheet.auto_filter.ref = sheet.dimensions
            for col in sheet.columns:
                sheet.column_dimensions[col[0].column_letter].width = max(16,len(col[0].value)+2)
    fig,axes = plt.subplots(1,2,figsize=(11,4.5),layout='constrained')
    for name,desc in [('A','A  Current design'),('B','B  Cruise only'),('C','C  Coupled ECM'),
                      ('D','D  Park cooling'),('E','E  20 steps/stage'),('H','H  All-stage, Park heat transfer')]:
        d = traces.loc[traces.case==name]
        axes[0].plot(d.end_s,d.peak_C,label=desc,ls='--' if name=='E' else '-')
        z = columns.loc[(columns.case==name)&(columns.phase=='Landing')]
        axes[1].plot(z.column,z.T_C,ls='--' if name=='E' else '-')
    axes[0].legend(fontsize=8)
    axes[0].set(xlabel='Mission time (s)',ylabel='Peak cell temperature (°C)')
    axes[1].scatter([1,20],[46.1,49.3],marker='x',color='black',label='Fig. 10b endpoints (approx.)')
    axes[1].axhline(47.7,ls=':',color='gray',label='Fig. 10b mean')
    axes[1].legend(fontsize=8)
    axes[1].set(xlabel='Column index',ylabel='Landing end temperature (°C)',xticks=[1,5,10,15,20])
    for ax in axes:
        ax.grid(alpha=.2)
    fig.savefig(OUT/'C0026R02_coupling.png',dpi=160)
    plt.close(fig)


if __name__ == '__main__':
    run()
