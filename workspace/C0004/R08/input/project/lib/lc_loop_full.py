"""Complete liquid-loop assembly; component models remain in BTMS_model.

Parameters, boundary conditions and results use SimpleNamespace for attribute
access. This module owns inventory dynamics, power accounting and outlet policy.
"""
from copy import copy
from types import SimpleNamespace
import math
import numpy as np

from .BTMS_model import (
    LiquidAirRadiator,
    air_path,
    air_supply,
    cal_friction_factor_rect_channel,
    coldplate_step,
)


SIGNAL_NAMES = (
    'next_maximum_temperature_C',
    'next_temperature_spread_K',
    'coldplate_inlet_temperature_C',
    'coldplate_outlet_temperature_C',
    'radiator_liquid_outlet_temperature_C',
    'radiator_air_outlet_temperature_C',
    'coldplate_heat_transfer_W',
    'radiator_heat_transfer_W',
    'radiator_air_pressure_drop_Pa',
    'radiator_liquid_pressure_drop_Pa',
    'pump_power_W',
    'fan_power_W',
    'additional_drag_N',
    'additional_propulsion_power_W',
    'total_electric_power_W',
    'energy_balance_residual_J',
    'pressure_balance_residual_Pa',
)


def loop_power(liquid_mass_flow_kg_s, air_mass_flow_kg_s, aircraft_speed_m_s, radiator, parameters):
    coldplate = parameters.coldplate

    # Coldplate channel area A (m2), diameter D_h (m), velocity v (m/s).
    A_ch = coldplate.channelWidth * coldplate.channelHeight
    D_h = 2 * A_ch / (coldplate.channelWidth + coldplate.channelHeight)
    v_ch = liquid_mass_flow_kg_s / (coldplate.numParallelChannels * parameters.rhoLiquid * A_ch)
    Re_ch = parameters.rhoLiquid * v_ch * D_h / parameters.muLiquid
    assert Re_ch < 2300
    f_D_ch = cal_friction_factor_rect_channel(Re_ch, coldplate.channelWidth, coldplate.channelHeight)

    # Coldplate pressure drop dp_plate (Pa).
    dp_plate = f_D_ch * coldplate.channelLength / D_h * parameters.rhoLiquid * v_ch ** 2 / 2

    # Pipe geometry, Re and Darcy friction factor f_D.
    A_pipe = math.pi * parameters.pipeDiameter ** 2 / 4
    v_pipe = liquid_mass_flow_kg_s / (parameters.rhoLiquid * A_pipe)
    Re_pipe = parameters.rhoLiquid * v_pipe * parameters.pipeDiameter / parameters.muLiquid
    assert Re_pipe < 100000.0
    if Re_pipe < 2300:
        f_D_pipe = 64 / Re_pipe
    elif Re_pipe >= 4000:
        f_D_pipe = 0.3164 * Re_pipe ** (-0.25)
    else:
        theta = (Re_pipe - 2300) / 1700
        f_D_pipe = (1 - theta) * 64 / 2300 + theta * 0.3164 * 4000 ** (-0.25)

    # Pipe pressure drop (Pa) and pump electric power (W).
    dp_pipe = (f_D_pipe * parameters.pipeLength / parameters.pipeDiameter + parameters.Kpipe) * parameters.rhoLiquid * v_pipe ** 2 / 2
    P_pump = (dp_plate + radiator.liquidPressureDrop + dp_pipe) * liquid_mass_flow_kg_s / (parameters.rhoLiquid * parameters.pumpEfficiency)
    pressure_path = air_path(air_mass_flow_kg_s, aircraft_speed_m_s, parameters)
    P_fan = pressure_path.fan * air_mass_flow_kg_s / (parameters.rhoAir * parameters.fanEfficiency)

    # Additional drag D_add (N) and battery-side propulsion power P_prop (W).
    D_add = air_mass_flow_kg_s * (aircraft_speed_m_s - pressure_path.exitVelocity)
    P_prop = D_add * aircraft_speed_m_s / (parameters.propellerEfficiency * parameters.motorEfficiency * parameters.inverterEfficiency)
    if not parameters.thrustCredit:
        P_prop = max(0, P_prop)
    return SimpleNamespace(
        pumpW=P_pump,
        fanW=P_fan,
        dragN=D_add,
        propulsionW=P_prop,
        totalW=P_pump + P_fan + P_prop,
        platePressureDrop=dp_plate,
        pipePressureDrop=dp_pipe,
        pressureResidualPa=pressure_path.residual,
    )


