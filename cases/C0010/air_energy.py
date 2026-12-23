"""R05 fan-only update paired with the matching historical component diagnostics."""
from pathlib import Path
import sys

import CoolProp.CoolProp as CP
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from lib.air_resistance import AirBank
from lib.config_io import load_case


def update_energy():
    profile = load_case(ROOT, 'cases/C0004/history_R06.json')
    objects = profile.objects
    module = objects.air_module
    if not np.allclose([module.velocity_m_s, module.gap_m], [1.5, 0.002]):
        raise ValueError('R02 thermal results require the historical 1.5 m/s, 2 mm configuration')
    battery = objects.battery
    bank = AirBank(battery.diameter_m, battery.height_m, objects.layout.flow_segments,
                   objects.layout.transverse_cells, module.fan_efficiency)
    history = load_case(ROOT, 'cases/C0010/history_R02.json')
    folder = ROOT / 'data/C0010'
    source = pd.read_excel(folder / 'C0010R02_PARK25_ACLC_INTG_1D_EVAL.xlsx', sheet_name='Summary')
    keys = ['Mission_key', 'Ambient_C', 'Duration_s']
    fields = ['Tmax_C', 'DeltaTmax_C', 'Component_mass_kg', 'E_aux_J']
    air = source.loc[source.Cooling == 'AC', keys + fields]
    liquid = source.loc[source.Cooling == 'LC', keys + fields]
    pairs = air.merge(liquid, on=keys, suffixes=('_AC_R02', '_LC_R02'), validate='one_to_one')
    if len(pairs) != len(air) or len(pairs) != len(liquid):
        raise ValueError('Unpaired historical missions')
    rows = []
    for pair in pairs.itertuples(index=False):
        mission = getattr(history.settings.MISSIONS, pair.Mission_key)
        bounds = np.cumsum([0, 6, 30, 144, mission.cruise_s, 144, 30, mission.hover_s + 6])
        if bounds[-1] != pair.Duration_s:
            raise ValueError('Mission duration mismatch')
        speed = np.interp(np.arange(pair.Duration_s), bounds,
                          [0, 0, 190/3.6, 241/3.6, 241/3.6, 190/3.6, 0, 0])
        state = ('T', pair.Ambient_C + 273.15, 'P', objects.boundary.pressure_Pa, objects.air.fluid)
        rho = CP.PropsSI('D', *state)
        mu = CP.PropsSI('V', *state)
        fan = bank.evaluate(module.velocity_m_s, module.gap_m, rho, mu, speed)
        if not np.isclose(fan['E_fan_Park_fixed125_J'], pair.E_aux_J_AC_R02, rtol=1e-6):
            raise ValueError('Historical fan replay mismatch')
        rows.append(dict(**pair._asdict(), **fan, gap_mm=1000 * module.gap_m,
                         velocity_m_s=module.velocity_m_s,
                         change_J=fan['E_fan_cumulative_J'] - pair.E_aux_J_AC_R02))
    result = pd.DataFrame(rows)
    output = ROOT / 'out/C0010'
    output.mkdir(parents=True, exist_ok=True)
    result.to_csv(output / 'C0010R05_AC_LC_components.csv', index=False)
    return result


if __name__ == '__main__':
    print(update_energy().to_string(index=False))
