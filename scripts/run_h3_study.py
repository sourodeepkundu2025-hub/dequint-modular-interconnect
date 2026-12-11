"""H3 Experiment Runner (EXP-DEQ-03): Forced-Cut Capacity-Constrained Multi-Core Compiler & QEC Scheduler.

CLI:
    python -B scripts/run_h3_study.py --phase {smoke,dev,confirm} --out experiments/h3_v2/<phase> --workers 4 [--overwrite]
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import time
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import numpy as np

from dequint_v2 import CONFIRM_SEEDS, DEV_SEEDS, SCALE_CONFIRM_SEEDS
from dequint_v2.h3_multicore_compiler import (
    H3Config,
    VALID_POLICIES,
    build_h3_circuit,
    default_h3_base_config,
    schedule_multicore_circuit,
    verify_telegate_burst_choi,
    verify_telegate_choi,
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

DEV_GRID_W_DAG: tuple[int, ...] = (4, 8, 16)
DEV_GRID_M_STAR: tuple[int, ...] = (2, 3, 4)


@dataclass(frozen=True)
class H3CellSpec:
    cell_id: str
    tier: str  # {"primary", "scale", "stress"}
    family: str
    param: int
    mesh_side: int
    q_core: int
    q_comm: int = 4
    excitation_rate_hz: float = 200_000.0
    memory_t2_s: float = 0.01
    raw_bell_fidelity: float = 0.99
    deadline_s: float = 0.50
    seeds_kind: str = "confirm"  # {"dev", "confirm", "scale_confirm"}


def primary_cells() -> list[H3CellSpec]:
    """Six preregistered forced-cut primary benchmark circuits (DEF-W1-01 capacities)."""
    return [
        H3CellSpec("qft_16", "primary", "qft", 16, mesh_side=2, q_core=6, seeds_kind="confirm"),
        H3CellSpec("qaoa_16_3reg", "primary", "qaoa_3reg", 16, mesh_side=2, q_core=6, seeds_kind="confirm"),
        H3CellSpec("ghz_16", "primary", "ghz", 16, mesh_side=2, q_core=6, seeds_kind="confirm"),
        H3CellSpec("ghz_32", "primary", "ghz", 32, mesh_side=4, q_core=4, seeds_kind="confirm"),
        H3CellSpec("surface_d3_r3", "primary", "surface_code", 3, mesh_side=2, q_core=6, seeds_kind="confirm"),
        H3CellSpec("surface_d5_r3", "primary", "surface_code", 5, mesh_side=4, q_core=5, seeds_kind="confirm"),
    ]


def scale_and_stress_cells() -> list[H3CellSpec]:
    """Scaling confirmation (24q on 4x4) + DEF-W1-01 tight-packing stress slice (q_core=4, 0 vacant slots)."""
    return [
        H3CellSpec("qft_24", "scale", "qft", 24, mesh_side=4, q_core=4, seeds_kind="scale_confirm"),
        H3CellSpec("qaoa_24_3reg", "scale", "qaoa_3reg", 24, mesh_side=4, q_core=4, seeds_kind="scale_confirm"),
        H3CellSpec("qft_16_tight", "stress", "qft", 16, mesh_side=2, q_core=4, seeds_kind="scale_confirm"),
    ]


def _prepare_out_dir(out_dir: Path, overwrite: bool) -> None:
    if out_dir.exists() and any(out_dir.iterdir()):
        if not overwrite:
            raise FileExistsError(
                f"Output directory {out_dir} is non-empty; pass --overwrite to replace."
            )
    out_dir.mkdir(parents=True, exist_ok=True)


def _write_jsonl_strict(path: Path, records: list[dict[str, Any]]) -> str:
    lines: list[str] = []
    for rec in records:
        lines.append(json.dumps(rec, sort_keys=True, allow_nan=False))
    payload = ("\n".join(lines) + "\n").encode("utf-8")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload)
    return sha256_bytes(payload)


def _run_ec2_choi_suite(out_dir: Path) -> tuple[dict[str, Any], str]:
    """Execute independent EC-2 Choi verifications (nominal + drop-Z mutation checks)."""
    checks = {
        "telegate_cnot_nominal": verify_telegate_choi(mutate_drop_z=False),
        "telegate_cnot_mutate_drop_z": verify_telegate_choi(mutate_drop_z=True),
        "telegate_burst_k2_ctrl_nominal": verify_telegate_burst_choi(2, mutate_drop_z=False, mode="ctrl"),
        "telegate_burst_k2_ctrl_mutate_drop_z": verify_telegate_burst_choi(2, mutate_drop_z=True, mode="ctrl"),
        "telegate_burst_k2_tgt_nominal": verify_telegate_burst_choi(2, mutate_drop_z=False, mode="tgt"),
        "telegate_burst_k2_tgt_mutate_drop_z": verify_telegate_burst_choi(2, mutate_drop_z=True, mode="tgt"),
    }
    nominal_ok = (
        checks["telegate_cnot_nominal"]["passed"]
        and checks["telegate_burst_k2_ctrl_nominal"]["passed"]
        and checks["telegate_burst_k2_tgt_nominal"]["passed"]
    )
    mutation_caught = (
        (not checks["telegate_cnot_mutate_drop_z"]["passed"])
        and checks["telegate_cnot_mutate_drop_z"]["max_choi_error"] > 0.1
        and (not checks["telegate_burst_k2_ctrl_mutate_drop_z"]["passed"])
        and checks["telegate_burst_k2_ctrl_mutate_drop_z"]["max_choi_error"] > 0.1
        and (not checks["telegate_burst_k2_tgt_mutate_drop_z"]["passed"])
        and checks["telegate_burst_k2_tgt_mutate_drop_z"]["process_infidelity"] > 0.1
    )
    payload = {
        "schema_version": "2.0",
        "study_id": "EXP-DEQ-03",
        "evidence_class": "EC-2",
        "all_nominal_passed": bool(nominal_ok),
        "all_mutations_detected": bool(mutation_caught),
        "checks": checks,
    }
    if not (nominal_ok and mutation_caught):
        raise RuntimeError("EC-2 Choi verification suite failed!")
    sha = write_json_strict(out_dir / "ec2_choi_checks.json", payload)
    return payload, sha


def _execute_single_run(task: dict[str, Any]) -> dict[str, Any]:
    cell = H3CellSpec(**task["cell"])
    arm = str(task["arm"])
    arm_label = str(task.get("arm_label", arm))
    seed = int(task["seed"])
    params = task["params"]
    run_id = str(task["run_id"])
    stim_shots = int(task.get("stim_shots", 4_096))

    t0 = time.perf_counter()
    circuit_spec = build_h3_circuit(cell.family, cell.param, seed=seed)
    base = default_h3_base_config(
        mesh_side=cell.mesh_side,
        q_comm=cell.q_comm,
        excitation_rate_hz=cell.excitation_rate_hz,
        memory_t2_s=cell.memory_t2_s,
        raw_bell_fidelity=cell.raw_bell_fidelity,
    )
    cfg = H3Config(
        base=base,
        policy=arm,
        mesh_side=cell.mesh_side,
        q_core=cell.q_core,
        q_comm=cell.q_comm,
        lookahead_window=int(params["lookahead_window"]),
        min_amortized_local_gates=int(params["min_amortized_local_gates"]),
        max_burst_size=int(params.get("max_burst_size", 4)),
        deadline_s=cell.deadline_s,
    )
    result = schedule_multicore_circuit(cfg, circuit_spec, seed=seed, stim_shots=stim_shots)
    s = result["summary"]
    wall_s = time.perf_counter() - t0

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

    return {
        "run_id": run_id,
        "evidence_class": s["evidence_class"],
        "cell": cell.cell_id,
        "tier": cell.tier,
        "arm": arm,
        "arm_label": arm_label,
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
        "is_recreated_baseline": s["is_recreated_baseline"],
        "recreated_baseline_label": s["recreated_baseline_label"],
        "intra_core_coupling": s["intra_core_coupling"],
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


def _run_tasks(tasks: list[dict[str, Any]], workers: int) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    if workers <= 1:
        for task in tasks:
            results.append(_execute_single_run(task))
    else:
        with ProcessPoolExecutor(max_workers=workers) as ex:
            futures = [ex.submit(_execute_single_run, task) for task in tasks]
            for fut in as_completed(futures):
                results.append(fut.result())
    results.sort(key=lambda r: (r["tier"], r["cell"], r["arm_label"], r["seed"]))
    return results


def _fmt_csv_val(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, float):
        if not math.isfinite(v):
            raise ValueError(f"Non-finite float in summary CSV: {v!r}")
        return f"{v:.8g}"
    return str(v)


def _aggregate_summary_csv(path: Path, records: list[dict[str, Any]], *, n_resamples: int) -> str:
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
        "surface_code_detector_error_rate",
        "surface_code_round_duration_s",
        "end_to_end_state_fidelity",
    ]

    fieldnames = [
        "evidence_class",
        "tier",
        "cell",
        "arm_label",
        "arm",
        "is_recreated_baseline",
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
            "is_recreated_baseline": str(recs[0]["is_recreated_baseline"]),
            "n_clusters": str(len(recs)),
            "completed_runs": str(sum(1 for r in recs if r["circuit_completed"])),
            "max_core_occupancy_max": str(max(r["max_core_occupancy"] for r in recs)),
            "capacity_violations_sum": str(sum(r["capacity_violations"] for r in recs)),
            "illegal_cross_core_cx_sum": str(sum(r["illegal_cross_core_cx"] for r in recs)),
            "resource_leaks_sum": str(sum(r["resource_leaks"] for r in recs)),
        }
        for idx, m in enumerate(metrics):
            vals = [r[m] for r in recs]
            cs = clustered_bootstrap_ci(vals, n_resamples=n_resamples, seed=20261202 + idx)
            row[f"{m}_mean"] = _fmt_csv_val(cs.mean)
            row[f"{m}_median"] = _fmt_csv_val(cs.median)
            row[f"{m}_iqr_lo"] = _fmt_csv_val(cs.iqr_lo)
            row[f"{m}_iqr_hi"] = _fmt_csv_val(cs.iqr_hi)
            row[f"{m}_ci95_lo"] = _fmt_csv_val(cs.ci95_lo)
            row[f"{m}_ci95_hi"] = _fmt_csv_val(cs.ci95_hi)
        rows_out.append(row)

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows_out)
    return sha256_file(path)


def _compute_h3_contrasts(
    records: list[dict[str, Any]],
    *,
    ec2_suite: dict[str, Any],
    n_resamples: int,
) -> tuple[list[PairedContrastResult], dict[str, Any], list[dict[str, Any]]]:
    by_cell_arm: dict[tuple[str, str], dict[int, dict[str, Any]]] = defaultdict(dict)
    tiers: dict[str, str] = {}
    for r in records:
        by_cell_arm[(r["cell"], r["arm_label"])][r["seed"]] = r
        tiers[r["cell"]] = r["tier"]

    cells_present = sorted({r["cell"] for r in records})
    arms_present = sorted({r["arm_label"] for r in records})

    raw_contrasts: list[PairedContrastResult] = []
    controls_for_jprt = [
        "static_hh_cap",
        "queue_rendezvous_cap",
        "telegate_only_static",
        "intercore_sabre_cut",
        "time_slice_repartition",
        "jprt_no_burst",
        "jprt_no_rendezvous",
        "jprt_naive_part",
    ]

    for cell in cells_present:
        if "jprt_full" not in arms_present or (cell, "jprt_full") not in by_cell_arm:
            continue
        jprt_map = by_cell_arm[(cell, "jprt_full")]
        tier = tiers[cell]
        sample_rec = next(iter(jprt_map.values()))
        is_sc = sample_rec["circuit_family"] == "surface_code"
        is_ghz = sample_rec["circuit_family"] == "ghz"

        for ctrl in controls_for_jprt:
            if (cell, ctrl) not in by_cell_arm:
                continue
            ctrl_map = by_cell_arm[(cell, ctrl)]
            fam_prefix = f"H3_{tier}"

            # 1. Total EPR pairs (lower is better: negative delta / negative RoM = reduction)
            raw_contrasts.append(
                paired_contrast(
                    {s: float(r["total_epr_pairs"]) for s, r in jprt_map.items()},
                    {s: float(r["total_epr_pairs"]) for s, r in ctrl_map.items()},
                    contrast_id=f"{cell}__epr__jprt_full_vs_{ctrl}",
                    family=f"{fam_prefix}_epr",
                    metric="total_epr_pairs",
                    arm_a="jprt_full",
                    arm_b=ctrl,
                    evidence_class="EC-5",
                    n_resamples=n_resamples,
                )
            )
            # 2. Makespan (lower is better)
            raw_contrasts.append(
                paired_contrast(
                    {s: float(r["makespan_s"]) for s, r in jprt_map.items()},
                    {s: float(r["makespan_s"]) for s, r in ctrl_map.items()},
                    contrast_id=f"{cell}__makespan__jprt_full_vs_{ctrl}",
                    family=f"{fam_prefix}_makespan",
                    metric="makespan_s",
                    arm_a="jprt_full",
                    arm_b=ctrl,
                    evidence_class="EC-5",
                    n_resamples=n_resamples,
                )
            )
            # 3. Surface-code logical error rate & round duration (lower is better)
            if is_sc:
                raw_contrasts.append(
                    paired_contrast(
                        {s: r["surface_code_logical_error_rate"] for s, r in jprt_map.items()},
                        {s: r["surface_code_logical_error_rate"] for s, r in ctrl_map.items()},
                        contrast_id=f"{cell}__sc_ler__jprt_full_vs_{ctrl}",
                        family=f"{fam_prefix}_qec",
                        metric="surface_code_logical_error_rate",
                        arm_a="jprt_full",
                        arm_b=ctrl,
                        evidence_class="EC-5",
                        n_resamples=n_resamples,
                    )
                )
                raw_contrasts.append(
                    paired_contrast(
                        {s: r["surface_code_round_duration_s"] for s, r in jprt_map.items()},
                        {s: r["surface_code_round_duration_s"] for s, r in ctrl_map.items()},
                        contrast_id=f"{cell}__sc_round_s__jprt_full_vs_{ctrl}",
                        family=f"{fam_prefix}_qec",
                        metric="surface_code_round_duration_s",
                        arm_a="jprt_full",
                        arm_b=ctrl,
                        evidence_class="EC-5",
                        n_resamples=n_resamples,
                    )
                )
            # 4. GHZ exact Clifford stabilizer fidelity (higher is better)
            if is_ghz:
                raw_contrasts.append(
                    paired_contrast(
                        {s: r["clifford_stabilizer_fidelity"] for s, r in jprt_map.items()},
                        {s: r["clifford_stabilizer_fidelity"] for s, r in ctrl_map.items()},
                        contrast_id=f"{cell}__ghz_fid__jprt_full_vs_{ctrl}",
                        family=f"{fam_prefix}_clifford",
                        metric="clifford_stabilizer_fidelity",
                        arm_a="jprt_full",
                        arm_b=ctrl,
                        evidence_class="EC-5",
                        n_resamples=n_resamples,
                    )
                )

    adjusted = apply_holm_bonferroni(raw_contrasts)
    by_id = {c.contrast_id: c for c in adjusted}

    # Log EVERY neutral, null, or adverse contrast honestly (never drop unfavorable runs!)
    neg_findings: list[dict[str, Any]] = []
    for c in adjusted:
        if c.delta_mean is None:
            continue
        higher_is_better = c.metric in {"clifford_stabilizer_fidelity", "end_to_end_state_fidelity"}
        if higher_is_better:
            favorable = (c.delta_ci95_lo is not None and c.delta_ci95_lo > 0.0 and (c.holm_p_adj or 1.0) < 0.05)
            adverse = (c.delta_ci95_hi is not None and c.delta_ci95_hi < 0.0)
        else:
            favorable = (c.delta_ci95_hi is not None and c.delta_ci95_hi < 0.0 and (c.holm_p_adj or 1.0) < 0.05)
            adverse = (c.delta_ci95_lo is not None and c.delta_ci95_lo > 0.0)
        if not favorable:
            neg_findings.append(
                {
                    "contrast_id": c.contrast_id,
                    "metric": c.metric,
                    "arm_a": c.arm_a,
                    "arm_b": c.arm_b,
                    "classification": "adverse" if adverse else "null_or_neutral",
                    "delta_mean": c.delta_mean,
                    "delta_ci95_lo": c.delta_ci95_lo,
                    "delta_ci95_hi": c.delta_ci95_hi,
                    "rom": c.rom,
                    "wilcoxon_p": c.wilcoxon_p,
                    "holm_p_adj": c.holm_p_adj,
                }
            )

    # Hard invariants (KILL-DEQ-03 hard gate)
    hard_cap_ok = all(r["capacity_violations"] == 0 and r["max_core_occupancy"] <= r["q_core"] for r in records)
    hard_cx_ok = all(r["illegal_cross_core_cx"] == 0 for r in records)
    hard_dag_ok = all(r["dag_order_violations"] == 0 and r["source_gate_coverage"] == 1.0 for r in records if r["circuit_completed"])
    hard_noncliff_ok = all(
        r["end_to_end_state_fidelity"] is None and r["clifford_stabilizer_fidelity"] is None
        for r in records
        if not r["is_clifford"]
    )
    hard_choi_ok = bool(ec2_suite.get("all_nominal_passed", False) and ec2_suite.get("all_mutations_detected", False))
    hard_leaks_ok = all(r["resource_leaks"] == 0 for r in records)
    hard_all_ok = hard_cap_ok and hard_cx_ok and hard_dag_ok and hard_noncliff_ok and hard_choi_ok and hard_leaks_ok

    # Substantive KILL-DEQ-03 check across primary circuits:
    # >= 20% EPR reduction vs static_hh_cap & queue_rendezvous_cap AND >= 10% vs telegate_only_static & intercore_sabre_cut
    # (CI strictly < 0 and Holm p < 0.05) across >= 4 of 6 primary circuits (including surface_d3_r3 & surface_d5_r3).
    primary_names = [c.cell_id for c in primary_cells() if c.cell_id in cells_present]
    per_circuit_kill: dict[str, dict[str, Any]] = {}
    passing_circuits = 0
    no_rdv_beats_everywhere = True

    def _beats_epr(cid: str, min_reduction_frac: float) -> tuple[bool, float | None, float | None]:
        c = by_id.get(cid)
        if c is None or c.rom is None or c.delta_ci95_hi is None or c.holm_p_adj is None:
            return False, None, None
        # Reduction fraction = -rom (since negative rom means A < B)
        red = -c.rom
        ok = (red >= min_reduction_frac) and (c.delta_ci95_hi < 0.0) and (c.holm_p_adj < 0.05)
        return ok, red, c.holm_p_adj

    for cname in primary_names:
        b_hh, r_hh, p_hh = _beats_epr(f"{cname}__epr__jprt_full_vs_static_hh_cap", 0.20)
        b_qr, r_qr, p_qr = _beats_epr(f"{cname}__epr__jprt_full_vs_queue_rendezvous_cap", 0.20)
        b_tg, r_tg, p_tg = _beats_epr(f"{cname}__epr__jprt_full_vs_telegate_only_static", 0.10)
        b_sb, r_sb, p_sb = _beats_epr(f"{cname}__epr__jprt_full_vs_intercore_sabre_cut", 0.10)
        # Check if jprt_full beats jprt_no_rendezvous strictly on this circuit
        c_nordv = by_id.get(f"{cname}__epr__jprt_full_vs_jprt_no_rendezvous")
        if c_nordv is not None and c_nordv.delta_ci95_hi is not None and c_nordv.delta_ci95_hi < 0.0 and (c_nordv.holm_p_adj or 1.0) < 0.05:
            no_rdv_beats_everywhere = False
        all_four = b_hh and b_qr and b_tg and b_sb
        if all_four:
            passing_circuits += 1
        per_circuit_kill[cname] = {
            "passed_all_four": all_four,
            "vs_static_hh_cap": {"ok": b_hh, "epr_reduction": r_hh, "holm_p": p_hh},
            "vs_queue_rendezvous_cap": {"ok": b_qr, "epr_reduction": r_qr, "holm_p": p_qr},
            "vs_telegate_only_static": {"ok": b_tg, "epr_reduction": r_tg, "holm_p": p_tg},
            "vs_intercore_sabre_cut": {"ok": b_sb, "epr_reduction": r_sb, "holm_p": p_sb},
        }

    sc_d3_ok = per_circuit_kill.get("surface_d3_r3", {}).get("passed_all_four", False)
    sc_d5_ok = per_circuit_kill.get("surface_d5_r3", {}).get("passed_all_four", False)
    substantive_ok = (passing_circuits >= 4) and sc_d3_ok and sc_d5_ok

    kill_criteria = {
        "id": "KILL-DEQ-03",
        "passed": bool(hard_all_ok and substantive_ok),
        "hard_invariants_passed": bool(hard_all_ok),
        "substantive_criteria_passed": bool(substantive_ok),
        "passing_primary_circuits": int(passing_circuits),
        "required_primary_circuits": 4,
        "surface_d3_r3_passed": bool(sc_d3_ok),
        "surface_d5_r3_passed": bool(sc_d5_ok),
        "jprt_no_rendezvous_ties_or_beats_everywhere": bool(no_rdv_beats_everywhere),
        "hard_checks": {
            "zero_capacity_violations": hard_cap_ok,
            "zero_illegal_cross_core_cx": hard_cx_ok,
            "complete_dag_coverage_and_order": hard_dag_ok,
            "non_clifford_null_fidelity": hard_noncliff_ok,
            "ec2_choi_nominal_and_mutation": hard_choi_ok,
            "zero_resource_leaks": hard_leaks_ok,
        },
        "per_primary_circuit": per_circuit_kill,
    }
    return adjusted, kill_criteria, neg_findings


def _write_h3_summary_md(
    path: Path,
    *,
    locked_params: dict[str, Any],
    ec2_suite: dict[str, Any],
    records: list[dict[str, Any]],
    contrasts: list[PairedContrastResult],
    kill_criteria: dict[str, Any],
    neg_findings: list[dict[str, Any]],
) -> None:
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    tiers: dict[str, str] = {}
    for r in records:
        grouped[(r["cell"], r["arm_label"])].append(r)
        tiers[r["cell"]] = r["tier"]

    lines: list[str] = [
        "# H3 Confirmatory Summary (`EXP-DEQ-03` — Forced-Cut Capacity-Constrained Multi-Core Compiler & QEC Scheduler)",
        "",
        "- **Evidence Classes:** `EC-2` (exact Qiskit 2.2.3 Choi verification of Cat-entangler telegate & burst primitives) + `EC-5` (SeQUeNCe 1.3.0 capacity-constrained multi-core replay + exact Stim 1.16.0 Clifford/surface-code Pauli-frame simulation). *Evidence classes are reported separately and never pooled.*",
        f"- **Locked Dev Parameters (`DEV_SEEDS = 1001..1010`):** `lookahead_window = {locked_params['lookahead_window']}`, `min_amortized_local_gates = {locked_params['min_amortized_local_gates']}`, `max_burst_size = {locked_params['max_burst_size']}`.",
        f"- **Total Confirmatory Runs:** `{len(records)}` | **Resource Leaks:** `{sum(r['resource_leaks'] for r in records)}` | **Capacity Violations:** `{sum(r['capacity_violations'] for r in records)}` | **Illegal Cross-Core CX:** `{sum(r['illegal_cross_core_cx'] for r in records)}`.",
        f"- **`KILL-DEQ-03` Overall Verdict:** `{'PASS' if kill_criteria['passed'] else 'FAIL / PARTIAL (see per-circuit breakdown & neg_findings)'}` (hard invariants=`{kill_criteria['hard_invariants_passed']}`, primary circuits meeting all 4 thresholds=`{kill_criteria['passing_primary_circuits']}/6`, `surface_d3_r3={kill_criteria['surface_d3_r3_passed']}`, `surface_d5_r3={kill_criteria['surface_d5_r3_passed']}`, `jprt_no_rendezvous_ties_or_beats_everywhere={kill_criteria['jprt_no_rendezvous_ties_or_beats_everywhere']}`).",
        "",
        "## 1. Exact Quantum Primitive Choi Verification (`EC-2`)",
        "",
        "| Primitive Check | Mutate Drop-Z | Passed | Max Choi Error | Process Fidelity | Trace |",
        "| :--- | :---: | :---: | ---: | ---: | ---: |",
    ]
    for name, c in ec2_suite["checks"].items():
        lines.append(
            f"| `{name}` | `{c['mutate_drop_z']}` | `{c['passed']}` | `{c['max_choi_error']:.3e}` | `{c['process_fidelity']:.12f}` | `{c['trace']:.12f}` |"
        )

    lines.extend([
        "",
        "## 2. Per-Circuit Capacity-Constrained Multi-Core Metrics (`EC-5`)",
        "",
        "Non-Clifford circuits (`qft_*`, `qaoa_*`) strictly retain `end_to_end_state_fidelity = None` (never fabricated from per-gate averages). Recreated baselines (`telegate_only_static`, `time_slice_repartition`) are explicitly labeled.",
        "",
        "| Tier | Circuit | Policy | Recreated | n | EPR Pairs | Makespan (ms) | Bursts | TD Moves (Evict) | Intra-Core SWAPs | Max Occ | Stim Fid / QEC LER | SC Round (ms, %T2) |",
        "| :--- | :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: | :--- | :--- |",
    ])

    ordered_cells = sorted({r["cell"] for r in records}, key=lambda c: ({"primary": 0, "scale": 1, "stress": 2}.get(tiers[c], 9), c))
    for cell in ordered_cells:
        for arm in VALID_POLICIES:
            recs = grouped.get((cell, arm))
            if not recs:
                continue
            n = len(recs)
            epr = float(np.mean([r["total_epr_pairs"] for r in recs]))
            ms = float(np.mean([r["makespan_s"] * 1e3 for r in recs]))
            bursts = float(np.mean([r["telegate_bursts"] for r in recs]))
            td = float(np.mean([r["teledata_moves"] for r in recs]))
            ev = float(np.mean([r["eviction_swaps"] for r in recs]))
            sw = float(np.mean([r["intra_core_swaps"] for r in recs]))
            max_occ = max(r["max_core_occupancy"] for r in recs)
            q_core = recs[0]["q_core"]
            rec_tag = recs[0]["recreated_baseline_label"] or "-"

            if recs[0]["circuit_family"] == "surface_code":
                ler = float(np.mean([r["surface_code_logical_error_rate"] for r in recs if r["surface_code_logical_error_rate"] is not None]))
                der = float(np.mean([r["surface_code_detector_error_rate"] for r in recs if r["surface_code_detector_error_rate"] is not None]))
                fid_str = f"LER={ler:.4f}, DER={der:.4f}"
                rnd_ms = float(np.mean([r["surface_code_round_duration_s"] * 1e3 for r in recs if r["surface_code_round_duration_s"] is not None]))
                t2_pct = float(np.mean([r["surface_code_round_t2_ratio"] * 100.0 for r in recs if r["surface_code_round_t2_ratio"] is not None]))
                rnd_str = f"{rnd_ms:.3f} ms ({t2_pct:.1f}%)"
            elif recs[0]["circuit_family"] == "ghz":
                cfid = float(np.mean([r["clifford_stabilizer_fidelity"] for r in recs if r["clifford_stabilizer_fidelity"] is not None]))
                fid_str = f"GHZ F={cfid:.4f}"
                rnd_str = "-"
            else:
                fid_str = "None (non-Clifford)"
                rnd_str = "-"

            lines.append(
                f"| {tiers[cell]} | `{cell}` | `{arm}` | `{rec_tag}` | {n} | {epr:.1f} | {ms:.3f} | {bursts:.1f} | {td:.1f} ({ev:.1f}) | {sw:.1f} | {max_occ}/{q_core} | {fid_str} | {rnd_str} |"
            )

    lines.extend([
        "",
        "## 3. Paired Contrasts (`jprt_full` vs Matched Controls & Ablations — 20,000-Resample Clustered Bootstrap, Exact Wilcoxon, Holm-Bonferroni)",
        "",
        "| Contrast ID | Family | n | Mean A | Mean B | Delta (A-B) | 95% CI | RoM | Wilcoxon p | Holm p_adj | W/T/L |",
        "| :--- | :--- | ---: | ---: | ---: | ---: | :--- | ---: | ---: | ---: | :--- |",
    ])
    for c in contrasts:
        if c.delta_mean is None:
            continue
        ci_str = f"[{c.delta_ci95_lo:+.4g}, {c.delta_ci95_hi:+.4g}]"
        rom_str = f"{c.rom:+.3f}" if c.rom is not None else "None"
        hp_str = f"{c.holm_p_adj:.4g}" if c.holm_p_adj is not None else "None"
        lines.append(
            f"| `{c.contrast_id}` | `{c.family}` | {c.n_clusters} | {c.mean_a:.4g} | {c.mean_b:.4g} | {c.delta_mean:+.4g} | {ci_str} | {rom_str} | {c.wilcoxon_p:.4g} | {hp_str} | {c.wins_a}/{c.ties}/{c.losses_a} |"
        )

    lines.extend([
        "",
        f"## 4. Honest Accounting of Null, Neutral, and Adverse Contrasts ({len(neg_findings)} logged)",
        "",
        "Every contrast where `jprt_full` did not achieve a statistically significant favorable separation (or lost to a simpler ablation/baseline) is preserved in `contrasts.json` (`neg_findings`):",
        "",
    ])
    if neg_findings:
        for nf in neg_findings[:30]:
            rom_s = f"{nf['rom']:+.3f}" if nf["rom"] is not None else "None"
            lines.append(
                f"- `{nf['contrast_id']}` (`{nf['classification']}`): delta=`{nf['delta_mean']:+.4g}`, RoM=`{rom_s}`, Holm p=`{nf['holm_p_adj']:.4g}`"
            )
        if len(neg_findings) > 30:
            lines.append(f"- ... and `{len(neg_findings) - 30}` additional null/neutral/adverse entries preserved in `contrasts.json`.")
    else:
        lines.append("- None.")

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run DEQUINT v2 H3 Multi-Core Compiler & QEC Study (EXP-DEQ-03).")
    parser.add_argument("--phase", choices=["smoke", "dev", "confirm"], required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--dev-params", type=Path, default=None)
    args = parser.parse_args()

    started = time.perf_counter()
    _prepare_out_dir(args.out, args.overwrite)

    foundry_root = Path(__file__).resolve().parents[1]
    source_files = [
        foundry_root / "src" / "dequint_v2" / "__init__.py",
        foundry_root / "src" / "dequint_v2" / "stats.py",
        foundry_root / "src" / "dequint_v2" / "h3_multicore_compiler.py",
        foundry_root / "scripts" / "run_h3_study.py",
    ]
    default_params = {"lookahead_window": 8, "min_amortized_local_gates": 2, "max_burst_size": 4}

    if args.phase == "smoke":
        smoke_seeds = DEV_SEEDS[:2]
        cells = [
            H3CellSpec("surface_d3_r3", "primary", "surface_code", 3, mesh_side=2, q_core=6, seeds_kind="dev"),
            H3CellSpec("qft_16", "primary", "qft", 16, mesh_side=2, q_core=6, seeds_kind="dev"),
        ]
        smoke_arms = ("static_hh_cap", "telegate_only_static", "jprt_full")
        preflight = build_run_provenance(
            study_id="EXP-DEQ-03",
            evidence_classes=["EC-2", "EC-3", "EC-5"],
            phase="smoke",
            seeds=smoke_seeds,
            source_files=source_files,
            extra={"params": default_params, "arms": list(smoke_arms)},
        )
        preflight_sha = write_json_strict(args.out / "PREFLIGHT_FREEZE.json", preflight)
        ec2_suite, ec2_sha = _run_ec2_choi_suite(args.out)

        tasks = [
            {
                "cell": asdict(c),
                "arm": arm,
                "arm_label": arm,
                "seed": seed,
                "params": default_params,
                "run_id": f"h3_smoke_{c.cell_id}_{arm}_s{seed}",
                "stim_shots": 2_048,
            }
            for c in cells
            for arm in smoke_arms
            for seed in smoke_seeds
        ]
        records = _run_tasks(tasks, args.workers)
        raw_sha = _write_jsonl_strict(args.out / "raw_runs.jsonl", records)
        csv_sha = _aggregate_summary_csv(args.out / "summary.csv", records, n_resamples=2_000)
        contrasts, kill_criteria, neg_findings = _compute_h3_contrasts(records, ec2_suite=ec2_suite, n_resamples=2_000)
        contrasts_sha = write_json_strict(
            args.out / "contrasts.json",
            {
                "schema_version": "2.0",
                "study_id": "EXP-DEQ-03",
                "evidence_class": "EC-5",
                "contrasts": [asdict(c) for c in contrasts],
                "kill_criteria": kill_criteria,
                "neg_findings": neg_findings,
            },
        )
        receipt = {
            "ok": True,
            "phase": "smoke",
            "total_runs": len(records),
            "resource_leaks": sum(r["resource_leaks"] for r in records),
            "capacity_violations": sum(r["capacity_violations"] for r in records),
            "illegal_cross_core_cx": sum(r["illegal_cross_core_cx"] for r in records),
            "wall_time_s": time.perf_counter() - started,
            "qpu_jobs_submitted": 0,
            "artifact_sha256s": {
                "PREFLIGHT_FREEZE.json": preflight_sha,
                "ec2_choi_checks.json": ec2_sha,
                "raw_runs.jsonl": raw_sha,
                "summary.csv": csv_sha,
                "contrasts.json": contrasts_sha,
            },
        }
        write_json_strict(args.out / "receipt.json", receipt)
        print(f"H3 smoke complete: {len(records)} runs in {receipt['wall_time_s']:.1f}s")
        return

    if args.phase == "dev":
        dev_cells = [
            H3CellSpec("qft_16", "primary", "qft", 16, mesh_side=2, q_core=6, seeds_kind="dev"),
            H3CellSpec("qaoa_16_3reg", "primary", "qaoa_3reg", 16, mesh_side=2, q_core=6, seeds_kind="dev"),
            H3CellSpec("surface_d3_r3", "primary", "surface_code", 3, mesh_side=2, q_core=6, seeds_kind="dev"),
        ]
        preflight = build_run_provenance(
            study_id="EXP-DEQ-03",
            evidence_classes=["EC-2", "EC-3", "EC-5"],
            phase="dev",
            seeds=DEV_SEEDS,
            source_files=source_files,
            extra={
                "dev_grid": {
                    "lookahead_window": list(DEV_GRID_W_DAG),
                    "min_amortized_local_gates": list(DEV_GRID_M_STAR),
                }
            },
        )
        preflight_sha = write_json_strict(args.out / "PREFLIGHT_FREEZE.json", preflight)
        ec2_suite, ec2_sha = _run_ec2_choi_suite(args.out)

        tasks: list[dict[str, Any]] = []
        for c in dev_cells:
            for base_arm in ("static_hh_cap", "queue_rendezvous_cap", "telegate_only_static", "jprt_no_rendezvous"):
                for seed in DEV_SEEDS:
                    tasks.append(
                        {
                            "cell": asdict(c),
                            "arm": base_arm,
                            "arm_label": base_arm,
                            "seed": seed,
                            "params": default_params,
                            "run_id": f"h3_dev_{c.cell_id}_{base_arm}_s{seed}",
                            "stim_shots": 2_048,
                        }
                    )
            for w_dag in DEV_GRID_W_DAG:
                for m_star in DEV_GRID_M_STAR:
                    p = {"lookahead_window": w_dag, "min_amortized_local_gates": m_star, "max_burst_size": 4}
                    label = f"jprt_W{w_dag}_m{m_star}"
                    for seed in DEV_SEEDS:
                        tasks.append(
                            {
                                "cell": asdict(c),
                                "arm": "jprt_full",
                                "arm_label": label,
                                "seed": seed,
                                "params": p,
                                "run_id": f"h3_dev_{c.cell_id}_{label}_s{seed}",
                                "stim_shots": 2_048,
                            }
                        )

        records = _run_tasks(tasks, args.workers)
        raw_sha = _write_jsonl_strict(args.out / "raw_runs.jsonl", records)
        csv_sha = _aggregate_summary_csv(args.out / "summary.csv", records, n_resamples=5_000)

        by_label_cell: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
        for r in records:
            by_label_cell[(r["arm_label"], r["cell"])].append(r)

        # Reference normalization: mean EPR of telegate_only_static per dev cell
        ref_epr = {
            c.cell_id: float(np.mean([r["total_epr_pairs"] for r in by_label_cell[("telegate_only_static", c.cell_id)]]))
            for c in dev_cells
        }
        grid_scores: list[dict[str, Any]] = []
        for w_dag in DEV_GRID_W_DAG:
            for m_star in DEV_GRID_M_STAR:
                label = f"jprt_W{w_dag}_m{m_star}"
                norm_eprs = []
                mean_ms_list = []
                per_cell_epr = {}
                for c in dev_cells:
                    recs = by_label_cell[(label, c.cell_id)]
                    mepr = float(np.mean([r["total_epr_pairs"] for r in recs]))
                    mms = float(np.mean([r["makespan_s"] for r in recs]))
                    per_cell_epr[c.cell_id] = mepr
                    norm_eprs.append(mepr / max(1.0, ref_epr[c.cell_id]))
                    mean_ms_list.append(mms)
                grid_scores.append(
                    {
                        "arm_label": label,
                        "lookahead_window": w_dag,
                        "min_amortized_local_gates": m_star,
                        "max_burst_size": 4,
                        "mean_normalized_epr": float(np.mean(norm_eprs)),
                        "mean_makespan_s": float(np.mean(mean_ms_list)),
                        "per_cell_mean_epr": per_cell_epr,
                    }
                )

        grid_scores.sort(
            key=lambda g: (
                round(g["mean_normalized_epr"], 6),
                round(g["mean_makespan_s"], 9),
                g["lookahead_window"],
                g["min_amortized_local_gates"],
            )
        )
        winner = grid_scores[0]
        best_params = {
            "schema_version": "2.0",
            "study_id": "EXP-DEQ-03",
            "selected_on_seeds": list(DEV_SEEDS),
            "lookahead_window": int(winner["lookahead_window"]),
            "min_amortized_local_gates": int(winner["min_amortized_local_gates"]),
            "max_burst_size": int(winner["max_burst_size"]),
            "selection_summary": winner,
            "all_9_candidates": grid_scores,
        }
        dev_best_sha = write_json_strict(args.out / "dev_best_params.json", best_params)

        dev_winner_records = [
            {**r, "arm_label": "jprt_full"} if r["arm_label"] == winner["arm_label"] else r
            for r in records
            if r["arm_label"] in {"static_hh_cap", "queue_rendezvous_cap", "telegate_only_static", "jprt_no_rendezvous", winner["arm_label"]}
        ]
        contrasts, kill_criteria, neg_findings = _compute_h3_contrasts(dev_winner_records, ec2_suite=ec2_suite, n_resamples=5_000)
        contrasts_sha = write_json_strict(
            args.out / "contrasts.json",
            {
                "schema_version": "2.0",
                "study_id": "EXP-DEQ-03",
                "evidence_class": "EC-5",
                "contrasts": [asdict(c) for c in contrasts],
                "kill_criteria": kill_criteria,
                "neg_findings": neg_findings,
            },
        )
        receipt = {
            "ok": True,
            "phase": "dev",
            "total_runs": len(records),
            "resource_leaks": sum(r["resource_leaks"] for r in records),
            "capacity_violations": sum(r["capacity_violations"] for r in records),
            "illegal_cross_core_cx": sum(r["illegal_cross_core_cx"] for r in records),
            "wall_time_s": time.perf_counter() - started,
            "qpu_jobs_submitted": 0,
            "selected_params": {
                "lookahead_window": best_params["lookahead_window"],
                "min_amortized_local_gates": best_params["min_amortized_local_gates"],
                "max_burst_size": best_params["max_burst_size"],
            },
            "artifact_sha256s": {
                "PREFLIGHT_FREEZE.json": preflight_sha,
                "ec2_choi_checks.json": ec2_sha,
                "raw_runs.jsonl": raw_sha,
                "summary.csv": csv_sha,
                "dev_best_params.json": dev_best_sha,
                "contrasts.json": contrasts_sha,
            },
        }
        write_json_strict(args.out / "receipt.json", receipt)
        print(
            f"H3 dev complete: {len(records)} runs in {receipt['wall_time_s']:.1f}s | "
            f"selected={receipt['selected_params']}"
        )
        return

    # CONFIRM PHASE
    dev_params_path = args.dev_params or (args.out.parent / "dev" / "dev_best_params.json")
    if not dev_params_path.exists():
        raise FileNotFoundError(
            f"Locked dev_best_params.json not found at {dev_params_path}; run --phase dev first."
        )
    dev_params_sha = sha256_file(dev_params_path)
    dev_blob = json.loads(dev_params_path.read_text(encoding="utf-8"))
    locked_params = {
        "lookahead_window": int(dev_blob["lookahead_window"]),
        "min_amortized_local_gates": int(dev_blob["min_amortized_local_gates"]),
        "max_burst_size": int(dev_blob.get("max_burst_size", 4)),
    }

    all_cells = primary_cells() + scale_and_stress_cells()
    preflight = build_run_provenance(
        study_id="EXP-DEQ-03",
        evidence_classes=["EC-2", "EC-3", "EC-5"],
        phase="confirm",
        seeds=CONFIRM_SEEDS,
        source_files=source_files,
        extra={
            "dev_params_sha256": dev_params_sha,
            "locked_params": locked_params,
            "scale_confirm_seeds": list(SCALE_CONFIRM_SEEDS),
            "arms": list(VALID_POLICIES),
            "cells": [asdict(c) for c in all_cells],
        },
    )
    preflight_sha = write_json_strict(args.out / "PREFLIGHT_FREEZE.json", preflight)
    ec2_suite, ec2_sha = _run_ec2_choi_suite(args.out)

    tasks = []
    for c in all_cells:
        seeds = CONFIRM_SEEDS if c.seeds_kind == "confirm" else SCALE_CONFIRM_SEEDS
        for arm in VALID_POLICIES:
            for seed in seeds:
                tasks.append(
                    {
                        "cell": asdict(c),
                        "arm": arm,
                        "arm_label": arm,
                        "seed": seed,
                        "params": locked_params,
                        "run_id": f"h3_confirm_{c.cell_id}_{arm}_s{seed}",
                        "stim_shots": 4_096,
                    }
                )

    records = _run_tasks(tasks, args.workers)
    if sum(r["resource_leaks"] for r in records) != 0:
        raise RuntimeError("H3 confirm detected non-zero resource leaks!")
    if sum(r["capacity_violations"] for r in records) != 0:
        raise RuntimeError("H3 confirm detected non-zero capacity violations!")
    if sum(r["illegal_cross_core_cx"] for r in records) != 0:
        raise RuntimeError("H3 confirm detected illegal cross-core CX gates!")

    raw_sha = _write_jsonl_strict(args.out / "raw_runs.jsonl", records)
    csv_sha = _aggregate_summary_csv(args.out / "summary.csv", records, n_resamples=20_000)
    contrasts, kill_criteria, neg_findings = _compute_h3_contrasts(records, ec2_suite=ec2_suite, n_resamples=20_000)
    contrasts_sha = write_json_strict(
        args.out / "contrasts.json",
        {
            "schema_version": "2.0",
            "study_id": "EXP-DEQ-03",
            "evidence_class": "EC-5",
            "contrasts": [asdict(c) for c in contrasts],
            "kill_criteria": kill_criteria,
            "neg_findings": neg_findings,
        },
    )

    summary_md_path = args.out.parent / "H3_SUMMARY.md"
    _write_h3_summary_md(
        summary_md_path,
        locked_params=locked_params,
        ec2_suite=ec2_suite,
        records=records,
        contrasts=contrasts,
        kill_criteria=kill_criteria,
        neg_findings=neg_findings,
    )
    summary_md_sha = sha256_file(summary_md_path)
    try:
        summary_md_rel = summary_md_path.resolve().relative_to(foundry_root.resolve()).as_posix()
    except ValueError:
        summary_md_rel = summary_md_path.name

    receipt = {
        "ok": True,
        "phase": "confirm",
        "total_runs": len(records),
        "resource_leaks": sum(r["resource_leaks"] for r in records),
        "capacity_violations": sum(r["capacity_violations"] for r in records),
        "illegal_cross_core_cx": sum(r["illegal_cross_core_cx"] for r in records),
        "wall_time_s": time.perf_counter() - started,
        "qpu_jobs_submitted": 0,
        "kill_criteria_passed": kill_criteria["passed"],
        "artifact_sha256s": {
            "PREFLIGHT_FREEZE.json": preflight_sha,
            "ec2_choi_checks.json": ec2_sha,
            "raw_runs.jsonl": raw_sha,
            "summary.csv": csv_sha,
            "contrasts.json": contrasts_sha,
            summary_md_rel: summary_md_sha,
        },
    }
    write_json_strict(args.out / "receipt.json", receipt)
    print(
        f"H3 confirm complete: {len(records)} runs in {receipt['wall_time_s']:.1f}s | "
        f"KILL-DEQ-03 passed={kill_criteria['passed']} ({kill_criteria['passing_primary_circuits']}/6 primary circuits)"
    )


if __name__ == "__main__":
    main()