def loop_step(state_vector, cell_heat_generation_W, liquid_mass_flow_kg_s, air_mass_flow_kg_s, air_inlet_temperature_C, aircraft_speed_m_s, parameters):
    assert parameters.timeStep == 1 and np.isfinite(state_vector).all()
    battery_next_C, coolant_node_temperature_C = coldplate_step(state_vector[:20], cell_heat_generation_W, liquid_mass_flow_kg_s, state_vector[20], parameters)
    radiator_result = LiquidAirRadiator(parameters).evaluate(coolant_node_temperature_C[-1], air_inlet_temperature_C, liquid_mass_flow_kg_s, air_mass_flow_kg_s)

    # Inventory update: alpha is the liquid replacement fraction per step.
    alpha = liquid_mass_flow_kg_s * parameters.timeStep / parameters.coolantInventory
    assert 0 < alpha <= 1
    T_mix_next = state_vector[20] + alpha * (radiator_result.liquidOut - state_vector[20])

    # Electric power and coldplate heat Q_plate (W).
    electric_power = loop_power(liquid_mass_flow_kg_s, air_mass_flow_kg_s, aircraft_speed_m_s, radiator_result, parameters)
    Q_plate = liquid_mass_flow_kg_s * parameters.cpLiquid * (coolant_node_temperature_C[-1] - state_vector[20])
    coldplate = parameters.coldplate

    # Energy increments dE (J) and energy-balance residual r_E (J).
    N_cell = coldplate.transverseCells * coldplate.numSegments
    dE_b = N_cell * coldplate.cellMass * coldplate.cellSpecificHeat * np.sum(battery_next_C - state_vector[:20]) / coldplate.numSegments
    dE_l = parameters.coolantInventory * parameters.cpLiquid * (T_mix_next - state_vector[20])
    r_E = dE_b + dE_l - (N_cell * cell_heat_generation_W - radiator_result.heatW) * parameters.timeStep

    # Assemble the storage vector for named outputs.
    signal_vector = np.array([
        battery_next_C.max(),
        np.ptp(battery_next_C),
        state_vector[20],
        coolant_node_temperature_C[-1],
        radiator_result.liquidOut,
        radiator_result.airOut,
        Q_plate,
        radiator_result.heatW,
        radiator_result.airPressureDrop,
        radiator_result.liquidPressureDrop,
        electric_power.pumpW,
        electric_power.fanW,
        electric_power.dragN,
        electric_power.propulsionW,
        electric_power.totalW,
        r_E,
        electric_power.pressureResidualPa,
    ])
    return (np.r_[battery_next_C, T_mix_next], signal_vector, coolant_node_temperature_C)


class OutletAreaController:
    """Causal two-position outlet object: hysteresis, dwell and finite stroke."""
    def __init__(self, parameters, settings):
        self.parameters = parameters
        self.settings = settings
        self.small_area_m2 = parameters.exitArea
        self.large_area_m2 = parameters.width * parameters.height
        self.reset()

    def reset(self):
        self.commanded_position = 2
        self.current_area_m2 = self.large_area_m2
        self._start_area_m2 = self.current_area_m2
        self._target_area_m2 = self.current_area_m2
        self._stroke_start_s = -np.inf
        self._last_switch_s = -np.inf
        self.switch_times_s = []
        self._operating_point_cache = {}

    def operating_point(self, outlet_area_m2: float, aircraft_speed_m_s: float):
        cache_key = (outlet_area_m2, aircraft_speed_m_s)
        if cache_key not in self._operating_point_cache:
            parameters = copy(self.parameters)
            parameters.exitArea = outlet_area_m2
            air_mass_flow, air_inlet_temperature, fan = air_supply(
                aircraft_speed_m_s, parameters.ambientTemperature, parameters)
            radiator = LiquidAirRadiator(parameters)
            radiator_result = radiator.evaluate(parameters.designHotInlet, air_inlet_temperature,
                                                parameters.liquidFlow, air_mass_flow)
            power = loop_power(parameters.liquidFlow, air_mass_flow, aircraft_speed_m_s,
                               radiator_result, parameters)
            self._operating_point_cache[cache_key] = SimpleNamespace(
                outlet_area_m2=outlet_area_m2,
                air_mass_flow_kg_s=air_mass_flow,
                air_inlet_temperature_C=air_inlet_temperature,
                pump_power_W=power.pumpW,
                fan_power_W=power.fanW,
                propulsion_power_W=power.propulsionW,
                total_power_W=power.totalW,
                fan_pressure_Pa=fan.fanPressure,
                fan_speed_fraction=fan.fanSpeedFraction,
            )
        return self._operating_point_cache[cache_key]

    def step(self, time_s: float, aircraft_speed_m_s: float):
        moving = time_s - self._stroke_start_s < self.settings.strokeTime_s
        if not moving and time_s - self._last_switch_s >= self.settings.minimumDwell_s:
            other_position = 3 - self.commanded_position
            areas = (self.small_area_m2, self.large_area_m2)
            current = self.operating_point(areas[self.commanded_position - 1], aircraft_speed_m_s)
            other = self.operating_point(areas[other_position - 1], aircraft_speed_m_s)
            if current.total_power_W - other.total_power_W > self.settings.switchMarginW:
                self._start_area_m2 = self.current_area_m2
                self._target_area_m2 = areas[other_position - 1]
                self._stroke_start_s = time_s
                self._last_switch_s = time_s
                self.commanded_position = other_position
                self.switch_times_s.append(time_s)

        # Apply the finite-stroke outlet-area motion.
        if np.isfinite(self._stroke_start_s):
            fraction = min(1, max(0, (time_s - self._stroke_start_s) / self.settings.strokeTime_s))
            self.current_area_m2 = self._start_area_m2 + fraction * (self._target_area_m2 - self._start_area_m2)

        # Evaluate the actual outlet area after motion.
        point = self.operating_point(self.current_area_m2, aircraft_speed_m_s)
        # The cache stores steady operating points; motion flags belong to this step.
        point = copy(point)
        point.commanded_position = self.commanded_position
        point.moving = time_s - self._stroke_start_s < self.settings.strokeTime_s
        return point

    def schedule(self, mission):
        self.reset()
        points = [self.step(float(t), float(v)) for t, v in zip(mission.time, mission.speed)]
        return assemble_outlet_schedule(mission.time, points, self.switch_times_s)


