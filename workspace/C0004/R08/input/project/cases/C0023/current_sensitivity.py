"""REF current assumption audit. No edits to the nominal heat source or shared inputs."""
from pathlib import Path
from types import SimpleNamespace
import json
import sys

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from lib.air_outlet import AirOutlet
from lib.config_io import load_case
from lib.BTMS_model import coldplate_axial_step, radiator_step
from lib.lc_loop_full import load_liquid_loop_case, OutletAreaController

P = SimpleNamespace(**json.loads(Path(__file__).with_name('current_settings.json').read_text()))
ENTROPY = json.loads((ROOT/'cases/C0023/settings.json').read_text())['coefficients_mV_K']


def resistances(x, T):
    # UDF base fits, before C-rate correction. Interpolation clamps outside the table.
    knots = [20, 30, 45, 60]
    r = [.0697*np.exp(-12.4547*x)+.0219*np.exp(.1674*x),
         .0470*np.exp(-17.2961*x)+.0222*np.exp(.1087*x),
         .0446*np.exp(-17.4001*x)+.0219*np.exp(.0766*x),
         .0448*np.exp(-18.6274*x)+.0225*np.exp(.1070*x)]
    rp = [.0592-.0356*x, .0485-.0306*x, .0451-.0260*x, .0447-.0296*x]
    return np.interp(T, knots, r), np.interp(T, knots, rp)


def simulate(case, air, schedule, phase, *, demand=None, prescribed=None, heat=None):
    c = case.config
    b = c.coldplate
    cells = P.modules*b.numSegments*b.transverseCells
    T = np.full((64, b.numSegments), float(c.initialTemperature))
    mix = c.initialTemperature
    soc = 1.
    vp = np.zeros_like(T)
    records = []
    assert sum(x is not None for x in (demand, prescribed, heat)) == 1
    for k, j in enumerate(phase):
        if heat is None:
            r, rp = resistances(soc, T)
            voc = 3.43*np.exp(.1938*soc) - .5517*np.exp(-5.0321*soc)
            if demand is None:
                current = prescribed[k]
            else:
                # I*(alpha / C-rate) = alpha * capacity for positive discharge.
                u = voc - vp.mean() - P.alpha_ohm*P.capacity_Ah
                target = 1000*demand[k]/cells
                disc = u*u - 4*r.mean()*target
                if disc < 0 or u <= 0 or target <= 0:
                    raise ValueError(f'Infeasible discharge request at {k} s')
                current = 2*target/(u+np.sqrt(disc))

            rate = current/P.capacity_Ah
            voltage = voc - vp - current*(r + P.alpha_ohm/rate)
            power = current*voltage.mean()*cells/1000
            loss = current*(voc-voltage)
            rev = -current*(T+273.15)*np.polyval(ENTROPY, soc)*1e-3
            q = (loss+rev).mean()
            resistance = rp*np.exp(P.beta*rate)
            decay = np.exp(-1/(P.polarization_F*resistance))
            vp = vp*decay + current*resistance*(1-decay)
            soc -= rate/3600
            assert 0 <= soc <= 1
            electric = dict(I_A=current, V_cell=voltage.mean(), power_kW=power, SOC_end=soc,
                            irreversible_W=loss.mean(), reversible_W=rev.mean())
        else:
            q = heat[k]
            electric = {}

        # Same representative heat input for both cooling systems, as in C0010.
        T, water = coldplate_axial_step(T, q, c.liquidFlow, mix, c)
        rad = radiator_step(water[-1], schedule.air_inlet_temperature_C[k], c.liquidFlow,
                            schedule.air_mass_flow_kg_s[k], c)
        mix += c.liquidFlow*(rad.liquidOut-mix)/c.coolantInventory
        records.append(dict(start_s=k, stage=P.phase[j], **electric, q_W=q,
                            LC_peak_C=T.max(), LC_mean_K=np.ptp(T.mean(axis=0)), LC_global_K=np.ptp(T)))

    d = pd.DataFrame(records)
    if demand is not None:
        np.testing.assert_allclose(d.power_kW,demand,rtol=0,atol=1e-9)
    ac = air.simulate(case.mission.speed[:-1],d.q_W.to_numpy())
    d['AC_peak_C'] = ac.Tmax_end_C
    d['AC_mean_K'] = ac.spread_end_K
    return d


