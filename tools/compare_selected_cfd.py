"""Diagnostic comparison of archived 1D and CFD signals; definitions differ.

Run from the project root. Outputs only in out; no inference of global CFD extrema.
"""
from pathlib import Path
import json,hashlib
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
R=Path(__file__).resolve().parents[1];OUT=R/'out/C0009/selected_cfd_comparison'
OUT.mkdir(parents=True,exist_ok=True)
protected={p:hashlib.sha256(p.read_bytes()).hexdigest() for folder in ['workspace','data'] for p in (R/folder).rglob('*') if p.is_file()}
plt.rcParams.update({'font.size':10,'axes.grid':True,'grid.alpha':.2})
records=[]
def read(name):
 a=np.loadtxt(R/name,skiprows=3);assert np.isfinite(a).all();assert len(a)==1765
 np.testing.assert_array_equal(a[:,2],np.arange(1765))
 return a[:,1]-273.15
def reference(case,rev):
 d=pd.read_csv(R/f'data/{case}/{rev}/input/reference_1d.csv')
 first={c:25. if c not in ['time_s','cell_mean_spread_K','global_node_spread_K'] else 0. for c in d.columns}
 return pd.concat([pd.DataFrame([first]),d],ignore_index=True)
def metric(label,t,a,b,note):
 delta=b-a
 records.append(dict(comparison=label,definition=note,one_d_peak_C=float(a.max()),CFD_observed_peak_C=float(b.max()),peak_difference_C=float(b.max()-a.max()),MAE_K=float(np.abs(delta).mean()),RMSE_K=float(np.sqrt(np.mean(delta**2))),max_absolute_difference_K=float(np.abs(delta).max()),one_d_peak_time_s=float(t[np.argmax(a)]),CFD_observed_peak_time_s=float(t[np.argmax(b)]),one_d_end_C=float(a[-1]),CFD_observed_end_C=float(b[-1])))
t=np.arange(1765)
a=pd.read_csv(R/'data/C0014/R01/input/reference_1d.csv').rename(columns={'one_d_high_C':'peak_C','one_d_low_C':'minimum_cell_mean_C'})
a['cell_mean_spread_K']=a.peak_C-a.minimum_cell_mean_C
np.testing.assert_array_equal(a.time_s,t)
hi=read('data/C0014/R01/results/max.out');lo=read('data/C0014/R01/results/min.out')
csv=pd.read_csv(R/'data/C0014/R01/results/cell_mean_temperatures.csv')
np.testing.assert_array_equal(csv.time_s,t)
np.testing.assert_allclose(csv.hot_cell_volume_mean_C,hi,atol=1e-8,rtol=0);np.testing.assert_allclose(csv.cold_cell_volume_mean_C,lo,atol=1e-8,rtol=0)
metric('AC: 1D hottest row vs CFD hottest-cell volume mean',t,a.peak_C.values,hi,'A2 confirmed; variable 1D supply vs fixed CFD inlet; cell volume means')
metric('AC: 1D coldest row vs CFD coldest-cell volume mean',t,a.minimum_cell_mean_C.values,lo,'Individual cell IDs and full-domain extrema not established')
fig,axs=plt.subplots(2,1,figsize=(11,7),sharex=True,layout='constrained')
axs[0].plot(t,a.peak_C,label='1D hottest row mean',color='#c44e30');axs[0].plot(t,a.minimum_cell_mean_C,label='1D coldest row mean',color='#2874a6')
axs[0].plot(t,hi,'--',label='CFD hottest-cell volume mean',color='#c44e30');axs[0].plot(t,lo,'--',label='CFD coldest-cell volume mean',color='#2874a6')
axs[0].set(ylabel='Temperature (C)',title='AC: current selected 1D vs submitted CFD monitors');axs[0].legend(ncol=2)
axs[1].plot(t,a.cell_mean_spread_K,label='1D spread across all row means');axs[1].plot(t,hi-lo,'--',label='CFD difference of two monitored cells')
axs[1].set(xlabel='Mission time (s)',ylabel='Temperature difference (K)');axs[1].legend()
fig.suptitle('Diagnostic comparison: 1D variable inlet / 320 cells; CFD fixed 2 m/s / single-column periodic domain',fontsize=11)
fig.savefig(OUT/'AC_comparison.png',dpi=170);plt.close(fig)
pd.DataFrame(dict(time_s=t,one_d_hot=a.peak_C,one_d_cold=a.minimum_cell_mean_C,CFD_hot_cell_mean=hi,CFD_cold_cell_mean=lo,one_d_spread=a.cell_mean_spread_K,CFD_pair_difference=hi-lo)).to_csv(OUT/'AC_aligned.csv',index=False)
ac_details=dict(one_d_max_spread_K=float(a.cell_mean_spread_K.max()),CFD_max_pair_difference_K=float((hi-lo).max()))
a=reference('C0015','R02');series={}
for cell in [3,79]:
 for end,suffix in [('top','max'),('bottom','min')]:series[f'bat{cell}_{end}']=read(f'data/C0015/R02/results/bat{cell}{suffix}-rfile.out')
