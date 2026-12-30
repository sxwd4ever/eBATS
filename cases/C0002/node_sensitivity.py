"""C0002 axial refinement, using the C0002R01 380-mm fixed-inlet baseline.

From the eBATS root:
python -m cases.C0002.node_sensitivity --target-rev R02 --owner "Sui Xin"
Use --trial for validation in out/C0002/node_sensitivity instead of workspace.
"""
import argparse
from pathlib import Path
import sys
from types import SimpleNamespace

import pandas as pd

from lib.node_sensitivity import (
    DEFAULT_NODES, analyze_node_sensitivity, candidate_directory,
    export_results, simulate_axial, source_fingerprint,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CASE_ID = "C0002"


def prepare_case():
    """Keep the existing notebook inputs; do not substitute the manuscript geometry."""
    heat_file = PROJECT_ROOT / "data" / "MD05E070207A1  data_power gen_single cell_Liu_20260421.xlsx"
    heat = pd.read_excel(heat_file, sheet_name="Sheet1")["Qbat(W)"].dropna().to_numpy(float)
    if len(heat) < 1920:
        raise ValueError("C0002 requires 1920 one-second heat-generation intervals.")
    heat = heat[:1920]
    coldplate = SimpleNamespace(
        numSegments=20, transverseCells=16, numParallelChannels=20,
        cellMass=0.048, cellSpecificHeat=830.0, cellDiameter=0.018,
        cellHeight=0.065, cellAxialConductivity=35.0,
        timThickness=0.00051, timConductivity=3.2,
        channelWidth=0.008, channelHeight=0.003, channelLength=0.380,
        plateThickness=0.002, plateConductivity=200.0,
        coolantSpecificHeat=4180.0, coolantConductivity=0.606,
    )
    parameters = SimpleNamespace(timeStep=1.0, coldplate=coldplate)

    def simulate(nodes):
        return simulate_axial(parameters, heat, 0.06106836, 25.0, nodes)

    metadata = {
        "case_id": CASE_ID, "label": "LC-PARK (380 mm baseline)",
        "project_root": str(PROJECT_ROOT), "dt_s": 1.0, "duration_s": 1920.0,
        "inlet_C": 25.0, "mass_flow_kg_s": 0.06106836,
        "coldplate": vars(coldplate),
        "scope": "C0002R01 baseline, not the 533.17 mm geometry in the manuscript table",
        "heat_sum_J_per_cell": float(heat.sum()),
        "sources": [source_fingerprint(p) for p in (
            heat_file, Path(__file__), PROJECT_ROOT / "lib" / "node_sensitivity.py",
            PROJECT_ROOT / "lib" / "BTMS_model.py",
            Path(__file__).with_name("C0002R01_PARK25_LC_1D_VAL.ipynb"))],
    }
    return simulate, metadata


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--target-rev", help="Administrator-assigned TargetRevID; e.g. R02")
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
                    command=[sys.executable, "-m", "cases.C0002.node_sensitivity", *sys.argv[1:]])
    export_results(result, output, metadata, overwrite=args.overwrite)
    print(result.refinement.to_string(index=False))
    print(f"Selected nodes: {result.selected_nodes}; output: {output}")


if __name__ == "__main__":
    main()
