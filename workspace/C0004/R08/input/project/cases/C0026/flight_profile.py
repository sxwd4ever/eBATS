"""Generate rounded Park mission drafts without modifying shared inputs."""
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from cases.C0023.current_sensitivity import P, simulate, simulation_inputs
from cases.C0026.mission_kinematics import DOC, OUT, V, VX, VZ
from lib.mission_io import load_excel_mission

NAME = "PARK25_1764s"
DEST = OUT / 'missions'
DT = np.array([12, 30, 140, 1220, 140, 30, 180, 12])
BOUND = np.r_[0, DT.cumsum()]


def save_json(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf8")


def write_schedule_candidates(table):
    stages = json.loads((ROOT / "config/missions/park25_stages.json").read_text())
    stages["object_id"] = "PARK25-1764s-STAGES"
    params = stages["parameters"]
    params["cooling_start_s"] = int(BOUND[3])
    params["cooling_end_s"] = int(BOUND[4])
    entries = []
    for stage, row in zip(params["stages"], table.itertuples(), strict=True):
        stage.update(start_s=row.start_s, end_s=row.end_s)
        entries.append(f"\t{{{row.start_s}.0, {row.end_s}.0, {row.C_rate:.14f}}},")
    entries.append(f"\t{{{BOUND[-1]}.0, 1.0e20, 0.0}}")
    save_json(DEST / 'park25_1764s_stages.json', stages)

    reference = (ROOT / "data/C0023/battery_heat_source_reference.c").read_bytes()
    first = reference.index(b"{", reference.index(b"static CrateSegment g_crate_schedule[]"))
    last = reference.index(b"};", first)
    newline = b"\r\n" if b"\r\n" in reference else b"\n"
    body = newline.join(entry.encode() for entry in entries)
    udf = reference[:first+1] + newline + body + newline + reference[last:]
    (DEST / f"{NAME}_udf.c").write_bytes(udf)


def run():
    DEST.mkdir(parents=True, exist_ok=True)
    source = pd.read_excel(DOC / "Park2025_Fig10_audit.xlsx", sheet_name=1)
    np.testing.assert_allclose(source["稿件 kW"], P.power_kW)
    power = source["图10功率 kW"].to_numpy()
    time = np.arange(BOUND[-1] + 1)
    speed = np.interp(time, BOUND, V / 3.6)
    phase = np.repeat(np.arange(8), DT)
    case, air, schedule, _ = simulation_inputs(time, speed)
    args = case, air, schedule, phase
    assert P.modules * case.config.coldplate.numSegments * case.config.coldplate.transverseCells == 16320

    cp = simulate(*args, demand=power[phase])
    avg = cp.groupby("stage", sort=False).I_A.mean().to_numpy()
    matched = simulate(*args, prescribed=avg[phase])
    paper = simulate(*args, demand=np.array(P.power_kW)[phase])
    ends = BOUND[1:] - 1
    np.testing.assert_allclose(cp.SOC_end.iloc[ends], matched.SOC_end.iloc[ends], atol=1e-12, rtol=0)
    np.testing.assert_allclose(1 - np.cumsum(avg * DT) / (3600 * P.capacity_Ah),
                               cp.SOC_end.iloc[ends], atol=1e-12, rtol=0)

    table = pd.DataFrame(dict(stage=P.phase, start_s=BOUND[:-1], end_s=BOUND[1:], duration_s=DT,
                              vx_start_m_s=V[:-1]/3.6, vx_end_m_s=V[1:]/3.6, vz_m_s=VZ,
                              altitude_end_m=np.cumsum(VZ*DT), distance_km=VX*DT/3600,
                              demand_kW=power, demand_kWh=power*DT/3600, mean_A=avg,
                              C_rate=avg/P.capacity_Ah, SOC_end=cp.SOC_end.to_numpy()[ends],
                              matched_kWh=np.bincount(phase, weights=matched.power_kW)/3600,
                              heat_J_cell=np.bincount(phase, weights=matched.q_W)))
    print(table.round(6).to_string(index=False))
    table["CP_min_A"] = np.minimum.reduceat(cp.I_A.to_numpy(), BOUND[:-1])
    table["CP_max_A"] = np.maximum.reduceat(cp.I_A.to_numpy(), BOUND[:-1])
    table["charge_Ah"] = avg * DT / 3600
    table["cumulative_kWh"] = table.demand_kWh.cumsum()
    table["Table1_kW"] = P.power_kW
    table["Table1_mean_A"] = paper.groupby("stage", sort=False).I_A.mean().to_numpy()
    table["Table1_C_rate"] = table.Table1_mean_A / P.capacity_Ah
    for frame in (cp, matched, paper):
        frame["C_rate"] = frame.I_A / P.capacity_Ah
        frame["vx_m_s"] = speed[:-1]
        frame["vz_m_s"] = VZ[phase]
        frame["altitude_m"] = np.r_[0, frame.vz_m_s.cumsum().to_numpy()[:-1]]
        frame["demand_kW"] = np.array(P.power_kW)[phase] if frame is paper else power[phase]
        frame["error_kW"] = frame.power_kW - frame.demand_kW
        frame["cumulative_kWh"] = frame.power_kW.cumsum() / 3600
        frame["SOC_start"] = np.r_[1., frame.SOC_end.to_numpy()[:-1]]
        print(frame.power_kW.sum()/3600, frame.SOC_end.iloc[-1], frame.q_W.sum(), frame.q_W.min())
    delta = matched.power_kW - cp.power_kW
    print("Peak absolute kW deviation", delta.abs().max(), "range km", table.distance_km.sum())
    assert len(matched) == 1764 and matched.q_W.min() >= 0

    book = DEST / f"{NAME}.xlsx"
    with pd.ExcelWriter(book, engine="openpyxl") as writer:
        for name, frame in [("Stages", table), ("Matched", matched), ("CP", cp), ("Table1_CP", paper)]:
            frame.to_excel(writer, sheet_name=name, index=False)
            sheet = writer.sheets[name]
            sheet.freeze_panes = "C2"
            sheet.auto_filter.ref = sheet.dimensions
            for column in sheet.columns:
                sheet.column_dimensions[column[0].column_letter].width = 21

    definition = dict(format_version="1.0.0", mission_id=NAME, duration_s=int(BOUND[-1]),
                      terminal_policy="hold_last",
                      heat_source=dict(file=book.relative_to(ROOT).as_posix(), sheet="Matched",
                                       column="q_W", unit="W/cell", sample_period_s=1),
                      speed_profile=dict(interpolation="linear", time_s=BOUND.tolist(),
                                         speed_m_s=(V/3.6).tolist()),
                      note="Park 2025 Fig. 10(a) digitized stage demand. CP stage mean current, 3 Ah. See Stages sheet.")
    save_json(DEST / f"{NAME}.json", definition)
    write_schedule_candidates(table)
    check = load_excel_mission(ROOT, dict(definition_file=(DEST / f'{NAME}.json').relative_to(ROOT).as_posix()))
    np.testing.assert_allclose(check.heat[:-1], matched.q_W)
    np.testing.assert_allclose(check.speed, speed)
    np.testing.assert_array_equal(check.time, time)

    fig, axes = plt.subplots(4, 1, figsize=(11, 8), sharex=True, layout="constrained")
    for ax, key, label in zip(axes, ["power_kW", "I_A", "SOC_end", "q_W"],
                               ["Pack power (kW)", "Cell current (A)", "SOC", "Cell heat (W)"]):
        for data, name, style in [(cp, "CP", "-"), (matched, "Stage mean", "--")]:
            if key == "SOC_end":
                ax.plot(time, np.r_[1., data[key]], label=name, linestyle=style)
            else:
                ax.stairs(data[key], time, baseline=None, label=name, linestyle=style)
        ax.set_ylabel(label)
        ax.grid(alpha=.2)
    axes[0].legend()
    axes[-1].set(xlabel="Mission time (s)", xlim=(0, time[-1]))
    fig.savefig(OUT / f"{NAME}.png", dpi=160)
    plt.close(fig)


if __name__ == "__main__":
    run()
