"""Re-evaluate the R08 geometry catalogue at C0037's first-stage operating point."""
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

from lib.config_io import load_case, to_plain
from lib.mission_io import load_excel_mission

ROOT = Path(__file__).resolve().parents[2]


def run():
    functions = {}
    # Existing solver uses no CoolProp calls. Use published reference water properties.
    text = (ROOT / 'lib/BTMS_model.py').read_text(encoding='utf-8-sig')
    exec(compile(text.replace('import CoolProp.CoolProp as CP', ''), 'BTMS_model.py', 'exec'), functions)
    case = load_case(ROOT, 'cases/C0003/case.json')
    axial = load_case(ROOT, 'cases/C0009/case.json').settings.AXIAL_SETTINGS
    mission = load_excel_mission(ROOT, to_plain(case.task))
    matched = pd.read_excel(ROOT / 'data/missions/PARK25_1764s.xlsx', sheet_name='Matched')
    np.testing.assert_array_equal(matched.start_s, mission.time[:-1])
    mission.heat[:-1] = matched.q_W
    functions.update(np=np, pd=pd, SimpleNamespace=SimpleNamespace, water=case.objects.water)
    notebook = json.loads((ROOT/'cases/C0003/C0003_PARK25_LC_1D_SCAN.ipynb').read_text(encoding='utf8'))
    code = ''.join(next(c['source'] for c in notebook['cells'] if c.get('id') == 'r07-2'))
    for key, field in [('C','specific_heat_J_kg_K'),('L','conductivity_W_m_K'),
                       ('D','density_kg_m3'),('V','viscosity_Pa_s')]:
        code = code.replace("CP.PropsSI('" + key + "', *state)", 'water.' + field)
    assert 'CP.' not in code
    exec(compile(code, 'C0003_history_hardware', 'exec'), functions)
    catalogue = pd.read_excel(ROOT/'data/C0003/C0003R08_geometry.xlsx', sheet_name=1)
    def sample(name, channels, flow):
        w, h, length = map(int, name[1:].split('x'))
        row = SimpleNamespace(T_water_in_C=25., num_parallel_channels=channels,
                              m_dot_total_kg_s=flow, W_channel_mm=w, H_channel_mm=h,
                              L_channel_mm=length)
        trace = functions['history'](row, mission, case.objects, axial)
        return dict(design=name, **functions['hardware'](row, case.objects, 1764),
                    **trace[['peak_C','mean_spread_K','internal_K','spread_K']].max().to_dict())
    check = sample('G8x3x410',28,.07)
    ref = catalogue.set_index('design').loc['G8x3x410']
    for field in ['mass_kg','pump_J','peak_C','mean_spread_K','spread_K']:
        np.testing.assert_allclose(check[field], ref[field], rtol=1e-9)
    rows = []
    for name in catalogue.design:
        rows.append(sample(name,32,.07))
        if len(rows) % 20 == 0:
            print(len(rows), flush=True)
    data = pd.DataFrame(rows)
    data.to_csv(ROOT/'out/C0037/LC_32x70.csv', index=False)
    return data


if __name__ == '__main__':
    run()
