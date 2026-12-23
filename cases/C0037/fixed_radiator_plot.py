"""Plot the saved installed-radiator scan without recomputing thermal histories."""
import json

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from cases.C0037.fixed_radiator import OUT, ROOT, winner


def run():
    first = pd.read_csv(OUT/'stage1.csv')
    equal = pd.read_csv(OUT/'stage2_equal.csv')
    physical = pd.read_csv(OUT/'stage2_physical.csv')
    baseline = json.loads((OUT/'summary.json').read_text())['baseline_A2']
    fig, axes = plt.subplots(2,2,figsize=(12,8),layout='constrained')
    fig.suptitle('Fixed C0024R03 radiator   /   1764 s A2 heat input   /   25 °C',fontsize=15)
    for channels, data in first.groupby('channels'):
        axes[0,0].plot(data.flow_kg_s*1000,data.total_kJ,'o-',lw=1,ms=3,label=f'{channels} channels')
    axes[0,0].set(xlabel='Liquid flow (g/s)',ylabel='Complete cooling energy (kJ)',
                  title='(a) Operating-point scan, 36 samples')
    axes[0,0].legend(fontsize=8,ncol=2)
    axes[0,1].scatter(first.mass_kg,first.peak_C,c='#9eb0ba',s=18)
    for name,color,marker in [('equal','#1760ab','o'),('physical','#c44e1b','*')]:
        row=winner(first,name)
        axes[0,1].scatter(row.mass_kg,row.peak_C,color=color,marker=marker,s=90,
                          label=f'{name}: {row.channels:g} channels, {row.flow_kg_s*1000:g} g/s')
    axes[0,1].set(xlabel='Accounted installed mass (kg)',ylabel='Peak temperature (°C)',
                  title='(b) Stage 1 mass and thermal response')
    axes[0,1].legend(fontsize=8)
    for data,name,color,marker in [(equal,'equal','#1760ab','o'),(physical,'physical','#c44e1b','*')]:
        axes[1,0].scatter(data.mass_kg,data.total_kJ,c=color,alpha=.35,s=15)
        axes[1,1].scatter(data.total_kJ,data.peak_C,c=color,alpha=.35,s=15)
        row=winner(data,name)
        label=f'{name}: {row.design}, {row.channels:g} channels'
        axes[1,0].scatter(row.mass_kg,row.total_kJ,marker=marker,s=105,c=color,label=label)
        axes[1,1].scatter(row.total_kJ,row.peak_C,marker=marker,s=105,c=color)
    axes[1,0].scatter(baseline['mass_kg'],baseline['total_kJ'],marker='s',s=80,
                      facecolors='none',edgecolors='black',label='Current design, 28 channels, 70 g/s')
    axes[1,1].scatter(baseline['total_kJ'],baseline['peak_C'],marker='s',s=80,
                      facecolors='none',edgecolors='black')
    axes[1,0].set(xlabel='Accounted installed mass (kg)',ylabel='Complete cooling energy (kJ)',
                  title='(c) Two geometry catalogues, 100 samples each')
    axes[1,0].legend(fontsize=7.5)
    axes[1,1].set(xlabel='Complete cooling energy (kJ)',ylabel='Peak temperature (°C)',
                  title='(d) Final designs compared on the same task')
    for ax in axes.flat:
        ax.grid(alpha=.15)
        ax.set_axisbelow(True)
    asset=ROOT/'doc/C0037/assets'
    asset.mkdir(parents=True,exist_ok=True)
    fig.savefig(asset/'fixed_radiator.png',dpi=175)
    fig.savefig(OUT/'comparison.pdf')
    plt.close(fig)


if __name__=='__main__':
    run()
