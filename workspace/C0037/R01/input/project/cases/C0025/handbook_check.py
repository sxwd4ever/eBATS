"""Audit HEDH against the same Fig. 4 points and propagate fan duty for AC-PARK."""
from pathlib import Path
import sys

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from cases.C0025.fit_friction import OUTPUT, PARK, main as fit_curves
from lib.air_resistance import AirBank, handbook_eu, row_factor
from lib.config_io import load_case, to_plain
from lib.mission_io import load_excel_mission


def compare_curves(points):
    points['handbook'] = [handbook_eu(row.Re, row.pitch) for row in points.itertuples()]
    summary = []
    for pitch, group in points.groupby('pitch'):
        for model in ['Park', 'handbook', 'log_quadratic']:
            for scope, subset in [('all', group), ('held_out', group.loc[~group.fit])]:
                error = 100 * (subset[model] / subset.digitized - 1)
                summary.append(dict(pitch=pitch, scope=scope, model=model, count=len(error),
                                    bias_pct=error.mean(), mape_pct=error.abs().mean(),
                                    max_pct=error.abs().max()))
    points.to_csv(OUTPUT / 'handbook_points.csv', index=False)
    pd.DataFrame(summary).to_csv(OUTPUT / 'handbook_metrics.csv', index=False)


def evaluate_reference():
    profile = load_case(ROOT, 'cases/C0004/history_R06.json')
    validation = load_case(ROOT, 'cases/C0016/case.json')
    objects = validation.objects
    geometry = objects.air_module
    battery = objects.battery
    pitch = 1 + geometry.gap_m / battery.diameter_m
    if not np.isclose(pitch, 1.25):
        raise ValueError('Expected the 1.25 AC-PARK reference bank')
    air = profile.objects.air
    rho = air.density_kg_m3
    mu = air.viscosity_Pa_s
    bank = AirBank(battery.diameter_m, battery.height_m, objects.layout.flow_segments,
                   objects.layout.transverse_cells, geometry.fan_efficiency)
    mission = load_excel_mission(ROOT, to_plain(profile.task))
    speed = mission.speed[:-1]
    dt = np.diff(mission.time)
    stages = profile.objects.stages
    cruise = (mission.time[:-1] >= stages.cooling_start_s) & (mission.time[:-1] < stages.cooling_end_s)
    ram = bank.recovery * rho * speed**2 / 2
    readings = pd.read_csv(OUTPUT / 'comparison.csv')
    readings = readings.loc[readings.pitch == 1.25]
    records = []
    for velocity in profile.settings.SCAN_VALUES.V_air_list:
        result = bank.evaluate(velocity, geometry.gap_m, rho, mu, speed, dt)
        reynolds = result['Re_gap']
        if not readings.Re.min() <= reynolds <= readings.Re.max():
            raise ValueError('Outside digitized Re range')
        graph = np.exp(np.interp(np.log(reynolds), np.log(readings.Re), np.log(readings.digitized)))
        amplitude, exponent, constant = PARK[1.25]
        park = amplitude * reynolds**(-exponent) + constant
        eu = handbook_eu(reynolds, 1.25)
        correction = row_factor(reynolds, bank.rows)
        flow = result['air_flow_m3_s']
        for model, factor in [('Park', park), ('Eq45', eu), ('Eq45_rows', eu * correction),
                              ('Fig4_rows', graph * correction)]:
            drop = bank.rows * rho * (5 * velocity)**2 / 2 * factor
            power = flow * np.maximum(drop - ram, 0) / bank.efficiency
            records.append(dict(velocity_m_s=velocity, Re=reynolds, model=model, coefficient=factor,
                                pressure_Pa=drop, peak_W=power.max(), active_s=dt[power > 0].sum(),
                                fan_J=power @ dt, cruise_only_fan_J=power[cruise] @ dt[cruise]))
        if not np.isclose(records[-2]['fan_J'], result['E_fan_cumulative_J']):
            raise ValueError('Fan power integration mismatch')
    results = pd.DataFrame(records)
    reference = results.loc[results.model == 'Fig4_rows'].set_index('velocity_m_s')
    for field in ['pressure_Pa', 'peak_W', 'fan_J']:
        scale = results.velocity_m_s.map(reference[field])
        results[field + '_deviation_pct'] = 100 * (results[field] / scale - 1)
    return results


def plot_check(points, energy):
    figure, axes = plt.subplots(1, 2, figsize=(11, 4.3), constrained_layout=True)
    reference = points.loc[points.pitch == 1.25]
    axes[0].scatter(reference.Re, reference.digitized, color='#223954', s=18, label='Fig. 4 readings')
    for column, label, color in [('handbook', 'HEDH Eq. 45', '#008577'), ('Park', 'Park Eq. 26', '#c35722')]:
        axes[0].plot(reference.Re, reference[column], color=color, label=label)
    axes[0].set(xscale='log', xlabel='Re based on gap velocity', ylabel='Base pressure coefficient',
                title='Equilateral bank, transverse pitch / D = 1.25')
    axes[0].set_xticks([2000, 5000, 10000, 20000, 30000], ['2000', '5000', '10000', '20000', '30000'])
    axes[0].tick_params(axis='x', which='minor', labelbottom=False)
    for model, label, color in [('Park', 'Park', '#c35722'), ('Eq45_rows', 'HEDH + row correction', '#008577'),
                                ('Fig4_rows', 'Fig. 4 + row correction', '#223954')]:
        rows = energy.loc[energy.model == model]
        axes[1].plot(rows.velocity_m_s, rows.fan_J / 1000, 'o--' if model == 'Fig4_rows' else 'o-',
                     label=label, color=color)
    axes[1].set(xlabel='Inlet velocity (m/s)', ylabel='Fan electricity (kJ/module)',
                title='1920 s, continuous airflow demand')
    for axis in axes:
        axis.legend(frameon=False)
        axis.grid(alpha=0.2)
    figure.savefig(OUTPUT / 'handbook_check.png', dpi=160)
    plt.close(figure)


if __name__ == '__main__':
    fit_curves()
    samples = pd.read_csv(OUTPUT / 'comparison.csv')
    compare_curves(samples)
    energy = evaluate_reference()
    energy.to_csv(OUTPUT / 'reference_energy.csv', index=False)
    plot_check(samples, energy)
