"""1764 s cruise inlet sensitivity. Student endpoints are reported data, not raw traces."""
from pathlib import Path
import sys

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from cases.C0016.park_validation import DATA, DOC, park, models, solve


def run():
    source = pd.read_excel(ROOT/'data/missions/PARK25_1764s.xlsx', sheet_name='Matched')
    student = {25.: (51.48,49.25,2.31), 22.0295: (49.23,46.75,2.63)}
    book = pd.read_excel(DATA/'C0016R01_Park.xlsx', sheet_name='Fig10').set_index('model')
    results = []
    columns = []
    for inlet, reported in student.items():
        results.append(dict(model='Student', heat='Reported', inlet_C=inlet, end_max=reported[0],
                            end_min=reported[1], end_spread=reported[0]-reported[1], max_spread=reported[2]))
        for name, current in [('Matched', None), ('Local ECM', source.I_A.to_numpy())]:
            for method in models:
                d, t, diag = solve(park.heat,182,1402,method,inlet,current)
                if inlet == 25 and current is None:
                    np.testing.assert_allclose(d['max'].max(),book.at[method,'peak'],rtol=0,atol=1e-8)
                results.append(dict(model=method, heat=name, inlet_C=inlet, end_max=d['max'].iloc[-1],
                                    end_min=d['min'].iloc[-1], end_spread=d.spread.iloc[-1],
                                    max_spread=d.spread.max(), spread_s=d.spread.idxmax(),
                                    cruise_end_mean=d.avg.iloc[1402], **diag))
                for k in (1402,1764):
                    columns.extend(dict(model=method, heat=name, inlet_C=inlet, time_s=k,
                                        column=j+1, T_C=value) for j,value in enumerate(t[k]))
        cp, _ = park.replay('E',steps=20,park_inlet_C=inlet)
        if inlet == 25:
            np.testing.assert_allclose(cp.peak_C.max(),book.at['Coupled E','peak'])
        results.append(dict(model='Park full', heat='CP 20', inlet_C=inlet, end_max=cp.peak_C.iloc[-1],
                            end_min=cp.low_C.iloc[-1], end_spread=cp.spread_K.iloc[-1],
                            max_spread=cp.spread_K.max(), spread_s=cp.end_s.iloc[cp.spread_K.argmax()],
                            cruise_end_mean=cp.loc[cp.end_s.eq(1402),'mean_C'].item(),heat_J=cp.heat_J.sum()))
    table = pd.DataFrame(results)
    for key in ['end_max','end_min','max_spread']:
        table['delta_'+key] = table[key]-table.inlet_C.map(table[table.model.eq('Student')].set_index('inlet_C')[key])
    with pd.ExcelWriter(DOC/'C0016R02_inlet.xlsx',engine='openpyxl') as writer:
        for name, frame in [('Summary',table),('Columns',pd.DataFrame(columns))]:
            frame.to_excel(writer,sheet_name=name,index=False,freeze_panes=(1,3))
            for col in writer.sheets[name].columns:
                writer.sheets[name].column_dimensions[col[0].column_letter].width = 19
    print(table.iloc[:,:8].round(4).to_string(index=False))


if __name__ == '__main__':
    run()
