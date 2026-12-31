"""Equivalent-energy ranking shared by the case entry points; energies in kJ."""
import numpy as np
from cases.C0003.C0003_pareto import nondominated_mask


def rank(data, km):
    old_scores = [c for c in data if c.startswith(('lambda','J','rank','z_','front','Pareto_rank','binding'))
                  or c in ['worst','feasible','pareto']]
    result = data.drop(columns=old_scores).copy()
    reference = result.mass_kg.min()
    result['mass_reference_kg'] = reference
    result['mass_energy_kJ'] = km*(result.mass_kg-reference)
    result['equivalent_kJ'] = result.total_kJ + result.mass_energy_kJ
    fields=['equivalent_kJ','peak_C','mean_spread_K']
    values=result[fields].to_numpy(float)
    span=np.ptp(values,axis=0)
    span[span==0]=1.
    z=(values-values.min(axis=0))/span
    result[['z_Eeq','z_T','z_dT']]=z
    result['front3']=nondominated_mask(values)
    result['J3']=z.max(axis=1)
    result['rank3']=result.J3.where(result.front3).rank(method='min')
    result['binding3']=np.array(['Eeq','T','dT'])[z.argmax(axis=1)]
    four=result[['mass_kg','total_kJ','peak_C','mean_spread_K']].to_numpy(float)
    four_span=np.ptp(four,axis=0)
    four_span[four_span==0]=1.
    result['J4_equal']=((four-four.min(axis=0))/four_span).max(axis=1)
    result['front4']=nondominated_mask(four)
    result['rank4_equal']=result.J4_equal.where(result.front4).rank(method='min')
    return result