def summarize(d):
    out = dict(heat_J=d.q_W.sum(), max_heat_W=d.q_W.max())
    if 'I_A' in d:
        out.update(I_min=d.I_A.min(), I_mean=d.I_A.mean(), I_max=d.I_A.max(),
                   V_min=d.V_cell.min(), SOC_end=d.SOC_end.iloc[-1], supply_kWh=d.power_kW.sum()/3600,
                   irreversible_J=d.irreversible_W.sum(), reversible_J=d.reversible_W.sum())
    for field in ['AC_peak_C','AC_mean_K','LC_peak_C','LC_mean_K','LC_global_K']:
        out[field] = d[field].max()
    return out


def simulation_inputs(time=None, speed=None):
    case = load_liquid_loop_case(ROOT/'cases/C0024/history_R02.json')
    if time is not None:
        case.mission = SimpleNamespace(time=time, speed=speed)
    c = case.config
    np.testing.assert_allclose(np.diff(case.mission.time),1)
    schedule = OutletAreaController(c,case.outletSettings).schedule(case.mission)
    objects = load_case(ROOT,'cases/C0004/history_R06.json').objects
    gap = pd.read_excel(ROOT/'data/C0004/C0004R06_gap_MOO.xlsx',sheet_name='Seven gaps')
    air = AirOutlet(objects,case,1.5,gap.loc[gap['rank'].eq(1),'s_gap_mm'].item()/1000,25)
    axial = load_case(ROOT,'cases/C0009/case.json').settings.AXIAL_SETTINGS
    b = c.coldplate
    b.cellDiameter = objects.battery.diameter_m
    b.cellHeight = objects.battery.height_m
    b.cellAxialConductivity = axial.cell_axial_conductivity_W_m_K
    b.timThickness = axial.tim_thickness_m
    b.timConductivity = axial.tim_conductivity_W_m_K
    assert axial.nodes_per_cell == 64

    return case, air, schedule, objects.stages.stages


