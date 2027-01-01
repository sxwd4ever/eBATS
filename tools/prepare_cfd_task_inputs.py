"""Export CFD boundary schedules from the approved 1D result.

This prepares inputs in out only; it does not run CFD or approve an upstream.
Run each case in a separate Python process so result imports stay isolated.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]


def run(case_id):
    import numpy as np
    import pandas as pd
    upstream = {'C0014': 'data/C0004/R08', 'C0015': 'data/C0003/R09'}[case_id]
    candidate = ROOT / upstream
    manifest_file = candidate / 'manifest.json'
    manifest = json.loads(manifest_file.read_text(encoding='utf8'))
    project = ROOT
    for name, record in manifest['files'].items():
        if hashlib.sha256((candidate / name).read_bytes()).hexdigest() != record['sha256']:
            raise ValueError(f'Changed upstream candidate: {name}')
    provenance = json.loads((candidate / 'source_inputs.json').read_text(encoding='utf8'))
    for name, record in provenance['inputs'].items():
        if hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != record['sha256']:
            raise ValueError(f'Input differs from approved computation: {name}')
    runtime_sources = provenance['runtime_sources'] if 'runtime_sources' in provenance else provenance['code_sha256']
    for name, expected in runtime_sources.items():
        if name.startswith('lib/') and hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != expected:
            raise ValueError(f'Thermal implementation changed: {name}')
    sys.path.insert(0, str(project))
    from lib.config_io import load_case
    from lib.lc_loop_full import load_liquid_loop_case, OutletAreaController
    from lib.BTMS_model import coldplate_axial_step, radiator_step
    from lib.air_outlet import AirOutlet

    loop = load_liquid_loop_case(project / 'cases/C0024/case.json')
    mission = loop.mission
    cell = load_case(project, 'cases/C0003/case.json').objects.battery
    dt = np.diff(mission.time)
    volume = np.pi * cell.diameter_m**2 * cell.height_m / 4
    folder = ROOT / 'out' / case_id / 'task_inputs'
    folder.mkdir(parents=True, exist_ok=True)
    common = dict(start_s=mission.time[:-1], end_s=mission.time[1:])

    if case_id == 'C0014':
        source = candidate / 'output/AC_49.csv'
        selected = pd.read_csv(source).query('rank3==1').iloc[0]
        objects = load_case(project, 'cases/C0004/case.json').objects
        heat = mission.heat[:-1]
        model = AirOutlet(objects, loop, selected.V_air_m_s, selected.s_gap_mm / 1000, 25)
        data = model.simulate(mission.speed[:-1], heat)
        boundary = pd.DataFrame(dict(**common, heat_W_cell=heat, heat_W_m3=heat / volume,
                                    inlet_face_velocity_m_s=data.face_m_s, inlet_temperature_C=25.,
                                    inlet_mass_flow_kg_s=data.air_mass_flow_kg_s))
        reference = pd.DataFrame(dict(time_s=mission.time[1:], peak_C=data.Tmax_end_C,
                                     cell_mean_spread_K=data.spread_end_K,
                                     minimum_cell_mean_C=data.Tmax_end_C-data.spread_end_K))
        geometry = dict(inlet_design_velocity_m_s=float(selected.V_air_m_s),
                        cell_gap_mm=float(selected.s_gap_mm), rows=20, transverse_cells=16,
                        staggering='triangular', cell_diameter_m=cell.diameter_m, cell_height_m=cell.height_m,
                        note='CFD inlet plane must match the model face area; a different plenum needs area/mass-flow mapping.')
        peak = reference.peak_C.max()
        spread = reference.cell_mean_spread_K.max()
        heat_label = 'A2 Excel referenced by PARK25_1764s.json'
    else:
        source = candidate / 'output/LC_stage2.csv'
        selected = pd.read_csv(source).query('rank3==1').iloc[0]
        c = loop.config
        b = c.coldplate
        width, height, length = map(float, selected.design[1:].split('x'))
        c.liquidFlow = float(selected.flow_kg_s)
        b.nominalFlow = c.liquidFlow
        b.numParallelChannels = int(selected.channels)
        b.channelWidth = width / 1000
        b.channelHeight = height / 1000
        b.channelLength = length / 1000
        schedule = OutletAreaController(c, loop.outletSettings).schedule(mission)
        axial = load_case(project, 'cases/C0009/case.json').settings.AXIAL_SETTINGS
        b.cellDiameter = cell.diameter_m
        b.cellHeight = cell.height_m
        b.cellAxialConductivity = axial.cell_axial_conductivity_W_m_K
        b.timThickness = axial.tim_thickness_m
        b.timConductivity = axial.tim_conductivity_W_m_K
        state = np.full((axial.nodes_per_cell, b.numSegments), float(c.initialTemperature))
        mix = c.initialTemperature
        rows = []
        boundary_rows = []
        for k, step in enumerate(dt):
            boundary_rows.append(dict(start_s=mission.time[k], end_s=mission.time[k+1],
                heat_W_cell=mission.heat[k], heat_W_m3=mission.heat[k]/volume,
                inlet_temperature_C=mix, inlet_total_mass_flow_kg_s=c.liquidFlow))
            state, water = coldplate_axial_step(state, mission.heat[k], c.liquidFlow, mix, c)
            radiator = radiator_step(water[-1], schedule.air_inlet_temperature_C[k], c.liquidFlow,
                                    schedule.air_mass_flow_kg_s[k], c)
            mix += step*c.liquidFlow*(radiator.liquidOut-mix)/c.coolantInventory
            row = dict(time_s=mission.time[k+1], peak_C=float(state.max()),
                       node_min_C=float(state.min()), cell_mean_spread_K=float(np.ptp(state.mean(axis=0))),
                       global_node_spread_K=float(np.ptp(state)), plate_outlet_C=float(water[-1]))
            row.update({f'row_{j+1:02d}_mean_C': float(t) for j, t in enumerate(state.mean(axis=0))})
            rows.append(row)
        boundary = pd.DataFrame(boundary_rows)
        reference = pd.DataFrame(rows)
        peak = reference.peak_C.max()
        spread = reference.cell_mean_spread_K.max()
        plate = load_case(project, 'cases/C0003/case.json').objects.coldplate
        geometry = dict(design=selected.design, parallel_channels=int(selected.channels),
                        total_flow_kg_s=float(selected.flow_kg_s), channel_width_mm=width,
                        channel_height_mm=height, channel_length_mm=length,
                        plate_width_m=max(16*cell.diameter_m, int(selected.channels)*width/1000+
                                          (int(selected.channels)+1)*plate.minimum_spacing_m),
                        minimum_spacing_m=plate.minimum_spacing_m, bottom_thickness_m=plate.plate_thickness_m,
                        axial_settings=vars(axial), cell_diameter_m=cell.diameter_m, cell_height_m=cell.height_m)
        heat_label = 'A2 Excel referenced by PARK25_1764s.json'

    differences = dict(peak_C=float(peak-selected.peak_C), cell_mean_spread_K=float(spread-selected.mean_spread_K))
    if max(abs(v) for v in differences.values()) > 1e-10:
        raise ValueError(f'Boundary export disagrees with selected 1D record: {differences}')
    boundary.to_csv(folder / 'boundary_schedule.csv', index=False)
    reference.to_csv(folder / 'reference_1d.csv', index=False)
    metadata = dict(CaseID=case_id, upstream_result=upstream,
                    upstream_manifest_sha256=hashlib.sha256(manifest_file.read_bytes()).hexdigest(),
                    upstream_approval='approved and archived by Xin authorization',
                    selected_sample_file=str(source.relative_to(ROOT)), geometry=geometry,
                    heat_source=heat_label, duration_s=1764, initial_temperature_C=25.,
                    cell_volume_m3=float(volume), sample_policy='piecewise constant on [start_s,end_s)',
                    reference_peak_C=float(peak), reference_spread_K=float(spread),
                    export_minus_selected=differences)
    (folder / 'input_specification.json').write_text(json.dumps(metadata, indent=2), encoding='utf8')
    print(json.dumps(metadata, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('case_id', choices=['C0014', 'C0015'])
    run(parser.parse_args().case_id)
