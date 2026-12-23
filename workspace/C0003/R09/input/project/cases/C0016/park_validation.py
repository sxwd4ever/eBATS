"""Compare alternative air-side heat transfer calculations on two distinct missions."""
from pathlib import Path
import sys

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from cases.C0026 import park_coupling as park
from lib.config_io import load_case, to_plain
from lib.mission_io import load_excel_mission
from lib.BTMS_model import select_correction_factor, zukauskas_nusellet

DATA = ROOT / 'data/C0016'
DOC = ROOT / 'out/C0016'
DOC.mkdir(parents=True, exist_ok=True)
CFD = ROOT / 'data/HP02E030113A2  result_T_peak_avg per bat cell_air cooling_CFD_Liu_20260625'
profile = load_case(ROOT, 'cases/C0016/case.json')
obj = profile.objects
module = obj.air_module
V = module.velocity_m_s
air = park.air
models = ['R00', 'Nu only', 'Park HTC', 'Park full']


def read_cfd():
    result = {}
    for key in ['min', 'avg', 'max']:
        step, time, temp = np.loadtxt(CFD / (key+'.out'), skiprows=3).T
        np.testing.assert_array_equal(step, np.arange(7681))
        np.testing.assert_array_equal(time, step/4)
        result[key] = temp-273.15
    ref = pd.DataFrame(result, index=time)
    ref.index.name = 'time_s'
    ref['spread'] = ref['max']-ref['min']
    # Preserve archived file mapping. Flag small early inconsistencies rather than clipping.
    ref['order_issue'] = (ref.avg > ref['max']+1e-7) | (ref.avg < ref['min']-1e-7)
    assert not ref.loc[185:, 'order_issue'].any()
    return ref


def solve(q, start, stop, method, inlet_C=None, currents=None):
    # Time intervals [start, stop). The historical last active step starts at 1560 s.
    inlet = module.inlet_temperature_C if inlet_C is None else inlet_C
    gas = park.AirOutlet(obj, park.loop, V, module.gap_m, inlet)
    n = obj.layout.flow_segments
    b = obj.battery
    area = np.pi*b.diameter_m*b.height_m
    capacity = b.mass_kg*b.specific_heat_J_kg_K
    pitch = b.diameter_m+module.gap_m
    width = b.diameter_m+(obj.layout.transverse_cells-1)*pitch
    mdot = V*gas.rho*width*b.height_m/obj.layout.transverse_cells
    np.testing.assert_allclose([V, module.inlet_temperature_C, pitch/b.diameter_m, n, area, capacity, mdot*air.rho/gas.rho],
                               [1.5, 25., 1.25, park.N, park.A, park.C, park.mdot])
    re = gas.rho*V*b.diameter_m/gas.mu
    if method == 'Park HTC':
        re *= pitch/module.gap_m
    pr = gas.cp*gas.mu/gas.k
    eps = select_correction_factor(1 if method == 'Park HTC' else n, re)
    assert 1000 < re < 2e5
    nu = eps*.35*re**.6*pr**.36*(2/np.sqrt(3))**.2
    if method == 'R00':
        nu = zukauskas_nusellet(re, pr, eps, pr)
    h = nu*gas.k/b.diameter_m
    rate = mdot*gas.cp
    factor = 1/(1/(h*area)+1/capacity+.5/rate)

    state = np.full((len(q)+1,n), float(obj.boundary.initial_temperature_C))
    diagnostics = []
    soc = 1.
    vp = np.zeros(n)
    generated = 0.
    if currents is not None:
        assert len(currents) == len(q)
    for k, heat in enumerate(q):
        if currents is not None:
            # Same imposed current as the new UDF, local temperature and polarization per column.
            current = currents[k]
            crate = current/park.P.capacity_Ah
            r, rp = park.resistances(soc, state[k])
            loss = current*(vp+current*(r+park.P.alpha_ohm/crate))
            rev = -current*(state[k]+273.15)*np.polyval(park.ENTROPY,soc)*1e-3
            heat = loss+rev
            rp *= np.exp(park.P.beta*crate)
            decay = np.exp(-1/(park.P.polarization_F*rp))
            vp = vp*decay+current*rp*(1-decay)
            soc -= crate/3600
        generated += np.mean(heat)
        duty = np.zeros(n)
        if start <= k < stop:
            if method == 'Park full':
                duty, h, re = park.cooling(state[k], V, True, inlet, mdot)
            else:
                # Eliminate the air outlet and new battery temperature from C0016R00.
                local = inlet
                for j, wall in enumerate(state[k]):
                    duty[j] = (wall+np.broadcast_to(heat,(n,))[j]/capacity-local)*factor
                    local += duty[j]/rate
                assert abs(rate*(local-inlet)-duty.sum()) < 1e-9
            diagnostics.append((h,re))
        state[k+1] = state[k]+(heat-duty)/capacity
        assert np.max(np.abs(capacity*(state[k+1]-state[k])+duty-heat)) < 1e-9
    d = pd.DataFrame(dict(min=state.min(axis=1), avg=state.mean(axis=1),
                          max=state.max(axis=1), spread=np.ptp(state,axis=1)))
    d.index.name = 'time_s'
    h, re = np.mean(diagnostics,axis=0)
    return d, state, dict(h=h, Re=re, heat_J=generated)


