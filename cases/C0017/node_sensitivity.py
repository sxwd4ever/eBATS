"""C0017 axial refinement using the LC-ZHANG BLC notebook inputs.

From the eBATS root:
python -m cases.C0017.node_sensitivity --target-rev R01 --owner "Sui Xin"
Use --trial for validation in out/C0017/node_sensitivity instead of workspace.
"""
import argparse
from pathlib import Path
import sys
from types import SimpleNamespace

import CoolProp.CoolProp as CP
import numpy as np
import pandas as pd

from lib import BTMS_model
from lib.node_sensitivity import (
    DEFAULT_NODES, analyze_node_sensitivity, candidate_directory,
    export_results, simulate_axial, source_fingerprint,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CASE_ID = "C0017"


def prepare_case():
    """Reproduce the existing pass-entry correlation and local property estimate."""
    heat_file = PROJECT_ROOT / "data" / "HP02E030111A1  result_Q_liquid cooling_18650FAC.xlsx"
    frame = pd.read_excel(heat_file, sheet_name="Sheet1")
    columns = {str(c).strip().lower().replace(" ", ""): c for c in frame.columns}

    def values(names, default=None):
        for name in names:
            key = name.strip().lower().replace(" ", "")
            if key in columns:
                return pd.to_numeric(frame[columns[key]], errors="coerce").dropna().to_numpy(float)
        if default is not None:
            return np.array([default])
        raise KeyError(f"Missing columns: {names}")

    heat = values(["Qbat(W)", "Qbat"])
    if len(heat) != 1200:
        raise ValueError("C0017 requires exactly 1200 one-second heat intervals.")
    height = float(values(["H(高度)", "H", "height"], 0.065)[0])
    diameter = float(values(["D(直径)", "D", "diameter"], 0.018)[0])
    dt = 1.0
    inlet = 25.0
    mass = 0.047
    specific_heat = 877.24
    coolant_cp = 4182.0
    mass_flow = 998.2 * 240e-6 / 60.0
    channel_diameter = 0.004
    area_cross = np.pi * channel_diameter**2 / 4
    area_segment = np.pi * channel_diameter * (4 * 0.144) / 20
    length_over_diameter = 0.144 / channel_diameter
    plate_resistance = (0.008 / 2) / 202.4
    mu, cp_water, k_water = CP.PropsSI(["V", "C", "L"], "T", inlet + 273.15, "P", 101325, "Water")
    reynolds = mass_flow * channel_diameter / (mu * area_cross)
    prandtl = cp_water * mu / k_water
    nusselt = BTMS_model.liquid_nusselt_number(
        reynolds, prandtl, length_over_diameter=length_over_diameter
    )
    overall = 1 / (plate_resistance + channel_diameter / (nusselt * k_water))
    # The notebook's 0D estimate supplies midpoint water temperatures for properties.
    cell_0d = inlet
    outlet_estimate = np.empty(len(heat))
    for i, power in enumerate(heat):
        removed = overall * area_segment * 20 * (cell_0d - inlet)
        cell_0d += (power * 15 - removed) * dt / (mass * specific_heat * 15)
        outlet_estimate[i] = inlet + removed / (mass_flow * coolant_cp)
    fractions = (np.arange(20) + 0.5) / 20
    guesses = inlet + 273.15 + (outlet_estimate[:, None] - inlet) * fractions
    mu, cp_water, k_water = CP.PropsSI(
        ["V", "C", "L"], "T", guesses.ravel(), "P", 101325, "Water"
    ).T
    reynolds = mass_flow * channel_diameter / (mu * area_cross)
    prandtl = cp_water * mu / k_water
    nusselt = np.array([BTMS_model.liquid_nusselt_number(
        re, pr, length_over_diameter=length_over_diameter
    ) for re, pr in zip(reynolds, prandtl)])
    conductance = (area_segment / (channel_diameter / (nusselt * k_water)
                                  + plate_resistance)).reshape(guesses.shape)
    mapping = {
        0: (0,), 1: (1,), 2: (2,), 3: (3,), 4: (4,),
        5: (9, 10), 6: (8, 11), 7: (7, 12), 8: (6, 13), 9: (5, 14),
        10: (19,), 11: (18,), 12: (17,), 13: (16,), 14: (15,),
    }
    segment_cell = np.full(20, -1, dtype=int)
    for cell, segments in mapping.items():
        segment_cell[list(segments)] = cell
    coldplate = SimpleNamespace(
        cellMass=mass, cellSpecificHeat=specific_heat, cellDiameter=diameter,
        cellHeight=height, cellAxialConductivity=32.557,
        coolantSpecificHeat=coolant_cp, segmentCellIndices=segment_cell,
    )
    parameters = SimpleNamespace(timeStep=dt, coldplate=coldplate)

    def simulate(nodes):
        return simulate_axial(parameters, heat, mass_flow, inlet, nodes,
                              segment_conductance_W_K=conductance)

    metadata = {
        "case_id": CASE_ID, "label": "LC-ZHANG", "project_root": str(PROJECT_ROOT),
        "dt_s": dt, "duration_s": 1200.0, "inlet_C": inlet,
        "mass_flow_kg_s": mass_flow, "heat_sum_J_per_cell": float(heat.sum()),
        "coldplate": {**vars(coldplate), "segmentCellIndices": segment_cell.tolist()},
        "channel_diameter_m": channel_diameter, "channel_length_m": 0.576,
        "pass_length_m": 0.144, "plate_thickness_m": 0.008,
        "plate_conductivity_W_mK": 202.4, "tim_thickness_m": 0.0,
        "correlation": "Shared liquid_nusselt_number, pass-entry length, existing 1.20 correction; not recalibrated",
        "sources": [source_fingerprint(p) for p in (
            heat_file, Path(__file__), PROJECT_ROOT / "lib" / "node_sensitivity.py",
            PROJECT_ROOT / "lib" / "BTMS_model.py",
            Path(__file__).with_name("C0017R00_ZHANG24_LC_THERM_1D_VAL.ipynb"))],
    }
    return simulate, metadata


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--target-rev", help="Administrator-assigned TargetRevID; e.g. R01")
    mode.add_argument("--trial", action="store_true", help="Write a trial to out, not workspace")
    parser.add_argument("--owner", default="Sui Xin")
    parser.add_argument("--nodes", type=int, nargs="+", default=list(DEFAULT_NODES))
    parser.add_argument("--tolerance", type=float, default=0.1)
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    output = (PROJECT_ROOT / "out" / CASE_ID / "node_sensitivity" if args.trial else
              candidate_directory(PROJECT_ROOT, CASE_ID, args.target_rev))
    if output.exists() and any(output.iterdir()) and not args.overwrite:
        parser.error(f"Output already exists: {output}; pass --overwrite deliberately.")
    simulate, metadata = prepare_case()
    result = analyze_node_sensitivity(simulate, tuple(args.nodes), args.tolerance)
    metadata.update(owner=args.owner, target_revision=args.target_rev,
                    command=[sys.executable, "-m", "cases.C0017.node_sensitivity", *sys.argv[1:]])
    export_results(result, output, metadata, overwrite=args.overwrite)
    print(result.refinement.to_string(index=False))
    print(f"Selected nodes: {result.selected_nodes}; output: {output}")


if __name__ == "__main__":
    main()