def load_liquid_loop_case(path):
    """Convert the shared JSON input to editable attribute-style objects."""
    import json
    from pathlib import Path

    if Path(path).is_dir():
        from .thermal_exchange import read_exchange_case
        return read_exchange_case(path)

    header = json.loads(Path(path).read_text(encoding='utf-8'))
    if 'objects' in header and 'settings_schema' in header:
        from .thermal_exchange import read_loop_profile
        from .config_io import project_root
        root = project_root(Path(path).parent)
        return read_loop_profile(root, Path(path).resolve().relative_to(root).as_posix())

    document = json.loads(Path(path).read_text(encoding='utf-8'),
                          object_hook=lambda fields: SimpleNamespace(**fields))
    document.mission.time = np.asarray(document.mission.time, dtype=float)
    document.mission.heat = np.asarray(document.mission.heat, dtype=float)
    document.mission.speed = np.asarray(document.mission.speed, dtype=float)
    return document


def simulate_liquid_loop(case):
    """Reusable evaluation; C0009 also exposes this recurrence in its notebook."""
    parameters = case.config
    mission = case.mission
    assert parameters.coldplate.numSegments == 20 and parameters.timeStep == 1
    assert parameters.cpLiquid == parameters.coldplate.coolantSpecificHeat
    schedule = OutletAreaController(parameters, case.outletSettings).schedule(mission)
    states = np.full((len(mission.time), 21), parameters.initialTemperature, dtype=float)
    metrics = np.zeros((len(mission.time), 17))
    coolant_nodes = np.zeros((len(mission.time), 20))
    for index in range(len(mission.time)):
        local_parameters = copy(parameters)
        local_parameters.exitArea = schedule.outlet_area_m2[index]
        next_state, metrics[index], coolant_nodes[index] = loop_step(
            states[index], mission.heat[index], parameters.liquidFlow,
            schedule.air_mass_flow_kg_s[index], schedule.air_inlet_temperature_C[index],
            mission.speed[index], local_parameters)
        if index < len(mission.time) - 1:
            states[index + 1] = next_state
    return SimpleNamespace(
        time=mission.time,
        states=states,
        metrics=metrics,
        coolantNodes=coolant_nodes,
        schedule=schedule,
        config=parameters,
    )


def advance_liquid_loop(state, boundary,
                        parameters):
    local_parameters = copy(parameters)
    local_parameters.exitArea = boundary.outlet_area_m2
    next_state, signals, coolant_nodes = loop_step(
        np.r_[state.battery_temperature_C, state.coolant_inventory_temperature_C],
        boundary.cell_heat_generation_W, boundary.liquid_mass_flow_kg_s,
        boundary.air_mass_flow_kg_s, boundary.air_inlet_temperature_C,
        boundary.aircraft_speed_m_s, local_parameters)
    return SimpleNamespace(
        next_state=SimpleNamespace(
            battery_temperature_C=next_state[:20],
            coolant_inventory_temperature_C=float(next_state[20]),
        ),
        coolant_node_temperature_C=coolant_nodes,
        signals=SimpleNamespace(**dict(zip(SIGNAL_NAMES, signals))),
        signal_vector=signals,
    )


def assemble_outlet_schedule(time_s, points, switch_times_s):
    """Store named outlet histories and the matrix used for MATLAB comparison."""
    names = (
        'outlet_area_m2',
        'air_mass_flow_kg_s',
        'air_inlet_temperature_C',
        'pump_power_W',
        'fan_power_W',
        'propulsion_power_W',
        'excluded_actuator_power_W',
        'fan_pressure_Pa',
        'fan_speed_fraction',
        'commanded_position',
        'moving',
    )
    history = SimpleNamespace(time_s=np.asarray(time_s),
                              switch_times_s=np.asarray(switch_times_s))
    for name in names:
        if name == 'excluded_actuator_power_W':
            values = np.full(len(points), np.nan)
        else:
            values = np.array([getattr(point, name) for point in points])
        setattr(history, name, values)

    # Matrix export order is fixed for the independent MATLAB replay.
    history.data = np.column_stack([getattr(history, name) for name in names])
    return history
