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


from lib.design_selection import rank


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
