"""C0004R08. Recompute the configured scan with the current Park Nu correlation."""
from itertools import product
from math import sqrt
from pathlib import Path
import sys
import json
import hashlib

import pandas as pd
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from lib.air_outlet import AirOutlet, summarize
from lib.config_io import load_case, to_plain
from lib.lc_loop_full import load_liquid_loop_case


def export(table, path):
    with pd.ExcelWriter(path, engine='openpyxl') as writer:
        table.to_excel(writer, sheet_name='All', index=False, freeze_panes=(1, 3))
        sheet = writer.sheets['All']
        sheet.auto_filter.ref = sheet.dimensions
        sheet.row_dimensions[1].height = 25
        for i, field in enumerate(table.columns, 1):
            column = get_column_letter(i)
            sheet.column_dimensions[column].width = max(15, len(field) + 4, table[field].astype(str).str.len().max() + 2)
            header = sheet.cell(1, i)
            header.font = Font(bold=True, color='FFFFFF')
            header.fill = PatternFill('solid', fgColor='176762' if field.endswith('_kJ') else '203955')
            for cell in sheet[column][1:]:
                if isinstance(cell.value, float):
                    cell.number_format = '0.000E+00' if 'residual' in field else '0.00000000' if field.endswith('_m2') else '0.000'
                if sheet.cell(cell.row, 1).value == 4.5:
                    cell.fill = PatternFill('solid', fgColor='E2F3F1')


def sweep(profile, gaps, velocities, temperatures, *, heat=None):
    loop = load_liquid_loop_case(ROOT / 'cases/C0024/case.json')
    objects = profile.objects
    module = objects.air_module
    if heat is None:
        heat = loop.mission.heat[:-1]
    if len(heat) != len(loop.mission.speed)-1:
        raise ValueError('Heat and speed samples must have identical mission length.')
    diameter = objects.battery.diameter_m
    rows = []
    for mm, v in product(gaps, velocities):
        gap = mm / 1000
        design = AirOutlet(objects, loop, v, gap, module.inlet_temperature_C)
        width = diameter + (design.bank.transverse - 1) * (diameter + gap)
        length = diameter + (design.bank.rows - 1) * sqrt(3) / 2 * (diameter + gap)
        mass = width * length * module.bottom_thickness_m * module.bottom_density_kg_m3
        for ambient in temperatures:
            model = AirOutlet(objects, loop, v, gap, ambient, design.small_area_m2)
            data = model.simulate(loop.mission.speed[:-1], heat)
            result = summarize(model, data)
            bank_drop = model.bank.resistance(v, gap, model.rho, model.mu)[-1]
            rows.append(dict(s_gap_mm=mm, V_air_m_s=v, T_air_in_C=ambient,
                             Tmax_C=result.pop('Tmax_C'), spread_K=result.pop('spread_K'),
                             fan_kJ=result['fan_J'] / 1000, propulsion_kJ=result['propulsion_J'] / 1000,
                             total_kJ=result['total_J'] / 1000, plate_kg=mass,
                             bank_design_Pa=bank_drop, **result))
    return pd.DataFrame(rows)


def scan():
    profile = load_case(ROOT, 'cases/C0004/case.json')
    settings = profile.settings.SCAN_VALUES
    diameter = profile.objects.battery.diameter_m
    gaps = sorted(set(settings.s_gap_mm_list) | {round(250 * diameter, 9)})
    table = sweep(profile, gaps, settings.V_air_list, settings.T_air_list)
    output = ROOT / 'out/C0004/R08/scan.xlsx'
    output.parent.mkdir(parents=True, exist_ok=True)
    export(table, output)
    table.to_csv(output.with_suffix('.csv'), index=False)
    joint = table.loc[table.T_air_in_C.eq(25)].rename(columns={
        'Tmax_C':'peak_C', 'spread_K':'mean_spread_K', 'plate_kg':'mass_kg'}).copy()
    if len(joint) != 49:
        raise ValueError('The R08 comparison requires 49 designs at 25 C.')
    joint['design'] = joint.apply(lambda r: f'{r.V_air_m_s:.1f} / {r.s_gap_mm:.1f}'
                                  if r.V_air_m_s in (1.,1.5,2.) else f'{r.V_air_m_s:g} / {r.s_gap_mm:.1f}',axis=1)
    joint.to_csv(output.parent / 'AC_49_scanned.csv', index=False)
    paths = ['cases/C0004/case.json','cases/C0024/case.json',
             'lib/BTMS_model.py','lib/air_outlet.py','cases/C0004/outlet_scan.py']
    from lib.mission_io import mission_files
    loop_profile = load_case(ROOT, 'cases/C0024/case.json')
    (output.parent/'resolved_inputs.json').write_text(json.dumps(
        {'air_case':to_plain(profile), 'loop_case':to_plain(loop_profile)},indent=2),encoding='utf8')
    paths += [str(p.relative_to(ROOT)) for p in mission_files(ROOT, to_plain(loop_profile.task))]
    sources = dict(scope='New scan; no archived data overwritten', samples=len(table),
                   ranking_samples=len(joint), nu='Current lib.BTMS_model.zukauskas_nusellet',
                   source_sha256={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in paths})
    (output.parent/'scan_sources.json').write_text(json.dumps(sources,indent=2),encoding='utf8')
    return table


if __name__ == '__main__':
    print(scan().groupby('s_gap_mm').size())
