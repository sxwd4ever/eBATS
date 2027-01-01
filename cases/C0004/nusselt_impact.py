"""C0004R08 controlled Nu/heat-source comparison against the archived 49 designs."""
import ast
import json
import subprocess
from io import StringIO

import numpy as np
import pandas as pd

import lib.air_outlet as air_model
from lib.config_io import load_case
from lib.design_selection import rank
from cases.C0004.outlet_scan import ROOT, sweep
from cases.C0004.evaluate import OUT, sha256

BASE_COMMIT = 'a981f1650ac0a6d49312e9d8d49f4ecab606a6a5'
LEGACY_ARCHIVE_COMMIT = '3722151f7039643c3571f821bfe2bb5bba04725c'


def score_scan(table, km):
    table = table.rename(columns={'Tmax_C':'peak_C', 'spread_K':'mean_spread_K',
                                  'plate_kg':'mass_kg'}).copy()
    table['design'] = table.apply(lambda r: f'{r.V_air_m_s:g} / {r.s_gap_mm:g}', axis=1)
    return rank(table, km)


def run():
    profile = load_case(ROOT, 'cases/C0004/case.json')
    provenance = ROOT/'data/C0004/R08/output/equivalent_energy_plot_sources.json'
    km = json.loads(provenance.read_text())['mass_sensitivity']['km_kJ_kg']
    # Retrieve only the original function, rather than importing a second model copy.
    source = subprocess.check_output(['git','show',f'{BASE_COMMIT}:lib/BTMS_model.py'],
                                     cwd=ROOT, text=True, encoding='utf8')
    node = next(n for n in ast.parse(source).body if isinstance(n,ast.FunctionDef)
                and n.name=='zukauskas_nusellet')
    space = {'np':np}
    exec(compile(ast.Module(body=[node],type_ignores=[]),'<archived Nu>','exec'),space)
    original = air_model.zukauskas_nusellet
    matched_file = ROOT/'data/missions/PARK25_1764s.xlsx'
    matched = pd.read_excel(matched_file, sheet_name='Matched').q_W.to_numpy()
    speeds = profile.settings.SCAN_VALUES.V_air_list
    gaps = profile.settings.SCAN_VALUES.s_gap_mm_list
    tables = {}
    try:
        for name, nu, heat in [('oldNu_A2',space['zukauskas_nusellet'],None),
                               ('oldNu_Matched',space['zukauskas_nusellet'],matched),
                               ('newNu_Matched',original,matched)]:
            air_model.zukauskas_nusellet = nu
            tables[name] = score_scan(sweep(profile,gaps,speeds,[25.],heat=heat),km)
            tables[name].to_csv(OUT/(name+'.csv'),index=False)
            print(name, tables[name].loc[tables[name].rank3.eq(1),['design','J3']].to_dict('records'),flush=True)
    finally:
        air_model.zukauskas_nusellet = original
    tables['newNu_A2'] = pd.read_csv(OUT/'AC_49_evaluated.csv',float_precision='round_trip')
    legacy_csv = subprocess.check_output(
        ['git','show',f'{LEGACY_ARCHIVE_COMMIT}:data/C0004/R08/output/AC_49.csv'],
        cwd=ROOT,text=True,encoding='utf8')
    archive = pd.read_csv(StringIO(legacy_csv),float_precision='round_trip')
    keys=['V_air_m_s','s_gap_mm']
    fields=['peak_C','mean_spread_K','total_kJ','mass_kg','J3']
    archived = archive.set_index(keys).sort_index()
    reproduced = tables['oldNu_Matched'].set_index(keys).sort_index()
    np.testing.assert_allclose(reproduced[fields],archived[fields],rtol=1e-9,atol=1e-9)
    records=[]
    for name, table in tables.items():
        for row in table.sort_values(['rank3','J3']).head(5).to_dict('records'):
            records.append(dict(scenario=name,**row))
    pd.DataFrame(records).to_csv(OUT/'ranking_comparison.csv',index=False)
    results = dict(legacy_commit=BASE_COMMIT, archived_replay='49 points match within 1e-9',
                   matched_source_sha256=sha256(matched_file),
                   scenarios={name:dict(winner=table.loc[table.rank3.eq(1)].to_dict('records'),
                                        pareto_count=int(table.front3.sum())) for name,table in tables.items()})
    (OUT/'nusselt_impact.json').write_text(json.dumps(results,indent=2),encoding='utf8')


if __name__=='__main__':
    run()
