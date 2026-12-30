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
import pandas as pd
from scipy.optimize import brentq

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from lib.BTMS_model import LiquidAirRadiator, radiator_geometry, air_supply
from lib.config_io import load_case
from lib.thermal_exchange import read_loop_profile
from lib.BTMS_model import coldplate_axial_step, radiator_step
from lib.lc_loop_full import OutletAreaController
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
    for label, width in [('width_only_sensitivity', load_case(ROOT,'cases/LC_G10_history/case.json').objects.coldplate.channel_width_m),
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
                  scope='Lumped parity model; frozen properties and radiator; no new aircraft energy feedback; not experimental validation')
    output = ROOT / 'out/C0024'
    output.mkdir(parents=True, exist_ok=True)
    (output / 'radiator_design_check.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report, indent=2))
    return report


def axial_trace(case, s, return_cell_means=False):
    c = case.config
    mission = case.mission
    dt = np.diff(mission.time)
    b = c.coldplate
    cell = load_case(ROOT, 'cases/C0003/case.json').objects.battery
    axial = load_case(ROOT, 'cases/C0009/case.json').settings.AXIAL_SETTINGS
    b.cellDiameter = cell.diameter_m
    b.cellHeight = cell.height_m
    b.cellAxialConductivity = axial.cell_axial_conductivity_W_m_K
    b.timThickness = axial.tim_thickness_m
    b.timConductivity = axial.tim_conductivity_W_m_K

    T = np.full((axial.nodes_per_cell, b.numSegments), float(c.initialTemperature))
    mix = c.initialTemperature
    peaks = []
    cell_means = []
    for k, step in enumerate(dt):
        T, water = coldplate_axial_step(T, mission.heat[k], c.liquidFlow, mix, c)
        r = radiator_step(water[-1], s.air_inlet_temperature_C[k], c.liquidFlow,
                          s.air_mass_flow_kg_s[k], c)
        mix += step*c.liquidFlow*(r.liquidOut-mix)/c.coolantInventory
        peaks.append([T.max(), np.ptp(T.mean(axis=0)), np.ptp(T)])
        if return_cell_means:
            cell_means.append(T.mean(axis=0).copy())
    if return_cell_means:
        return np.array(peaks), np.array(cell_means)
    return np.array(peaks)


def review_supply():
    case = read_loop_profile(ROOT, 'cases/C0024/case.json')
    c = case.config
    mission = case.mission
    b = c.coldplate
    scan = ROOT/'data/C0003/C0003R08_geometry.xlsx'
    stage = pd.read_excel(scan, sheet_name='G25x28x70')
    assert stage.loc[stage['rank'].eq(1), 'design'].item() == 'G8x3x410'
    np.testing.assert_allclose([c.liquidFlow, b.numParallelChannels, b.channelWidth,
                                b.channelHeight, b.channelLength], [.070, 28, .008, .003, .410])

    factor = c.rhoAir*c.width*c.height
    dt = np.diff(mission.time)
    np.testing.assert_allclose(dt, c.timeStep)
    cruise = np.isclose(mission.speed[:-1], c.cruiseSpeed)
    outlet = c.exitArea

    def margin(v):
        z = radiator_step(c.designHotInlet, c.ambientTemperature, c.liquidFlow, factor*v, c)
        return z.heatW - c.designHeatW

    sizing = load_case(ROOT, 'cases/C0024/case.json').settings.sizing
    load = mission.heat[:-1].max()*b.numSegments*b.transverseCells
    np.testing.assert_allclose(c.designHeatW, load*(1+sizing.heat_margin_fraction))
    threshold = brentq(margin, 1.5, 2.1)
    np.testing.assert_allclose(c.faceVelocity, np.ceil(1000*threshold)/1000)
    print('Minimum speed', threshold, 'target W', c.designHeatW)
    rows = []
    for v in [1.811, 1.90, 1.95, np.ceil(1000*threshold)/1000, 2.0]:
        c.faceVelocity = v
        c.airFlow = factor*v
        z = radiator_step(c.designHotInlet, c.ambientTemperature, c.liquidFlow, c.airFlow, c)
        s = OutletAreaController(c, case.outletSettings).schedule(mission)
        assert c.exitArea == outlet
        speed = s.air_mass_flow_kg_s[:-1]/factor
        np.testing.assert_allclose(speed[cruise], 2.0, atol=1e-6)

        peak, mean, spread = axial_trace(case, s).max(axis=0)
        fan = dt @ s.fan_power_W[:-1]/1000
        prop = dt @ s.propulsion_power_W[:-1]/1000
        pump = dt @ s.pump_power_W[:-1]/1000
        rows.append(dict(target_m_s=v, capacity_W=z.heatW, margin_W=z.heatW-c.designHeatW,
                         core_Pa=z.airPressureDrop, liquid_Pa=z.liquidPressureDrop, cruise_m_s=speed[cruise].mean(),
                         fan_kJ=fan, propulsion_kJ=prop, pump_kJ=pump, total_kJ=fan+prop+pump,
                         peak_C=peak, mean_K=mean, global_K=spread,
                         switches_s=' / '.join(map(str, s.switch_times_s))))
    result = pd.DataFrame(rows)
    print(result.round(5).to_string(index=False))
    out = ROOT/'out/C0024'
    out.mkdir(parents=True, exist_ok=True)
    result.to_csv(out/'fixed_core_speed.csv', index=False)
    result.to_csv(out/'C0024R03_speed.csv', index=False)


if __name__ == '__main__':
    review()
    review_supply()
