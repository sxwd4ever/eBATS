"""Plot saved three-objective rankings for the coldplate and air module."""
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from cases.C0037.equivalent_energy import OUT, ROOT


def run():
    fig,axes=plt.subplots(2,2,figsize=(12.5,8.2),layout='constrained')
    groups=[('LC_stage2','Liquid cooling, fixed radiator, 28 channels, 70 g/s'),
            ('AC_49','Air cooling, joint speed and gap scan')]
    colors=['#c44712','#1759ac','#07836d']
    for row,(name,title) in enumerate(groups):
        data=pd.read_csv(OUT/(name+'.csv'))
        a,b=axes[row]
        dominated=data.loc[~data.front3]
        a.scatter(dominated.equivalent_kJ,dominated.peak_C,c='#c6cdd2',s=17)
        front=data.loc[data.front3]
        dots=a.scatter(front.equivalent_kJ,front.peak_C,c=front.mean_spread_K,
                       cmap='viridis',s=26,zorder=2)
        fig.colorbar(dots,ax=a,label='Cell-mean spread (K)',shrink=.82)
        top=front.nsmallest(3,'J3')
        for idx,r in data.iterrows():
            if idx not in top.index:
                b.plot(range(3),r[['z_Eeq','z_T','z_dT']].to_numpy(float),
                       color='#9eafb9',lw=.8,alpha=.35)
        for (_,r),color in zip(top.iterrows(),colors):
            a.scatter(r.equivalent_kJ,r.peak_C,facecolors='none',edgecolors=color,
                      s=95,lw=1.7,zorder=4)
            label=r.design if name=='LC_stage2' else f'{r.V_air_m_s:g} m/s, {r.s_gap_mm:g} mm'
            b.plot(range(3),r[['z_Eeq','z_T','z_dT']].to_numpy(float),'o-',color=color,
                   lw=2,label=f'{label}   J = {r.J3:.4f}')
        a.set(title=title,xlabel='Equivalent energy (kJ, group mass reference)',
              ylabel='Peak temperature (°C)')
        b.set(title=f'Normalized objectives, {len(data)} designs',ylim=(-.05,1.06))
        b.set_xticks(range(3),['Equivalent energy','Peak temperature','Cell spread'])
        b.legend(loc='upper center',fontsize=8,framealpha=1)
        for ax in (a,b):
            ax.grid(alpha=.15)
            ax.set_axisbelow(True)
    fig.suptitle('Equal-weight three-objective minimax   /   k = 126.369 kJ/kg',fontsize=15)
    asset=ROOT/'doc/C0037/assets'
    asset.mkdir(parents=True,exist_ok=True)
    fig.savefig(asset/'equivalent_energy.png',dpi=180)
    fig.savefig(OUT/'pareto.pdf')
    plt.close(fig)


if __name__=='__main__':
    run()
