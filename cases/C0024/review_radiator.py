"""C0024: qualify the frozen liquid-air radiator before any redesign.

No model equations are copied. Component physics belongs to BTMS_model;
mission assembly belongs to lc_loop_full. This script never changes the design.
"""
from pathlib import Path
from copy import copy
from types import SimpleNamespace
import hashlib
import json
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from lib.BTMS_model import LiquidAirRadiator, radiator_geometry, air_supply
from lib.config_io import load_case
from lib.lc_loop_full import load_liquid_loop_case, simulate_liquid_loop


def review():
    settings = load_case(ROOT, 'cases/C0024/case.json').settings.sizing
    source = Path(__file__).with_name('exchange')
    case = load_liquid_loop_case(source)
    c = case.config
    component = LiquidAirRadiator(c).evaluate(c.designHotInlet, c.ambientTemperature,
                                              c.liquidFlow, c.airFlow)
    Q_l = c.liquidFlow * c.cpLiquid * (c.designHotInlet - component.liquidOut)
    Q_a = c.airFlow * c.cpAir * (component.airOut - c.ambientTemperature)
    assert np.isclose(Q_l, component.heatW) and np.isclose(Q_a, component.heatW)
    ma_cruise, T_a_cruise, _ = air_supply(c.cruiseSpeed, c.ambientTemperature, c)
    cruise = LiquidAirRadiator(c).evaluate(c.designHotInlet, T_a_cruise,
                                         c.liquidFlow, ma_cruise)
    geometry = radiator_geometry(c)
    runs = []
    for label, width in [('original', load_case(ROOT,'cases/LC_G10_history/case.json').objects.coldplate.channel_width_m),
                         ('selected', c.coldplate.channelWidth)]:
        local = copy(case)
        local.config = copy(c)
        local.config.coldplate = copy(c.coldplate)
        local.config.coldplate.channelWidth = width
        result = simulate_liquid_loop(local)
        # Last row is a terminal diagnostic and excluded from interval integrals.
        m = result.metrics[:-1]
        dt = np.diff(result.time)
        n_cell = c.coldplate.numSegments * c.coldplate.transverseCells
        runs.append(dict(design=label, coldplate_width_m=width,
                         Tmax_C=float(result.states[:, :20].max()),
                         peak_battery_heat_W=float(np.max(case.mission.heat[:-1]) * n_cell),
                         generated_heat_J=float(np.sum(case.mission.heat[:-1] * dt) * n_cell),
                         peak_coldplate_heat_W=float(m[:, 6].max()),
                         peak_radiator_heat_W=float(m[:, 7].max()),
                         peak_radiator_liquid_inlet_C=float(m[:, 3].max()),
                         radiator_heat_J=float(np.sum(m[:, 7] * dt))))
    assert runs[0]['generated_heat_J'] == runs[1]['generated_heat_J']
    report = dict(source_case=str(source.relative_to(ROOT)),
                  source_sha256=hashlib.sha256((source / 'thermal_case.json').read_bytes()).hexdigest(),
                  exchange_manifest=json.loads((source / 'manifest.json').read_text(encoding='utf-8')),
                  target_heat_W=c.designHeatW,
                  static_component_capacity_W=float(component.heatW),
                  cruise_air_inlet_C=float(T_a_cruise),
                  cruise_air_flow_kg_s=float(ma_cruise),
                  cruise_design_capacity_W=float(cruise.heatW),
                  meets_cruise_design_target=bool(cruise.heatW >= c.designHeatW),
                  cruise_capacity_shortfall_W=float(max(0, c.designHeatW-cruise.heatW)),
                  design_air_pressure_drop_Pa=float(component.airPressureDrop),
                  design_liquid_pressure_drop_Pa=float(component.liquidPressureDrop),
                  radiator_dry_mass_kg=float(geometry.dryMass),
                  energy_balance_verified=True, mission_runs=runs,
                  design_changed=False,
                  scope='Frozen properties and radiator; no new aircraft energy feedback; not experimental validation')
    output = ROOT / 'out/C0024'
    output.mkdir(parents=True, exist_ok=True)
    (output / 'radiator_design_check.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report, indent=2))
    return report


if __name__ == '__main__':
    review()
