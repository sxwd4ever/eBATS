"""Compare archived C0014 CFD against the new-Nu/A2 C0004 selection."""
import argparse
import hashlib
import inspect
import json
from pathlib import Path

import numpy as np
import pandas as pd

from lib.air_outlet import AirOutlet
from lib.config_io import load_case, to_plain
from lib.mission_io import mission_files
from lib.lc_loop_full import load_liquid_loop_case
from lib.selected_validation import checked_archive, read_report
from lib import validation_plot_style as style

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'out/C0008'
STEM = 'C0008R02_PARK25_AC_THERM_1D_EVAL'


def run(plots=True, cfd_root=ROOT/'data/C0014/R01'):
    # Lock the design to the approved scan and verify archived CFD when supplied.
    cfd_root = Path(cfd_root).resolve()
    reports = cfd_root/'results' if (cfd_root/'results').is_dir() else cfd_root
    if (cfd_root/'manifest.json').is_file():
        checked_archive(cfd_root)
    design_root = ROOT/'data/C0004/R08'
    checked_archive(design_root)
    samples = pd.read_csv(design_root/'output/AC_49.csv')
    selected = samples.loc[samples.rank3.eq(1)].iloc[0]
    profile = load_case(ROOT, 'cases/C0008/case.json')
    module = profile.objects.air_module
    np.testing.assert_allclose([module.velocity_m_s,module.gap_m,module.inlet_temperature_C],
                               [selected.V_air_m_s,selected.s_gap_mm/1000,selected.T_air_in_C])
    loop = load_liquid_loop_case(ROOT/'cases/C0024/case.json')
    time = loop.mission.time
    np.testing.assert_array_equal(time,np.arange(1765))
    high = read_report(reports/'max.out',time)
    low = read_report(reports/'min.out',time)
    if np.any(high<low-1e-9):
        raise ValueError('CFD high/low ordering is inconsistent.')
    np.testing.assert_allclose([high[0],low[0]],[25,25],atol=1e-8)
    heat = loop.mission.heat[:-1]
    model = AirOutlet(profile.objects,loop,module.velocity_m_s,module.gap_m,25)
    trace = model.simulate(loop.mission.speed[:-1],heat)
    hot = np.r_[25.,trace.Tmax_end_C]
    cold = np.r_[25.,trace.Tmax_end_C-trace.spread_end_K]
    np.testing.assert_allclose([hot.max(),(hot-cold).max()],
                              [selected.peak_C,selected.mean_spread_K],rtol=0,atol=1e-9)
    # A constant inlet-speed thermal check isolates the CFD's prescribed flow boundary.
    fixed = trace.copy()
    fixed['face_m_s'] = module.velocity_m_s
    fixed['air_mass_flow_kg_s'] = model.rho*module.velocity_m_s*model.large_area_m2
    model.thermal(fixed,heat)
    fixed_h = np.r_[25.,fixed.Tmax_end_C]
    fixed_c = np.r_[25.,fixed.Tmax_end_C-fixed.spread_end_K]
    baseline = AirOutlet(profile.objects,loop,1.5,.005,25).simulate(loop.mission.speed[:-1],heat)
    baseline_h = np.r_[25.,baseline.Tmax_end_C]
    baseline_c = np.r_[25.,baseline.Tmax_end_C-baseline.spread_end_K]
    aligned = pd.DataFrame(dict(time_s=time,one_d_high_C=hot,one_d_low_C=cold,
        cfd_observed_high_C=high,cfd_observed_low_C=low,baseline_high_C=baseline_h,
        baseline_low_C=baseline_c,one_d_spread_K=hot-cold,cfd_observed_spread_K=high-low,
        fixed_inlet_high_C=fixed_h,fixed_inlet_low_C=fixed_c,
        difference_high_K=hot-high,difference_low_K=cold-low))
    OUT.mkdir(parents=True,exist_ok=True)
    aligned.to_csv(OUT/f'{STEM}_aligned.csv',index=False)
    rows=[]
    for method,h,c in [('C0004 supply',hot,cold),('Fixed 2 m/s',fixed_h,fixed_c)]:
        for observable,a,b in [('hot',h,high),('cold',c,low),('spread',h-c,high-low)]:
            error=a-b
            rows.append(dict(method=method,observable=observable,one_d_peak=float(a.max()),
                cfd_peak=float(b.max()),peak_difference_K=float(a.max()-b.max()),
                bias_K=float(error.mean()),RMSE_K=float(np.sqrt(np.mean(error**2))),
                max_absolute_difference_K=float(abs(error).max())))
    pd.DataFrame(rows).to_csv(OUT/f'{STEM}_metrics.csv',index=False)
    phases=load_case(ROOT,'cases/C0004/case.json').objects.stages.stages
    boundaries=np.array([p['end_s'] for p in phases],float)
    labels=[p['name'].replace('_',' ').title() for p in phases]
    stage=pd.DataFrame(dict(end_s=boundaries,phase=labels))
    for column in aligned.columns[1:]:
        stage[column]=np.interp(boundaries,time,aligned[column])
    stage.to_csv(OUT/f'{STEM}_stage_end.csv',index=False)
    files=[reports/'max.out',reports/'min.out',cfd_root/'C0014R01.md',
           design_root/'manifest.json',ROOT/'cases/C0008/case.json',
           ROOT/'config/components/air_module_C0008R02.json',
           ROOT/'cases/C0024/case.json',ROOT/'lib/air_outlet.py',
           ROOT/'lib/BTMS_model.py',ROOT/'cases/C0008/compare_cfd.py']
    loop_profile=load_case(ROOT,'cases/C0024/case.json')
    files.extend(mission_files(ROOT,to_plain(loop_profile.task)))
    metadata=dict(CaseID='C0008',source_design='C0004R08 new Nu / A2',
        CFD_status=('archived' if (cfd_root/'manifest.json').is_file() else 'explicit candidate'),CFD_source=str(cfd_root),
        CFD_monitor_definition='Hottest/coldest cell volume-mean temperatures; confirmed by Xin in this conversation',
        CFD_heat_confirmation='Xin confirms A2, identical heat-source identity to C0004R08',
        heat='A2, current C0024 task; all-mission cooling, initial/inlet 25 C',
        face_speed_range_m_s=[float(trace.face_m_s.min()),float(trace.face_m_s.max())],
        one_d_archive_replay='Peak and spread agree within 1e-9 K',
        source_sha256={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in files},
        comparison_scope='Cell-mean thermal comparison; CFD fixed 2 m/s vs modeled supply plus fixed-inlet cross-check',
        numerical_checks=dict(samples=len(time),initial_temperature_C=25.,
            pressure_residual_Pa=float(trace.residual_Pa.abs().max()),
            heat_residual_J=float(trace.balance_J_per_lane.abs().max())))
    (OUT/f'{STEM}_sources.json').write_text(json.dumps(metadata,indent=2),encoding='utf8')
    if plots:
        note='New Nu / A2; CFD hottest/coldest cell volume means; C0014R01'
        context=dict(baseline_h_end=stage.baseline_high_C.to_numpy(),baseline_c_end=stage.baseline_low_C.to_numpy(),
            selected_h_end=stage.one_d_high_C.to_numpy(),selected_c_end=stage.one_d_low_C.to_numpy(),
            cfd_h_end=stage.cfd_observed_high_C.to_numpy(),cfd_c_end=stage.cfd_observed_low_C.to_numpy(),
            delta_h_end=stage.difference_high_K.to_numpy(),delta_c_end=stage.difference_low_K.to_numpy(),
            delta_error_low=np.minimum(stage.difference_high_K,stage.difference_low_K),
            delta_error_high=np.maximum(stage.difference_high_K,stage.difference_low_K),
            delta_baseline_selected_h_end=(stage.baseline_high_C-stage.one_d_high_C).to_numpy(),
            delta_baseline_selected_c_end=(stage.baseline_low_C-stage.one_d_low_C).to_numpy(),
            x=np.arange(len(stage)),stage_labels=labels,font_size=14,marker_size=8.,note=note,
            figure_path=str(OUT/f'{STEM}_COMBINED_COMPARE.png'),
            figure_path_pdf=str(OUT/f'{STEM}_COMBINED_COMPARE.pdf'))
        style.stage_c0008(**{k:context[k] for k in inspect.signature(style.stage_c0008).parameters})
        names=dict(one_d_high='1D hot-row mean',one_d_low='1D cold-row mean',
                   cfd_high='CFD hottest-cell volume mean',cfd_low='CFD coldest-cell volume mean')
        observed={k:pd.DataFrame(dict(time_s=time,temperature_C=v))
                  for k,v in [('CFD_max',high),('CFD_min',low)]}
        style.temperature_history(str(OUT),STEM+'.png',dict(time_s=time,Tmax_C=hot,Tmin_C=cold),
            observed,boundaries,[f'{chr(65+i)}: {name}' for i,name in enumerate(labels)],names,note,
            spread_curves=(time,hot-cold,high-low))
    return metadata


if __name__=='__main__':
    import matplotlib
    matplotlib.use('Agg')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cfd-dir',type=Path,default=ROOT/'data/C0014/R01')
    parser.add_argument('--no-plots',action='store_true')
    args=parser.parse_args()
    run(plots=not args.no_plots,cfd_root=args.cfd_dir)
