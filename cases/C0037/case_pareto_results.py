"""Show three-objective distributions, extrema and existing design references."""
import hashlib
import json

import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
import numpy as np
import pandas as pd

from cases.C0037.equivalent_energy import OUT, ROOT
from cases.C0037.fixed_radiator import evaluate
from lib.config_io import load_case
from lib.lc_loop_full import load_liquid_loop_case


def label(row, stage):
    if stage=='operating' or row.get('external',False):
        return f'{row.design}, {row.channels:g} ch, {row.flow_kg_s*1000:.2f} g/s'
    if stage=='air':
        return f'{row.V_air_m_s:g} m/s, {row.s_gap_mm:g} mm'
    return row.design


def highlights(data,stage,reference,km):
    roles={}
    def add(idx,role):
        roles.setdefault(idx,[]).append(role)
    for field,title in [('equivalent_kJ','Min. Eeq'),('peak_C','Min. peak'),
                        ('mean_spread_K','Min. spread')]:
        minimum=data[field].min()
        for idx in data.index[np.isclose(data[field],minimum,rtol=0,atol=1e-10)]:
            add(idx,title)
    for idx in data.index[data.rank3.eq(1)]:
        add(idx,'Minimax')
    if stage=='air':
        for key,title in [('1.5 / 5.0','Park baseline speed'),('2.0 / 5.0','Park optimal speed')]:
            idx=data.index[data.design.eq(key)]
            assert len(idx)==1
            add(idx[0],title)
    records=[]
    for idx,titles in roles.items():
        row=data.loc[idx].copy()
        row['role']=' + '.join(titles)
        row['external']=False
        records.append(row)
    if stage!='air':
        row=pd.Series(reference).copy()
        row['role']='EPS-NTU reference'
        row['external']=True
        row['mass_reference_kg']=data.mass_reference_kg.iloc[0]
        row['equivalent_kJ']=row.total_kJ+km*(row.mass_kg-row.mass_reference_kg)
        raw=['equivalent_kJ','peak_C','mean_spread_K']
        values=data[raw]
        z=(row[raw]-values.min())/(values.max()-values.min())
        for column,value in zip(['z_Eeq','z_T','z_dT'],z.to_numpy()):
            row[column]=value
        row['J3']=float(z.max())
        row['rank3']=np.nan
        records.append(row)
    return pd.DataFrame(records)


def design_groups(data,stage):
    """Connect samples that differ in one prescribed design variable."""
    data=data.copy()
    if stage=='geometry':
        dimensions=data.design.str.extract(r'^G(\d+)x(\d+)x(\d+)$').astype(int)
        data[['W_mm','H_mm','L_mm']]=dimensions.to_numpy()
        keys=['W_mm','H_mm']
        variable='L_mm'
        title='Fixed W × H (mm); length increases from 380 to 420 mm'
    elif stage=='operating':
        keys=['channels']
        variable='flow_kg_s'
        title='Fixed channel count; flow increases from 45 to 70 g/s'
    else:
        keys=['V_air_m_s']
        variable='s_gap_mm'
        title='Fixed design speed (m/s); gap increases from 2 to 7 mm'
    groups=[]
    records=[]
    for key,frame in data.groupby(keys):
        key=key if isinstance(key,tuple) else (key,)
        frame=frame.sort_values(variable)
        text=(f'{key[0]:g}×{key[1]:g}' if stage=='geometry' else
              f'N={key[0]:g}' if stage=='operating' else f'v={key[0]:.2f}')
        groups.append((text,frame))
        for order,(idx,row) in enumerate(frame.iterrows(),1):
            records.append(dict(sample_index=int(idx),design=row.design,group=text,
                                varying_parameter=variable,varying_value=float(row[variable]),
                                order=order,equivalent_kJ=row.equivalent_kJ,peak_C=row.peak_C))
    assert sum(len(frame) for _,frame in groups)==len(data)
    return groups,pd.DataFrame(records),title


def draw_groups(ax,groups,stage):
    annotations=[]
    for text,frame in groups:
        ax.plot(frame.equivalent_kJ,frame.peak_C,color='#8698a7',lw=1.05,alpha=.72,zorder=1)
        # Length is monotone along the LC branches. Air branches may fold in Eeq.
        endpoint=frame.iloc[-1] if stage!='air' else frame.loc[frame.equivalent_kJ.idxmax()]
        annotations.append(ax.annotate(text,(endpoint.equivalent_kJ,endpoint.peak_C),
                                      xytext=(6,0),textcoords='offset points',
                                      fontsize=7.3,color='#485965',ha='left',va='center',zorder=6,
                                      bbox=dict(facecolor='white',edgecolor='none',alpha=.75,pad=.4),
                                      arrowprops=dict(arrowstyle='-',color='#8698a7',lw=.5)))
    return annotations


def separate_labels(fig,ax,annotations):
    """Move labels locally when neighbouring geometry branches meet in projection."""
    fig.canvas.draw()
    renderer=fig.canvas.get_renderer()
    occupied=[]
    for text in sorted(annotations,key=lambda a:a.xy[1],reverse=True):
        for dx,dy in [(6,0),(6,8),(6,-8),(6,16),(6,-16),(-32,0),(6,24),(6,-24)]:
            text.set_position((dx,dy))
            # Use only the text bounds; the leader line is allowed to cross other branches.
            box=plt.Text.get_window_extent(text,renderer).expanded(1.04,1.12)
            if ax.bbox.contains(box.x0,box.y0) and ax.bbox.contains(box.x1,box.y1) and not any(box.overlaps(b) for b in occupied):
                break
        occupied.append(plt.Text.get_window_extent(text,renderer).expanded(1.04,1.12))


