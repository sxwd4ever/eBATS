"""Axial-node refinement using a case-supplied transient thermal calculation.

No plotting, case parameters, or archive writes belong in this module.
Temperature extrema are node-center values at the same instant, not extrapolated
surface values. Adjacent-refinement differences are not continuum error bounds.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import json
from pathlib import Path
import platform
import re
import subprocess
from time import perf_counter

import numpy as np
import pandas as pd

DEFAULT_NODES = (4, 8, 16, 32, 64, 128)


@dataclass
class TemperatureHistory:
    time_s: np.ndarray
    hot_end_C: np.ndarray
    cold_end_C: np.ndarray
    max_energy_residual_W: float = 0.0


@dataclass
class SensitivityResult:
    summary: pd.DataFrame
    histories: pd.DataFrame
    refinement: pd.DataFrame
    selected_nodes: int | None
    tolerance_K: float


def simulate_axial(parameters, heat_W, mass_flow_kg_s, inlet_C, nodes,
                   *, segment_conductance_W_K=None):
    """Run the shared solver with fixed inlet and one-second (or case-set) heat intervals.

    heat_W is per physical cell. For mapped channels, the optional conductance
    array has shape (number of time steps, number of coolant segments).
    """
    from lib.BTMS_model import coldplate_axial_step

    cp = parameters.coldplate
    dt = float(parameters.timeStep)
    heat = np.asarray(heat_W, dtype=float)
    if heat.ndim != 1 or not heat.size or not np.isfinite(heat).all():
        raise ValueError("Supply a finite, nonempty one-dimensional heat profile.")
    if nodes < 2 or dt <= 0 or mass_flow_kg_s <= 0:
        raise ValueError("Require >=2 axial nodes, a positive time step and flow.")
    mapped = segment_conductance_W_K is not None
    if mapped:
        conductance = np.asarray(segment_conductance_W_K, dtype=float)
        if conductance.shape != (len(heat), len(cp.segmentCellIndices)):
            raise ValueError("Conductance history does not match the heat profile and channel map.")
        columns = int(np.max(cp.segmentCellIndices)) + 1
        multiplicity = 1
    else:
        columns = cp.numSegments
        multiplicity = cp.transverseCells
    state = np.full((nodes, columns), float(inlet_C))
    hot = np.empty(len(heat) + 1)
    cold = np.empty_like(hot)
    hot[0] = cold[0] = inlet_C
    max_residual = 0.0
    for index, power in enumerate(heat):
        kwargs = {"segment_conductance_W_K": conductance[index]} if mapped else {}
        next_state, coolant = coldplate_axial_step(
            state, power, mass_flow_kg_s, inlet_C, parameters, **kwargs
        )
        if not np.isfinite(next_state).all() or not np.isfinite(coolant).all():
            raise FloatingPointError(f"Nonfinite temperature at step {index + 1}.")
        stored_W = (cp.cellMass * cp.cellSpecificHeat * multiplicity / (nodes * dt)
                    * np.sum(next_state - state))
        removed_W = mass_flow_kg_s * cp.coolantSpecificHeat * (coolant[-1] - inlet_C)
        generated_W = float(power) * columns * multiplicity
        residual = abs(generated_W - stored_W - removed_W)
        if residual > 1e-6 * max(1.0, abs(generated_W)):
            raise RuntimeError(f"Energy balance failed at step {index + 1}: {residual:g} W")
        max_residual = max(max_residual, residual)
        state = next_state
        hot[index + 1] = state.max()
        cold[index + 1] = state.min()
    return TemperatureHistory(np.arange(len(hot)) * dt, hot, cold, max_residual)


def analyze_node_sensitivity(simulate, nodes=DEFAULT_NODES, tolerance_K=0.1):
    """simulate(N_z) returns TemperatureHistory; compare N_z with 2*N_z.

    The selected count is the smallest tested coarse count whose doubling
    changes all three complete histories by strictly less than tolerance_K.
    The highest tested count has no finer comparator and is never auto-selected.
    """
    nodes = tuple(nodes)
    if (len(nodes) < 2 or any(not isinstance(n, (int, np.integer)) or n < 2 for n in nodes)
            or tuple(sorted(set(nodes))) != nodes):
        raise ValueError("Node counts must be unique, increasing integers >=2.")
    if not np.isfinite(tolerance_K) or tolerance_K <= 0:
        raise ValueError("Tolerance must be finite and positive.")
    results = {}
    summaries = []
    histories = []
    common_time = None
    for n in nodes:
        start = perf_counter()
        history = simulate(n)
        elapsed = perf_counter() - start
        t, hot, cold = [np.asarray(a, dtype=float) for a in
                        (history.time_s, history.hot_end_C, history.cold_end_C)]
        if (t.ndim != 1 or len(t) < 2 or hot.shape != t.shape or cold.shape != t.shape
                or not np.isfinite(np.concatenate((t, hot, cold))).all()
                or np.any(np.diff(t) <= 0) or np.any(hot < cold)):
            raise ValueError(f"Invalid time/temperature histories for {n} nodes.")
        if common_time is not None and not np.array_equal(t, common_time):
            raise ValueError("All node counts must use the identical time grid.")
        common_time = t
        difference = hot - cold
        results[n] = (hot, cold, difference)
        summaries.append({"nodes": n, "end_hi": hot[-1], "end_lo": cold[-1],
                          "peak_hi": hot.max(), "max_spread": difference.max(),
                          "runtime_s": elapsed,
                          "max_energy_residual_W": history.max_energy_residual_W})
        histories.append(pd.DataFrame({"nodes": n, "time_s": t,
                                       "hot_end_C": hot, "cold_end_C": cold,
                                       "temperature_difference_K": difference}))
        print(f"N_z={n}: final hot={hot[-1]:.6f}, cold={cold[-1]:.6f} C; {elapsed:.2f} s",
              flush=True)
    changes = []
    for n in nodes:
        if 2 * n not in results:
            continue
        errors = [float(np.max(np.abs(a - b)))
                  for a, b in zip(results[n], results[2*n])]
        changes.append({"coarse_nodes": n, "fine_nodes": 2*n,
                        "hot_end_change_K": errors[0], "cold_end_change_K": errors[1],
                        "temperature_difference_change_K": errors[2],
                        "all_below_tolerance": max(errors) < tolerance_K})
    refinement = pd.DataFrame(changes, columns=["coarse_nodes", "fine_nodes",
        "hot_end_change_K", "cold_end_change_K", "temperature_difference_change_K",
        "all_below_tolerance"])
    passing = refinement.loc[refinement.all_below_tolerance == True, "coarse_nodes"]
    selected = int(passing.min()) if len(passing) else None
    return SensitivityResult(pd.DataFrame(summaries), pd.concat(histories, ignore_index=True),
                             refinement, selected, float(tolerance_K))


def candidate_directory(project_root, case_id, target_revision):
    """Use only an explicitly supplied administrator-assigned target revision."""
    root = Path(project_root).resolve()
    if not re.fullmatch(r"C\d{4}", case_id) or not re.fullmatch(r"R\d{2}", target_revision):
        raise ValueError("Require CaseID Cxxxx and assigned TargetRevID Rxx.")
    case_root = root / "workspace" / case_id
    other = [p.name for p in case_root.glob("R[0-9][0-9]")
             if p.is_dir() and p.name != target_revision]
    if other:
        raise ValueError(f"Other candidate revision directories exist: {other}; confirm status first.")
    if (root / "data" / case_id / target_revision).exists():
        raise ValueError("Target revision already exists in data; confirm the assigned target.")
    return case_root / target_revision / "node_sensitivity"


def source_fingerprint(path):
    path = Path(path).resolve()
    return {"path": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def export_results(result, directory, metadata, *, overwrite=False):
    """Export analysis and provenance; caller chooses an authorized review/trial directory."""
    directory = Path(directory)
    if directory.exists() and any(directory.iterdir()) and not overwrite:
        raise FileExistsError(f"Output directory is not empty: {directory}; use --overwrite deliberately.")
    directory.mkdir(parents=True, exist_ok=True)
    result.summary.to_csv(directory / "summary.csv", index=False)
    result.histories.to_csv(directory / "histories.csv", index=False)
    result.refinement.to_csv(directory / "refinement.csv", index=False)
    environment = {"python": platform.python_version()}
    for name in ("numpy", "pandas", "scipy", "CoolProp"):
        environment[name] = importlib.metadata.version(name)
    root = Path(metadata["project_root"])
    git = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"],
                         text=True, capture_output=True, check=False)
    status = subprocess.run(["git", "-C", str(root), "status", "--short"],
                            text=True, capture_output=True, check=False)
    payload = {**metadata, "created_utc": datetime.now(timezone.utc).isoformat(),
               "environment": environment, "git_head": git.stdout.strip(),
               "git_worktree_status": status.stdout.splitlines(),
               "tolerance_K": result.tolerance_K, "selected_nodes": result.selected_nodes,
               "criterion": "max_t abs(X_Nz(t)-X_2Nz(t)) < tolerance for hot, cold and their simultaneous difference",
               "temperature_basis": "extrema over all cell node centers; no end extrapolation"}
    (directory / "metadata.json").write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    (directory / "README.md").write_text(
        f"# {metadata['case_id']} axial-node sensitivity\n\n"
        f"Owner: {metadata['owner']}\n\nTargetRevID: {metadata.get('target_revision')}\n\n"
        f"Selected axial nodes: {result.selected_nodes}; tolerance: {result.tolerance_K} K.\n\n"
        "Required result files: summary.csv, histories.csv, refinement.csv, metadata.json, README.md.\n\n"
        "summary.csv contains end-of-run temperatures, peak metrics, runtime and energy residual. "
        "histories.csv contains every time state at every tested node count. refinement.csv "
        "compares complete histories at N_z and 2*N_z; differences are in K. "
        "metadata.json records geometry, source hashes, environment and actual command.\n\n"
        "These results await review; no approval or archival is implied. Spatial refinement "
        "does not establish physical accuracy, radial resolution or time-step independence.\n",
        encoding="utf-8")
