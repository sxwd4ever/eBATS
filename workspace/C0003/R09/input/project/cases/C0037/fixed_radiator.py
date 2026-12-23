"""Rank the C0003 catalogue with the installed C0024R03 radiator and outlet policy."""
from copy import deepcopy
import hashlib
import json

from cases.C0037.mass_energy import sensitivity_summary
from pathlib import Path

import numpy as np
import pandas as pd

from cases.C0003.C0003_pareto import nondominated_mask
from cases.C0024.review_radiator import axial_trace
from lib.BTMS_model import cal_btms_mass, radiator_geometry, radiator_step
from lib.config_io import load_case, to_plain
from lib.lc_loop_full import load_liquid_loop_case, OutletAreaController

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT/'out/C0037/fixed_radiator'
FIELDS = ['mass_kg','total_kJ','peak_C','mean_spread_K']


def evaluate(base, width_mm, height_mm, length_mm, channels, flow):
    case = deepcopy(base)
    c = case.config
    b = c.coldplate
    c.liquidFlow = flow
    b.nominalFlow = flow
    b.numParallelChannels = int(channels)
    b.channelWidth = width_mm/1000
    b.channelHeight = height_mm/1000
    b.channelLength = length_mm/1000
    assert c.coolantInventory == base.config.coolantInventory
    schedule = OutletAreaController(c,case.outletSettings).schedule(case.mission)
    trace = axial_trace(case,schedule)
    assert np.isfinite(trace).all()
    assert schedule.fan_speed_fraction.max() <= 1
    dt = np.diff(case.mission.time)
    energy = [float(getattr(schedule,key)[:-1] @ dt / 1000) for key in
              ['pump_power_W','fan_power_W','propulsion_power_W']]
    profile = load_case(ROOT,'cases/C0003/case.json')
    p = profile.objects.coldplate
    plate_width = max(b.transverseCells*b.cellDiameter, channels*b.channelWidth+(channels+1)*p.minimum_spacing_m)
    mass = cal_btms_mass(dict(fluid_cool='water',rho_cool=c.rhoLiquid,num_channel=channels,
                            L_channel=b.channelLength,A_cool_cs=b.channelWidth*b.channelHeight,
                            rho_plate=p.plate_density_kg_m3,W_plate=plate_width,H_channel=b.channelHeight,
                            H_bottom=p.plate_thickness_m,m_pump=0.,m_pipe=0.,return_components=True))
    # Mixing inventory already includes radiator and pipe liquid, but excludes
    # coldplate liquid. Add radiator dry mass once, avoiding double-counting water.
    known_system_mass = mass['m_BTMS_kg'] + radiator_geometry(c).dryMass + c.coolantInventory
    capacity = radiator_step(c.designHotInlet,c.ambientTemperature,flow,c.airFlow,c)
    return dict(design=f'G{width_mm:g}x{height_mm:g}x{length_mm:g}',
                channels=int(channels),flow_kg_s=flow,plate_wet_kg=mass['m_BTMS_kg'],
                mass_kg=known_system_mass,pump_kJ=energy[0],fan_kJ=energy[1],propulsion_kJ=energy[2],
                total_kJ=sum(energy),peak_C=float(trace[:,0].max()),
                mean_spread_K=float(trace[:,1].max()),global_spread_K=float(trace[:,2].max()),
                cooling_capacity_W=capacity.heatW,design_load_W=c.designHeatW,
                fan_max_fraction=float(schedule.fan_speed_fraction.max()),
                switches_s=' '.join(map(str,schedule.switch_times_s)),
                thermal_pass=bool(trace[:,0].max()<=45 and trace[:,1].max()<=5))


def rank(data,km):
    data = data.copy()
    x=data[FIELDS].to_numpy(float)
    span=np.ptp(x,axis=0)
    assert np.all(span>0)
    z=(x-x.min(axis=0))/span
    data['front']=nondominated_mask(x)
    coefficient=km*span[0]/span[1]
    data['lambda_m']=coefficient
    for suffix,weights in [('equal',np.ones(4)),('physical',np.array([coefficient,1,1,1]))]:
        j=(z*weights).max(axis=1)
        data['J_'+suffix]=j
        data['rank_'+suffix]=pd.Series(j).where(data.front).rank(method='min').to_numpy()
    data[['z_mass','z_energy','z_peak','z_spread']]=z
    return data


