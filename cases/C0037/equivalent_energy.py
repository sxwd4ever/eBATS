"""Three-objective minimax with mass converted into incremental mission energy."""
import hashlib
import json

from cases.C0037.mass_energy import sensitivity_summary
from pathlib import Path
import sys

import numpy as np
import pandas as pd

from cases.C0003.C0003_pareto import nondominated_mask
from cases.C0037.fixed_radiator import evaluate, ROOT
from lib.lc_loop_full import load_liquid_loop_case

OUT = ROOT/'out/C0037/equivalent_energy'

ARCHIVED_TABLES = {
    'LC_stage1': 'data/C0003/R09/output/LC_stage1.csv',
    'LC_stage2': 'data/C0003/R09/output/LC_stage2.csv',
    'AC_49': 'data/C0004/R08/output/AC_49.csv',
}


def table_source(name):
    return ROOT / ARCHIVED_TABLES[name]


def rank(data, km):
    old_scores = [c for c in data if c.startswith(('lambda','J','rank','z_','front','Pareto_rank','binding'))
                  or c in ['worst','feasible','pareto']]
    result = data.drop(columns=old_scores).copy()
    reference = result.mass_kg.min()
    result['mass_reference_kg'] = reference
    result['mass_energy_kJ'] = km*(result.mass_kg-reference)
    result['equivalent_kJ'] = result.total_kJ + result.mass_energy_kJ
    fields=['equivalent_kJ','peak_C','mean_spread_K']
    values=result[fields].to_numpy(float)
    span=np.ptp(values,axis=0)
    span[span==0]=1.
    z=(values-values.min(axis=0))/span
    result[['z_Eeq','z_T','z_dT']]=z
    result['front3']=nondominated_mask(values)
    result['J3']=z.max(axis=1)
    result['rank3']=result.J3.where(result.front3).rank(method='min')
    result['binding3']=np.array(['Eeq','T','dT'])[z.argmax(axis=1)]
    four=result[['mass_kg','total_kJ','peak_C','mean_spread_K']].to_numpy(float)
    four_span=np.ptp(four,axis=0)
    four_span[four_span==0]=1.
    result['J4_equal']=((four-four.min(axis=0))/four_span).max(axis=1)
    result['front4']=nondominated_mask(four)
    result['rank4_equal']=result.J4_equal.where(result.front4).rank(method='min')
    return result


def best(data):
    return data.loc[data.rank3.eq(1)].sort_values('design').iloc[0]


def run(reuse_geometry=False):
    OUT.mkdir(parents=True,exist_ok=True)
    sensitivity=sensitivity_summary()
    km=sensitivity['km_kJ_kg']
    first=rank(pd.read_csv(table_source('LC_stage1'), float_precision='round_trip'),km)
    selected=best(first)
    channels=int(selected.channels)
    flow=float(selected.flow_kg_s)
    base=load_liquid_loop_case(ROOT/'cases/C0024/case.json')
    geometry=pd.read_csv(table_source('LC_stage2'), float_precision='round_trip').design
    if reuse_geometry:
        raw=pd.read_csv(table_source('LC_stage2'), float_precision='round_trip')
        assert raw.channels.eq(channels).all() and np.allclose(raw.flow_kg_s,flow)
        assert set(raw.design)==set(geometry)
    else:
        rows=[]
        for name in geometry:
            w,h,length=map(int,name[1:].split('x'))
            rows.append(evaluate(base,w,h,length,channels,flow))
            if len(rows)%20==0:print('new stage2',len(rows),flush=True)
        raw=pd.DataFrame(rows)
    second=rank(raw,km)
    # Retain the original 49 operating conditions and thermophysical data.
    # These AC thermal responses use the archived Matched heat source.
    air=pd.read_csv(table_source('AC_49'), float_precision='round_trip')
    assert len(air)==49 and air.design.is_unique
    air=rank(air,km)
    tables={'LC_stage1':first,'LC_stage2':second,'AC_49':air}
    for name,frame in tables.items():
        frame.to_csv(OUT/(name+'.csv'),index=False)
    with pd.ExcelWriter(OUT/'ranking.xlsx',engine='openpyxl') as writer:
        for name,frame in tables.items():
            frame.sort_values(['rank3','J3']).to_excel(writer,sheet_name=name,index=False,freeze_panes=(1,1))
            ws=writer.sheets[name]
            ws.auto_filter.ref=ws.dimensions
            for column in ws.columns:
                from openpyxl.utils import get_column_letter
                ws.column_dimensions[get_column_letter(column[0].column)].width=18
    report=dict(km_kJ_kg=km,km_source=sensitivity,rule='Equal-weight minimax of Eeq, peak and cell-mean spread. All points retained.',
                LC_heat='A2',AC_heat='Archived Matched, no AC/LC absolute-energy comparison',
                choices={name:best(frame).to_dict() for name,frame in tables.items()},
                samples={name:len(frame) for name,frame in tables.items()},
                non_dominated={name:int(frame.front3.sum()) for name,frame in tables.items()},
                source_sha256={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in
                               [table_source('LC_stage1'),table_source('LC_stage2'),table_source('AC_49'),
                                ROOT/'cases/C0037/case.json', ROOT/'cases/C0012/power_model.py',
                                ROOT/'cases/C0037/mass_energy.py', ROOT/'data/C0012/power_source.json',
                                ROOT/'data/missions/PARK25_1764s.xlsx', Path(__file__)]})
    (OUT/'summary.json').write_text(json.dumps(report,indent=2,default=str,allow_nan=False),encoding='utf8')
    print(json.dumps(report['choices'],indent=2,default=str))


if __name__=='__main__':
    run(reuse_geometry='--rerank' in sys.argv)
