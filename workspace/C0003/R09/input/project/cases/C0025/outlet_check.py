"""C0025R02. Fixed and controlled outlets on the same air module."""
from pathlib import Path
import sys

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from lib.air_outlet import AirOutlet, summarize
from lib.config_io import load_case
from lib.lc_loop_full import load_liquid_loop_case


def compare():
    folder = ROOT / 'out/C0025'
    folder.mkdir(exist_ok=True, parents=True)
    loop = load_liquid_loop_case(ROOT / 'cases/C0024/history_R02.json')
    objects = load_case(ROOT, 'cases/C0004/history_R06.json').objects
    module = objects.air_module
    speed = loop.mission.speed[:-1]
    heat = loop.mission.heat[:-1]
    assert np.array_equal(loop.mission.time, np.arange(1921))
    model = AirOutlet(objects, loop, module.velocity_m_s, module.gap_m, module.inlet_temperature_C)
    summary = []
    stages = []
    fig, axes = plt.subplots(3, 1, figsize=(10, 6), sharex=True, constrained_layout=True)
    for mode, color in [('large', '#6282ac'), ('small', '#cc7834'), ('variable', '#006e59')]:
        data = model.simulate(speed, heat, mode)
        summary.append(dict(mode=mode, **summarize(model, data)))
        data.to_csv(folder / f'outlet_{mode}.csv', index=False)
        for stage in objects.stages.stages:
            part = data.iloc[int(stage['start_s']):int(stage['end_s'])]
            stages.append(dict(mode=mode, stage=stage['name'], start_s=stage['start_s'], end_s=stage['end_s'],
                               fan_on_s=int((part.fan_W > 0).sum()), fan_J=part.fan_W.sum(),
                               propulsion_J=part.propulsion_W.sum(), total_J=part.total_power_W.sum()))
        for axis, key, scale in zip(axes, ['outlet_area_m2', 'fan_W', 'propulsion_W'], [1e4, 1, 1]):
            axis.stairs(data[key].to_numpy() * scale, loop.mission.time, baseline=None,
                        color=color, label=mode.title(), lw=1.7, linestyle='-' if mode == 'variable' else '--')

    previous = pd.read_csv(ROOT / 'data/C0010/C0010R05_AC_LC_components.csv')
    baseline = previous.query("Mission_key == 'baseline' and Ambient_C == 25").iloc[0]
    np.testing.assert_allclose([data.Tmax_end_C.max(), data.spread_end_K.max()],
                               [baseline.Tmax_C_AC_R02, baseline.DeltaTmax_C_AC_R02], atol=1e-6, rtol=0)
    assert np.all(data.fan_W.iloc[180:1560] == 0)
    alternative = AirOutlet(objects, loop, module.velocity_m_s, module.gap_m, module.inlet_temperature_C,
                            small_area=model.small_area_m2, power_law=True)
    alt = alternative.simulate(speed, heat)
    summary.append(dict(mode='variable_power_law_same_hardware', **summarize(alternative, alt)))
    alt.to_csv(folder / 'outlet_alternative.csv', index=False)
    pd.DataFrame(stages).to_csv(folder / 'outlet_stages.csv', index=False)
    pd.DataFrame(summary).to_csv(folder / 'outlet_summary.csv', index=False)

    for axis, title in zip(axes, ['Outlet area (cm²)', 'Fan (W)', 'Extra propulsion (W)']):
        axis.set_ylabel(title)
        axis.set_xlim(0, 1920)
        axis.axvspan(180, 1560, color='#e9eff6', zorder=-1)
        axis.grid(alpha=0.2)
    axes[0].legend(ncol=3, loc='center')
    axes[0].set_title('2 mm gap, 1.5 m/s design flow, 25 °C     |     Shaded interval: cruise')
    axes[-1].set_xlabel('Mission time (s)')
    fig.savefig(folder / 'outlet_comparison.png', dpi=175)
    plt.close(fig)
    return pd.DataFrame(summary)


if __name__ == '__main__':
    print(compare().to_string(index=False))
