"""Scalar replay of the shared C0012 Power library equations.

Source is preserved in data/C0012/power_source.json. Efficiencies identify the
report and current library variants. No thermal mission is modified.
"""
from dataclasses import dataclass
import math

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class Aircraft:
    mass_kg: float = 3175.
    lift_motor_efficiency: float = .92
    lift_esc_efficiency: float = .95
    propulsion_efficiency: float = .749075


def atmosphere(height):
    temperature = 298.15 - .0065 * height
    pressure = 101325 * (temperature / 298.15)**(9.80665 / (287.05287 * .0065))
    return pressure / (287.05287 * temperature), math.sqrt(1.4 * 287.05287 * temperature)


def power(phase, speed, vertical_speed, acceleration, height, aircraft):
    rho, sound_speed = atmosphere(height)
    weight = aircraft.mass_kg * 9.80665
    area = 21.114327272727273
    q = .5 * rho * speed**2
    cosine = max(math.cos(math.atan2(vertical_speed, speed)), 1e-6)
    if phase in (1, 7, 8):
        fraction = 1.
    elif phase == 2:
        ratio = np.clip(speed / (190 / 3.6), 0, 1)
        local = np.clip((ratio - .015) / .985, 0, 1)
        fraction = 1. if ratio <= .015 else .05 + .95 * (1 - local)**.55
    elif phase == 6:
        fraction = .05 + .95 * np.clip((190 / 3.6 - speed) / (190 / 3.6), 0, 1)**.60
    else:
        fraction = 1. if speed <= 1e-8 else np.clip(1 - q * area * .8577798294743834 * cosine / weight, 0, 1)
    thrust = fraction * weight
    disk_area = 4 * math.pi * 1.95**2
    tip_speed = .65 * sound_speed
    hover_velocity = math.sqrt(thrust / (2 * rho * disk_area))
    axial_velocity = -vertical_speed / 2 + math.sqrt((vertical_speed / 2)**2 + hover_velocity**2)
    induced_factor = .93 if phase == 1 and vertical_speed > 1e-6 else 1.
    profile = .09920658119394811 * .00918 * rho * disk_area * tip_speed**3 * fraction / 8
    axial = induced_factor * thrust * max(axial_velocity + vertical_speed, 0) + profile
    transition_velocity = hover_velocity
    for _ in range(100):
        updated = hover_velocity**2 / max(math.sqrt(speed**2 + (vertical_speed + transition_velocity)**2), 1e-8)
        if abs(updated - transition_velocity) < 1e-8:
            transition_velocity = updated
            break
        transition_velocity = .65 * transition_velocity + .35 * updated
    profile_forward = profile * (1 + .15 * (speed / max(tip_speed, 1e-6))**2)
    if phase == 2:
        ratio = np.clip(speed / 15, 0, 1)
        factor = 1 + .08 * (6 * ratio**5 - 15 * ratio**4 + 10 * ratio**3)
        rotor = factor * thrust * max(transition_velocity + vertical_speed, 0) + profile_forward
    elif vertical_speed >= 0 and speed > 0:
        forward = 1.08 * thrust * max(transition_velocity + vertical_speed, 0) + profile_forward
        ratio = np.clip((speed - 3) / 12, 0, 1)
        blend = ratio**2 * (3 - 2 * ratio)
        rotor = (1 - blend) * axial + blend * forward
    else:
        rotor = axial
    lift_kw = 0. if fraction < 1e-8 else rotor / (aircraft.lift_motor_efficiency * aircraft.lift_esc_efficiency) / 1000
    if speed < 1e-8:
        forward_kw = 0.
    else:
        wing_load = (1 - fraction) * weight
        cl = wing_load / cosine / max(q * area, 1e-8)
        cd = .026619542307867682 + (.0035 if phase == 4 else 0) + cl**2 / (math.pi * .8 * 11)
        vertical = wing_load * vertical_speed * (.85 if phase == 5 and vertical_speed < 0 else 1)
        mechanical = q * area * cd * speed + vertical
        if vertical_speed < 0:
            mechanical = max(mechanical, 0)
        mechanical += aircraft.mass_kg * max(acceleration, 0) * speed
        forward_kw = mechanical / aircraft.propulsion_efficiency / 1000
    return lift_kw, forward_kw, float(fraction)


def mission(duration_s, dt=1., legacy=True):
    """Midpoint quadrature. Legacy follows SLX's original phase geometry."""
    durations = np.array(duration_s, dtype=float)
    bounds = np.r_[0, durations.cumsum()]
    rows = []
    altitude = 0.
    for phase, duration in enumerate(durations, 1):
        count = round(duration / dt)
        assert abs(count * dt - duration) < 1e-8
        for j in range(count):
            local = (j + .5) * dt
            ratio = local / duration
            v1, v2 = [(0,0),(0,190),(190,241),(241,241),(241,190),(190,0),(0,0),(0,0)][phase-1]
            v1 /= 3.6
            v2 /= 3.6
            if legacy and phase == 2:
                end_a = .25
                start_a = end_a + ((v2-v1)/duration - end_a) * 1.5
                acceleration = end_a + (start_a-end_a)*(1-ratio**2)
                speed = v1 + duration*(start_a*ratio-(start_a-end_a)*ratio**3/3)
            else:
                acceleration = (v2-v1)/duration
                speed = v1 + acceleration * local
            vertical = [2.5,2.5,2.5,0,-2.5,-2.5,0,-2.5][phase-1]
            if legacy:
                h0 = [0,15,90,457,450,90,15,15][phase-1]
            else:
                h0 = altitude
            height = max(h0 + vertical * local, 0)
            rows.append((bounds[phase-1]+local,phase,speed,vertical,acceleration,height,dt))
        altitude = max(altitude + vertical * duration, 0)
    return pd.DataFrame(rows, columns=['time_s','phase','speed_m_s','vertical_m_s','acceleration_m_s2','height_m','dt_s'])


def replay(trace, aircraft):
    return np.array([power(int(r.phase),r.speed_m_s,r.vertical_m_s,r.acceleration_m_s2,r.height_m,aircraft)
                     for r in trace.itertuples()])
