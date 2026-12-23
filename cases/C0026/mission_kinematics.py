"""Audit Park 2025 Fig. 8 against Fig. 10 and the archived manuscript Table 1."""
import json
from pathlib import Path
from types import SimpleNamespace

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


DOC = Path(__file__).resolve().parents[2] / "doc/C0026"
OUT = Path(__file__).resolve().parents[2] / 'out/C0026'
P = SimpleNamespace(**json.loads(Path(__file__).with_name("settings.json").read_text()))
V = np.array(P.horizontal_kmh)
VX = (V[:-1] + V[1:]) / 2
VZ = P.vertical_m_s * np.array([1, 1, 1, 0, -1, -1, 0, -1])


def close_range(seconds):
    t = seconds.copy()
    t[3] = 0
    t[3] = (3600 * P.range_km - VX @ t) / VX[3]
    assert np.all(t > 0)
    np.testing.assert_allclose(VX @ t / 3600, P.range_km)
    return t


def reconstruct(vertical, transition):
    acceleration = P.height_m / P.vertical_m_s - vertical - transition
    t = np.array([vertical, transition, acceleration, 0,
                  acceleration, transition, P.hover_s, vertical])
    np.testing.assert_allclose((VZ * t).cumsum()[[2, 7]], [P.height_m, 0], atol=1e-9)
    return close_range(t)


def run():
    source = pd.read_excel(DOC / "Park2025_Fig10_audit.xlsx", sheet_name=1)
    base = source["稿件时长 s"].to_numpy(dtype=float)
    power = source["稿件 kW"].to_numpy()
    figure = source["图10能量 kWh"].to_numpy()
    inferred = 3600 * figure / source["图10功率 kW"].to_numpy()
    np.testing.assert_allclose(inferred, source["图反推时长 s"])
    np.testing.assert_allclose(power * base / 3600, source["稿件能量 kWh"])

    cutoff = base.copy()
    cutoff[3] -= base[:3].sum()
    np.testing.assert_allclose(cutoff[:4].sum(), base[3])
    profiles = {
        "Table 1": base,
        "1380 as end": cutoff,
        "Range only": close_range(base),
        "Fig 8 + 6 s": reconstruct(base[0], base[1]),
        "Fig 8 + 12 s": reconstruct(P.vertical_only_candidate_s, base[1]),
        "Fig 10 inferred": inferred,
    }

    rows = []
    stages = []
    fig, axes = plt.subplots(1, 2, figsize=(11, 4), layout="constrained")
    for label, t in profiles.items():
        distance = VX * t / 3600
        height = (VZ * t).cumsum()
        energy = power * t / 3600
        rows.append(dict(profile=label, cruise_s=t[3], end_cruise_s=t[:4].sum(),
                         mission_s=t.sum(), range_km=distance.sum(), altitude_m=height[2],
                         end_m=height[-1], demand_kWh=energy.sum(),
                         delta_kWh=energy.sum() - P.figure10_kWh))
        stages.append(pd.DataFrame(dict(profile=label, stage=source["阶段"], seconds=t,
                                        end_s=t.cumsum(), mean_kmh=VX, km=distance,
                                        cumulative_km=distance.cumsum(), altitude_m=height,
                                        table_kW=power, kWh=energy, cumulative_kWh=energy.cumsum(),
                                        figure_kWh=figure, delta_kWh=energy - figure)))
        if label in ("Range only", "Fig 8 + 6 s"):
            continue
        axes[0].plot(np.r_[0, t.cumsum()], np.r_[0, distance.cumsum()], label=label, lw=1.6)
        axes[1].plot(range(1, 9), (energy - figure).cumsum(), marker="o", label=label)

    axes[0].axhline(P.range_km, color="grey", ls="--")
    axes[0].set(xlabel="Time (s)", ylabel="Horizontal distance (km)")
    axes[1].axhline(0, color="grey", ls="--")
    axes[1].set(xlabel="Stage", ylabel="Cumulative demand minus Fig. 10 bars (kWh)")
    axes[0].legend(fontsize=8)
    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / "C0026_kinematics.png", dpi=170)
    plt.close(fig)

    summary = pd.DataFrame(rows)
    with pd.ExcelWriter(OUT / "C0026_kinematics.xlsx", engine="openpyxl") as writer:
        summary.to_excel(writer, sheet_name="Summary", index=False)
        pd.concat(stages).to_excel(writer, sheet_name="Stages", index=False)
        for sheet in writer.sheets.values():
            sheet.freeze_panes = "C2"
            for col in sheet.columns:
                sheet.column_dimensions[col[0].column_letter].width = 20
    print(summary.round(5).to_string(index=False))
    print(stages[4].round(4).to_string(index=False))


if __name__ == "__main__":
    run()