def compare(ref, results):
    rows = []
    spans = [('Mission',0,1920),('Ordered',185,1920),('Post',1561,1920)]
    spans += [(s['name'],int(s['start_s']),int(s['end_s'])) for s in obj.stages.stages]
    for name, trace in results.items():
        for phase, start, end in spans:
            for key in trace:
                values = trace.loc[start:end,key]
                truth = ref.loc[values.index,key]
                error = values-truth
                rows.append(dict(model=name, phase=phase, metric=key, start_s=start, end_s=end,
                                 samples=len(error), bias=error.mean(), MAE=error.abs().mean(),
                                 RMSE=np.sqrt((error**2).mean()), max_abs=error.abs().max(),
                                 max_abs_s=error.abs().idxmax(), peak_delta=values.max()-truth.max(),
                                 end_delta=error.iloc[-1]))
    return pd.DataFrame(rows)


def plot(ref, results):
    fig, axes = plt.subplots(2,2,figsize=(12,7),layout='constrained')
    colors = ['#17609b','#b57a00','#9187bd','#008473']
    for ax,key,title in zip(axes.flat,['max','avg','min','spread'],
                           ['Hottest cell (°C)','Mean (°C)','Coldest cell (°C)','Cell spread (K)']):
        ax.axvspan(180,1560,color='#dae8f1',alpha=.45)
        for name,color in zip(models, colors):
            d = results[name]
            ax.plot(d.index,d[key],color=color,label=name,lw=2 if name=='Park HTC' else 1.5,
                    ls='--' if name=='Park full' else '-')
        ax.plot(ref.index,ref[key],color='#20282c',label='CFD',ls=':',lw=2.2)
        ax.set(title=title,xlabel='Time (s)',xlim=(0,1920))
        ax.grid(alpha=.18)
        if key != 'spread':
            inset = ax.inset_axes([.16,.48,.58,.44])
            for name,color in zip(models,colors):
                inset.plot(results[name][key],color=color,ls='--' if name=='Park full' else '-')
            inset.plot(ref.index,ref[key],color='black',ls=':')
            inset.set(xlim=(180,1560),ylim=(25,31))
            inset.tick_params(labelsize=7)
    axes[1,1].legend(fontsize=8,ncol=2,loc='lower right')
    fig.savefig(DOC/'C0016R01_CFD.png',dpi=170)
    plt.close(fig)


def run():
    DOC.mkdir(exist_ok=True)
    mission = load_excel_mission(ROOT, to_plain(profile.task))
    np.testing.assert_array_equal(mission.time, np.arange(1921))
    archive = pd.read_excel(DATA/'C0016R00_PARK25_AC_THERM_1D_VAL.xlsx')
    ref = read_cfd()
    print('CFD order flags',ref.order_issue.sum(),ref.spread.min(),(ref.avg-ref['max']).max())
    results = {}
    detail = {}
    rows = []
    for task, q, start, stop in [('CFD1920',mission.heat[:-1],180,1561),
                                  ('Fig10_1764',park.heat,int(park.DT[:3].sum()),int(park.DT[:4].sum()))]:
        for name in models:
            d, state, coeff = solve(q,start,stop,name)
            if task == 'CFD1920':
                results[name] = d
                if name == 'R00':
                    err = np.max(np.abs(state-archive.iloc[:,1:21].values))
                    print('R00 max K',err)
                    assert err < 1e-5
            detail[task+' '+name] = d
            rows.append(dict(task=task, model=name, **coeff, peak=d['max'].max(),
                             max_spread=d.spread.max(), mean_end=d.avg.iloc[-1],
                             min_end=d['min'].iloc[-1], spread_end=d.spread.iloc[-1]))
    summary = pd.DataFrame(rows)
    metrics = compare(ref,results)
    print(summary.round(5).to_string(index=False))
    print(metrics.query("phase=='Mission'").iloc[:,[0,2,6,8,9,10,11]].round(4).to_string(index=False))
    control = solve(mission.heat[:-1],180,1560,'Park full')[0]
    print('Exclusive end effect',control['max'].max()-results['Park full']['max'].max())
    balance = []
    for name, trace in {'CFD':ref, **results}.items():
        cruise_change = trace.avg.loc[1560]-trace.avg.loc[180]
        balance.append(dict(model=name, cruise_peak_end_C=trace['max'].loc[1560],
                            cruise_mean_end_C=trace.avg.loc[1560],
                            cruise_spread_end_K=trace.spread.loc[1560],
                            inferred_removal_J=mission.heat[180:1560].sum()-park.C*cruise_change,
                            post_rise_K=trace.avg.loc[1920]-trace.avg.loc[1560]))
    park_models = summary.loc[summary.task=='Fig10_1764'].set_index('model')
    e = pd.read_excel(park.DOC/'C0026R02_coupling.xlsx').set_index('case')
    np.testing.assert_allclose(park_models.loc[['R00','Park full'],'peak'],e.loc[['B','G'],'peak'])
    park_models.loc['Coupled E'] = e.loc['E'].reindex(park_models.columns)
    park_models.loc['Coupled E','task'] = 'Fig10_1764'
    park_models.loc['Coupled E',['mean_end','min_end','max_spread','spread_end']] = e.loc[
        'E',['end_mean','end_low','spread','end_spread']].values
    for key, value in [('peak',49.3),('mean_end',47.7),('spread_end',3.2)]:
        park_models['delta_'+key] = park_models[key]-value
    with pd.ExcelWriter(DOC/'C0016R01_Park.xlsx',engine='openpyxl') as writer:
        for title, table in dict(Summary=summary, Errors=metrics, CFD=ref.reset_index(),
                                 Balance=pd.DataFrame(balance), Fig10=park_models.reset_index(),
                                 **{k:v.reset_index() for k,v in detail.items()}).items():
            table.to_excel(writer,sheet_name=title,index=False,freeze_panes=(1,1))
            sheet = writer.sheets[title]
            sheet.auto_filter.ref = sheet.dimensions
            for col in sheet.columns:
                sheet.column_dimensions[col[0].column_letter].width = 18
    plot(ref,results)


if __name__ == '__main__':
    run()