def plot(data,case,stage,title,points):
    target=ROOT/'out'/case
    target.mkdir(parents=True,exist_ok=True)
    asset=ROOT/'doc'/case/'assets'
    asset.mkdir(parents=True,exist_ok=True)
    fig,(left,right)=plt.subplots(1,2,figsize=(14,6.5))
    fig.subplots_adjust(left=.055,right=.965,bottom=.30,top=.86,wspace=.24)
    fig.suptitle(title,fontsize=15,y=.97)
    groups,membership,group_title=design_groups(data,stage)
    annotations=draw_groups(left,groups,stage)
    dots=left.scatter(data.equivalent_kJ,data.peak_C,c=data.mean_spread_K,
                      cmap='viridis',s=30,zorder=2,alpha=.88)
    fig.colorbar(dots,ax=left,label='Maximum cell-mean spread (K)',pad=.025,shrink=.92)
    for _,row in data.iterrows():
        right.plot(range(3),row[['z_Eeq','z_T','z_dT']].to_numpy(float),
                   color='#9eafb9',alpha=.30,lw=.8,zorder=1)
    markers=['D','^','v','*','s','o','P']
    colors=['#8751a2','#087e73','#537994','#ca440f','#a36b13','#155aa7','#b32e75']
    handles=[]
    for i,(_,row) in enumerate(points.iterrows()):
        role=row.role
        if 'Minimax' in role:
            marker,color='*','#ca440f'
        elif row.external:
            marker,color='s','#333333'
        elif 'Park baseline' in role:
            marker,color='s','#a36b13'
        elif 'Park optimal' in role:
            marker,color='o','#155aa7'
        else:
            marker,color=markers[i%len(markers)],colors[i%len(colors)]
        left.scatter(row.equivalent_kJ,row.peak_C,s=210 if marker=='*' else 120,
                     marker=marker,facecolors='none',edgecolors=color,lw=1.7,zorder=5)
        right.plot(range(3),row[['z_Eeq','z_T','z_dT']].to_numpy(float),
                   marker=marker,color=color,ls='--' if row.external else '-',
                   lw=1.8,ms=11 if marker=='*' else 6,zorder=4)
        text=f'{role}\n{label(row,stage)}'
        if row.external:
            text+=' (external)'
        handles.append(Line2D([],[],color=color,marker=marker,label=text,
                              ls='--' if row.external else '-',ms=9 if marker=='*' else 6))
    left.set(xlabel='Equivalent energy (kJ per module)',ylabel='Peak temperature (°C)',
             title='(a) '+group_title)
    left.title.set_fontsize(10)
    left.margins(x=.13,y=.12)
    if stage=='air':
        left.set_xscale('log')
        left.set_xlim(data.equivalent_kJ.min()*.80,data.equivalent_kJ.max()*1.30)
        left.set_xticks([20,50,100,200,500],labels=[20,50,100,200,500])
        left.set_xlabel('Equivalent energy (kJ per module, log scale)')
    right.set(title='(b) Normalized objectives / lower is better',xlim=(-.12,2.12))
    right.set_xticks(range(3),['Equivalent energy','Peak temperature','Cell spread'])
    right.set_ylim(min(-.06,points[['z_Eeq','z_T','z_dT']].min().min()-.06),
                   max(1.06,points[['z_Eeq','z_T','z_dT']].max().max()+.06))
    fig.legend(handles=handles,ncol=3,loc='lower center',bbox_to_anchor=(.5,.03),
               fontsize=8.7,frameon=False,columnspacing=2.2,labelspacing=1.0)
    for ax in (left,right):
        ax.grid(alpha=.15)
        ax.set_axisbelow(True)
    separate_labels(fig,left,annotations)
    stem='equivalent_energy_'+stage
    membership.to_csv(target/(stem+'_groups.csv'),index=False)
    for folder in [target,asset]:
        fig.savefig(folder/(stem+'.png'),dpi=180)
    fig.savefig(target/(stem+'.pdf'))
    plt.close(fig)


def run():
    sources={}
    profile=load_case(ROOT,'cases/C0003/case.json')
    baseline=profile.settings.BASELINE_CASE
    assert baseline.num_channel==20 and baseline.T_water==25
    reference=evaluate(load_liquid_loop_case(ROOT/'cases/C0024/case.json'),
                       8,3,380,baseline.num_channel,baseline.m_dot_total)
    km=json.loads((ROOT/'out/C0037/summary.json').read_text())['km_kJ_kg']
    for name,case,stage,title in [
        ('LC_stage1','C0003','operating','C0003 / 36 operating points / Three-objective minimax'),
        ('LC_stage2','C0003','geometry','C0003 / 28 channels, 70 g/s / 100 geometries / Three-objective minimax'),
        ('AC_49','C0004','air','C0004 / 49 joint designs / Three-objective minimax')]:
        source=OUT/(name+'.csv')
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
