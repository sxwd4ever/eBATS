"""Map shared objects onto established notebook/component input interfaces."""
from types import SimpleNamespace
from pathlib import Path
import hashlib
from .config_io import load_case, to_plain, referenced_file
from .mission_io import mission_files



def case_input_manifest(root, profile, extra_files=()):
    """Input provenance for result workbooks, separate from physical parameters."""
    root = Path(root).resolve()
    files = {referenced_file(root,item['file']) for item in profile.sources}
    files.update(mission_files(root,to_plain(profile.task)))
    files.update(root/'lib'/name for name in ('BTMS_model.py','config_io.py','case_inputs.py','mission_io.py'))
    files.update(referenced_file(root,name) for name in extra_files)
    return [dict(file=file.relative_to(root).as_posix(),
                 sha256=hashlib.sha256(file.read_bytes()).hexdigest() if file.is_file() else 'MISSING')
            for file in sorted(files)]

def case_inputs(root, case_id, profile="case.json"):
    c = load_case(root, f'cases/{case_id}/{profile}')
    b = c.objects.battery
    layout = c.objects.layout
    result = dict(profile=c, settings=c.settings, input_manifest=case_input_manifest(root,c),
        BATTERY_PROPS=dict(m_bat=b.mass_kg, cp_bat=b.specific_heat_J_kg_K,
                           D_bat=b.diameter_m, H_bat=b.height_m),
        mission_stages=[(s['name'],s['start_s'],s['end_s']) for s in c.objects.stages.stages])
    if hasattr(c.objects, 'coldplate'):
        g = c.objects.coldplate
        pump = c.objects.pump
        liquid = dict(fluid=c.objects.water.fluid, p_water=c.objects.boundary.pressure_Pa,
            W_channel=g.channel_width_m, H_channel=g.channel_height_m, L_channel=g.channel_length_m,
            W_battery=layout.transverse_cells*b.diameter_m, S_min=g.minimum_spacing_m,
            delta_plate_coolant=g.plate_thickness_m, k_plate=g.plate_conductivity_W_m_K,
            rho_plate=g.plate_density_kg_m3, pump_efficiency=pump.efficiency,
            K_minor=pump.coldplate_minor_loss_k, m_pump=pump.mass_kg,
            m_pipe=pump.component_pipe_mass_kg)
        if hasattr(c.settings,'reference_geometry'):
            liquid.update(to_plain(c.settings.reference_geometry))
        result.update(LIQUID_SETTINGS=liquid,
            MODULE_LAYOUT=dict(N_r=layout.flow_segments,N_c=layout.transverse_cells),
            SELECTED_CONDITION=dict(case_id=f'G{g.channel_width_m*1000:g}x{g.channel_height_m*1000:g}x{g.channel_length_m*1000:g}',
                T_water=c.objects.boundary.coolant_inlet_temperature_C,
                m_dot_total=g.nominal_flow_kg_s, num_parallel_channels=g.parallel_channels,
                num_cell_seg=layout.transverse_cells/g.parallel_channels,
                W_channel_case=g.channel_width_m,H_channel_case=g.channel_height_m,
                L_channel_case=g.channel_length_m,S_channel_fixed=g.minimum_spacing_m))
    if hasattr(c.objects,'air_module'):
        a = c.objects.air_module
        result.update(
            MODULE_LAYOUT=dict(N_r=layout.transverse_cells,N_c=layout.flow_segments,
                               num_cell_seg=a.cells_per_segment),
            AIR_SETTINGS=dict(fluid=c.objects.air.fluid,p_air=c.objects.boundary.pressure_Pa,
                              fan_efficiency=a.fan_efficiency),
            BOTTOM_PLATE_SETTINGS=dict(t_plate=a.bottom_thickness_m,rho_plate=a.bottom_density_kg_m3),
            EVALUATION_CASE=dict(V_air=a.velocity_m_s,T_air=a.inlet_temperature_C,
                                s_gap_mm=1000*a.gap_m,cooling_mode=c.settings.cooling_mode))
    return SimpleNamespace(**result)
