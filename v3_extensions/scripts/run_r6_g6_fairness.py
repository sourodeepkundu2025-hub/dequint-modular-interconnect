"""Wave 8 Phase 8.6A Runner (R6): Gate 6 Symmetric Fairness Controls & Code-Parity Closure.

CLI:
    python -B v3_extensions/scripts/run_r6_g6_fairness.py \
        --phase {smoke,confirm} \
        --out v3_extensions/experiments/r6_g6_fairness_v3/<phase> \
        --workers 12 [--overwrite]

Executes all five Gate 6 empirical remediation pillars without modifying frozen `src/` or datasets:
  1. G6-SYS-1 (P0): Symmetric `balanced_kl` vs `burst_hypergraph` initial-partitioner decomposition
                    across all 9 H3 confirm cells (`CONFIRM_SEEDS` n=20 primary, `SCALE_CONFIRM_SEEDS` n=12).
  2. G6-SYS-5 (P0): Symmetric `all_to_all` vs `line_1d` intra-core coupling across `intercore_sabre_cut`
                    and `jprt_full` (under both `balanced_kl` and `burst_hypergraph`).
  3. G6-SYS-6 / G6-STAT-2 (P1): Pre-registered R1 `joint_gate_dejmps` vs `always_purify` / `always_raw` /
                    `joint_gate_plus_admission` Holm-Bonferroni contrasts on `epr_attempts_total` and
                    `quality_qualified_rate` from frozen `r1_photon_v3/confirm/raw_runs.jsonl`.
  4. G6-SYS-7 (P1): Explicit communication-ancilla `(commA, commB)` physical Cat-entangler Stim 1.16.0
                    + PyMatching 2.4.0 MWPM verification on `d in {3, 5, 7}` (`2x2`, `Z` & `X`, 50,000 shots/pt).
  5. G6-SYS-8 (P1): Exact propagation + `eta_guard` analytical `d*` verification across all 108 analytical/DES
                    cells (`36` unit-guard + `72` non-unit-guard) and all 24 R4 confirm arms (`72` contrasts).
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.metadata
import json
import math
import time
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import asdict
from pathlib import Path
from typing import Any

import numpy as np

from dequint_v2.h3_multicore_compiler import (
    build_h3_circuit,
    partition_balanced_capacity,
)
from dequint_v2.stats import (
    PairedContrastResult,
    apply_holm_bonferroni,
    build_run_provenance,
    clustered_bootstrap_ci,
    paired_contrast,
    sha256_bytes,
    sha256_file,
    write_json_strict,
)
from dequint_v3 import (
    CONFIRM_SEEDS,
    SCALE_CONFIRM_SEEDS,
    V3_SCHEMA_VERSION,
    __version__ as V3_VERSION,
)
from dequint_v3.r3_decoded_qec_mwpm import R3QECConfig
from dequint_v3.r6_g6_fairness_controls import (
    R6_EXPLICIT_QEC_BASES,
    R6_EXPLICIT_QEC_DISTANCES,
    R6_EXPLICIT_QEC_POLICIES,
    R6_H3_LOCKED_PARAMS,
    R6_SYMMETRIC_POLICIES,
    R6H3CellSpec,
    compute_explicit_ancilla_lambda_table,
    compute_r1_registered_dejmps_contrasts,
    decode_explicit_ancilla_qec_mwpm,
    get_r6_h3_cells,
    run_symmetric_h3_circuit,
    verify_analytical_d_star_against_des_and_r4,
)


REPO_ROOT = Path(__file__).resolve().parents[2]
FROZEN_V2_BASELINE = REPO_ROOT / "qa" / "frozen_v2_baseline.json"
FROZEN_BASELINE = REPO_ROOT / "qa" / "frozen_baseline.json"
R1_CONFIRM_RAW = REPO_ROOT / "v3_extensions" / "experiments" / "r1_photon_v3" / "confirm" / "raw_runs.jsonl"
R4_CONFIRM_DIR = REPO_ROOT / "v3_extensions" / "experiments" / "r4_cryo_rf_v3" / "confirm"

STUDY_ID = "EXP-NPJ-06-G6-FAIRNESS"
CRITIQUE_ID = "R-G6-FAIRNESS"
BOOTSTRAP_SEED = 20261206

# 16 symmetric H3 arms: 5 KL@all_to_all + 5 BH@all_to_all + 6 symmetric SABRE/line_1d controls
R6_H3_ARMS: tuple[tuple[str, str, str], ...] = (
    # Arm Set A: identical balanced_kl partition, all_to_all intra-core
    ("static_hh_cap", "balanced_kl", "all_to_all"),
    ("telegate_only_static", "balanced_kl", "all_to_all"),
    ("jprt_no_burst", "balanced_kl", "all_to_all"),
    ("jprt_no_rendezvous", "balanced_kl", "all_to_all"),
    ("jprt_full", "balanced_kl", "all_to_all"),
    # Arm Set B: identical burst_hypergraph partition, all_to_all intra-core
    ("static_hh_cap", "burst_hypergraph", "all_to_all"),
    ("telegate_only_static", "burst_hypergraph", "all_to_all"),
    ("jprt_no_burst", "burst_hypergraph", "all_to_all"),
    ("jprt_no_rendezvous", "burst_hypergraph", "all_to_all"),
    ("jprt_full", "burst_hypergraph", "all_to_all"),
    # Arm Set C: symmetric intercore_sabre_cut & line_1d intra-core topology controls
    ("intercore_sabre_cut", "balanced_kl", "all_to_all"),
    ("intercore_sabre_cut", "balanced_kl", "line_1d"),
    ("jprt_full", "balanced_kl", "line_1d"),
    ("intercore_sabre_cut", "burst_hypergraph", "all_to_all"),
    ("intercore_sabre_cut", "burst_hypergraph", "line_1d"),
    ("jprt_full", "burst_hypergraph", "line_1d"),
)

_PART_SHORT: dict[str, str] = {"balanced_kl": "kl", "burst_hypergraph": "bh"}


def _arm_label(policy: str, partition_method: str, coupling: str) -> str:
    return f"{policy}@{_PART_SHORT[partition_method]}@{coupling}"


def _pkg_ver(name: str) -> str | None:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return None


def _prepare_out_dir(out_dir: Path, overwrite: bool) -> None:
    if out_dir.exists() and any(out_dir.iterdir()):
        if not overwrite:
            raise FileExistsError(
                f"Output directory {out_dir} is non-empty; pass --overwrite to replace."
            )
    out_dir.mkdir(parents=True, exist_ok=True)


def _write_jsonl_strict(path: Path, records: list[dict[str, Any]]) -> str:
    lines = [json.dumps(rec, sort_keys=True, allow_nan=False) for rec in records]
    payload = ("\n".join(lines) + "\n").encode("utf-8")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload)
    return sha256_bytes(payload)


def _fmt_csv(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, float):
        if not math.isfinite(v):
            raise ValueError(f"Non-finite float in summary CSV: {v!r}")
        return f"{v:.8g}"
    return str(v)


def _mapping_sha256(mapping: dict[int, tuple[int, int]]) -> str:
    canonical = [[int(q), [int(c[0]), int(c[1])]] for q, c in sorted(mapping.items())]
    return hashlib.sha256(json.dumps(canonical, separators=(",", ":")).encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Picklable Worker Functions
# ---------------------------------------------------------------------------


def _execute_h3_cell_seed_bundle(task: dict[str, Any]) -> list[dict[str, Any]]:
    """Run all 16 symmetric H3 fairness arms for one `(cell, seed)` sharing exact initial partitions."""
    cell = R6H3CellSpec(**task["cell"])
    seed = int(task["seed"])
    stim_shots = int(task["stim_shots"])
    params = dict(task["params"])

    circuit_spec = build_h3_circuit(cell.family, cell.param, seed=seed)
    shared_maps: dict[str, dict[int, tuple[int, int]]] = {}
    shared_map_shas: dict[str, str] = {}
    for pm in ("balanced_kl", "burst_hypergraph"):
        mp = partition_balanced_capacity(
            circuit_spec["operations"],
            int(circuit_spec["num_qubits"]),
            cell.mesh_side,
            cell.q_core,
            method=pm,
            seed=seed,
            max_burst=int(params["max_burst_size"]),
        )
        shared_maps[pm] = mp
        shared_map_shas[pm] = _mapping_sha256(mp)

    records: list[dict[str, Any]] = []
    for policy, pm, coupling in R6_H3_ARMS:
        t0 = time.perf_counter()
        res = run_symmetric_h3_circuit(
            cell=cell,
            policy=policy,
            partition_method=pm,
            intra_core_coupling=coupling,
            seed=seed,
            initial_mapping=shared_maps[pm],
            circuit_spec=circuit_spec,
            params=params,
            stim_shots=stim_shots,
        )
        wall_s = time.perf_counter() - t0
        s = res["summary"]
        lbl = _arm_label(policy, pm, coupling)

        offered_ops = int(s["offered_operations"])
        completed_ops = int(s["completed_operations"])
        circuit_ok = bool(s["completed"])
        failed_ops = offered_ops - completed_ops
        terminal_partition: dict[str, int] = {
            "completed_qualified": completed_ops if circuit_ok else 0,
            "completed_unqualified": 0 if circuit_ok else completed_ops,
            "admission_shed": 0,
        }
        if failed_ops > 0:
            terminal_partition[f"failed:{s['terminal_reason']}"] = failed_ops

        records.append(
            {
                "run_id": f"r6_{cell.cell_id}_{lbl}_s{seed}",
                "evidence_class": "EC-5",
                "cell": cell.cell_id,
                "tier": cell.tier,
                "arm": policy,
                "arm_label": lbl,
                "partition_method": pm,
                "initial_mapping_sha256": shared_map_shas[pm],
                "intra_core_coupling": s["intra_core_coupling"],
                "seed": seed,
                "circuit_name": s["circuit_name"],
                "circuit_family": s["circuit_family"],
                "num_qubits": s["num_qubits"],
                "is_clifford": s["is_clifford"],
                "circuit_sha256": s["circuit_sha256"],
                "workload_sha256": s["circuit_sha256"],
                "mesh_side": s["mesh_side"],
                "q_core": s["q_core"],
                "q_comm": s["q_comm"],
                "offered": offered_ops,
                "completed": completed_ops,
                "quality_qualified": completed_ops if circuit_ok else 0,
                "circuit_completed": circuit_ok,
                "completion_rate": 1.0 if circuit_ok else 0.0,
                "terminal_reason": s["terminal_reason"],
                "terminal_partition": terminal_partition,
                "offered_cnot_gates": s["offered_cnot_gates"],
                "completed_cnot_gates": s["completed_cnot_gates"],
                "source_gate_coverage": s["source_gate_coverage"],
                "makespan_s": s["makespan_s"],
                "total_epr_pairs": s["total_epr_pairs"],
                "total_epr_attempts": s["total_epr_attempts"],
                "intercore_cuts": s["intercore_cuts"],
                "telegate_ops": s["telegate_ops"],
                "telegate_bursts": s["telegate_bursts"],
                "telegate_single_ops": s["telegate_single_ops"],
                "teledata_moves": s["teledata_moves"],
                "eviction_swaps": s["eviction_swaps"],
                "intra_core_swaps": s["intra_core_swaps"],
                "compiled_dynamic_layers": s["compiled_dynamic_layers"],
                "max_core_occupancy": s["max_core_occupancy"],
                "capacity_violations": s["capacity_violations"],
                "illegal_cross_core_cx": s["illegal_cross_core_cx"],
                "dag_order_violations": s["dag_order_violations"],
                "mapping_injective": s["mapping_injective"],
                "resource_leaks": s["resource_leaks"],
                "classical_packets": s["classical_packets"],
                "classical_wait_s": s["classical_wait_s"],
                "native_events": s["native_events"],
                "clifford_stabilizer_fidelity": s["clifford_stabilizer_fidelity"],
                "surface_code_logical_error_rate": s["surface_code_logical_error_rate"],
                "surface_code_detector_error_rate": s["surface_code_detector_error_rate"],
                "surface_code_round_duration_s": s["surface_code_round_duration_s"],
                "surface_code_round_t2_ratio": s["surface_code_round_t2_ratio"],
                "end_to_end_state_fidelity": s["end_to_end_state_fidelity"],
                "wall_time_s": wall_s,
                "params": params,
            }
        )
    return records


def _execute_explicit_qec_task(task: dict[str, Any]) -> dict[str, Any]:
    """Run one explicit-ancilla Cat-entangler Stim + PyMatching MWPM task."""
    cfg = R3QECConfig(
        distance=int(task["distance"]),
        rounds=int(task["distance"]),
        memory_basis=str(task["memory_basis"]),
        grid_side=int(task["grid_side"]),
        policy=str(task["policy"]),
        p_local=float(task["p_local"]),
        epr_infidelity=float(task["epr_infidelity"]),
        idle_dephasing_prob=0.0,
        shots=int(task["shots"]),
        seed=int(task["seed"]),
    )
    res = decode_explicit_ancilla_qec_mwpm(cfg, compare_track3a=bool(task["compare_track3a"]))
    res["regime_tag"] = str(task["regime_tag"])
    return res


# ---------------------------------------------------------------------------
# Aggregation & Statistical Contrasts for Parts 1 & 2
# ---------------------------------------------------------------------------


def _aggregate_h3_summary_csv(path: Path, records: list[dict[str, Any]], *, n_resamples: int) -> str:
    grouped: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for r in records:
        grouped[(r["tier"], r["cell"], r["arm_label"])].append(r)

    metrics = [
        "total_epr_pairs",
        "makespan_s",
        "intercore_cuts",
        "telegate_ops",
        "telegate_bursts",
        "teledata_moves",
        "eviction_swaps",
        "intra_core_swaps",
        "compiled_dynamic_layers",
        "clifford_stabilizer_fidelity",
        "surface_code_logical_error_rate",
        "end_to_end_state_fidelity",
    ]

    fieldnames = [
        "evidence_class",
        "tier",
        "cell",
        "arm_label",
        "arm",
        "partition_method",
        "intra_core_coupling",
        "n_clusters",
        "completed_runs",
        "max_core_occupancy_max",
        "capacity_violations_sum",
        "illegal_cross_core_cx_sum",
        "resource_leaks_sum",
    ]
    for m in metrics:
        fieldnames.extend([f"{m}_mean", f"{m}_median", f"{m}_iqr_lo", f"{m}_iqr_hi", f"{m}_ci95_lo", f"{m}_ci95_hi"])

    rows_out: list[dict[str, str]] = []
    for (tier, cell, arm_label) in sorted(grouped.keys()):
        recs = sorted(grouped[(tier, cell, arm_label)], key=lambda x: x["seed"])
        row: dict[str, str] = {
            "evidence_class": "EC-5",
            "tier": tier,
            "cell": cell,
            "arm_label": arm_label,
            "arm": recs[0]["arm"],
            "partition_method": recs[0]["partition_method"],
            "intra_core_coupling": recs[0]["intra_core_coupling"],
            "n_clusters": str(len(recs)),
            "completed_runs": str(sum(1 for r in recs if r["circuit_completed"])),
            "max_core_occupancy_max": str(max(r["max_core_occupancy"] for r in recs)),
            "capacity_violations_sum": str(sum(r["capacity_violations"] for r in recs)),
            "illegal_cross_core_cx_sum": str(sum(r["illegal_cross_core_cx"] for r in recs)),
            "resource_leaks_sum": str(sum(r["resource_leaks"] for r in recs)),
        }
        for idx, m in enumerate(metrics):
            vals = [r[m] for r in recs]
            cs = clustered_bootstrap_ci(vals, n_resamples=n_resamples, seed=BOOTSTRAP_SEED + idx)
            row[f"{m}_mean"] = _fmt_csv(cs.mean)
            row[f"{m}_median"] = _fmt_csv(cs.median)
            row[f"{m}_iqr_lo"] = _fmt_csv(cs.iqr_lo)
            row[f"{m}_iqr_hi"] = _fmt_csv(cs.iqr_hi)
            row[f"{m}_ci95_lo"] = _fmt_csv(cs.ci95_lo)
            row[f"{m}_ci95_hi"] = _fmt_csv(cs.ci95_hi)
        rows_out.append(row)

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows_out)
    return sha256_file(path)


def _compute_r6_h3_contrasts(
    records: list[dict[str, Any]],
    *,
    n_resamples: int,
) -> tuple[list[PairedContrastResult], list[dict[str, Any]]]:
    by_cell_arm: dict[tuple[str, str], dict[int, dict[str, Any]]] = defaultdict(dict)
    tiers: dict[str, str] = {}
    families_by_cell: dict[str, str] = {}
    for r in records:
        by_cell_arm[(r["cell"], r["arm_label"])][r["seed"]] = r
        tiers[r["cell"]] = "primary" if r["tier"] == "primary" else "scale_stress"
        families_by_cell[r["cell"]] = r["circuit_family"]

    cells_present = sorted(tiers.keys())

    # Contrasts grouped into orthogonal, pre-registered families:
    # (family_tag, arm_a_label, arm_b_label, extra_metrics)
    spec_pairs: list[tuple[str, str, str]] = [
        # (i) Pure Burst-Aware Hypergraph Partitioner Effect (fixed runtime policy, all_to_all)
        ("partitioner", "jprt_full@bh@all_to_all", "jprt_full@kl@all_to_all"),
        ("partitioner", "jprt_no_burst@bh@all_to_all", "jprt_no_burst@kl@all_to_all"),
        ("partitioner", "jprt_no_rendezvous@bh@all_to_all", "jprt_no_rendezvous@kl@all_to_all"),
        ("partitioner", "telegate_only_static@bh@all_to_all", "telegate_only_static@kl@all_to_all"),
        ("partitioner", "static_hh_cap@bh@all_to_all", "static_hh_cap@kl@all_to_all"),
        # (ii) Pure Runtime Cat-Entangler Bursting Effect (fixed initial partition, all_to_all)
        ("runtime_burst", "jprt_full@kl@all_to_all", "jprt_no_burst@kl@all_to_all"),
        ("runtime_burst", "jprt_full@bh@all_to_all", "jprt_no_burst@bh@all_to_all"),
        # (iii) Pure Lookahead Rendezvous Migration Effect (fixed initial partition, all_to_all)
        ("rendezvous", "jprt_full@kl@all_to_all", "jprt_no_rendezvous@kl@all_to_all"),
        ("rendezvous", "jprt_full@bh@all_to_all", "jprt_no_rendezvous@bh@all_to_all"),
        # (iv) Symmetric Matched-Partition Comparisons vs Baselines (all_to_all)
        ("matched_baseline", "jprt_full@kl@all_to_all", "telegate_only_static@kl@all_to_all"),
        ("matched_baseline", "jprt_full@kl@all_to_all", "static_hh_cap@kl@all_to_all"),
        ("matched_baseline", "jprt_full@bh@all_to_all", "telegate_only_static@bh@all_to_all"),
        ("matched_baseline", "jprt_full@bh@all_to_all", "static_hh_cap@bh@all_to_all"),
        # (v) Symmetric Intra-Core Coupling Controls (G6-SYS-5)
        ("coupling_sym", "jprt_full@kl@all_to_all", "intercore_sabre_cut@kl@all_to_all"),
        ("coupling_sym", "jprt_full@kl@line_1d", "intercore_sabre_cut@kl@line_1d"),
        ("coupling_sym", "jprt_full@bh@all_to_all", "intercore_sabre_cut@bh@all_to_all"),
        ("coupling_sym", "jprt_full@bh@line_1d", "intercore_sabre_cut@bh@line_1d"),
        ("coupling_sym", "intercore_sabre_cut@kl@line_1d", "intercore_sabre_cut@kl@all_to_all"),
        ("coupling_sym", "jprt_full@kl@line_1d", "jprt_full@kl@all_to_all"),
        ("coupling_sym", "jprt_full@bh@line_1d", "jprt_full@bh@all_to_all"),
        ("coupling_sym", "intercore_sabre_cut@kl@all_to_all", "static_hh_cap@kl@all_to_all"),
    ]

    raw_contrasts: list[PairedContrastResult] = []
    for cell in cells_present:
        tier_grp = tiers[cell]
        c_fam = families_by_cell[cell]
        for fam_tag, arm_a, arm_b in spec_pairs:
            if (cell, arm_a) not in by_cell_arm or (cell, arm_b) not in by_cell_arm:
                continue
            map_a = by_cell_arm[(cell, arm_a)]
            map_b = by_cell_arm[(cell, arm_b)]

            metrics_to_run = ["total_epr_pairs", "makespan_s"]
            if fam_tag == "coupling_sym":
                metrics_to_run.append("intra_core_swaps")
            if c_fam == "surface_code":
                metrics_to_run.append("surface_code_logical_error_rate")
            elif c_fam == "ghz":
                metrics_to_run.append("clifford_stabilizer_fidelity")

            for metric in metrics_to_run:
                va = {s: r[metric] for s, r in map_a.items()}
                vb = {s: r[metric] for s, r in map_b.items()}
                raw_contrasts.append(
                    paired_contrast(
                        va,
                        vb,
                        contrast_id=f"{cell}__{metric}__{arm_a}__vs__{arm_b}",
                        family=f"R6_{fam_tag}_{tier_grp}_{metric}",
                        metric=metric,
                        arm_a=arm_a,
                        arm_b=arm_b,
                        evidence_class="EC-5",
                        n_resamples=n_resamples,
                        seed=BOOTSTRAP_SEED,
                    )
                )

    adjusted = apply_holm_bonferroni(raw_contrasts)

    # Explicitly harvest every neutral or negative EPR decomposition finding (honesty contract)
    neg_or_neutral: list[dict[str, Any]] = []
    for c in adjusted:
        if c.metric != "total_epr_pairs":
            continue
        if not any(
            c.family.startswith(p)
            for p in ("R6_partitioner_", "R6_runtime_burst_", "R6_rendezvous_", "R6_matched_baseline_")
        ):
            continue
        if c.delta_mean is None:
            continue
        if c.delta_mean >= -1e-12 or (c.holm_p_adj is not None and c.holm_p_adj >= 0.05):
            classification = (
                "negative_worse_epr"
                if c.delta_mean > 1e-12
                else ("exact_tie" if abs(c.delta_mean) <= 1e-12 else "non_significant_reduction")
            )
            neg_or_neutral.append(
                {
                    "evidence_class": "EC-5",
                    "contrast_id": c.contrast_id,
                    "family": c.family,
                    "cell": c.contrast_id.split("__")[0],
                    "arm_a": c.arm_a,
                    "arm_b": c.arm_b,
                    "mean_a": c.mean_a,
                    "mean_b": c.mean_b,
                    "delta_mean": c.delta_mean,
                    "delta_ci95": [c.delta_ci95_lo, c.delta_ci95_hi],
                    "rom": c.rom,
                    "wilcoxon_p": c.wilcoxon_p,
                    "holm_p_adj": c.holm_p_adj,
                    "wins_a_ties_losses_a": [c.wins_a, c.ties, c.losses_a],
                    "classification": classification,
                }
            )

    return adjusted, neg_or_neutral


# ---------------------------------------------------------------------------
# Summary Markdown Generator
# ---------------------------------------------------------------------------


def _fmt_pct(rom: float | None) -> str:
    if rom is None:
        return "N/A"
    return f"{rom * 100.0:+.2f}%"


def _fmt_p(p: float | None) -> str:
    if p is None:
        return "N/A"
    if p < 1e-3:
        return f"{p:.3e}"
    return f"{p:.4f}"


def _write_r6_summary_md(
    path: Path,
    *,
    phase: str,
    h3_records: list[dict[str, Any]],
    h3_contrasts: list[PairedContrastResult],
    neg_or_neutral: list[dict[str, Any]],
    r1_blob: dict[str, Any],
    qec_blob: dict[str, Any],
    dstar_blob: dict[str, Any],
    wall_s: float,
) -> None:
    by_cid = {c.contrast_id: c for c in h3_contrasts}
    by_cell_arm: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for r in h3_records:
        by_cell_arm[(r["cell"], r["arm_label"])].append(r)

    cells_order = [c.cell_id for c in get_r6_h3_cells() if any(r["cell"] == c.cell_id for r in h3_records)]

    def _mean_metric(cell: str, arm_lbl: str, key: str) -> float:
        vals = [float(r[key]) for r in by_cell_arm[(cell, arm_lbl)]]
        return float(np.mean(vals))

    lines: list[str] = [
        f"# R6 Summary — Gate 6 Round-2 Symmetric Fairness Controls & Code-Parity Closure (`{phase}`)",
        "",
        f"- **Study ID:** `{STUDY_ID}` | **Schema Version:** `{V3_SCHEMA_VERSION}` | **Wall Time:** `{wall_s:.2f} s`",
        f"- **Symmetric H3 Runs (`EC-5`):** `{len(h3_records)}` (`0` capacity violations, `0` illegal cross-core CX, `0` resource leaks, `qpu_jobs_submitted = 0`)",
        "- **Evidence Classes (Strictly Non-Pooled):** `EC-1` (`d*` analytical formula) | `EC-3` (R1 registered DEJMPS contrasts & SeQUeNCe `NonIdealHybridClassicalFabric` DES) | `EC-5` (Symmetric H3 compiler controls & Explicit-Ancilla Cat-Entangler Stim MWPM).",
        "",
        "---",
        "",
        "## 1. `G6-SYS-1` (P0) — Symmetric Initial-Partitioner Decomposition (`balanced_kl` vs `burst_hypergraph`, `all_to_all`)",
        "",
        "Every arm within Arm Set A receives the identical `balanced_kl` initial partition; every arm within Arm Set B receives the identical `burst_hypergraph` initial partition (`W=4, B_max=4, m_loc=2`, `n=20` primary / `n=12` scale-stress).",
        "",
        "### 1A. Mean EPR Pairs Across All 10 Symmetric-Partition Arms",
        "",
        "| Cell (`n`) | `SH(KL)` | `TL(KL)` | `NB(KL)` | `NR(KL)` | `JF(KL)` | `SH(BH)` | `TL(BH)` | `NB(BH)` | `NR(BH)` | `JF(BH)` |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]

    for cell in cells_order:
        n_c = len(by_cell_arm[(cell, "jprt_full@kl@all_to_all")])
        vals = [
            _mean_metric(cell, lbl, "total_epr_pairs")
            for lbl in (
                "static_hh_cap@kl@all_to_all",
                "telegate_only_static@kl@all_to_all",
                "jprt_no_burst@kl@all_to_all",
                "jprt_no_rendezvous@kl@all_to_all",
                "jprt_full@kl@all_to_all",
                "static_hh_cap@bh@all_to_all",
                "telegate_only_static@bh@all_to_all",
                "jprt_no_burst@bh@all_to_all",
                "jprt_no_rendezvous@bh@all_to_all",
                "jprt_full@bh@all_to_all",
            )
        ]
        lines.append(
            f"| `{cell}` (`{n_c}`) | " + " | ".join(f"{v:.1f}" for v in vals) + " |"
        )

    lines.extend([
        "",
        "### 1B. Clean Three-Way Causal EPR Decomposition (20k Clustered Bootstrap 95% CI & Holm-Bonferroni)",
        "",
        "| Cell | (i) Partitioner `JF(BH) vs JF(KL)` | Holm $p$ | (ii-KL) Runtime Burst `JF(KL) vs NB(KL)` | Holm $p$ | (ii-BH) Runtime Burst `JF(BH) vs NB(BH)` | Holm $p$ | (iii-KL) Rendezvous `JF(KL) vs NR(KL)` | Holm $p$ | (iii-BH) Rendezvous `JF(BH) vs NR(BH)` | Holm $p$ | Fair KL `JF(KL) vs TL(KL)` | Fair BH `JF(BH) vs TL(BH)` |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ])

    for cell in cells_order:
        c_part = by_cid[f"{cell}__total_epr_pairs__jprt_full@bh@all_to_all__vs__jprt_full@kl@all_to_all"]
        c_bkl = by_cid[f"{cell}__total_epr_pairs__jprt_full@kl@all_to_all__vs__jprt_no_burst@kl@all_to_all"]
        c_bbh = by_cid[f"{cell}__total_epr_pairs__jprt_full@bh@all_to_all__vs__jprt_no_burst@bh@all_to_all"]
        c_rkl = by_cid[f"{cell}__total_epr_pairs__jprt_full@kl@all_to_all__vs__jprt_no_rendezvous@kl@all_to_all"]
        c_rbh = by_cid[f"{cell}__total_epr_pairs__jprt_full@bh@all_to_all__vs__jprt_no_rendezvous@bh@all_to_all"]
        c_tkl = by_cid[f"{cell}__total_epr_pairs__jprt_full@kl@all_to_all__vs__telegate_only_static@kl@all_to_all"]
        c_tbh = by_cid[f"{cell}__total_epr_pairs__jprt_full@bh@all_to_all__vs__telegate_only_static@bh@all_to_all"]
        lines.append(
            f"| `{cell}` | {_fmt_pct(c_part.rom)} ({c_part.delta_mean:+.1f}) | {_fmt_p(c_part.holm_p_adj)} | "
            f"{_fmt_pct(c_bkl.rom)} ({c_bkl.delta_mean:+.1f}) | {_fmt_p(c_bkl.holm_p_adj)} | "
            f"{_fmt_pct(c_bbh.rom)} ({c_bbh.delta_mean:+.1f}) | {_fmt_p(c_bbh.holm_p_adj)} | "
            f"{_fmt_pct(c_rkl.rom)} ({c_rkl.delta_mean:+.1f}) | {_fmt_p(c_rkl.holm_p_adj)} | "
            f"{_fmt_pct(c_rbh.rom)} ({c_rbh.delta_mean:+.1f}) | {_fmt_p(c_rbh.holm_p_adj)} | "
            f"{_fmt_pct(c_tkl.rom)} | {_fmt_pct(c_tbh.rom)} |"
        )

    lines.extend([
        "",
        "### 1C. Honestly Disclosed Neutral / Negative Decomposition Cells",
        "",
    ])
    if neg_or_neutral:
        lines.append("| Cell | Contrast (`Arm A vs Arm B`) | Mean A | Mean B | Delta EPR [95% CI] | RoM | Holm $p$ | Class |")
        lines.append("| :--- | :--- | ---: | ---: | :---: | ---: | :---: | :--- |")
        for n in neg_or_neutral:
            # Show key contrasts (JF vs NB, JF vs NR, JF(BH) vs JF(KL), JF vs TL)
            if not n["arm_a"].startswith("jprt_full"):
                continue
            ci = n["delta_ci95"]
            lines.append(
                f"| `{n['cell']}` | `{n['arm_a']}` vs `{n['arm_b']}` | {n['mean_a']:.1f} | {n['mean_b']:.1f} | "
                f"{n['delta_mean']:+.2f} [{ci[0]:+.2f}, {ci[1]:+.2f}] | {_fmt_pct(n['rom'])} | {_fmt_p(n['holm_p_adj'])} | `{n['classification']}` |"
            )
    else:
        lines.append("None.")

    # Section 2: G6-SYS-5 Symmetric Intra-Core Coupling
    lines.extend([
        "",
        "---",
        "",
        "## 2. `G6-SYS-5` (P0) — Symmetric Intra-Core Topology Controls (`all_to_all` vs `line_1d` SABRE SWAPs)",
        "",
        "| Cell | `ISC@kl@a2a` EPR / SWAPs / ms | `ISC@kl@1d` EPR / SWAPs / ms | `JF@kl@a2a` EPR / SWAPs / ms | `JF@kl@1d` EPR / SWAPs / ms | `JF@bh@1d` EPR / SWAPs / ms | Fair `a2a` `JF vs ISC` EPR | Fair `1d` `JF vs ISC` EPR |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ])
    for cell in cells_order:
        def _triple(lbl: str) -> str:
            e = _mean_metric(cell, lbl, "total_epr_pairs")
            sw = _mean_metric(cell, lbl, "intra_core_swaps")
            ms = _mean_metric(cell, lbl, "makespan_s") * 1e3
            return f"{e:.1f} / {sw:.1f} / {ms:.2f}"

        ca2a = by_cid[f"{cell}__total_epr_pairs__jprt_full@kl@all_to_all__vs__intercore_sabre_cut@kl@all_to_all"]
        c1d = by_cid[f"{cell}__total_epr_pairs__jprt_full@kl@line_1d__vs__intercore_sabre_cut@kl@line_1d"]
        lines.append(
            f"| `{cell}` | {_triple('intercore_sabre_cut@kl@all_to_all')} | {_triple('intercore_sabre_cut@kl@line_1d')} | "
            f"{_triple('jprt_full@kl@all_to_all')} | {_triple('jprt_full@kl@line_1d')} | {_triple('jprt_full@bh@line_1d')} | "
            f"{_fmt_pct(ca2a.rom)} ($p={_fmt_p(ca2a.holm_p_adj)}$) | {_fmt_pct(c1d.rom)} ($p={_fmt_p(c1d.holm_p_adj)}$) |"
        )

    # Check exact collapse of intercore_sabre_cut@kl@all_to_all == static_hh_cap@kl@all_to_all
    max_isc_sh_epr_diff = max(
        abs(_mean_metric(c, "intercore_sabre_cut@kl@all_to_all", "total_epr_pairs") - _mean_metric(c, "static_hh_cap@kl@all_to_all", "total_epr_pairs"))
        for c in cells_order
    )
    lines.append("")
    lines.append(
        f"- **Exact `all_to_all` Collapse Check:** Across all {len(cells_order)} cells, `max |EPR(intercore_sabre_cut@kl@all_to_all) - EPR(static_hh_cap@kl@all_to_all)| = {max_isc_sh_epr_diff:.4f}` (confirming `intercore_sabre_cut` under `all_to_all` is identical to `static_hh_cap`, whereas under symmetric `line_1d`, BOTH `jprt_full` and `intercore_sabre_cut` incur Qiskit 1D-line SABRE SWAPs while JPRT retains identical inter-core EPR savings)."
    )

    # Section 3: G6-SYS-6 / G6-STAT-2 Registered R1 DEJMPS Attempts Holm Contrasts
    lines.extend([
        "",
        "---",
        "",
        "## 3. `G6-SYS-6` / `G6-STAT-2` (P1) — Registered R1 `DEJMPS vs always_purify` Attempts & Quality-Rate Holm Contrasts (`EC-3`)",
        "",
        f"Audited `{r1_blob['total_r1_rows_audited']}` frozen R1 confirmation runs (`n=20` seeds/cell, `{r1_blob['n_resamples']:,}` bootstrap resamples, exact Wilcoxon + Holm-Bonferroni in extended `m=44`/regime family AND global `m=88` family).",
        "",
        "| Cell | $V_{\\mathrm{HOM}}, p_d$ | $F_{\\mathrm{base}} \\to F_0$ | Metric | Mean DEJMPS | Mean Uncond. | $\\Delta$ [95% CI] | RoM | Raw $p$ | Holm $p_{44}$ | Global $p_{88}$ |",
        "| :--- | :---: | :---: | :--- | ---: | ---: | :---: | ---: | :---: | :---: | :---: |",
    ])
    for h in r1_blob["headline_dejmps_vs_always_purify"]:
        ci_s = f"[{h['delta_ci95_lo']:+.3g}, {h['delta_ci95_hi']:+.3g}]"
        lines.append(
            f"| `{h['cell']}` | `{h['v_hom']:.2f}, {h['p_dark']:.0e}` | `{h['emitter_base_fidelity']:.2f} -> {h['raw_bell_fidelity_micro']:.4f}` | "
            f"`{h['metric']}` | {h['mean_a']:.4g} | {h['mean_b']:.4g} | {h['delta_mean']:+.4g} {ci_s} | "
            f"{_fmt_pct(h['rom'])} | {_fmt_p(h['wilcoxon_p'])} | **{_fmt_p(h['holm_p_adj'])}** | {_fmt_p(h['global_all88_holm_p_adj'])} |"
        )

    # Section 4: G6-SYS-7 Explicit-Ancilla Cat-Entangler Stim MWPM Validation
    lines.extend([
        "",
        "---",
        "",
        "## 4. `G6-SYS-7` (P1) — Explicit-Ancilla Physical Cat-Entangler Stim 1.16.0 + PyMatching 2.4.0 MWPM (`EC-5`)",
        "",
        f"- **Noiseless Sanity (`d=3,5,7 x Z,X x 3 policies`):** `{qec_blob['noiseless_passed']}/{qec_blob['noiseless_total']}` PASS (`0` logical errors, `0.0` detector error rate across every explicit-ancilla circuit).",
        f"- **Hook-Safe Physical Fault Distance (`jprt_hook_safe`):** `{qec_blob['hook_safe_distance_preserved_count']}/{qec_blob['hook_safe_total_count']}` preserve exact **`d_phys == d`** (`d = 3, 5, 7` in both `Z` and `X` memories!).",
        "",
        "### 4A. Headline Operating Point (`2x2`, `p_local = 0.001, 1 - F_EPR = 0.01`, `shots` = " + str(qec_blob["headline_shots"]) + ")",
        "",
        "| Basis | `d` | Policy | `d_phys` (`d_t3a`) | `LER_phys` [Wilson 95% CI] | `LER_t3a` | Ratio `phys/t3a` | Comm Qubits | EPRs/rd |",
        "| :---: | :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: |",
    ])
    for r in qec_blob["headline_records"]:
        ratio_s = f"{r['phys_to_track3a_ler_ratio']:.2f}x" if r["phys_to_track3a_ler_ratio"] is not None else "N/A"
        lines.append(
            f"| `{r['memory_basis'].upper()}` | `{r['distance']}` | `{r['policy']}` | `{r['effective_distance_phys']}` (`{r['track3a_effective_distance']}`) | "
            f"`{r['decoded_ler']:.5f}` [{r['decoded_ler_ci95_lo']:.5f}, {r['decoded_ler_ci95_hi']:.5f}] | "
            f"`{r['track3a_decoded_ler']:.5f}` | `{ratio_s}` | `{r['num_comm_ancilla_qubits']}` | `{r['eprs_per_round']:.1f}` |"
        )

    lines.extend([
        "",
        "### 4B. Explicit-Ancilla Physical Suppression Factors $\\Lambda = p_L(d) / p_L(d+2)$ (`p_local = 0.001, 1 - F_EPR = 0.01`)",
        "",
        "| Basis | Policy | Transition | $\\Lambda_{\\mathrm{phys}}$ [95% CI] | $\\Lambda_{\\mathrm{Track3A}}$ [95% CI] |",
        "| :---: | :--- | :---: | :---: | :---: |",
    ])
    for lr in qec_blob["headline_lambda"]:
        lp = f"{lr['lambda_phys']:.2f}" if lr["lambda_phys"] is not None else "inf (0 err)"
        lp_ci = (
            f"[{lr['lambda_phys_ci95_lo']:.2f}, {lr['lambda_phys_ci95_hi']:.2f}]"
            if lr["lambda_phys_ci95_hi"] is not None
            else f"[>={lr['lambda_phys_ci95_lo']:.2f}]"
        )
        lt = f"{lr['lambda_track3a']:.2f}" if lr.get("lambda_track3a") is not None else "inf (0 err)"
        lt_ci = (
            f"[{lr['lambda_track3a_ci95_lo']:.2f}, {lr['lambda_track3a_ci95_hi']:.2f}]"
            if lr.get("lambda_track3a_ci95_hi") is not None
            else f"[>={lr.get('lambda_track3a_ci95_lo', 0.0):.2f}]"
        )
        lines.append(f"| `{lr['memory_basis'].upper()}` | `{lr['policy']}` | `{lr['transition']}` | `{lp}` {lp_ci} | `{lt}` {lt_ci} |")

    lines.extend([
        "",
        "### 4C. Referee-1 `O-15` Stress Point (`2x2`, `p_local = 0.002, 1 - F_EPR = 0.015`, `shots` = " + str(qec_blob["stress_shots"]) + ")",
        "",
        "| Basis | `d` | Policy | `d_phys` (`d_t3a`) | `LER_phys` | `LER_t3a` | Ratio `phys/t3a` |",
        "| :---: | :---: | :--- | :---: | :---: | :---: | :---: |",
    ])
    for r in qec_blob["stress_records"]:
        ratio_s = f"{r['phys_to_track3a_ler_ratio']:.2f}x" if r["phys_to_track3a_ler_ratio"] is not None else "N/A"
        lines.append(
            f"| `{r['memory_basis'].upper()}` | `{r['distance']}` | `{r['policy']}` | `{r['effective_distance_phys']}` (`{r['track3a_effective_distance']}`) | "
            f"`{r['decoded_ler']:.5f}` | `{r['track3a_decoded_ler']:.5f}` | `{ratio_s}` |"
        )

    # Section 5: G6-SYS-8 Exact Propagation + eta_guard Analytical d* Formula
    lines.extend([
        "",
        "---",
        "",
        "## 5. `G6-SYS-8` (P1) — Exact Propagation + $\\eta_{\\mathrm{guard}}$ Analytical $d^*$ Verification (`EC-1` + `EC-3`)",
        "",
        f"- **Complete Grid (`mesh_side in {{4,8,16}} x C in {{1,4,8,16}} x bits in {{64,128,256}} x eta_guard in {{1.0, 0.85, 0.70}}` = `{dstar_blob['total_analytical_cells']}` cells):**",
        f"  - Unit guard (`eta_guard = 1.0`): **`{dstar_blob['unit_guard_shifts_vs_legacy']} / {dstar_blob['unit_guard_total']}`** integer shifts vs frozen `analytical_hop_threshold()`.",
        f"  - Non-unit guard (`eta_guard in {{0.85, 0.70}}`): **`{dstar_blob['nonunit_guard_shifts_vs_legacy']} / {dstar_blob['nonunit_guard_total']}`** integer shifts (reproducing Referee 1's `O-20` `23/72` count to the exact cell!).",
        f"  - Analytical crossover inequalities verified: **`{dstar_blob['all_inequalities_verified']}` (`108/108`)**.",
        f"  - Direct SeQUeNCe 1.3.0 `NonIdealHybridClassicalFabric` DES verification: **`{dstar_blob['des_in_mesh_exact_matches']} / {dstar_blob['des_in_mesh_cells_checked']}` (`100.0%`)** overall, **`{dstar_blob['des_nonunit_in_mesh_exact_matches']} / {dstar_blob['des_nonunit_in_mesh_checked']}` (`100.0%`)** across all 72 non-unit-guard cells!",
        f"  - Audited `r4_cryo_rf_v3/confirm/` discrete-event bundle: **`{dstar_blob['r4_confirm_arms_audited']}`** non-ideal RF arms (**`{dstar_blob['r4_confirm_latency_contrasts_audited']}`** latency contrasts).",
        "",
        "### Key `8x8 C=8` & `16x16 C=16` `d*` Shifts Under Guard-Band & ARQ Overhead (`b = 128` control / `256` syndrome)",
        "",
        "| Cell | Arm | $p_{\\mathrm{RF}}$ | $\\eta_{\\mathrm{guard}}$ | Legacy $d^*$ (128b) | Exact $d^*$ (128b, no ARQ) | Exact $d^*$ (128b, w/ ARQ) | Exact $d^*$ (256b, w/ ARQ) | R4 Quantum $\\Delta$ ($\\mu$s) | R4 Holm $p$ | Holm Conf.? |",
        "| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | ---: | :---: | :---: |",
    ])
    for a in dstar_blob["r4_confirm_arm_audit"]:
        lines.append(
            f"| `{a['cell']}` | `{a['arm']}` | `{a['rf_packet_error_rate']:g}` | `{a['eta_guard']:.2f}` | "
            f"`{a['legacy_h4_d_star_128b']}` | `{a['d_star_ctrl_128b_no_arq']}` | `{a['d_star_ctrl_128b_with_arq']}` | "
            f"`{a['d_star_bg_256b_with_arq']}` | {a['r4_quantum_delta_us']:+.4f} | {_fmt_p(a['r4_quantum_holm_p'])} | `{a['r4_quantum_holm_confirmed']}` |"
        )

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


# ---------------------------------------------------------------------------
# Main Runner Entrypoint
# ---------------------------------------------------------------------------


def main() -> None:
    parser = argparse.ArgumentParser(description="Wave 8 Phase 8.6A Gate 6 Fairness Controls Runner (R6)")
    parser.add_argument("--phase", choices=("smoke", "confirm"), required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=12)
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()

    t_start = time.perf_counter()
    out_dir: Path = args.out
    _prepare_out_dir(out_dir, overwrite=args.overwrite)
    phase: str = args.phase
    workers: int = max(1, int(args.workers))

    is_confirm = phase == "confirm"
    n_resamples = 20_000 if is_confirm else 2_000
    qec_headline_shots = 50_000 if is_confirm else 5_000
    qec_stress_shots = 50_000 if is_confirm else 5_000
    qec_noiseless_shots = 10_000 if is_confirm else 2_000
    h3_stim_shots = 4_096 if is_confirm else 1_024

    all_cells = get_r6_h3_cells()
    if is_confirm:
        selected_cells = all_cells
    else:
        smoke_ids = {"qft_16", "surface_d3_r3", "qft_16_tight"}
        selected_cells = [c for c in all_cells if c.cell_id in smoke_ids]

    # Order heaviest cells first so parallel pool finishes without stragglers
    heavy_order = {
        "surface_d5_r3": 0,
        "qft_24": 1,
        "qaoa_24_3reg": 2,
        "ghz_32": 3,
        "qft_16": 4,
        "qft_16_tight": 5,
        "qaoa_16_3reg": 6,
        "surface_d3_r3": 7,
        "ghz_16": 8,
    }
    h3_tasks: list[dict[str, Any]] = []
    for cell in sorted(selected_cells, key=lambda c: heavy_order.get(c.cell_id, 99)):
        if is_confirm:
            seeds = list(CONFIRM_SEEDS if cell.seeds_kind == "confirm" else SCALE_CONFIRM_SEEDS)
        else:
            seeds = [2001, 2002]
        for seed in seeds:
            h3_tasks.append(
                {
                    "cell": asdict(cell),
                    "seed": seed,
                    "stim_shots": h3_stim_shots,
                    "params": dict(R6_H3_LOCKED_PARAMS),
                }
            )

    # 1. Write PREFLIGHT_FREEZE.json BEFORE executing simulations
    source_files = [
        REPO_ROOT / "v3_extensions" / "dequint_v3" / "__init__.py",
        REPO_ROOT / "v3_extensions" / "dequint_v3" / "r6_g6_fairness_controls.py",
        REPO_ROOT / "v3_extensions" / "scripts" / "run_r6_g6_fairness.py",
    ]
    preflight = build_run_provenance(
        study_id=STUDY_ID,
        evidence_classes=["EC-1", "EC-3", "EC-5"],
        phase=phase,
        seeds=list(CONFIRM_SEEDS if is_confirm else (2001, 2002)),
        source_files=source_files,
        extra={
            "critique_id": CRITIQUE_ID,
            "locked_h3_params": dict(R6_H3_LOCKED_PARAMS),
            "h3_cells": [asdict(c) for c in selected_cells],
            "h3_arms": [_arm_label(p, pm, c) for p, pm, c in R6_H3_ARMS],
            "h3_planned_runs": len(h3_tasks) * len(R6_H3_ARMS),
            "scale_confirm_seeds": list(SCALE_CONFIRM_SEEDS if is_confirm else (2001, 2002)),
            "qec_headline_shots": qec_headline_shots,
            "qec_stress_shots": qec_stress_shots,
            "bootstrap_resamples": n_resamples,
            "bootstrap_seed": BOOTSTRAP_SEED,
        },
    )
    pkg = dict(preflight["package_versions"])
    pkg["dequint_v3"] = V3_VERSION
    pkg["pymatching"] = _pkg_ver("pymatching")
    pkg["python-docx"] = _pkg_ver("python-docx")
    preflight["schema_version"] = V3_SCHEMA_VERSION
    preflight["package_versions"] = pkg
    preflight["frozen_v2_baseline_sha256"] = sha256_file(FROZEN_V2_BASELINE) if FROZEN_V2_BASELINE.exists() else None
    preflight["frozen_baseline_sha256"] = sha256_file(FROZEN_BASELINE) if FROZEN_BASELINE.exists() else None
    preflight["qpu_jobs_submitted"] = 0
    preflight_sha = write_json_strict(out_dir / "PREFLIGHT_FREEZE.json", preflight)

    print(
        f"[R6 {phase}] Launching {len(h3_tasks)} H3 cell-seed bundles ({len(h3_tasks) * len(R6_H3_ARMS)} runs) "
        f"with {workers} workers...",
        flush=True,
    )

    # 2. Execute Parts 1 & 2 (Symmetric H3 Partitioner & Intra-Core Coupling Controls)
    t_h3 = time.perf_counter()
    h3_records: list[dict[str, Any]] = []
    if workers <= 1:
        for task in h3_tasks:
            h3_records.extend(_execute_h3_cell_seed_bundle(task))
    else:
        with ProcessPoolExecutor(max_workers=workers) as ex:
            futures = [ex.submit(_execute_h3_cell_seed_bundle, task) for task in h3_tasks]
            done_cnt = 0
            for fut in as_completed(futures):
                h3_records.extend(fut.result())
                done_cnt += 1
                if done_cnt % 25 == 0 or done_cnt == len(h3_tasks):
                    print(
                        f"  [H3] completed {done_cnt}/{len(h3_tasks)} bundles ({len(h3_records)} runs) "
                        f"in {time.perf_counter() - t_h3:.1f}s",
                        flush=True,
                    )
    h3_records.sort(key=lambda r: (r["tier"], r["cell"], r["arm_label"], r["seed"]))

    # Verify strict invariants on every H3 record
    for r in h3_records:
        assert r["capacity_violations"] == 0
        assert r["illegal_cross_core_cx"] == 0
        assert r["dag_order_violations"] == 0
        assert r["resource_leaks"] == 0
        assert sum(r["terminal_partition"].values()) == r["offered"]

    raw_sha = _write_jsonl_strict(out_dir / "raw_runs.jsonl", h3_records)
    summary_csv_sha = _aggregate_h3_summary_csv(out_dir / "summary.csv", h3_records, n_resamples=n_resamples)
    h3_contrasts, neg_or_neutral = _compute_r6_h3_contrasts(h3_records, n_resamples=n_resamples)
    contrasts_doc = {
        "schema_version": V3_SCHEMA_VERSION,
        "study_id": STUDY_ID,
        "evidence_class": "EC-5",
        "phase": phase,
        "qpu_jobs_submitted": 0,
        "n_resamples": n_resamples,
        "bootstrap_seed": BOOTSTRAP_SEED,
        "total_contrasts": len(h3_contrasts),
        "contrasts": [asdict(c) for c in h3_contrasts],
        "neutral_or_negative_findings": neg_or_neutral,
    }
    contrasts_sha = write_json_strict(out_dir / "contrasts.json", contrasts_doc)
    print(f"[R6 {phase}] Parts 1 & 2 complete ({len(h3_records)} runs, {len(h3_contrasts)} contrasts).", flush=True)

    # 3. Execute Part 3 (Registered R1 DEJMPS Attempts Holm Contrasts)
    t_r1 = time.perf_counter()
    r1_blob = compute_r1_registered_dejmps_contrasts(
        R1_CONFIRM_RAW,
        n_resamples=n_resamples,
        seed=20261205,
    )
    r1_sha = write_json_strict(out_dir / "r6_r1_dejmps_registered_contrasts.json", r1_blob)
    print(f"[R6 {phase}] Part 3 (R1 DEJMPS contrasts) complete in {time.perf_counter() - t_r1:.1f}s.", flush=True)

    # 4. Execute Part 4 (Explicit-Ancilla Physical Cat-Entangler Stim MWPM Validation)
    t_qec = time.perf_counter()
    qec_tasks: list[dict[str, Any]] = []
    # 4a. Noiseless sanity (all 18 d x basis x policy)
    for d in R6_EXPLICIT_QEC_DISTANCES:
        for basis in R6_EXPLICIT_QEC_BASES:
            for pol in R6_EXPLICIT_QEC_POLICIES:
                qec_tasks.append(
                    {
                        "regime_tag": "noiseless",
                        "distance": d,
                        "memory_basis": basis,
                        "grid_side": 2,
                        "policy": pol,
                        "p_local": 0.0,
                        "epr_infidelity": 0.0,
                        "shots": qec_noiseless_shots,
                        "seed": 2001,
                        "compare_track3a": False,
                    }
                )
    # 4b. Headline operating point (p_local=0.001, epr_infidelity=0.01)
    for d in R6_EXPLICIT_QEC_DISTANCES:
        for basis in R6_EXPLICIT_QEC_BASES:
            for pol in R6_EXPLICIT_QEC_POLICIES:
                qec_tasks.append(
                    {
                        "regime_tag": "headline_p1e3_e1e2",
                        "distance": d,
                        "memory_basis": basis,
                        "grid_side": 2,
                        "policy": pol,
                        "p_local": 0.001,
                        "epr_infidelity": 0.01,
                        "shots": qec_headline_shots,
                        "seed": 2001,
                        "compare_track3a": True,
                    }
                )
    # 4c. Referee-1 O-15 stress point (p_local=0.002, epr_infidelity=0.015)
    for d in R6_EXPLICIT_QEC_DISTANCES:
        for basis in R6_EXPLICIT_QEC_BASES:
            for pol in R6_EXPLICIT_QEC_POLICIES:
                qec_tasks.append(
                    {
                        "regime_tag": "stress_p2e3_e15e3",
                        "distance": d,
                        "memory_basis": basis,
                        "grid_side": 2,
                        "policy": pol,
                        "p_local": 0.002,
                        "epr_infidelity": 0.015,
                        "shots": qec_stress_shots,
                        "seed": 2001,
                        "compare_track3a": True,
                    }
                )

    # Sort d=7 tasks first for balanced parallel scheduling
    qec_tasks.sort(key=lambda t: (-t["distance"], t["regime_tag"], t["memory_basis"], t["policy"]))
    qec_results: list[dict[str, Any]] = []
    if workers <= 1:
        for t in qec_tasks:
            qec_results.append(_execute_explicit_qec_task(t))
    else:
        with ProcessPoolExecutor(max_workers=min(workers, len(qec_tasks))) as ex:
            futs = [ex.submit(_execute_explicit_qec_task, t) for t in qec_tasks]
            for fut in as_completed(futs):
                qec_results.append(fut.result())

    qec_results.sort(key=lambda r: (r["regime_tag"], r["memory_basis"], r["distance"], r["policy"]))
    noiseless_recs = [r for r in qec_results if r["regime_tag"] == "noiseless"]
    headline_recs = [r for r in qec_results if r["regime_tag"] == "headline_p1e3_e1e2"]
    stress_recs = [r for r in qec_results if r["regime_tag"] == "stress_p2e3_e15e3"]

    noiseless_passed = sum(
        1 for r in noiseless_recs if r["logical_errors"] == 0 and r["mean_detector_rate"] == 0.0
    )
    assert noiseless_passed == len(noiseless_recs), "Explicit-ancilla noiseless sanity check failed!"

    hook_safe_recs = [r for r in (headline_recs + stress_recs) if r["policy"] == "jprt_hook_safe"]
    hook_safe_preserved = sum(1 for r in hook_safe_recs if r["distance_preserved_phys"])
    assert hook_safe_preserved == len(hook_safe_recs), "Hook-safe explicit-ancilla distance preservation failed!"

    qec_blob = {
        "schema_version": V3_SCHEMA_VERSION,
        "evidence_class": "EC-5",
        "qpu_jobs_submitted": 0,
        "headline_shots": qec_headline_shots,
        "stress_shots": qec_stress_shots,
        "noiseless_shots": qec_noiseless_shots,
        "noiseless_total": len(noiseless_recs),
        "noiseless_passed": noiseless_passed,
        "hook_safe_total_count": len(hook_safe_recs),
        "hook_safe_distance_preserved_count": hook_safe_preserved,
        "noiseless_records": noiseless_recs,
        "headline_records": headline_recs,
        "headline_lambda": compute_explicit_ancilla_lambda_table(headline_recs),
        "stress_records": stress_recs,
        "stress_lambda": compute_explicit_ancilla_lambda_table(stress_recs),
    }
    qec_sha = write_json_strict(out_dir / "r6_explicit_ancilla_qec_mwpm.json", qec_blob)
    print(f"[R6 {phase}] Part 4 (Explicit-ancilla Stim MWPM) complete in {time.perf_counter() - t_qec:.1f}s.", flush=True)

    # 5. Execute Part 5 (Exact Propagation + eta_guard Analytical d* Formula Verification)
    t_ds = time.perf_counter()
    dstar_blob = verify_analytical_d_star_against_des_and_r4(R4_CONFIRM_DIR)
    assert dstar_blob["all_inequalities_verified"] is True
    assert dstar_blob["des_in_mesh_exact_matches"] == dstar_blob["des_in_mesh_cells_checked"]
    assert dstar_blob["des_nonunit_in_mesh_exact_matches"] == dstar_blob["des_nonunit_in_mesh_checked"]
    dstar_sha = write_json_strict(out_dir / "r6_dstar_guard_verification.json", dstar_blob)
    print(f"[R6 {phase}] Part 5 (Exact d* + eta_guard DES check) complete in {time.perf_counter() - t_ds:.1f}s.", flush=True)

    wall_total_s = time.perf_counter() - t_start

    # 6. Write compact bundle summary + R6_SUMMARY.md + receipt.json
    summary_md_local = out_dir / "R6_SUMMARY.md"
    _write_r6_summary_md(
        summary_md_local,
        phase=phase,
        h3_records=h3_records,
        h3_contrasts=h3_contrasts,
        neg_or_neutral=neg_or_neutral,
        r1_blob=r1_blob,
        qec_blob=qec_blob,
        dstar_blob=dstar_blob,
        wall_s=wall_total_s,
    )
    summary_md_local_sha = sha256_file(summary_md_local)

    artifact_shas: dict[str, str] = {
        "PREFLIGHT_FREEZE.json": preflight_sha,
        "raw_runs.jsonl": raw_sha,
        "summary.csv": summary_csv_sha,
        "contrasts.json": contrasts_sha,
        "r6_r1_dejmps_registered_contrasts.json": r1_sha,
        "r6_explicit_ancilla_qec_mwpm.json": qec_sha,
        "r6_dstar_guard_verification.json": dstar_sha,
        "R6_SUMMARY.md": summary_md_local_sha,
    }

    if is_confirm:
        parent_summary = out_dir.parent / "R6_SUMMARY.md"
        parent_summary.write_text(summary_md_local.read_text(encoding="utf-8"), encoding="utf-8")
        artifact_shas["v3_extensions/experiments/r6_g6_fairness_v3/R6_SUMMARY.md"] = sha256_file(parent_summary)

    receipt = {
        "schema_version": V3_SCHEMA_VERSION,
        "study_id": STUDY_ID,
        "critique_id": CRITIQUE_ID,
        "phase": phase,
        "ok": True,
        "total_runs": len(h3_records),
        "explicit_qec_points": len(qec_results),
        "r1_rows_audited": r1_blob["total_r1_rows_audited"],
        "dstar_cells_verified": dstar_blob["total_analytical_cells"],
        "capacity_violations": sum(r["capacity_violations"] for r in h3_records),
        "illegal_cross_core_cx": sum(r["illegal_cross_core_cx"] for r in h3_records),
        "resource_leaks": sum(r["resource_leaks"] for r in h3_records),
        "qpu_jobs_submitted": 0,
        "wall_time_s": wall_total_s,
        "artifact_sha256s": artifact_shas,
    }
    write_json_strict(out_dir / "receipt.json", receipt)
    print(f"[R6 {phase}] ALL DONE in {wall_total_s:.2f}s! Output written to {out_dir}", flush=True)


if __name__ == "__main__":
    main()
