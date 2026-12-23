"""C0004R07. Unfiltered two-position outlet sweep with a direct 1.25 pitch case."""
from itertools import product
from math import sqrt
from pathlib import Path
import sys

import pandas as pd
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from lib.air_outlet import AirOutlet, summarize
from lib.config_io import load_case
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


def sweep(profile, gaps, velocities, temperatures):
    loop = load_liquid_loop_case(ROOT / 'cases/C0024/case.json')
    objects = profile.objects
    module = objects.air_module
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
            data = model.simulate(loop.mission.speed[:-1], loop.mission.heat[:-1])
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
    output = ROOT / 'out/C0004/C0004R07_all.xlsx'
    output.parent.mkdir(parents=True, exist_ok=True)
    export(table, output)
    return table


if __name__ == '__main__':
    print(scan().groupby('s_gap_mm').size())
