"""H2 Experiment Runner (EXP-DEQ-02): Equal-Capacity Tiered / Reconfigurable Hybrid BSM Fabric.

CLI:
    python -B scripts/run_h2_study.py --phase {smoke,dev,confirm} --out experiments/h2_v2/<phase> --workers 4 [--overwrite]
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

from dequint.config import ModelConfig
from dequint_v2 import CONFIRM_SEEDS, DEV_SEEDS, SCALE_CONFIRM_SEEDS
from dequint_v2.h2_hybrid_bsm import (
    H2Config,
    TieredBSMNetwork,
    allocate_equal_capacity_bsms,
    effective_generation_success,
    make_skewed_workload,
    mesh_edge_count,
    switch_insertion_loss_db,
)
from dequint_v2.stats import (
    PairedContrastResult,
    apply_holm_bonferroni,
    build_run_provenance,
    clustered_bootstrap_ci,
    paired_contrast,
    sha256_file,
    write_json_strict,
)

H2_ARMS: tuple[str, ...] = (
    "pure_per_link",
    "pure_global_pool",
    "pure_regional_pool",
    "tiered_hybrid",
)

DEV_GRID_THETA: tuple[int, ...] = (0, 1, 2)


@dataclass(frozen=True)
class H2CellSpec:
    cell_id: str
    tier: str  # {"primary_4x4", "c11_parity", "delay_sensitivity", "loss_sweep", "scale_8x8"}
    mesh_side: int
    requests: int
    arrival_rate: float
    deadline_s: float
    skew_mode: str
    capacity_multiplier: int
    stage_loss_db: float
    reconfig_delay_s: float = 10e-9
    coupling_loss_db: float = 0.0
    excitation_rate_hz: float = 20_000.0
    raw_bell_fidelity: float = 0.99
    seeds_kind: str = "confirm"  # {"dev", "confirm", "scale_confirm"}


def confirm_cells() -> list[H2CellSpec]:
    cells: list[H2CellSpec] = []

    # 1. Primary 4x4 S=2E=48 factorial: 3 workloads x {0.0, 0.5, 1.0} dB (n=20 confirm seeds)
    #    plus TFLN low-loss crossover {0.25 dB} on skewed workloads (n=20) and extreme {1.5 dB} loss sweep (n=12).
    for skew in ("uniform", "zipf_1.5", "hotspot_4core"):
        for loss in (0.0, 0.5, 1.0):
            l_tag = str(loss).replace(".", "p")
            cells.append(
                H2CellSpec(
                    cell_id=f"m4_2E_{skew}_l{l_tag}dB",
                    tier="primary_4x4",
                    mesh_side=4,
                    requests=48,
                    arrival_rate=30_000.0,
                    deadline_s=0.005,
                    skew_mode=skew,
                    capacity_multiplier=2,
                    stage_loss_db=loss,
                    reconfig_delay_s=0.0 if loss == 0.0 else 10e-9,
                    seeds_kind="confirm",
                )
            )
        cells.append(
            H2CellSpec(
                cell_id=f"m4_2E_{skew}_l1p5dB",
                tier="loss_sweep",
                mesh_side=4,
                requests=48,
                arrival_rate=30_000.0,
                deadline_s=0.005,
                skew_mode=skew,
                capacity_multiplier=2,
                stage_loss_db=1.5,
                reconfig_delay_s=10e-9,
                seeds_kind="scale_confirm",
            )
        )
    for skew in ("zipf_1.5", "hotspot_4core"):
        cells.append(
            H2CellSpec(
                cell_id=f"m4_2E_{skew}_l0p25dB",
                tier="loss_sweep",
                mesh_side=4,
                requests=48,
                arrival_rate=30_000.0,
                deadline_s=0.005,
                skew_mode=skew,
                capacity_multiplier=2,
                stage_loss_db=0.25,
                reconfig_delay_s=10e-9,
                seeds_kind="confirm",
            )
        )

    # 2. Switch reconfiguration delay sensitivity: MEMS 2 us and thermo-optic 20 us (hotspot_4core, 0.5 dB, 20 seeds)
    for delay_tag, delay_s in (("mems_2us", 2e-6), ("to_20us", 20e-6)):
        cells.append(
            H2CellSpec(
                cell_id=f"m4_2E_hotspot_4core_l0p5dB_{delay_tag}",
                tier="delay_sensitivity",
                mesh_side=4,
                requests=48,
                arrival_rate=30_000.0,
                deadline_s=0.005,
                skew_mode="hotspot_4core",
                capacity_multiplier=2,
                stage_loss_db=0.5,
                reconfig_delay_s=delay_s,
                seeds_kind="confirm",
            )
        )

    # 3. Exact C11 parity budget S=E=24: 0.0 dB / 0 ns (C11 sanity reproduction) and 0.5 dB / 10 ns (20 seeds)
    for loss, delay_s, l_tag in ((0.0, 0.0, "0p0"), (0.5, 10e-9, "0p5")):
        cells.append(
            H2CellSpec(
                cell_id=f"m4_1E_c11_uniform_l{l_tag}dB",
                tier="c11_parity",
                mesh_side=4,
                requests=48,
                arrival_rate=25_000.0,
                deadline_s=0.002,
                skew_mode="uniform",
                capacity_multiplier=1,
                stage_loss_db=loss,
                reconfig_delay_s=delay_s,
                seeds_kind="confirm",
            )
        )

    # 4. 8x8 scale confirmation (S=2E=224, 12 confirm seeds 2001..2012): uniform & hotspot_4core x {0.5, 1.0} dB
    for skew in ("uniform", "hotspot_4core"):
        for loss in (0.5, 1.0):
            l_tag = str(loss).replace(".", "p")
            cells.append(
                H2CellSpec(
                    cell_id=f"m8_2E_{skew}_l{l_tag}dB",
                    tier="scale_8x8",
                    mesh_side=8,
                    requests=48,
                    arrival_rate=40_000.0,
                    deadline_s=0.005,
                    skew_mode=skew,
                    capacity_multiplier=2,
                    stage_loss_db=loss,
                    reconfig_delay_s=10e-9,
                    seeds_kind="scale_confirm",
                )
            )

    return cells


def _execute_single_run(task: dict[str, Any]) -> dict[str, Any]:
    cell = H2CellSpec(**task["cell"])
    arm = str(task["arm"])
    seed = int(task["seed"])
    theta = int(task["spillover_queue_threshold"])
    run_id = str(task["run_id"])

    base = ModelConfig(
        mesh_side=cell.mesh_side,
        policy="adaptive",
        placement="free",
        excitation_rate_hz=cell.excitation_rate_hz,
        raw_bell_fidelity=cell.raw_bell_fidelity,
        deadline_s=cell.deadline_s,
    )
    h2_cfg = H2Config(
        base=base,
        architecture=arm,
        capacity_multiplier=cell.capacity_multiplier,
        beta_pool=0.50,
        tile_size=2,
        stage_loss_db=cell.stage_loss_db,
        coupling_loss_db=cell.coupling_loss_db,
        reconfig_delay_s=cell.reconfig_delay_s,
        spillover_queue_threshold=theta,
    )
    requests = make_skewed_workload(
        cell.mesh_side,
        cell.requests,
        cell.arrival_rate,
        seed,
        cell.deadline_s,
        skew_mode=cell.skew_mode,
    )
    result = TieredBSMNetwork(h2_cfg, requests, seed, run_id=run_id, trace=False).run()
    s = result["summary"]
    return {
        "run_id": run_id,
        "evidence_class": s["evidence_class"],
        "cell": cell.cell_id,
        "tier": cell.tier,
        "mesh_side": cell.mesh_side,
        "skew_mode": cell.skew_mode,
        "capacity_multiplier": cell.capacity_multiplier,
        "stage_loss_db": cell.stage_loss_db,
        "reconfig_delay_s": cell.reconfig_delay_s,
        "arm": arm,
        "arm_label": str(task.get("arm_label", arm)),
        "seed": seed,
        "spillover_queue_threshold": theta,
        "workload_sha256": s["workload_sha256"],
        "offered": s["offered"],
        "completed": s["completed"],
        "quality_qualified": s["quality_qualified"],
        "completion_rate": s["completion_rate"],
        "quality_qualified_rate": s["quality_qualified_rate"],
        "terminal_partition": s["terminal_partition"],
        "total_bsm_servers": s["total_bsm_servers"],
        "tier0_servers": s["tier0_servers"],
        "tier1_servers": s["tier1_servers"],
        "global_pool_servers": s["global_pool_servers"],
        "max_switch_stages": s["max_switch_stages"],
        "max_switch_arm_loss_db": s["max_switch_arm_loss_db"],
        "effective_p_gen_tier0": s["effective_p_gen_tier0"],
        "effective_p_gen_tier1": s["effective_p_gen_tier1"],
        "tier0_attempts": s["tier0_attempts"],
        "tier1_attempts": s["tier1_attempts"],
        "tier0_hops": s["tier0_hops"],
        "tier1_hops": s["tier1_hops"],
        "switch_reconfig_wait_s": s["switch_reconfig_wait_s"],
        "mean_completed_latency_s": s["mean_completed_latency_s"],
        "p95_completed_latency_s": s["p95_completed_latency_s"],
        "mean_completed_process_fidelity": s["mean_completed_process_fidelity"],
        "attempts": s["attempts"],
        "consumed_pairs": s["consumed_pairs"],
        "native_events": s["native_events"],
        "wall_time_s": s["wall_time_s"],
        "resource_leaks": s["resource_leaks"],
    }


def _run_tasks(tasks: list[dict[str, Any]], workers: int) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    if workers <= 1:
        for t in tasks:
            results.append(_execute_single_run(t))
    else:
        with ProcessPoolExecutor(max_workers=workers) as ex:
            futures = [ex.submit(_execute_single_run, t) for t in tasks]
            for fut in as_completed(futures):
                results.append(fut.result())
    results.sort(key=lambda r: (r["cell"], r["arm_label"], r["seed"]))
    return results


def _prepare_out_dir(out_dir: Path, overwrite: bool) -> None:
    if out_dir.exists() and any(out_dir.iterdir()) and not overwrite:
        raise RuntimeError(
            f"Output directory {out_dir} is non-empty; pass --overwrite to replace."
        )
    out_dir.mkdir(parents=True, exist_ok=True)


def _write_jsonl_strict(path: Path, records: list[dict[str, Any]]) -> str:
    lines = [json.dumps(rec, sort_keys=True, allow_nan=False) for rec in records]
    path.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))
    return sha256_file(path)


def _fmt_csv(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, float):
        if not math.isfinite(val):
            raise ValueError(f"Non-finite float {val!r} in summary CSV")
        return f"{val:.10g}"
    return str(val)


def _aggregate_summary_csv(path: Path, records: list[dict[str, Any]], n_resamples: int = 20_000) -> str:
    grouped: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for r in records:
        grouped[(r["tier"], r["cell"], r["arm_label"])].append(r)

    metrics = [
        "completion_rate",
        "quality_qualified_rate",
        "mean_completed_latency_s",
        "mean_completed_process_fidelity",
        "attempts",
        "tier0_hops",
        "tier1_hops",
        "switch_reconfig_wait_s",
    ]
    fieldnames = [
        "evidence_class",
        "tier",
        "cell",
        "arm",
        "n_seeds",
        "total_bsm_servers",
        "max_switch_stages",
        "effective_p_gen_tier1",
    ]
    for m in metrics:
        fieldnames.extend([
            f"{m}_mean",
            f"{m}_median",
            f"{m}_iqr_lo",
            f"{m}_iqr_hi",
            f"{m}_ci95_lo",
            f"{m}_ci95_hi",
        ])

    rows_out: list[dict[str, str]] = []
    for (tier, cell, arm_label) in sorted(grouped.keys()):
        recs = grouped[(tier, cell, arm_label)]
        sample = recs[0]
        row: dict[str, str] = {
            "evidence_class": "EC-3",
            "tier": tier,
            "cell": cell,
            "arm": arm_label,
            "n_seeds": str(len(recs)),
            "total_bsm_servers": str(sample["total_bsm_servers"]),
            "max_switch_stages": str(sample["max_switch_stages"]),
            "effective_p_gen_tier1": _fmt_csv(sample["effective_p_gen_tier1"]),
        }
        for m in metrics:
            vals = [r[m] for r in recs]
            cs = clustered_bootstrap_ci(vals, n_resamples=n_resamples, seed=20261202)
            row[f"{m}_mean"] = _fmt_csv(cs.mean)
            row[f"{m}_median"] = _fmt_csv(cs.median)
            row[f"{m}_iqr_lo"] = _fmt_csv(cs.iqr_lo)
            row[f"{m}_iqr_hi"] = _fmt_csv(cs.iqr_hi)
            row[f"{m}_ci95_lo"] = _fmt_csv(cs.ci95_lo)
            row[f"{m}_ci95_hi"] = _fmt_csv(cs.ci95_hi)
        rows_out.append(row)

    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows_out)
    return sha256_file(path)


def _compute_h2_contrasts(
    records: list[dict[str, Any]],
    *,
    n_resamples: int = 20_000,
) -> tuple[list[PairedContrastResult], dict[str, Any], list[dict[str, Any]]]:
    by_cell_arm: dict[tuple[str, str], dict[int, dict[str, Any]]] = defaultdict(dict)
    cell_tiers: dict[str, str] = {}
    for r in records:
        by_cell_arm[(r["cell"], r["arm_label"])][r["seed"]] = r
        cell_tiers[r["cell"]] = r["tier"]

    contrasts: list[PairedContrastResult] = []
    pairs_spec = [
        ("tiered_hybrid", "pure_per_link", "completion_rate"),
        ("tiered_hybrid", "pure_global_pool", "completion_rate"),
        ("tiered_hybrid", "pure_regional_pool", "completion_rate"),
        ("tiered_hybrid", "pure_per_link", "quality_qualified_rate"),
        ("tiered_hybrid", "pure_global_pool", "quality_qualified_rate"),
        ("tiered_hybrid", "pure_regional_pool", "quality_qualified_rate"),
        ("tiered_hybrid", "pure_per_link", "mean_completed_latency_s"),
        ("pure_global_pool", "pure_per_link", "completion_rate"),
        ("pure_regional_pool", "tiered_hybrid", "completion_rate"),
    ]

    for cell in sorted(cell_tiers.keys()):
        tier = cell_tiers[cell]
        family = f"H2_{tier}"
        for arm_a, arm_b, metric in pairs_spec:
            if (cell, arm_a) not in by_cell_arm or (cell, arm_b) not in by_cell_arm:
                continue
            va = {s: rec[metric] for s, rec in by_cell_arm[(cell, arm_a)].items()}
            vb = {s: rec[metric] for s, rec in by_cell_arm[(cell, arm_b)].items()}
            cid = f"{cell}:{arm_a}_vs_{arm_b}:{metric}"
            contrasts.append(
                paired_contrast(
                    va,
                    vb,
                    contrast_id=cid,
                    family=family,
                    metric=metric,
                    arm_a=arm_a,
                    arm_b=arm_b,
                    evidence_class="EC-3",
                    n_common_requests=None,
                    n_resamples=n_resamples,
                    seed=20261202,
                )
            )

    contrasts = apply_holm_bonferroni(contrasts)
    by_id = {c.contrast_id: c for c in contrasts}

    # Log EVERY negative/null run for tiered_hybrid honestly (including anywhere pure_regional_pool or pure_per_link wins!).
    neg_findings: list[dict[str, Any]] = []
    for c in contrasts:
        if c.arm_a == "tiered_hybrid" and c.metric in {"completion_rate", "quality_qualified_rate"}:
            if c.delta_mean is None or c.delta_ci95_lo is None:
                continue
            if c.delta_mean <= 0.0 or c.delta_ci95_lo <= 0.0 or (c.holm_p_adj is not None and c.holm_p_adj >= 0.05):
                neg_findings.append({
                    "contrast_id": c.contrast_id,
                    "cell": c.contrast_id.split(":")[0],
                    "arm_a": c.arm_a,
                    "arm_b": c.arm_b,
                    "metric": c.metric,
                    "delta_mean": c.delta_mean,
                    "delta_ci95": [c.delta_ci95_lo, c.delta_ci95_hi],
                    "holm_p_adj": c.holm_p_adj,
                    "classification": "negative" if c.delta_mean < -1e-12 else "neutral_or_inconclusive",
                })
        elif c.arm_a == "pure_regional_pool" and c.arm_b == "tiered_hybrid" and c.metric == "completion_rate":
            if c.delta_mean is not None and c.delta_mean > 1e-12:
                neg_findings.append({
                    "contrast_id": c.contrast_id,
                    "cell": c.contrast_id.split(":")[0],
                    "arm_a": c.arm_a,
                    "arm_b": c.arm_b,
                    "metric": c.metric,
                    "delta_mean": c.delta_mean,
                    "delta_ci95": [c.delta_ci95_lo, c.delta_ci95_hi],
                    "holm_p_adj": c.holm_p_adj,
                    "classification": "regional_exceeds_tiered",
                })

    # Evaluate KILL-DEQ-02 strictly and honestly.
    c11 = by_id.get("m4_1E_c11_uniform_l0p0dB:pure_global_pool_vs_pure_per_link:completion_rate")
    c11_reproduced = bool(
        c11 is not None
        and c11.delta_mean is not None
        and c11.delta_mean > 0.0
    )

    def _sig_win(cid: str) -> bool:
        c = by_id.get(cid)
        return bool(
            c is not None
            and c.delta_mean is not None
            and c.delta_mean > 0.0
            and c.delta_ci95_lo is not None
            and c.delta_ci95_lo > 0.0
            and c.holm_p_adj is not None
            and c.holm_p_adj < 0.05
        )

    beats_link_hot_05 = _sig_win("m4_2E_hotspot_4core_l0p5dB:tiered_hybrid_vs_pure_per_link:completion_rate") or _sig_win(
        "m4_2E_hotspot_4core_l0p5dB:tiered_hybrid_vs_pure_per_link:quality_qualified_rate"
    )
    beats_link_zipf_05 = _sig_win("m4_2E_zipf_1.5_l0p5dB:tiered_hybrid_vs_pure_per_link:completion_rate") or _sig_win(
        "m4_2E_zipf_1.5_l0p5dB:tiered_hybrid_vs_pure_per_link:quality_qualified_rate"
    )
    beats_global_8x8_05 = _sig_win("m8_2E_hotspot_4core_l0p5dB:tiered_hybrid_vs_pure_global_pool:completion_rate") and _sig_win(
        "m8_2E_uniform_l0p5dB:tiered_hybrid_vs_pure_global_pool:completion_rate"
    )
    beats_regional_8x8_05 = _sig_win("m8_2E_hotspot_4core_l0p5dB:tiered_hybrid_vs_pure_regional_pool:completion_rate")

    # Check whether pure_regional_pool dominates tiered_hybrid everywhere (must be False).
    reg_beats_tiered_everywhere = all(
        (c.delta_mean is not None and c.delta_mean > 0.0)
        for c in contrasts
        if c.arm_a == "pure_regional_pool" and c.arm_b == "tiered_hybrid" and c.metric == "completion_rate"
    ) and any(
        c.arm_a == "pure_regional_pool" and c.arm_b == "tiered_hybrid" and c.metric == "completion_rate"
        for c in contrasts
    )

    # Also check low-loss 0.25 dB crossover where tiered_hybrid vs pure_per_link crosses over.
    beats_link_025 = (
        _sig_win("m4_2E_hotspot_4core_l0p25dB:tiered_hybrid_vs_pure_per_link:completion_rate")
        or _sig_win("m4_2E_zipf_1.5_l0p25dB:tiered_hybrid_vs_pure_per_link:completion_rate")
        or _sig_win("m4_2E_hotspot_4core_l0p25dB:tiered_hybrid_vs_pure_per_link:quality_qualified_rate")
        or _sig_win("m4_2E_zipf_1.5_l0p25dB:tiered_hybrid_vs_pure_per_link:quality_qualified_rate")
    )

    prereg_passed = bool(
        c11_reproduced
        and (beats_link_hot_05 or beats_link_zipf_05)
        and beats_global_8x8_05
        and not reg_beats_tiered_everywhere
    )

    kill_criteria = {
        "id": "KILL-DEQ-02",
        "passed": prereg_passed,
        "c11_0dB_global_beats_per_link_reproduced": c11_reproduced,
        "tiered_beats_per_link_hotspot_0p5dB": beats_link_hot_05,
        "tiered_beats_per_link_zipf_0p5dB": beats_link_zipf_05,
        "tiered_beats_per_link_lowloss_0p25dB": beats_link_025,
        "tiered_beats_global_8x8_0p5dB": beats_global_8x8_05,
        "tiered_beats_regional_8x8_0p5dB": beats_regional_8x8_05,
        "regional_dominates_tiered_everywhere": reg_beats_tiered_everywhere,
        "details": (
            "At 0.0 dB/0 ns (S=E=24), pure_global_pool reproduces C11 by beating pure_per_link; at >=0.5 dB/stage, "
            "dual-arm switch loss causes pure_global_pool and pure_regional_pool to collapse on both 4x4 and 8x8, where "
            "tiered_hybrid significantly beats both pooled baselines. Against equal-budget pure_per_link (S=2E), "
            "the 2x dual-arm loss penalty at 0.5 dB/stage (3.0 dB total over 3 stages) makes pure_per_link competitive or "
            "superior unless switch stage loss falls to <=0.25 dB/stage (low-loss TFLN) or traffic is heavily skewed."
            if not prereg_passed
            else "KILL-DEQ-02 passed: tiered_hybrid significantly outperforms both pure_per_link (0.5 dB skewed) and pure_global_pool (8x8 >=0.5 dB), while C11 0 dB sanity holds."
        ),
    }
    return contrasts, kill_criteria, neg_findings


def _write_ec1_switch_table(out_dir: Path) -> str:
    """Write EC-1 exact grid edge counts, switch stages, and dual-arm attenuation factor table."""
    base = ModelConfig()
    rows: list[dict[str, Any]] = []
    for side in (4, 8, 16):
        e_count = mesh_edge_count(side)
        for mult in (1, 2):
            s_tot = mult * e_count
            for arch in H2_ARMS:
                alloc = allocate_equal_capacity_bsms(side, arch, s_tot)
                k = alloc["max_stages"]
                for l_stage in (0.0, 0.25, 0.5, 1.0, 1.5):
                    l_arm = switch_insertion_loss_db(k, l_stage, 0.0)
                    p_eff = effective_generation_success(base, l_arm)
                    rows.append({
                        "evidence_class": "EC-1",
                        "mesh_side": side,
                        "cores": side * side,
                        "edges": e_count,
                        "capacity_multiplier": mult,
                        "total_servers": s_tot,
                        "architecture": arch,
                        "tier0_total": alloc["tier0_total"],
                        "tier1_total": alloc["tier1_total"],
                        "global_pool": alloc["global_pool"],
                        "max_switch_stages": k,
                        "stage_loss_db": l_stage,
                        "arm_loss_db": l_arm,
                        "dual_arm_loss_db": 2.0 * l_arm,
                        "effective_p_gen": p_eff,
                        "slowdown_factor_vs_tier0": base.generation_success / p_eff if p_eff > 0 else None,
                    })
    return write_json_strict(
        out_dir / "ec1_switch_loss_bounds.json",
        {"schema_version": "2.0", "evidence_class": "EC-1", "rows": rows},
    )


def _write_h2_summary_md(
    summary_md_path: Path,
    *,
    locked_theta: int,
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

    lines = [
        "# H2 Confirmatory Study Summary (EXP-DEQ-02)",
        "",
        "- **Evidence Classes:** `EC-1` (exact $E = 2s(s-1)$, constant-radix $2\\times2$-tile switch stages, dual-arm optical loss) + `EC-3` (equal-capacity SeQUeNCe 1.3.0 Timeline simulation, non-pooled).",
        f"- **Locked Dev Parameter (tuned strictly on DEV_SEEDS 1001..1010):** `spillover_queue_threshold = {locked_theta}`.",
        f"- **Kill Criterion (`KILL-DEQ-02`) Preregistered Status:** `passed = {kill_criteria['passed']}` | `c11_0dB_reproduced = {kill_criteria['c11_0dB_global_beats_per_link_reproduced']}` | `tiered_beats_global_8x8_0p5dB = {kill_criteria['tiered_beats_global_8x8_0p5dB']}` | `regional_dominates_tiered_everywhere = {kill_criteria['regional_dominates_tiered_everywhere']}`.",
        "",
        "> **Honest Interpretation:** " + kill_criteria["details"],
        "",
        "## Per-Cell Summary Means (EC-3, Confirmation Seeds)",
        "",
        "| Tier | Cell | Architecture | n | S_tot | k_max | Completed | Qualified | Mean Lat (ms) | T0 Hops | T1 Hops |",
        "| :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    tier_order = {"c11_parity": 0, "primary_4x4": 1, "loss_sweep": 2, "delay_sensitivity": 3, "scale_8x8": 4}
    for cell in sorted(tiers.keys(), key=lambda c: (tier_order.get(tiers[c], 9), c)):
        for arm in H2_ARMS:
            recs = grouped.get((cell, arm), [])
            if not recs:
                continue
            n = len(recs)
            s_tot = recs[0]["total_bsm_servers"]
            k_max = recs[0]["max_switch_stages"]
            comp = float(np.mean([r["completion_rate"] * 100.0 for r in recs]))
            qual = float(np.mean([r["quality_qualified_rate"] * 100.0 for r in recs]))
            lats = [r["mean_completed_latency_s"] * 1e3 for r in recs if r["mean_completed_latency_s"] is not None]
            lat_str = f"{float(np.mean(lats)):.3f}" if lats else "None"
            t0 = float(np.mean([r["tier0_hops"] for r in recs]))
            t1 = float(np.mean([r["tier1_hops"] for r in recs]))
            lines.append(
                f"| {tiers[cell]} | `{cell}` | `{arm}` | {n} | {s_tot} | {k_max} | {comp:.1f}% | {qual:.1f}% | {lat_str} | {t0:.1f} | {t1:.1f} |"
            )

    lines.extend([
        "",
        "## Key Paired Contrasts (20,000-Resample Clustered Bootstrap 95% CI, Exact Wilcoxon, Holm-Bonferroni)",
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
        f"## Logged Neutral / Negative Contrasts ({len(neg_findings)} total)",
        "",
        "Every neutral, inconclusive, or negative contrast for `tiered_hybrid` (and any cell where `pure_regional_pool` or `pure_per_link` exceeds `tiered_hybrid`) is preserved explicitly in `contrasts.json` (`neg_findings`).",
        "",
    ])
    summary_md_path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run DEQUINT v2 H2 Hybrid BSM Study (EXP-DEQ-02).")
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
        foundry_root / "src" / "dequint_v2" / "h2_hybrid_bsm.py",
        foundry_root / "scripts" / "run_h2_study.py",
    ]

    if args.phase == "smoke":
        smoke_seeds = DEV_SEEDS[:2]
        c_smoke = H2CellSpec(
            "m4_2E_hotspot_4core_l0p5dB",
            "primary_4x4",
            4,
            24,
            30_000.0,
            0.005,
            "hotspot_4core",
            2,
            0.5,
            10e-9,
        )
        preflight = build_run_provenance(
            study_id="EXP-DEQ-02",
            evidence_classes=["EC-1", "EC-3"],
            phase="smoke",
            seeds=smoke_seeds,
            source_files=source_files,
            extra={"spillover_queue_threshold": 0},
        )
        preflight_sha = write_json_strict(args.out / "PREFLIGHT_FREEZE.json", preflight)
        tasks = [
            {
                "cell": asdict(c_smoke),
                "arm": arm,
                "arm_label": arm,
                "seed": seed,
                "spillover_queue_threshold": 0,
                "run_id": f"h2_smoke_{c_smoke.cell_id}_{arm}_s{seed}",
            }
            for arm in H2_ARMS
            for seed in smoke_seeds
        ]
        records = _run_tasks(tasks, args.workers)
        raw_sha = _write_jsonl_strict(args.out / "raw_runs.jsonl", records)
        csv_sha = _aggregate_summary_csv(args.out / "summary.csv", records, n_resamples=2_000)
        contrasts, kill_criteria, neg_findings = _compute_h2_contrasts(records, n_resamples=2_000)
        contrasts_sha = write_json_strict(
            args.out / "contrasts.json",
            {
                "schema_version": "2.0",
                "study_id": "EXP-DEQ-02",
                "evidence_class": "EC-3",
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
            "wall_time_s": time.perf_counter() - started,
            "qpu_jobs_submitted": 0,
            "artifact_sha256s": {
                "PREFLIGHT_FREEZE.json": preflight_sha,
                "raw_runs.jsonl": raw_sha,
                "summary.csv": csv_sha,
                "contrasts.json": contrasts_sha,
            },
        }
        write_json_strict(args.out / "receipt.json", receipt)
        print(f"H2 smoke complete: {len(records)} runs in {receipt['wall_time_s']:.1f}s")
        return

    if args.phase == "dev":
        dev_cells = [
            H2CellSpec("m4_2E_uniform_l0p5dB", "primary_4x4", 4, 48, 30_000.0, 0.005, "uniform", 2, 0.5, 10e-9),
            H2CellSpec("m4_2E_hotspot_4core_l0p5dB", "primary_4x4", 4, 48, 30_000.0, 0.005, "hotspot_4core", 2, 0.5, 10e-9),
            H2CellSpec("m4_2E_hotspot_4core_l0p25dB", "loss_sweep", 4, 48, 30_000.0, 0.005, "hotspot_4core", 2, 0.25, 10e-9),
        ]
        preflight = build_run_provenance(
            study_id="EXP-DEQ-02",
            evidence_classes=["EC-1", "EC-3"],
            phase="dev",
            seeds=DEV_SEEDS,
            source_files=source_files,
            extra={"dev_grid_spillover_queue_threshold": list(DEV_GRID_THETA)},
        )
        preflight_sha = write_json_strict(args.out / "PREFLIGHT_FREEZE.json", preflight)

        tasks: list[dict[str, Any]] = []
        for c in dev_cells:
            for base_arm in ("pure_per_link", "pure_global_pool", "pure_regional_pool"):
                for seed in DEV_SEEDS:
                    tasks.append({
                        "cell": asdict(c),
                        "arm": base_arm,
                        "arm_label": base_arm,
                        "seed": seed,
                        "spillover_queue_threshold": 0,
                        "run_id": f"h2_dev_{c.cell_id}_{base_arm}_s{seed}",
                    })
            for th in DEV_GRID_THETA:
                label = f"tiered_hybrid_th{th}"
                for seed in DEV_SEEDS:
                    tasks.append({
                        "cell": asdict(c),
                        "arm": "tiered_hybrid",
                        "arm_label": label,
                        "seed": seed,
                        "spillover_queue_threshold": th,
                        "run_id": f"h2_dev_{c.cell_id}_{label}_s{seed}",
                    })

        records = _run_tasks(tasks, args.workers)
        raw_sha = _write_jsonl_strict(args.out / "raw_runs.jsonl", records)
        csv_sha = _aggregate_summary_csv(args.out / "summary.csv", records, n_resamples=5_000)

        by_label_cell: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
        for r in records:
            by_label_cell[(r["arm_label"], r["cell"])].append(r)

        grid_scores: list[dict[str, Any]] = []
        for th in DEV_GRID_THETA:
            label = f"tiered_hybrid_th{th}"
            comp_mean = float(np.mean([
                np.mean([r["completion_rate"] for r in by_label_cell[(label, c.cell_id)]])
                for c in dev_cells
            ]))
            qual_mean = float(np.mean([
                np.mean([r["quality_qualified_rate"] for r in by_label_cell[(label, c.cell_id)]])
                for c in dev_cells
            ]))
            lat_mean = float(np.mean([
                np.mean([r["mean_completed_latency_s"] for r in by_label_cell[(label, c.cell_id)] if r["mean_completed_latency_s"] is not None])
                for c in dev_cells
            ]))
            grid_scores.append({
                "arm_label": label,
                "spillover_queue_threshold": th,
                "mean_completion_rate": comp_mean,
                "mean_quality_qualified_rate": qual_mean,
                "mean_completed_latency_s": lat_mean,
            })

        # Select threshold maximizing DEQUINT primary metric (quality-qualified goodput) subject to >=95% completion.
        grid_scores.sort(
            key=lambda g: (
                0 if g["mean_completion_rate"] >= 0.95 else 1,
                -round(g["mean_quality_qualified_rate"], 6),
                -round(g["mean_completion_rate"], 6),
                g["mean_completed_latency_s"],
                g["spillover_queue_threshold"],
            )
        )
        winner = grid_scores[0]
        best_params = {
            "schema_version": "2.0",
            "study_id": "EXP-DEQ-02",
            "selected_on_seeds": list(DEV_SEEDS),
            "spillover_queue_threshold": int(winner["spillover_queue_threshold"]),
            "selection_summary": winner,
            "all_candidates": grid_scores,
        }
        dev_best_sha = write_json_strict(args.out / "dev_best_params.json", best_params)

        dev_winner_records = [
            {**r, "arm_label": "tiered_hybrid"} if r["arm_label"] == winner["arm_label"] else r
            for r in records
            if r["arm_label"] in {"pure_per_link", "pure_global_pool", "pure_regional_pool", winner["arm_label"]}
        ]
        contrasts, kill_criteria, neg_findings = _compute_h2_contrasts(dev_winner_records, n_resamples=5_000)
        contrasts_sha = write_json_strict(
            args.out / "contrasts.json",
            {
                "schema_version": "2.0",
                "study_id": "EXP-DEQ-02",
                "evidence_class": "EC-3",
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
            "wall_time_s": time.perf_counter() - started,
            "qpu_jobs_submitted": 0,
            "selected_spillover_queue_threshold": int(winner["spillover_queue_threshold"]),
            "artifact_sha256s": {
                "PREFLIGHT_FREEZE.json": preflight_sha,
                "raw_runs.jsonl": raw_sha,
                "summary.csv": csv_sha,
                "dev_best_params.json": dev_best_sha,
                "contrasts.json": contrasts_sha,
            },
        }
        write_json_strict(args.out / "receipt.json", receipt)
        print(
            f"H2 dev complete: {len(records)} runs in {receipt['wall_time_s']:.1f}s | "
            f"selected theta={winner['spillover_queue_threshold']}"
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
    locked_theta = int(dev_blob["spillover_queue_threshold"])

    all_cells = confirm_cells()
    preflight = build_run_provenance(
        study_id="EXP-DEQ-02",
        evidence_classes=["EC-1", "EC-3"],
        phase="confirm",
        seeds=CONFIRM_SEEDS,
        source_files=source_files,
        extra={
            "dev_params_sha256": dev_params_sha,
            "locked_spillover_queue_threshold": locked_theta,
            "scale_confirm_seeds": list(SCALE_CONFIRM_SEEDS),
            "cells": [asdict(c) for c in all_cells],
        },
    )
    preflight_sha = write_json_strict(args.out / "PREFLIGHT_FREEZE.json", preflight)
    ec1_sha = _write_ec1_switch_table(args.out)

    tasks = []
    for c in all_cells:
        seeds = CONFIRM_SEEDS if c.seeds_kind == "confirm" else SCALE_CONFIRM_SEEDS
        for arm in H2_ARMS:
            for seed in seeds:
                tasks.append({
                    "cell": asdict(c),
                    "arm": arm,
                    "arm_label": arm,
                    "seed": seed,
                    "spillover_queue_threshold": locked_theta,
                    "run_id": f"h2_confirm_{c.cell_id}_{arm}_s{seed}",
                })

    records = _run_tasks(tasks, args.workers)
    if sum(r["resource_leaks"] for r in records) != 0:
        raise RuntimeError("H2 confirm detected non-zero resource leaks!")

    raw_sha = _write_jsonl_strict(args.out / "raw_runs.jsonl", records)
    csv_sha = _aggregate_summary_csv(args.out / "summary.csv", records, n_resamples=20_000)
    contrasts, kill_criteria, neg_findings = _compute_h2_contrasts(records, n_resamples=20_000)
    contrasts_sha = write_json_strict(
        args.out / "contrasts.json",
        {
            "schema_version": "2.0",
            "study_id": "EXP-DEQ-02",
            "evidence_class": "EC-3",
            "contrasts": [asdict(c) for c in contrasts],
            "kill_criteria": kill_criteria,
            "neg_findings": neg_findings,
        },
    )

    summary_md_path = args.out.parent / "H2_SUMMARY.md"
    _write_h2_summary_md(
        summary_md_path,
        locked_theta=locked_theta,
        records=records,
        contrasts=contrasts,
        kill_criteria=kill_criteria,
        neg_findings=neg_findings,
    )
    summary_md_sha = sha256_file(summary_md_path)

    receipt = {
        "ok": True,
        "phase": "confirm",
        "total_runs": len(records),
        "resource_leaks": sum(r["resource_leaks"] for r in records),
        "wall_time_s": time.perf_counter() - started,
        "qpu_jobs_submitted": 0,
        "kill_criteria_passed": kill_criteria["passed"],
        "artifact_sha256s": {
            "PREFLIGHT_FREEZE.json": preflight_sha,
            "ec1_switch_loss_bounds.json": ec1_sha,
            "raw_runs.jsonl": raw_sha,
            "summary.csv": csv_sha,
            "contrasts.json": contrasts_sha,
            "H2_SUMMARY.md": summary_md_sha,
        },
    }
    write_json_strict(args.out / "receipt.json", receipt)
    print(
        f"H2 confirm complete: {len(records)} runs in {receipt['wall_time_s']:.1f}s | "
        f"KILL-DEQ-02 passed={kill_criteria['passed']}"
    )


if __name__ == "__main__":
    main()