def run():
    case, air, schedule, stages = simulation_inputs()
    phase = np.concatenate([np.full(int(t['end_s']-t['start_s']),i) for i,t in enumerate(stages)])
    assert len(phase) == len(case.mission.time)-1 == 1920
    args = case,air,schedule,phase
    demand = np.array(P.power_kW)[phase]
    original = np.array(P.C_rate)[phase]*P.capacity_Ah
    excel = case.mission.heat[:-1]
    runs = {}
    runs['Excel'] = simulate(*args,heat=excel)
    runs['CC'] = simulate(*args,prescribed=original)
    runs['CP'] = simulate(*args,demand=demand)
    averages = runs['CP'].groupby('stage',sort=False).I_A.transform('mean').to_numpy()
    runs['Matched'] = simulate(*args,prescribed=averages)
    # Transfer only the relative within-stage current shape to the UDF charge budget.
    shaped = original*runs['CP'].I_A.to_numpy()/averages
    runs['ShapeCC'] = simulate(*args,prescribed=shaped)
    ends = np.r_[phase[1:]!=phase[:-1],True]
    np.testing.assert_allclose(runs['CP'].SOC_end[ends],runs['Matched'].SOC_end[ends],atol=1e-10,rtol=0)
    np.testing.assert_allclose(runs['ShapeCC'].SOC_end[ends],runs['CC'].SOC_end[ends],atol=1e-10,rtol=0)
    np.testing.assert_allclose(runs['CC'].SOC_end,np.loadtxt(ROOT/'data/C0010/SOC_1920s.out',skiprows=1)[1:,1],atol=1e-10)
    scale = P.figure_energy_kWh*3600/demand.sum()
    runs['Scaled128'] = simulate(*args,demand=demand*scale)
    runs['Excel_plus_delta'] = simulate(*args,heat=excel+runs['CP'].q_W-runs['CC'].q_W)
    runs['Excel_shape'] = simulate(*args,heat=excel+runs['ShapeCC'].q_W-runs['CC'].q_W)
    baseline = pd.read_csv(ROOT/'data/C0010/C0010R07_outlet.csv')
    for row in baseline.query("mission=='baseline' and ambient_C==25").itertuples():
        np.testing.assert_allclose(runs['Excel'][row.system+'_peak_C'].max(),row.Tmax_C,atol=1e-7,rtol=0)
    summary = pd.DataFrame({name:summarize(d) for name,d in runs.items()}).T
    rows = []
    for name,d in runs.items():
        for i,(label,group) in enumerate(d.groupby('stage',sort=False)):
            rows.append(dict(case=name,stage=label,seconds=len(group),table_kW=P.power_kW[i],**summarize(group)))
    stage = pd.DataFrame(rows)
    print(summary.round(5).to_string())
    print(stage.query("case in ['CC','CP','Matched']")[['stage','case','I_mean','I_min','I_max','heat_J']].round(4).to_string(index=False))
    comparisons = []
    for new, ref in [('ShapeCC','CC'), ('CP','Matched'), ('CP','CC'), ('Scaled128','CC'),
                     ('Excel_plus_delta','Excel'), ('Excel_shape','Excel')]:
        for field in ['I_A','q_W','AC_peak_C','AC_mean_K','LC_peak_C','LC_mean_K','LC_global_K']:
            if field not in runs[new]:
                continue
            delta = runs[new][field]-runs[ref][field]
            comparisons.append(dict(comparison=new+' minus '+ref,field=field,
                                    peak_difference=runs[new][field].max()-runs[ref][field].max(),
                                    min_delta=delta.min(),max_delta=delta.max(),
                                    max_abs=delta.abs().max(),interval_start_s=delta.abs().idxmax()))
    save(summary,stage,runs,pd.DataFrame(comparisons))


def save(summary,stage,runs,comparisons):
    folder = ROOT/'doc/C0023'
    folder.mkdir(exist_ok=True,parents=True)
    with pd.ExcelWriter(folder/'C0023R01_REF.xlsx',engine='openpyxl') as writer:
        for key,d in {'Summary':summary.rename_axis('case').reset_index(),'Stages':stage,
                      'Differences':comparisons,**runs}.items():
            d.to_excel(writer,sheet_name=key,index=False,freeze_panes=(1,2))
            sheet = writer.sheets[key]
            sheet.auto_filter.ref = sheet.dimensions
            for column in sheet.columns:
                sheet.column_dimensions[column[0].column_letter].width = max(17,len(column[0].value)+3)
    fig,axes = plt.subplots(2,2,figsize=(12,7),layout='constrained')
    for ax,key,label in zip(axes.flat,['I_A','q_W','AC_peak_C','LC_peak_C'],
                             ['Cell current (A)','Cell heat generation (W)','Air cooling (°C)','Liquid cooling (°C)']):
        for name,color in [('CC','#265d9a'),('CP','#c24720'),('Matched','#008678')]:
            d = runs[name]
            ax.plot(d.start_s+int('peak' in key),d[key],label=name,color=color,lw=1.6,
                    ls='--' if name=='Matched' else '-')
        ax.set(title=label,xlabel='Time (s)',xlim=(0,1920))
        ax.grid(alpha=.2)
        if 'peak' in key:
            ax.axhline(45,color='#666666',ls=':',lw=1)
    axes[0,0].legend(loc='upper center',ncol=3)
    fig.savefig(folder/'C0023R01_REF.png',dpi=165)
    plt.close(fig)


if __name__ == '__main__':
    run()
