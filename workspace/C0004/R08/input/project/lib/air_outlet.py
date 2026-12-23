"""Air-cooled module using the C0024 two-position controller and pressure budget."""
from types import SimpleNamespace
from math import sqrt, pi

import CoolProp.CoolProp as CP
import numpy as np
import pandas as pd
from scipy.optimize import brentq

from .air_resistance import AirBank
from .BTMS_model import select_correction_factor, zukauskas_nusellet
from .lc_loop_full import OutletAreaController


class AirOutlet(OutletAreaController):
    def __init__(self, objects, loop, velocity, gap, ambient, small_area=None, power_law=False):
        self.parameters = p = loop.config
        self.settings = loop.outletSettings
        self.battery = b = objects.battery
        self.ambient = ambient
        self.gap = gap
        self.velocity = velocity
        self.power_law = power_law
        layout = objects.layout
        self.bank = AirBank(b.diameter_m, b.height_m, layout.flow_segments, layout.transverse_cells,
                            p.fanEfficiency, p.inletPressureRecovery)
        state = ('T', ambient + 273.15, 'P', objects.boundary.pressure_Pa, objects.air.fluid)
        self.rho = CP.PropsSI('D', *state)
        self.mu = CP.PropsSI('V', *state)
        self.cp = CP.PropsSI('C', *state)
        self.k = CP.PropsSI('L', *state)

        design = self.bank.resistance(velocity, gap, self.rho, self.mu)
        self.pitch_method = design[1]
        self.large_area_m2 = design[6] / velocity
        available = self.ram(p.cruiseSpeed) - self.loss(velocity)
        self.matched = available > self.rho * velocity**2 / 2
        if small_area is None:
            if not self.matched:
                raise ValueError('No matched small outlet at the prescribed cruise flow')
            small_area = design[6] / sqrt(2 * available / self.rho)
        if not 0 < small_area <= self.large_area_m2:
            raise ValueError('Invalid outlet area')
        self.small_area_m2 = small_area
        self.reset()

    def ram(self, speed):
        return self.parameters.inletPressureRecovery * self.rho * speed**2 / 2

    def loss(self, velocity):
        values = self.bank.resistance(velocity, self.gap, self.rho, self.mu)
        drop = values[7] * values[5] * values[4] if self.power_law else values[8]
        return drop + self.parameters.ductLossK * self.rho * velocity**2 / 2

    def operating_point(self, outlet_area_m2, aircraft_speed_m_s):
        key = (outlet_area_m2, aircraft_speed_m_s)
        if key in self._operating_point_cache:
            return self._operating_point_cache[key]
        p = self.parameters
        ram = self.ram(aircraft_speed_m_s)
        ratio = self.large_area_m2 / outlet_area_m2

        def deficit(v):
            return self.loss(v) + self.rho * (v * ratio)**2 / 2 - ram

        v = self.velocity
        if deficit(v) < -1e-8:
            upper = v * 1.25
            while deficit(upper) < 0:
                upper *= 1.25
            v = brentq(deficit, v, upper, xtol=1e-13)

        flow = v * self.large_area_m2
        pressure = max(0., deficit(v))
        if pressure < 1e-8:
            pressure = 0.
        fraction = 0.
        if pressure:
            fraction = sqrt(pressure / p.fanShutoffPressure + (v / (p.fanFreeFlowRatio * self.velocity))**2)
        fan = pressure * flow / p.fanEfficiency
        drag = self.rho * flow * (aircraft_speed_m_s - v * ratio)
        propulsion = drag * aircraft_speed_m_s / (p.propellerEfficiency * p.motorEfficiency * p.inverterEfficiency)
        if not p.thrustCredit:
            propulsion = max(0., propulsion)
        point = SimpleNamespace(
            outlet_area_m2=outlet_area_m2, air_mass_flow_kg_s=flow * self.rho,
            air_inlet_temperature_C=self.ambient, pump_power_W=0.,
            fan_power_W=fan, propulsion_power_W=propulsion,
            face_m_s=v, exit_m_s=v * ratio, ram_Pa=ram, loss_Pa=self.loss(v),
            exit_head_Pa=self.rho * (v * ratio)**2 / 2, residual_Pa=pressure - deficit(v),
            fan_pressure_Pa=pressure, fan_speed_fraction=fraction, total_power_W=fan + propulsion,
        )
        self._operating_point_cache[key] = point
        return point

    def simulate(self, speed, heat, mode='variable'):
        """Left-endpoint inputs, one second per interval, temperatures at interval end."""
        if len(speed) != len(heat) or mode not in ('variable', 'large', 'small'):
            raise ValueError('Check mission samples and outlet mode')
        self.reset()
        if mode == 'variable':
            points = [self.step(t, float(u)) for t, u in enumerate(speed)]
        else:
            area = self.large_area_m2 if mode == 'large' else self.small_area_m2
            points = [self.operating_point(area, float(u)) for u in speed]
        data = pd.DataFrame([vars(point) for point in points])
        data.rename(columns={'fan_power_W': 'fan_W', 'propulsion_power_W': 'propulsion_W'}, inplace=True)
        data.insert(0, 'start_s', np.arange(len(speed)))
        data.insert(1, 'speed_m_s', speed)
        if data.residual_Pa.abs().max() > 1e-6 or data.fan_speed_fraction.max() > 1:
            raise ValueError('Pressure imbalance or fan capacity exceeded')
        self.thermal(data, heat)
        return data

    def thermal(self, data, heat):
        """Eliminate row heat duty from the implicit C0004 balances, one cell per row per lane."""
        b = self.battery
        capacity = b.mass_kg * b.specific_heat_J_kg_K
        pr = self.cp * self.mu / self.k
        conductance = {}
        for v in data.face_m_s.unique():
            re = self.rho * v * b.diameter_m / self.mu
            eps = select_correction_factor(self.bank.rows, re)
            nu = zukauskas_nusellet(re, pr, eps, pr)
            conductance[v] = nu * self.k * pi * b.height_m

        rate = data.air_mass_flow_kg_s.to_numpy() * self.cp / self.bank.transverse
        ua = data.face_m_s.map(conductance).to_numpy()
        factor = 1 / (1 / ua + 1 / capacity + 0.5 / rate)
        temperatures = np.full((len(data) + 1, self.bank.rows), self.ambient, dtype=float)
        residual = np.empty(len(data))
        for t, q in enumerate(heat):
            air = self.ambient
            for j, previous in enumerate(temperatures[t]):
                duty = (previous + q / capacity - air) * factor[t]
                temperatures[t + 1, j] = previous + (q - duty) / capacity
                air += duty / rate[t]
            stored = capacity * np.sum(temperatures[t + 1] - temperatures[t])
            residual[t] = self.bank.rows * q - stored - rate[t] * (air - self.ambient)
        data['Tmax_end_C'] = temperatures[1:].max(axis=1)
        data['spread_end_K'] = np.ptp(temperatures[1:], axis=1)
        data['balance_J_per_lane'] = residual
        if not np.isfinite(temperatures).all() or np.max(abs(residual)) > 1e-7:
            raise ValueError('Thermal balance failed')


def intervals(mask):
    edges = np.flatnonzero(np.diff(np.r_[0, mask, 0]))
    return ' '.join(f'[{a},{b})' for a, b in edges.reshape(-1, 2))


def summarize(model, data):
    on = data.fan_pressure_Pa > 0
    return dict(
        small_m2=model.small_area_m2, large_m2=model.large_area_m2, pitch_method=model.pitch_method,
        switch_s=' '.join(str(t) for t in model.switch_times_s), fan_intervals_s=intervals(on),
        fan_on_s=int(on.sum()), peak_Pa=data.fan_pressure_Pa.max(), peak_W=data.fan_W.max(),
        max_fraction=data.fan_speed_fraction.max(), max_velocity=data.face_m_s.max(),
        fan_J=data.fan_W.sum(), propulsion_J=data.propulsion_W.sum(), total_J=data.total_power_W.sum(),
        Tmax_C=data.Tmax_end_C.max(), spread_K=data.spread_end_K.max(),
        pressure_residual_Pa=data.residual_Pa.abs().max(), heat_residual_J=data.balance_J_per_lane.abs().max(),
    )