csv=pd.read_csv(R/'data/C0015/R02/results/cell_endface_temperatures_bat3_bat79.csv')
for cell in [3,79]:
 for end,column in [('top','top_face_area_mean_C'),('bottom','bottom_face_area_mean_C')]:np.testing.assert_allclose(csv[csv.cell_id.eq(cell)][column],series[f'bat{cell}_{end}'],atol=1e-8,rtol=0)
upper=np.max(list(series.values()),axis=0);lower=np.min(list(series.values()),axis=0)
metric('LC: 1D global node maximum vs highest of four CFD face means',t,a.peak_C.values,upper,'Face averages are not global extrema; heat UDF/A2 equivalence unverified')
metric('LC: 1D global node minimum vs lowest of four CFD face means',t,a.node_min_C.values,lower,'Face averages are not global extrema; cell/row mapping not established')
fig,axs=plt.subplots(2,1,figsize=(11,7),sharex=True,layout='constrained')
axs[0].fill_between(t,a.node_min_C,a.peak_C,alpha=.16,color='#2874a6',label='1D global node-temperature envelope')
axs[0].plot(t,a.peak_C,color='#2874a6',lw=1.5,label='1D global node maximum')
for name,v in series.items():axs[0].plot(t,v,label='CFD '+name+' face mean',lw=1.2)
axs[0].set(ylabel='Temperature (C)',title='LC: current selected 1D vs four submitted end-face monitors');axs[0].legend(ncol=2,fontsize=8)
axs[1].plot(t,a.global_node_spread_K,label='1D global node spread')
axs[1].plot(t,upper-lower,'--',label='CFD range of four face means')
axs[1].plot(t,a.cell_mean_spread_K,':',label='1D cell-mean spread (different metric)')
axs[1].set(xlabel='Mission time (s)',ylabel='Temperature difference (K)');axs[1].legend(fontsize=9)
fig.suptitle('Diagnostic comparison: global node extrema and face means are different quantities',fontsize=11)
fig.savefig(OUT/'LC_comparison.png',dpi=170);plt.close(fig)
pd.DataFrame(dict(time_s=t,one_d_peak=a.peak_C,one_d_node_min=a.node_min_C,one_d_cell_mean_spread=a.cell_mean_spread_K,one_d_node_spread=a.global_node_spread_K,**series)).to_csv(OUT/'LC_aligned.csv',index=False)
lc_details=dict(one_d_max_node_spread_K=float(a.global_node_spread_K.max()),CFD_max_four_face_range_K=float((upper-lower).max()),one_d_max_cell_mean_spread_K=float(a.cell_mean_spread_K.max()),CFD_top_face_pair_difference_K=float(np.max(series['bat79_top']-series['bat3_top'])))
pd.DataFrame(records).to_csv(OUT/'comparison_metrics.csv',index=False)
report=dict(comparisons=records,AC=ac_details,LC=lc_details,source_sha256={str(p.relative_to(R)):v for p,v in protected.items() if ('C0014' in p.parts or 'C0015' in p.parts) and p.suffix in ['.out','.csv','.md','.json']})
(OUT/'summary.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
for p,v in protected.items():assert hashlib.sha256(p.read_bytes()).hexdigest()==v,p
print(json.dumps(dict(metrics=records,AC=ac_details,LC=lc_details,protected_files_unchanged=len(protected)),indent=2))
