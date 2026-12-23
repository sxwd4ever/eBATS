"""HEDH (1983) 2.2.4, equilateral staggered banks, fixed inlet air properties."""
from dataclasses import dataclass
import math

import numpy as np


def handbook_eu(reynolds, pitch):
    """Eqs. 45, 47 and 49–52 at tabulated pitches, before row correction."""
    if not 1000 < reynolds < 2e6:
        raise ValueError('Re outside high-Re handbook branches')
    if pitch == 1.25:
        coefficients = (0.245, 3390, -9.84e6, 1.32e10, -5.99e12)
    elif pitch == 1.5:
        coefficients = (0.203, 2480, -7.58e6, 1.04e10, -4.82e12)
    elif pitch == 2 and reynolds < 1e4:
        coefficients = (0.343, 303, -7.17e4, 8.8e6, -3.8e8)
    elif pitch == 2:
        coefficients = (0.162, 1810, 7.92e7, -1.65e12, 8.72e15)
    elif pitch == 2.5 and reynolds < 5000:
        coefficients = (0.33, 98.9, -1.48e4, 1.92e6, -8.62e7)
    elif pitch == 2.5:
        coefficients = (0.119, 4980, -5.07e7, 2.51e11, -4.63e14)
    else:
        raise ValueError('Expected tabulated pitch ratio')
    return sum(value / reynolds**order for order, value in enumerate(coefficients))


def row_factor(reynolds, rows):
    """Table 1, staggered rows. Sum individual corrections before log-Re interpolation."""
    if rows < 4 or not 1000 <= reynolds <= 1e5:
        raise ValueError('Outside supported row correction range')
    excess = np.interp(math.log10(reynolds), [3, 4, 5], [-0.66, 0.209, 0.69])
    return 1 + excess / rows


@dataclass(frozen=True)
class AirBank:
    diameter: float
    height: float
    rows: int
    transverse: int
    efficiency: float
    recovery: float = 0.30

    def resistance(self, velocity, gap, density, viscosity):
        pitch = 1 + gap / self.diameter
        if not 1.11 <= pitch <= 1.5 or min(velocity, density, viscosity, self.efficiency) <= 0:
            raise ValueError('Outside supported C0004 geometry or flow conditions')
        if math.isclose(pitch, 1.25):
            pitch = 1.25
        maximum = velocity * pitch / (pitch - 1)
        reynolds = density * maximum * self.diameter / viscosity
        correction = row_factor(reynolds, self.rows)
        lower = handbook_eu(reynolds, 1.25)
        upper = handbook_eu(reynolds, 1.5)
        eu = lower + (pitch - 1.25) / 0.25 * (upper - lower)
        mode = 'tabulated' if pitch in (1.25, 1.5) else 'interpolated'
        if pitch < 1.25:
            mode = 'extrapolated'

        if reynolds < 7000:
            alternative = 1.42 * (pitch - 1)**(-0.33) * reynolds**(-0.15)
        else:
            alternative = 5.2 * (pitch - 1)**(-0.25) * reynolds**(-0.29)
        area = self.height * self.diameter * (1 + (self.transverse - 1) * pitch)
        flow = velocity * area
        head = self.rows * density * maximum**2 / 2
        pressure = head * eu * correction
        return pitch, mode, reynolds, eu, correction, alternative, flow, head, pressure

    def evaluate(self, velocity, gap, density, viscosity, speed, dt=1.0):
        """Full-mission fan-only accounting with explicit close-pitch sensitivity."""
        pitch, mode, reynolds, eu, correction, alternative, flow, head, pressure = self.resistance(
            velocity, gap, density, viscosity
        )
        ram = self.recovery * density * np.asarray(speed)**2 / 2
        power = flow * np.maximum(pressure - ram, 0) / self.efficiency

        def energy(drop, volume_flow):
            return float(np.sum(np.maximum(drop - ram, 0) * volume_flow * dt / self.efficiency))

        fixed_flow = self.height * self.diameter * (1 + (self.transverse - 1) * 1.25) * velocity
        fixed_re = density * 5 * velocity * self.diameter / viscosity
        fixed_head = self.rows * density * (5 * velocity)**2 / 2
        fixed_eu = handbook_eu(fixed_re, 1.25) * row_factor(fixed_re, self.rows)
        park = 265.4245 * fixed_re**(-1.0482) + 0.0807
        return dict(
            pitch_ratio=pitch, pitch_method=mode, Re_gap=reynolds, Eu_base=eu,
            row_factor=correction, air_flow_m3_s=flow, delta_p_Pa=pressure,
            peak_fan_W=float(np.max(power)), fan_on_s=float(np.sum((power > 0) * dt)),
            E_fan_cumulative_J=float(np.sum(power * dt)),
            E_fan_no_row_J=energy(head * eu, flow),
            E_fan_power_law_J=energy(head * alternative * correction, flow),
            E_fan_fixed125_J=energy(fixed_head * fixed_eu, fixed_flow),
            E_fan_Park_fixed125_J=energy(fixed_head * park, fixed_flow),
        )
