"""Show three-objective distributions, extrema and existing design references."""
import hashlib
import json

from cases.C0037.mass_energy import sensitivity_summary

import pandas as pd

from cases.C0037.equivalent_energy import OUT, ROOT, table_source
from cases.C0037.fixed_radiator import evaluate
from lib.config_io import load_case
from lib.lc_loop_full import load_liquid_loop_case


from lib.design_pareto_plot import highlights, plot


def run():
    sources={}
    profile=load_case(ROOT,'cases/C0003/case.json')
    baseline=profile.settings.BASELINE_CASE
    assert baseline.num_channel==20 and baseline.T_water==25
    reference=evaluate(load_liquid_loop_case(ROOT/'cases/C0024/case.json'),
                       8,3,380,baseline.num_channel,baseline.m_dot_total)
    sensitivity=sensitivity_summary()
    km=sensitivity['km_kJ_kg']
    for name,case,stage,title in [
        ('LC_stage1','C0003','operating','C0003 / 36 operating points / Three-objective minimax'),
        ('LC_stage2','C0003','geometry','C0003 / 28 channels, 70 g/s / 100 geometries / Three-objective minimax'),
        ('AC_49','C0004','air','C0004 / 49 joint designs / Three-objective minimax')]:
        source=table_source(name)
        data=pd.read_csv(source)
        assert len(data)=={'LC_stage1':36,'LC_stage2':100,'AC_49':49}[name]
        points=highlights(data,stage,reference,km)
        plot(data,case,stage,title,points)
        target=ROOT/'out'/case
        with pd.ExcelWriter(target/('equivalent_energy_'+stage+'.xlsx'),engine='openpyxl') as writer:
            data.sort_values(['rank3','J3']).to_excel(writer,sheet_name='Candidates',index=False,freeze_panes=(1,1))
            points.to_excel(writer,sheet_name='Highlights',index=False)
        points.to_csv(target/('equivalent_energy_'+stage+'_highlights.csv'),index=False)
        sources[name]=dict(path=str(source.relative_to(ROOT)),sha256=hashlib.sha256(source.read_bytes()).hexdigest())
    sources['mass_sensitivity']=sensitivity
    sources['EPS_NTU']=dict(geometry_mm=[8,3,380],channels=20,flow_kg_s=baseline.m_dot_total,
                            source='cases/C0001/C0001R01_PARK25_LC_EPSNTU_SIZ.ipynb',
                            source_sha256=hashlib.sha256((ROOT/'cases/C0001/C0001R01_PARK25_LC_EPSNTU_SIZ.ipynb').read_bytes()).hexdigest(),
                            evaluated_on='C0024R03 fixed radiator, A2 heat, 25 C, 1764 s',
                            values=reference,normalization='existing candidate bounds; excluded from ranking')
    for case in ['C0003','C0004']:
        (ROOT/'out'/case/'equivalent_energy_plot_sources.json').write_text(
            json.dumps(sources,indent=2),encoding='utf8')


if __name__=='__main__':
    run()