def winner(data,key):
    return data.loc[data['rank_'+key].eq(1)].sort_values(['channels','flow_kg_s','design']).iloc[0]


def run():
    OUT.mkdir(parents=True,exist_ok=True)
    base=load_liquid_loop_case(ROOT/'cases/C0024/case.json')
    assert len(base.mission.time)==1765
    sensitivity=sensitivity_summary()
    km=sensitivity['km_kJ_kg']
    book=ROOT/'data/C0003/C0003R08_geometry.xlsx'
    operating=pd.read_excel(book,sheet_name='operating').query('inlet_C==25')
    assert len(operating)==36
    matched=deepcopy(base)
    matched.mission.heat[:-1]=pd.read_excel(ROOT/'data/missions/PARK25_1764s.xlsx',sheet_name='Matched').q_W
    check=evaluate(matched,8,3,410,28,.07)
    archive=pd.read_csv(ROOT/'data/C0010/C0010R08_outlet.csv')
    ref=archive.query("mission=='baseline' and ambient_C==25 and system=='LC'").iloc[0]
    for key,old in [('pump_kJ','pump_J'),('fan_kJ','fan_J'),('propulsion_kJ','propulsion_J')]:
        np.testing.assert_allclose(check[key],ref[old]/1000,rtol=1e-9)
    np.testing.assert_allclose([check['peak_C'],check['mean_spread_K'],check['global_spread_K']],
                               [ref.Tmax_C,ref.spread_K,ref.global_spread_K],rtol=1e-9)
    baseline=evaluate(base,8,3,410,28,.07)
    rows=[]
    for row in operating.itertuples():
        result=evaluate(base,8,3,380,row.channels,row.flow_kg_s)
        result['operating_id']=row.design
        rows.append(result)
        print('stage1',len(rows),flush=True)
    first=rank(pd.DataFrame(rows),km)
    first.to_csv(OUT/'stage1.csv',index=False)
    print(first.sort_values('rank_equal').head(3).to_string(index=False),flush=True)
    print(first.sort_values('rank_physical').head(3).to_string(index=False),flush=True)
    geometry=pd.read_excel(book,sheet_name='G25x28x70').design
    tables={'stage1':first}
    points={key:(int(winner(first,key).channels),float(winner(first,key).flow_kg_s)) for key in ['equal','physical']}
    bank={}
    for key,(channels,flow) in points.items():
        if (channels,flow) not in bank:
            rows=[]
            for name in geometry:
                width,height,length=map(int,name[1:].split('x'))
                rows.append(evaluate(base,width,height,length,channels,flow))
                if len(rows)%20==0:print(key,len(rows),flush=True)
            bank[(channels,flow)]=rank(pd.DataFrame(rows),km)
        tables['stage2_'+key]=bank[(channels,flow)]
        tables['stage2_'+key].to_csv(OUT/('stage2_'+key+'.csv'),index=False)
    with pd.ExcelWriter(OUT/'ranking.xlsx',engine='openpyxl') as writer:
        for name,data in tables.items():
            data.to_excel(writer,sheet_name=name,index=False,freeze_panes=(1,1))
    report=dict(km_kJ_kg=km,km_source=sensitivity,baseline_A2=baseline,matched_reference_check=check,
                fixed_radiator=to_plain(base.config),fixed_outlet_policy=to_plain(base.outletSettings),
                heat_sum_J_cell=float(base.mission.heat[:-1].sum()),
                source_sha256={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in
                               [book,ROOT/'data/missions/PARK25_1764s.json',
                                ROOT/'data/MD05E070207A2  data_power gen_single cell_Liu_20261217.xlsx',
                                ROOT/'config/systems/liquid_loop_C0024R03.json',Path(__file__)]},
                choices={key:dict(stage1=winner(first,key).to_dict(),
                                  stage2=winner(tables['stage2_'+key],key).to_dict()) for key in points})
    (OUT/'summary.json').write_text(json.dumps(report,indent=2,default=str),encoding='utf8')
    print(json.dumps(report['choices'],indent=2,default=str),flush=True)


if __name__=='__main__':
    run()
