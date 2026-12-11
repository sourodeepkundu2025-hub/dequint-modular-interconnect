"""Wave 8 Runner CLI for R-NPJ-4 (4 K 60 GHz Cryo-RF & Non-Ideal FDMA) and R-NPJ-5b (Pure-SimPy & Native Cross-Validation).

CLI:
  python -B v3_extensions/scripts/run_r4_r5_rf_crossval.py \
      --phase {smoke,confirm} \
      --out-r4 v3_extensions/experiments/r4_cryo_rf_v3/<phase> \
      --out-r5 v3_extensions/experiments/r5_crossval_v3/<phase> \
      --workers 4 [--overwrite]

Writes standardized Wave 8 artifacts (schema_version: "3.0", Section 8 of docs/03_WAVE8_CONTRACTS.md):
  For R-NPJ-4:
    1. PREFLIGHT_FREEZE.json
    2. raw_runs.jsonl
    3. summary.csv
    4. contrasts.json
    5. receipt.json
    6. r4_cryo_rf_link_budget_ec6.json
    7. R4_SUMMARY.md (and parent R4_SUMMARY.md in confirm)
  For R-NPJ-5b:
    1. PREFLIGHT_FREEZE.json
    2. raw_runs.jsonl
    3. summary.csv
    4. contrasts.json
    5. receipt.json
    6. r5_tost_and_native_crossval.json
    7. R5_SUMMARY.md (and parent R5_SUMMARY.md in confirm)
"""

from __future__ import annotations

import argparse
import csv
import importlib.metadata
import json
import math
import subprocess
import sys
import time
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

import numpy as np

from dequint.config import ModelConfig
from dequint.workload import make_workload
from dequint_v2.h4_winoc_crossover import (
    H4FabricConfig,
    analytical_hop_threshold,
    detect_crossover_regime,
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
from dequint_v3 import (
    CONFIRM_SEEDS,
    SCALE_CONFIRM_SEEDS,
    V3_SCHEMA_VERSION,
    __version__ as V3_VERSION,
)
from dequint_v3.r4_cryo_rf_nonideal import (
    R4_GUARD_BAND_GRID,
    R4_RF_PKT_ERROR_GRID,
    NonIdealFDMAFabricConfig,
    NonIdealFDMANetwork,
    run_cryo_rf_link_budget_sweep,
)
from dequint_v3.r5_simpy_native_crossval import (
    SimPyMeshParams,
    compute_tost_equivalence,
    run_native_sequence_bk_darkcount_check,
    run_native_sequence_mesh_crossval,
    simpy_generate_workload,
    simpy_run_h1,
    simpy_run_h2,
    simpy_run_h4,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
FROZEN_V2_BASELINE = REPO_ROOT / "qa" / "frozen_v2_baseline.json"
FROZEN_BASELINE = REPO_ROOT / "qa" / "frozen_baseline.json"
BOOTSTRAP_SEED = 20261205


def _pkg_ver(name: str) -> str | None:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return None


def _prepare_out_dir(out_dir: Path, overwrite: bool) -> None:
    if out_dir.exists() and any(out_dir.iterdir()) and not overwrite:
        raise RuntimeError(f"Output directory {out_dir} is non-empty; pass --overwrite to replace.")
    out_dir.mkdir(parents=True, exist_ok=True)


def _write_jsonl_strict(path: Path, records: list[dict[str, Any]]) -> str:
    lines = [json.dumps(rec, sort_keys=True, allow_nan=False) for rec in records]
    path.parent.mkdir(parents=True, exist_ok=True)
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


def _build_v3_preflight(
    *,
    study_id: str,
    critique_id: str,
    phase: str,
    evidence_classes: list[str],
    seeds: list[int],
    source_files: list[Path],
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    base_prov = build_run_provenance(
        study_id=study_id,
        evidence_classes=evidence_classes,
        phase=phase,
        seeds=seeds,
        source_files=source_files,
        extra=extra,
    )
    pkg = dict(base_prov["package_versions"])
    pkg["dequint_v3"] = V3_VERSION
    pkg["pymatching"] = _pkg_ver("pymatching")
    pkg["python-docx"] = _pkg_ver("python-docx")
    base_prov["schema_version"] = V3_SCHEMA_VERSION
    base_prov["critique_id"] = critique_id
    base_prov["package_versions"] = pkg
    base_prov["frozen_v2_baseline_sha256"] = (
        sha256_file(FROZEN_V2_BASELINE) if FROZEN_V2_BASELINE.exists() else None
    )
    base_prov["frozen_baseline_sha256"] = (
        sha256_file(FROZEN_BASELINE) if FROZEN_BASELINE.exists() else None
    )
    base_prov["qpu_jobs_submitted"] = 0
    return base_prov


# ===========================================================================
# R-NPJ-4 Worker & Runner
# ===========================================================================

def _execute_r4_task(task: dict[str, Any]) -> dict[str, Any]:
    """Top-level picklable worker for R-NPJ-4 non-ideal FDMA discrete-event runs."""
    base = replace(
        ModelConfig(),
        mesh_side=int(task["mesh_side"]),
        policy="midpoint",
        placement="free",
        classical="wired",
        excitation_rate_hz=float(task["excitation_rate_hz"]),
        deadline_s=float(task["deadline_s"]),
        memory_t2_s=0.01,
        memory_cutoff_s=0.02,
        max_attempts=1_000,
        max_events=5_000_000,
    )
    h4_cfg = H4FabricConfig(
        base=base,
        fabric_mode=str(task["fabric_mode"]),
        control_scope="multihop_end_to_end",
        radio_channels=int(task["radio_channels"]),
        hybrid_hop_threshold=int(task["hybrid_hop_threshold"]),
        herald_always_wired=True,
        background_syndrome_rate_hz=float(task["background_syndrome_rate_hz"]),
        background_packet_bits=256,
        decoder_placement="central",
        stop_background_when_quantum_done=True,
    )
    ni_cfg = NonIdealFDMAFabricConfig(
        h4_config=h4_cfg,
        rf_packet_error_rate=float(task["rf_packet_error_rate"]),
        fdma_guard_band_factor=float(task["fdma_guard_band_factor"]),
        rf_arq_timeout_s=float(task["rf_arq_timeout_s"]),
    )
    reqs = make_workload(
        int(task["mesh_side"]),
        int(task["num_requests"]),
        float(task["arrival_rate_hz"]),
        int(task["seed"]),
        float(task["deadline_s"]),
    )
    out = NonIdealFDMANetwork(ni_cfg, reqs, int(task["seed"]), run_id=str(task["run_id"]), trace=False).run()
    s = out["summary"]
    completed_latencies = {
        int(r["request_id"]): float(r["latency_s"]) for r in out["requests"] if r["completed"]
    }
    record = {
        "run_id": str(task["run_id"]),
        "evidence_class": "EC-3",
        "cell": str(task["cell"]),
        "arm": str(task["arm"]),
        "seed": int(task["seed"]),
        "mesh_side": int(task["mesh_side"]),
        "fabric_mode": str(task["fabric_mode"]),
        "radio_channels": int(s["radio_channels"]),
        "hybrid_hop_threshold": int(task["hybrid_hop_threshold"]),
        "background_syndrome_rate_hz": float(task["background_syndrome_rate_hz"]),
        "rf_packet_error_rate": float(task["rf_packet_error_rate"]),
        "fdma_guard_band_factor": float(task["fdma_guard_band_factor"]),
        "rf_arq_timeout_s": float(task["rf_arq_timeout_s"]),
        "effective_radio_rate_bps": float(s["effective_radio_rate_bps"]),
        "workload_sha256": str(s["workload_sha256"]),
        "offered": int(s["offered"]),
        "completed": int(s["completed"]),
        "quality_qualified": int(s["quality_qualified"]),
        "completed_fraction": float(s["completed"]) / float(s["offered"]),
        "qualified_fraction": float(s["quality_qualified"]) / float(s["offered"]),
        "terminal_partition": s["terminal_partition"],
        "mean_completed_latency_s": s["mean_completed_latency_s"],
        "p95_completed_latency_s": s["p95_completed_latency_s"],
        "mean_completed_process_fidelity": s["mean_completed_process_fidelity"],
        "mean_classical_msg_latency_s": s["mean_classical_msg_latency_s"],
        "mean_quantum_classical_msg_latency_s": s["mean_quantum_classical_msg_latency_s"],
        "wired_packets": int(s["wired_packets"]),
        "radio_packets": int(s["radio_packets"]),
        "rf_lost_packets": int(s["rf_lost_packets"]),
        "rf_arq_retries": int(s["rf_arq_retries"]),
        "wired_lost_packets": int(s["wired_lost_packets"]),
        "background_packets": int(s["background_packets"]),
        "native_events": int(s["native_events"]),
        "wall_time_s": float(s["wall_time_s"]),
        "resource_leaks": int(s["resource_leaks"]),
    }
    return {"record": record, "completed_latencies": completed_latencies}


def _r4_arm_name(prefix: str, p_rf: float, guard: float) -> str:
    p_tag = {0.0: "p0", 1e-3: "p1e3", 1e-2: "p1e2", 5e-2: "p5e2"}.get(p_rf, f"p{p_rf:g}")
    g_tag = f"g{int(round(guard * 100))}"
    return f"{prefix}_{p_tag}_{g_tag}"


def _build_r4_tasks(phase: str) -> tuple[list[dict[str, Any]], list[int]]:
    tasks: list[dict[str, Any]] = []
    if phase == "smoke":
        smoke_seeds = (2001, 2002)
        configs = [
            ("wired_xy", "wired_xy", 1, 3, 0.0, 1.0),
            (_r4_arm_name("fdma8", 0.0, 1.0), "hybrid_plane_sep", 8, 3, 0.0, 1.0),
            (_r4_arm_name("fdma8", 1e-3, 0.85), "hybrid_plane_sep", 8, 3, 1e-3, 0.85),
            (_r4_arm_name("fdma8", 5e-2, 0.70), "hybrid_plane_sep", 8, 3, 5e-2, 0.70),
        ]
        for seed in smoke_seeds:
            for arm, fmode, ch, d_star, p_rf, guard in configs:
                tasks.append({
                    "run_id": f"r4_smoke_m8_{arm}_s{seed}",
                    "cell": "m8_2mhz_bg50k",
                    "arm": arm,
                    "seed": seed,
                    "mesh_side": 8,
                    "num_requests": 24,
                    "excitation_rate_hz": 2_000_000.0,
                    "arrival_rate_hz": 100_000.0,
                    "deadline_s": 0.002,
                    "fabric_mode": fmode,
                    "radio_channels": ch,
                    "hybrid_hop_threshold": d_star,
                    "background_syndrome_rate_hz": 50_000.0,
                    "rf_packet_error_rate": p_rf,
                    "fdma_guard_band_factor": guard,
                    "rf_arq_timeout_s": 100e-9,
                })
        return tasks, list(smoke_seeds)

    # Confirm phase: 8x8 (CONFIRM_SEEDS, n=20, C=8, d*=3) + 16x16 (SCALE_CONFIRM_SEEDS, n=12, C=16, d*=3)
    d_star_16_c16 = analytical_hop_threshold(mesh_side=16, radio_channels=16, bits=128)
    specs = [
        ("m8_2mhz_bg50k", 8, 48, 8, 3, "fdma8", CONFIRM_SEEDS),
        ("m16_2mhz_bg50k", 16, 32, 16, d_star_16_c16, "fdma16", SCALE_CONFIRM_SEEDS),
    ]
    for cell, side, n_req, ch, d_star, prefix, seeds in specs:
        for seed in seeds:
            tasks.append({
                "run_id": f"r4_confirm_{cell}_wired_xy_s{seed}",
                "cell": cell,
                "arm": "wired_xy",
                "seed": int(seed),
                "mesh_side": side,
                "num_requests": n_req,
                "excitation_rate_hz": 2_000_000.0,
                "arrival_rate_hz": 100_000.0,
                "deadline_s": 0.002,
                "fabric_mode": "wired_xy",
                "radio_channels": 1,
                "hybrid_hop_threshold": d_star,
                "background_syndrome_rate_hz": 50_000.0,
                "rf_packet_error_rate": 0.0,
                "fdma_guard_band_factor": 1.0,
                "rf_arq_timeout_s": 100e-9,
            })
            for p_rf in R4_RF_PKT_ERROR_GRID:
                for guard in R4_GUARD_BAND_GRID:
                    arm = _r4_arm_name(prefix, p_rf, guard)
                    tasks.append({
                        "run_id": f"r4_confirm_{cell}_{arm}_s{seed}",
                        "cell": cell,
                        "arm": arm,
                        "seed": int(seed),
                        "mesh_side": side,
                        "num_requests": n_req,
                        "excitation_rate_hz": 2_000_000.0,
                        "arrival_rate_hz": 100_000.0,
                        "deadline_s": 0.002,
                        "fabric_mode": "hybrid_plane_sep",
                        "radio_channels": ch,
                        "hybrid_hop_threshold": d_star,
                        "background_syndrome_rate_hz": 50_000.0,
                        "rf_packet_error_rate": p_rf,
                        "fdma_guard_band_factor": guard,
                        "rf_arq_timeout_s": 100e-9,
                    })
    return tasks, list(CONFIRM_SEEDS)


def _run_r4_study(phase: str, out_dir: Path, workers: int, overwrite: bool) -> dict[str, Any]:
    started = time.perf_counter()
    _prepare_out_dir(out_dir, overwrite)
    n_resamples = 2_000 if phase == "smoke" else 20_000

    source_files = [
        REPO_ROOT / "v3_extensions" / "dequint_v3" / "__init__.py",
        REPO_ROOT / "v3_extensions" / "dequint_v3" / "r4_cryo_rf_nonideal.py",
        REPO_ROOT / "v3_extensions" / "scripts" / "run_r4_r5_rf_crossval.py",
    ]
    tasks, seeds = _build_r4_tasks(phase)
    preflight = _build_v3_preflight(
        study_id="EXP-NPJ-04",
        critique_id="R-NPJ-4",
        phase=phase,
        evidence_classes=["EC-6", "EC-3"],
        seeds=seeds,
        source_files=source_files,
        extra={
            "rf_packet_error_grid": list(R4_RF_PKT_ERROR_GRID),
            "fdma_guard_band_grid": list(R4_GUARD_BAND_GRID),
            "total_planned_runs": len(tasks),
        },
    )
    preflight_sha = write_json_strict(out_dir / "PREFLIGHT_FREEZE.json", preflight)

    # Part 4A: Deterministic EC-6 4 K 60 GHz Cryo-RF Link Budget Sweep
    ec6_payload = run_cryo_rf_link_budget_sweep()
    ec6_sha = write_json_strict(out_dir / "r4_cryo_rf_link_budget_ec6.json", ec6_payload)

    # Part 4B: EC-3 Non-Ideal FDMA Discrete-Event Sweep
    records: list[dict[str, Any]] = []
    completed_maps: dict[str, dict[int, float]] = {}
    if workers <= 1:
        for t in tasks:
            res = _execute_r4_task(t)
            records.append(res["record"])
            completed_maps[res["record"]["run_id"]] = res["completed_latencies"]
    else:
        with ProcessPoolExecutor(max_workers=workers) as ex:
            futs = [ex.submit(_execute_r4_task, t) for t in tasks]
            for fut in as_completed(futs):
                res = fut.result()
                records.append(res["record"])
                completed_maps[res["record"]["run_id"]] = res["completed_latencies"]

    records.sort(key=lambda r: (r["cell"], r["arm"], r["seed"]))
    raw_sha = _write_jsonl_strict(out_dir / "raw_runs.jsonl", records)

    # Verify < 300,000 events on 16x16 and 0 leaks everywhere
    max_events_16 = max((r["native_events"] for r in records if r["mesh_side"] == 16), default=0)
    total_leaks = sum(r["resource_leaks"] for r in records)
    total_wired_losses = sum(r["wired_lost_packets"] for r in records)
    if total_leaks != 0:
        raise RuntimeError(f"R-NPJ-4 resource leak detected: {total_leaks}")
    if total_wired_losses != 0:
        raise RuntimeError(f"R-NPJ-4 wired packet loss invariant violated: {total_wired_losses}")
    if max_events_16 >= 300_000:
        raise RuntimeError(f"R-NPJ-4 16x16 event ceiling exceeded: {max_events_16} >= 300,000")

    # Summary CSV
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    order: list[tuple[str, str]] = []
    for rec in records:
        k = (rec["cell"], rec["arm"])
        if k not in grouped:
            order.append(k)
        grouped[k].append(rec)

    csv_fields = [
        "evidence_class",
        "cell",
        "arm",
        "mesh_side",
        "fabric_mode",
        "radio_channels",
        "rf_packet_error_rate",
        "fdma_guard_band_factor",
        "n_seeds",
        "total_offered",
        "total_completed",
        "total_qualified",
        "completed_frac_mean",
        "qualified_frac_mean",
        "latency_us_mean",
        "latency_us_median",
        "latency_us_iqr_lo",
        "latency_us_iqr_hi",
        "latency_us_ci95_lo",
        "latency_us_ci95_hi",
        "classical_msg_ns_mean",
        "classical_msg_ns_ci95_lo",
        "classical_msg_ns_ci95_hi",
        "quantum_msg_ns_mean",
        "mean_rf_lost_packets",
        "mean_wired_lost_packets",
        "max_native_events",
        "total_resource_leaks",
    ]
    csv_path = out_dir / "summary.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=csv_fields)
        writer.writeheader()
        for cell, arm in order:
            grp = grouped[(cell, arm)]
            s0 = grp[0]
            lat_us = clustered_bootstrap_ci(
                [r["mean_completed_latency_s"] * 1e6 if r["mean_completed_latency_s"] is not None else None for r in grp],
                n_resamples=n_resamples,
                seed=BOOTSTRAP_SEED,
            )
            cmsg_ns = clustered_bootstrap_ci(
                [r["mean_classical_msg_latency_s"] * 1e9 if r["mean_classical_msg_latency_s"] is not None else None for r in grp],
                n_resamples=n_resamples,
                seed=BOOTSTRAP_SEED,
            )
            qmsg_ns = clustered_bootstrap_ci(
                [r["mean_quantum_classical_msg_latency_s"] * 1e9 if r["mean_quantum_classical_msg_latency_s"] is not None else None for r in grp],
                n_resamples=n_resamples,
                seed=BOOTSTRAP_SEED,
            )
            writer.writerow({
                "evidence_class": "EC-3",
                "cell": cell,
                "arm": arm,
                "mesh_side": s0["mesh_side"],
                "fabric_mode": s0["fabric_mode"],
                "radio_channels": s0["radio_channels"],
                "rf_packet_error_rate": _fmt_csv(s0["rf_packet_error_rate"]),
                "fdma_guard_band_factor": _fmt_csv(s0["fdma_guard_band_factor"]),
                "n_seeds": len(grp),
                "total_offered": sum(r["offered"] for r in grp),
                "total_completed": sum(r["completed"] for r in grp),
                "total_qualified": sum(r["quality_qualified"] for r in grp),
                "completed_frac_mean": _fmt_csv(float(np.mean([r["completed_fraction"] for r in grp]))),
                "qualified_frac_mean": _fmt_csv(float(np.mean([r["qualified_fraction"] for r in grp]))),
                "latency_us_mean": _fmt_csv(lat_us.mean),
                "latency_us_median": _fmt_csv(lat_us.median),
                "latency_us_iqr_lo": _fmt_csv(lat_us.iqr_lo),
                "latency_us_iqr_hi": _fmt_csv(lat_us.iqr_hi),
                "latency_us_ci95_lo": _fmt_csv(lat_us.ci95_lo),
                "latency_us_ci95_hi": _fmt_csv(lat_us.ci95_hi),
                "classical_msg_ns_mean": _fmt_csv(cmsg_ns.mean),
                "classical_msg_ns_ci95_lo": _fmt_csv(cmsg_ns.ci95_lo),
                "classical_msg_ns_ci95_hi": _fmt_csv(cmsg_ns.ci95_hi),
                "quantum_msg_ns_mean": _fmt_csv(qmsg_ns.mean),
                "mean_rf_lost_packets": _fmt_csv(float(np.mean([r["rf_lost_packets"] for r in grp]))),
                "mean_wired_lost_packets": _fmt_csv(float(np.mean([r["wired_lost_packets"] for r in grp]))),
                "max_native_events": max(r["native_events"] for r in grp),
                "total_resource_leaks": sum(r["resource_leaks"] for r in grp),
            })
    csv_sha = sha256_file(csv_path)

    # Paired contrasts vs matched wired_xy (strictly EC-3!)
    by_ca: dict[tuple[str, str], dict[int, dict[str, Any]]] = defaultdict(dict)
    cells_list: list[str] = []
    arms_by_cell: dict[str, list[str]] = defaultdict(list)
    for r in records:
        if r["cell"] not in cells_list:
            cells_list.append(r["cell"])
        if r["arm"] not in arms_by_cell[r["cell"]]:
            arms_by_cell[r["cell"]].append(r["arm"])
        by_ca[(r["cell"], r["arm"])][r["seed"]] = r

    raw_contrasts: list[PairedContrastResult] = []
    for cell in cells_list:
        if "wired_xy" not in arms_by_cell[cell]:
            continue
        wired_map = by_ca[(cell, "wired_xy")]
        for arm in arms_by_cell[cell]:
            if arm == "wired_xy":
                continue
            arm_map = by_ca[(cell, arm)]
            common_seeds = sorted(set(arm_map) & set(wired_map))
            lat_a: dict[int, float | None] = {}
            lat_b: dict[int, float | None] = {}
            tot_common = 0
            for s in common_seeds:
                ca = completed_maps[arm_map[s]["run_id"]]
                cb = completed_maps[wired_map[s]["run_id"]]
                cids = sorted(set(ca) & set(cb))
                tot_common += len(cids)
                if cids:
                    lat_a[s] = float(np.mean([ca[i] for i in cids]))
                    lat_b[s] = float(np.mean([cb[i] for i in cids]))
                else:
                    lat_a[s] = None
                    lat_b[s] = None

            raw_contrasts.append(
                paired_contrast(
                    lat_a,
                    lat_b,
                    contrast_id=f"{cell}::{arm}_vs_wired_xy::common_completed_latency_s",
                    family=f"R4_{cell}_quantum_latency",
                    metric="common_completed_latency_s",
                    arm_a=arm,
                    arm_b="wired_xy",
                    evidence_class="EC-3",
                    n_common_requests=tot_common,
                    n_resamples=n_resamples,
                    seed=BOOTSTRAP_SEED,
                )
            )
            raw_contrasts.append(
                paired_contrast(
                    {s: arm_map[s]["mean_classical_msg_latency_s"] for s in common_seeds},
                    {s: wired_map[s]["mean_classical_msg_latency_s"] for s in common_seeds},
                    contrast_id=f"{cell}::{arm}_vs_wired_xy::mean_classical_msg_latency_s",
                    family=f"R4_{cell}_classical_msg_latency",
                    metric="mean_classical_msg_latency_s",
                    arm_a=arm,
                    arm_b="wired_xy",
                    evidence_class="EC-3",
                    n_resamples=n_resamples,
                    seed=BOOTSTRAP_SEED,
                )
            )
            raw_contrasts.append(
                paired_contrast(
                    {s: arm_map[s]["mean_quantum_classical_msg_latency_s"] for s in common_seeds},
                    {s: wired_map[s]["mean_quantum_classical_msg_latency_s"] for s in common_seeds},
                    contrast_id=f"{cell}::{arm}_vs_wired_xy::mean_quantum_classical_msg_latency_s",
                    family=f"R4_{cell}_quantum_msg_latency",
                    metric="mean_quantum_classical_msg_latency_s",
                    arm_a=arm,
                    arm_b="wired_xy",
                    evidence_class="EC-3",
                    n_resamples=n_resamples,
                    seed=BOOTSTRAP_SEED,
                )
            )
            raw_contrasts.append(
                paired_contrast(
                    {s: arm_map[s]["qualified_fraction"] for s in common_seeds},
                    {s: wired_map[s]["qualified_fraction"] for s in common_seeds},
                    contrast_id=f"{cell}::{arm}_vs_wired_xy::qualified_fraction",
                    family=f"R4_{cell}_qualified_fraction",
                    metric="qualified_fraction",
                    arm_a=arm,
                    arm_b="wired_xy",
                    evidence_class="EC-3",
                    n_resamples=n_resamples,
                    seed=BOOTSTRAP_SEED,
                )
            )

    contrasts = apply_holm_bonferroni(raw_contrasts)
    q_lat_contrasts = [c for c in contrasts if c.metric == "common_completed_latency_s"]
    c_msg_contrasts = [c for c in contrasts if c.metric == "mean_classical_msg_latency_s"]
    regime_q = detect_crossover_regime(q_lat_contrasts)
    regime_msg = detect_crossover_regime(c_msg_contrasts)

    # Identify RF impairment tolerance thresholds per cell
    c_by_id = {c.contrast_id: c for c in contrasts}
    tolerance_by_cell: dict[str, Any] = {}
    neg_findings: list[dict[str, Any]] = []

    hc_fail = ec6_payload["headline_corners"]["failing_eta015_10cm_6ghz_6dbfade"]
    hc_pass = ec6_payload["headline_corners"]["closing_eta030_10cm_6ghz_6dbfade"]
    neg_findings.append({
        "id": "NEG-NPJ-04A",
        "evidence_class": "EC-6",
        "title": "Low on-chip antenna efficiency (eta_ant=0.15) fails to close 6 GHz 4 K link at 10 cm",
        "summary": (
            f"At eta_ant=0.15, r=10 cm, B=6 GHz, 6 dB cavity fade, effective SINR drops to "
            f"{hc_fail['effective_sinr_db']:.2f} dB (PER_256={hc_fail['packet_error_rate']:.3f} > 0.1), "
            f"failing uncoded link closure without eta_ant >= 0.30 (SINR={hc_pass['effective_sinr_db']:.2f} dB, "
            f"PER_256={hc_pass['packet_error_rate']:.2e}) or narrowband B=1.5 GHz / FEC."
        ),
    })

    for cell in cells_list:
        winoc_surviving: list[dict[str, Any]] = []
        winoc_lost: list[dict[str, Any]] = []
        for arm in arms_by_cell[cell]:
            if arm == "wired_xy":
                continue
            sample = next(iter(by_ca[(cell, arm)].values()))
            cq = c_by_id[f"{cell}::{arm}_vs_wired_xy::common_completed_latency_s"]
            cm = c_by_id[f"{cell}::{arm}_vs_wired_xy::mean_classical_msg_latency_s"]
            q_wins = bool(
                cq.delta_mean is not None
                and cq.delta_mean < 0.0
                and cq.delta_ci95_hi is not None
                and cq.delta_ci95_hi < 0.0
            )
            q_holm = bool(q_wins and cq.holm_p_adj is not None and cq.holm_p_adj < 0.05)
            m_wins = bool(
                cm.delta_mean is not None
                and cm.delta_mean < 0.0
                and cm.delta_ci95_hi is not None
                and cm.delta_ci95_hi < 0.0
            )
            entry = {
                "arm": arm,
                "rf_packet_error_rate": sample["rf_packet_error_rate"],
                "fdma_guard_band_factor": sample["fdma_guard_band_factor"],
                "q_delta_us": cq.delta_mean * 1e6 if cq.delta_mean is not None else None,
                "q_ci95_us": [cq.delta_ci95_lo * 1e6, cq.delta_ci95_hi * 1e6] if cq.delta_ci95_lo is not None else None,
                "q_holm_p": cq.holm_p_adj,
                "msg_delta_ns": cm.delta_mean * 1e9 if cm.delta_mean is not None else None,
                "msg_holm_p": cm.holm_p_adj,
                "quantum_winoc_dominant": q_wins,
                "quantum_holm_confirmed": q_holm,
                "classical_winoc_dominant": m_wins,
            }
            if q_wins:
                winoc_surviving.append(entry)
            else:
                winoc_lost.append(entry)
        tolerance_by_cell[cell] = {
            "surviving_quantum_crossover": winoc_surviving,
            "lost_quantum_crossover": winoc_lost,
            "max_p_pkt_rf_surviving_quantum": max(
                (e["rf_packet_error_rate"] for e in winoc_surviving), default=None
            ),
            "min_guard_factor_surviving_quantum": min(
                (e["fdma_guard_band_factor"] for e in winoc_surviving), default=None
            ),
        }
        if winoc_lost:
            worst_lost = sorted(winoc_lost, key=lambda e: (e["rf_packet_error_rate"], -e["fdma_guard_band_factor"]))[0]
            neg_findings.append({
                "id": f"NEG-NPJ-04B-{cell}",
                "evidence_class": "EC-3",
                "title": f"ARQ retries erase quantum latency crossover on {cell} at p_pkt_rf >= {worst_lost['rf_packet_error_rate']:g}",
                "summary": (
                    f"On {cell}, plane-separated FDMA loses significant negative quantum gate latency delta vs wired_xy "
                    f"at {worst_lost['arm']} (p_pkt_rf={worst_lost['rf_packet_error_rate']:g}, "
                    f"guard={worst_lost['fdma_guard_band_factor']:.2f}, q_delta={worst_lost['q_delta_us']:+.4f} us), "
                    f"confirming that 100 ns ARQ retransmissions bound the allowable uncoded RF PER."
                ),
            })

    ec6_ok = bool((not hc_fail["link_closes_per_1e3"]) and hc_pass["link_closes_per_1e3"])
    m8_tol = tolerance_by_cell.get("m8_2mhz_bg50k", {})
    ec3_survives_1e3 = any(
        e["rf_packet_error_rate"] >= 1e-3 and e["fdma_guard_band_factor"] <= 0.85
        for e in m8_tol.get("surviving_quantum_crossover", [])
    )
    kill_criteria = {
        "id": "KILL-NPJ-04",
        "passed": bool(ec6_ok and ec3_survives_1e3 and total_leaks == 0 and total_wired_losses == 0 and max_events_16 < 300_000),
        "ec6_link_closure_and_failure_corner_verified": ec6_ok,
        "ec3_survives_realistic_rf_impairment": ec3_survives_1e3,
        "zero_wired_rf_loss_verified": total_wired_losses == 0,
        "max_events_16x16": max_events_16,
        "resource_leaks": total_leaks,
        "tolerance_by_cell": tolerance_by_cell,
    }

    contrasts_sha = write_json_strict(
        out_dir / "contrasts.json",
        {
            "schema_version": V3_SCHEMA_VERSION,
            "study_id": "EXP-NPJ-04",
            "critique_id": "R-NPJ-4",
            "evidence_classes": ["EC-6", "EC-3"],
            "contrasts": [asdict(c) for c in contrasts],
            "quantum_latency_regime_summary": regime_q,
            "classical_msg_latency_regime_summary": regime_msg,
            "tolerance_by_cell": tolerance_by_cell,
            "kill_criteria": kill_criteria,
            "neg_findings": neg_findings,
        },
    )

    # Write R4_SUMMARY.md
    summary_md_lines = [
        "# R-NPJ-4 Summary — 4 K 60 GHz Cryo-RF Link Budget (`EC-6`) & Non-Ideal FDMA Sensitivity (`EC-3`)",
        "",
        f"- **Phase:** `{phase}` | **Schema:** `{V3_SCHEMA_VERSION}` | **Kill Criterion (`KILL-NPJ-04`):** `passed = {kill_criteria['passed']}`",
        f"- **Evidence Classes (non-pooled):** `EC-6` (`TRL <= 4`, analytical 4 K 60 GHz RF link budget) + `EC-3` (SeQUeNCe 1.3.0 non-ideal FDMA DES)",
        f"- **Hygiene:** `resource_leaks = {total_leaks}`, `wired_lost_packets = {total_wired_losses}`, `max_events_16x16 = {max_events_16}` (`< 300,000`), `qpu_jobs_submitted = 0`",
        "",
        "## 1. First-Principles 4 K 60 GHz Cryo-RF Link Budget (`EC-6`, `TRL <= 4`)",
        "",
        f"- Exact Callen–Welton noise temperature at `60 GHz, 4.0 K`: **`T_CW = {ec6_payload['callen_welton_60ghz_4k_k']:.3f} K`** (`+0.182 dB` above classical 4 K).",
        "- System noise temperature uses IEEE cryogenic addition `T_sys = T_CW + T_LNA = 34.171 K` (at `T_LNA = 30 K`, `NF_290K = 0.43 dB`).",
        "- Sub-gap carrier check: `60.0 GHz < 87.05 GHz` (`2 Delta_Al / h`), `sub_al_gap = True`.",
        "",
        "| Corner (`60 GHz, -10 dBm, 6 dB fade, T_LNA=30 K, B=6 GHz, QPSK, 256 b`) | `eta_ant` | `r` (cm) | `P_RX` (dBm) | Thermal SNR (dB) | Eff. SINR (dB) | EVM (%) | Uncoded BER | `PER_256` | Closes (`<=1e-3`)? |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for label, key in (
        ("Nominal midpoint", "nominal_eta030_5cm_6ghz_6dbfade"),
        ("Failing low-efficiency corner (`NEG-NPJ-04A`)", "failing_eta015_10cm_6ghz_6dbfade"),
        ("Minimum closing efficiency at 10 cm", "closing_eta030_10cm_6ghz_6dbfade"),
        ("Centritto 2025 cryo-Si benchmark at 10 cm", "centritto_eta077_10cm_6ghz_6dbfade"),
    ):
        c = ec6_payload["headline_corners"][key]
        summary_md_lines.append(
            f"| {label} | `{c['antenna_efficiency']:.2f}` | `{c['distance_cm']:.1f}` | {c['rx_power_dbm']:.2f} | "
            f"{c['thermal_snr_db']:.2f} | {c['effective_sinr_db']:.2f} | {c['evm_rms_percent']:.2f} | "
            f"{c['uncoded_ber']:.3e} | {c['packet_error_rate']:.3e} | `{c['link_closes_per_1e3']}` |"
        )

    summary_md_lines.extend([
        "",
        "## 2. Non-Ideal Plane-Separated FDMA vs. Wired XY (`EC-3`, Paired Clustered Bootstrap & Holm-Bonferroni)",
        "",
        "Negative latency delta (`< 0`) favors plane-separated FDMA; positive delta (`> 0`) favors `wired_xy`.",
        "",
        "| Cell | Arm | `p_pkt,RF` | `eta_guard` | Quantum Gate $\\Delta$ (µs) [95% CI] | Holm $p$ | Classical Msg $\\Delta$ (ns) | Holm $p$ | RF Drops/run | Quantum Regime |",
        "| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ])
    for cell in cells_list:
        for arm in arms_by_cell[cell]:
            if arm == "wired_xy":
                continue
            grp = grouped[(cell, arm)]
            s0 = grp[0]
            cq = c_by_id[f"{cell}::{arm}_vs_wired_xy::common_completed_latency_s"]
            cm = c_by_id[f"{cell}::{arm}_vs_wired_xy::mean_classical_msg_latency_s"]
            rf_drops = float(np.mean([r["rf_lost_packets"] for r in grp]))
            if cq.delta_mean is not None and cq.delta_ci95_hi is not None and cq.delta_mean < 0.0 and cq.delta_ci95_hi < 0.0:
                reg = "winoc_dominant"
            elif cq.delta_mean is not None and cq.delta_ci95_lo is not None and cq.delta_mean > 0.0 and cq.delta_ci95_lo > 0.0:
                reg = "wired_dominant"
            else:
                reg = "inconclusive"
            ci_str = f"[{cq.delta_ci95_lo*1e6:+.4f}, {cq.delta_ci95_hi*1e6:+.4f}]" if cq.delta_ci95_lo is not None else "None"
            qh_str = f"{cq.holm_p_adj:.4g}" if cq.holm_p_adj is not None else "None"
            mh_str = f"{cm.holm_p_adj:.4g}" if cm.holm_p_adj is not None else "None"
            cm_str = f"{cm.delta_mean*1e9:+.2f}" if cm.delta_mean is not None else "None"
            cq_str = f"{cq.delta_mean*1e6:+.4f}" if cq.delta_mean is not None else "None"
            summary_md_lines.append(
                f"| `{cell}` | `{arm}` | `{s0['rf_packet_error_rate']:g}` | `{s0['fdma_guard_band_factor']:.2f}` | "
                f"{cq_str} {ci_str} | {qh_str} | {cm_str} | {mh_str} | {rf_drops:.1f} | `{reg}` |"
            )

    summary_md_lines.extend(["", "## 3. Preserved Negative / Boundary Findings", ""])
    for nf in neg_findings:
        summary_md_lines.append(f"- **`{nf['id']}` (`{nf['evidence_class']}`):** *{nf['title']}* — {nf['summary']}")
    summary_md_lines.append("")

    md_text = "\n".join(summary_md_lines)
    md_path = out_dir / "R4_SUMMARY.md"
    md_path.write_text(md_text, encoding="utf-8")
    md_sha = sha256_file(md_path)
    if phase == "confirm":
        (out_dir.parent / "R4_SUMMARY.md").write_text(md_text, encoding="utf-8")

    receipt = {
        "schema_version": V3_SCHEMA_VERSION,
        "ok": True,
        "study_id": "EXP-NPJ-04",
        "critique_id": "R-NPJ-4",
        "phase": phase,
        "total_runs": len(records),
        "resource_leaks": total_leaks,
        "max_events_16x16": max_events_16,
        "wall_time_s": time.perf_counter() - started,
        "qpu_jobs_submitted": 0,
        "artifact_sha256s": {
            "PREFLIGHT_FREEZE.json": preflight_sha,
            "r4_cryo_rf_link_budget_ec6.json": ec6_sha,
            "raw_runs.jsonl": raw_sha,
            "summary.csv": csv_sha,
            "contrasts.json": contrasts_sha,
            "R4_SUMMARY.md": md_sha,
        },
    }
    write_json_strict(out_dir / "receipt.json", receipt)
    return receipt


# ===========================================================================
# R-NPJ-5b Worker & Runner (Pure-SimPy EC-3 + Native SeQUeNCe EC-4)
# ===========================================================================

def _verify_pure_simpy_subprocess_isolation() -> dict[str, Any]:
    """Run a clean Python subprocess importing and executing Pure-SimPy functions, proving zero
    `sequence`, `dequint`, or `dequint_v2` presence in `sys.modules`."""
    code = (
        "import json, sys; "
        "from dequint_v3.r5_simpy_native_crossval import ("
        "SimPyMeshParams, simpy_generate_workload, simpy_run_h1, simpy_run_h2, simpy_run_h4, compute_tost_equivalence"
        "); "
        "w, sha = simpy_generate_workload(4, 8, 20000.0, 2001, 0.005); "
        "p = SimPyMeshParams(mesh_side=4, excitation_rate_hz=200000.0, raw_bell_fidelity=0.95, deadline_s=0.005); "
        "r1 = simpy_run_h1(p, w, mode='joint_gate_plus_admission', seed=2001)['summary']; "
        "r2 = simpy_run_h2(p, w, architecture='tiered_hybrid', stage_loss_db=0.25, reconfig_delay_s=10e-9, seed=2001)['summary']; "
        "r4 = simpy_run_h4(p, w, fabric_mode='hybrid_plane_sep', control_scope='multihop_end_to_end', radio_channels=4, hybrid_hop_threshold=2, background_syndrome_rate_hz=0.0, seed=2001)['summary']; "
        "t = compute_tost_equivalence({1: 0.5, 2: 0.51}, {1: 0.5, 2: 0.5}, margin=0.03); "
        "bad = sorted(m for m in sys.modules if any(m == pkg or m.startswith(pkg + '.') for pkg in ('sequence', 'dequint', 'dequint_v2'))); "
        "print(json.dumps({'ok': len(bad) == 0, 'forbidden_loaded': bad, 'simpy_loaded': 'simpy' in sys.modules, 'leaks': r1['resource_leaks'] + r2['resource_leaks'] + r4['resource_leaks']}))"
    )
    out = subprocess.check_output([sys.executable, "-B", "-c", code], text=True)
    res = json.loads(out)
    if not res["ok"]:
        raise RuntimeError(f"Pure-SimPy zero-import isolation FAILED: {res}")
    return res


def _execute_r5_simpy_task(task: dict[str, Any]) -> dict[str, Any]:
    """Top-level picklable worker executing a Pure-SimPy H1, H2, or H4 cell."""
    study = str(task["study"])
    seed = int(task["seed"])
    params = SimPyMeshParams(**task["params"])
    workload, w_sha = simpy_generate_workload(
        params.mesh_side,
        int(task["num_requests"]),
        float(task["arrival_rate_hz"]),
        seed,
        params.deadline_s,
        skew_mode=str(task["skew_mode"]),
    )
    if study == "H1":
        out = simpy_run_h1(
            params,
            workload,
            mode=str(task["arm"]),
            seed=seed,
            policy="adaptive",
            kappa=1.1,
            fidelity_shed_tol=0.02,
            deadline_shed_gamma=0.95,
            local_cnot_error=0.0,
        )
    elif study == "H2":
        out = simpy_run_h2(
            params,
            workload,
            architecture=str(task["arm"]),
            stage_loss_db=float(task["stage_loss_db"]),
            reconfig_delay_s=float(task["reconfig_delay_s"]),
            seed=seed,
            capacity_multiplier=2,
            spillover_queue_threshold=0,
            policy="adaptive",
        )
    elif study == "H4":
        out = simpy_run_h4(
            params,
            workload,
            fabric_mode=str(task["fabric_mode"]),
            control_scope=str(task["control_scope"]),
            radio_channels=int(task["radio_channels"]),
            hybrid_hop_threshold=int(task["hybrid_hop_threshold"]),
            background_syndrome_rate_hz=float(task["background_syndrome_rate_hz"]),
            seed=seed,
            background_packet_bits=256,
            policy="midpoint",
        )
    else:
        raise ValueError(f"Unknown study {study!r}")

    s = out["summary"]
    return {
        "run_id": str(task["run_id"]),
        "evidence_class": "EC-3",
        "backend": s["backend"],
        "study": study,
        "cell": str(task["cell"]),
        "arm": str(task["arm"]),
        "seed": seed,
        "workload_sha256": w_sha,
        "offered": int(s["offered"]),
        "completed": int(s["completed"]),
        "quality_qualified": int(s["quality_qualified"]),
        "completion_rate": float(s["completion_rate"]),
        "quality_qualified_rate": float(s["quality_qualified_rate"]),
        "terminal_partition": s["terminal_partition"],
        "mean_completed_latency_s": s["mean_completed_latency_s"],
        "p95_completed_latency_s": s["p95_completed_latency_s"],
        "mean_completed_process_fidelity": s["mean_completed_process_fidelity"],
        "mean_classical_msg_latency_s": s.get("mean_classical_msg_latency_s"),
        "attempts": int(s["attempts"]),
        "consumed_pairs": int(s["consumed_pairs"]),
        "wall_time_s": float(s["wall_time_s"]),
        "resource_leaks": int(s["resource_leaks"]),
    }


def _build_r5_simpy_tasks(phase: str) -> tuple[list[dict[str, Any]], list[int]]:
    seeds = (2001, 2002) if phase == "smoke" else CONFIRM_SEEDS
    tasks: list[dict[str, Any]] = []

    # 1. Matched H1 cells: slow_lowF & fast_crossover95_congested x {always_raw, always_purify, joint_gate_plus_admission}
    h1_specs = [
        ("slow_lowF", 4, 48, 10_000.0, 20_000.0, 0.70, 0.01),
        ("fast_crossover95_congested", 4, 48, 40_000.0, 200_000.0, 0.95, 0.002),
    ]
    h1_arms = ("always_raw", "always_purify", "joint_gate_plus_admission")
    for cell, side, n_req, arr, f_ex, f0, dl in h1_specs:
        p_dict = asdict(SimPyMeshParams(mesh_side=side, excitation_rate_hz=f_ex, raw_bell_fidelity=f0, deadline_s=dl))
        for arm in h1_arms:
            for seed in seeds:
                tasks.append({
                    "run_id": f"r5_simpy_{phase}_H1_{cell}_{arm}_s{seed}",
                    "study": "H1",
                    "cell": cell,
                    "arm": arm,
                    "seed": int(seed),
                    "num_requests": n_req,
                    "arrival_rate_hz": arr,
                    "skew_mode": "uniform",
                    "params": p_dict,
                })

    # 2. Matched H2 cells: m4_2E_zipf_1.5 at {0.0, 0.25, 0.50} dB x {pure_per_link, pure_global_pool, tiered_hybrid}
    h2_specs = [
        ("m4_2E_zipf_1.5_l0p0dB", 0.0, 0.0),
        ("m4_2E_zipf_1.5_l0p25dB", 0.25, 10e-9),
        ("m4_2E_zipf_1.5_l0p5dB", 0.5, 10e-9),
    ]
    if phase == "smoke":
        h2_specs = [h2_specs[0], h2_specs[2]]
    h2_arms = ("pure_per_link", "pure_global_pool", "tiered_hybrid")
    p_h2 = asdict(SimPyMeshParams(mesh_side=4, excitation_rate_hz=20_000.0, raw_bell_fidelity=0.99, deadline_s=0.005))
    for cell, loss_db, reconfig_s in h2_specs:
        for arm in h2_arms:
            for seed in seeds:
                tasks.append({
                    "run_id": f"r5_simpy_{phase}_H2_{cell}_{arm}_s{seed}",
                    "study": "H2",
                    "cell": cell,
                    "arm": arm,
                    "seed": int(seed),
                    "num_requests": 48,
                    "arrival_rate_hz": 30_000.0,
                    "skew_mode": "zipf_1.5",
                    "stage_loss_db": loss_db,
                    "reconfig_delay_s": reconfig_s,
                    "params": p_h2,
                })

    # 3. Matched H4 cells: c05_4x4_2mhz_1hop (1-hop wired vs winoc_1ch_all) + m8_2mhz_bg50k (wired vs hybrid_plane_sep_fdma8)
    h4_specs = [
        ("c05_4x4_2mhz_1hop", 4, 48, 100_000.0, 2_000_000.0, 0.005, "h0_1hop_parity", 0.0, "wired_xy", "wired_xy", 1, 2),
        ("c05_4x4_2mhz_1hop", 4, 48, 100_000.0, 2_000_000.0, 0.005, "h0_1hop_parity", 0.0, "winoc_1ch_all", "winoc_1ch_all", 1, 2),
        ("m8_2mhz_bg50k", 8, 48, 100_000.0, 2_000_000.0, 0.002, "multihop_end_to_end", 50_000.0, "wired_xy", "wired_xy", 1, 3),
        ("m8_2mhz_bg50k", 8, 48, 100_000.0, 2_000_000.0, 0.002, "multihop_end_to_end", 50_000.0, "hybrid_plane_sep_fdma8", "hybrid_plane_sep", 8, 3),
    ]
    for cell, side, n_req, arr, f_ex, dl, scope, bg_hz, arm, fmode, ch, d_star in h4_specs:
        p_h4 = asdict(
            SimPyMeshParams(mesh_side=side, excitation_rate_hz=f_ex, raw_bell_fidelity=0.99, deadline_s=dl, max_attempts=1_000)
        )
        for seed in seeds:
            tasks.append({
                "run_id": f"r5_simpy_{phase}_H4_{cell}_{arm}_s{seed}",
                "study": "H4",
                "cell": cell,
                "arm": arm,
                "seed": int(seed),
                "num_requests": n_req,
                "arrival_rate_hz": arr,
                "skew_mode": "uniform",
                "fabric_mode": fmode,
                "control_scope": scope,
                "radio_channels": ch,
                "hybrid_hop_threshold": d_star,
                "background_syndrome_rate_hz": bg_hz,
                "params": p_h4,
            })

    return tasks, list(seeds)


def _load_frozen_confirm_records() -> dict[tuple[str, str, str, int], dict[str, Any]]:
    mapping: dict[tuple[str, str, str, int], dict[str, Any]] = {}
    files = {
        "H1": REPO_ROOT / "experiments" / "h1_v2" / "confirm" / "raw_runs.jsonl",
        "H2": REPO_ROOT / "experiments" / "h2_v2" / "confirm" / "raw_runs.jsonl",
        "H4": REPO_ROOT / "experiments" / "h4_v2" / "confirm" / "raw_runs.jsonl",
    }
    for study, path in files.items():
        if not path.is_file():
            raise FileNotFoundError(f"Missing frozen confirm baseline file: {path}")
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            if "completion_rate" not in r and "completed_fraction" in r:
                r["completion_rate"] = r["completed_fraction"]
            if "quality_qualified_rate" not in r and "qualified_fraction" in r:
                r["quality_qualified_rate"] = r["qualified_fraction"]
            mapping[(study, str(r["cell"]), str(r["arm"]), int(r["seed"]))] = r
    return mapping


def _run_r5_study(phase: str, out_dir: Path, workers: int, overwrite: bool) -> dict[str, Any]:
    started = time.perf_counter()
    _prepare_out_dir(out_dir, overwrite)
    n_resamples = 2_000 if phase == "smoke" else 20_000

    source_files = [
        REPO_ROOT / "v3_extensions" / "dequint_v3" / "__init__.py",
        REPO_ROOT / "v3_extensions" / "dequint_v3" / "r5_simpy_native_crossval.py",
        REPO_ROOT / "v3_extensions" / "scripts" / "run_r4_r5_rf_crossval.py",
    ]
    simpy_tasks, seeds = _build_r5_simpy_tasks(phase)
    preflight = _build_v3_preflight(
        study_id="EXP-NPJ-05B",
        critique_id="R-NPJ-5",
        phase=phase,
        evidence_classes=["EC-3", "EC-4"],
        seeds=seeds,
        source_files=source_files,
        extra={"planned_simpy_runs": len(simpy_tasks)},
    )
    preflight_sha = write_json_strict(out_dir / "PREFLIGHT_FREEZE.json", preflight)

    # 1. Subprocess zero-import isolation audit
    isolation_audit = _verify_pure_simpy_subprocess_isolation()

    # 2. Execute Pure-SimPy DES cross-validation (EC-3)
    simpy_records: list[dict[str, Any]] = []
    if workers <= 1:
        for t in simpy_tasks:
            simpy_records.append(_execute_r5_simpy_task(t))
    else:
        with ProcessPoolExecutor(max_workers=workers) as ex:
            futs = [ex.submit(_execute_r5_simpy_task, t) for t in simpy_tasks]
            for fut in as_completed(futs):
                simpy_records.append(fut.result())
    simpy_records.sort(key=lambda r: (r["study"], r["cell"], r["arm"], r["seed"]))

    # Match against frozen SeQUeNCe confirm raw_runs & verify 100% workload_sha256 identity!
    frozen_map = _load_frozen_confirm_records()
    simpy_grouped: dict[tuple[str, str, str], dict[int, dict[str, Any]]] = defaultdict(dict)
    frozen_grouped: dict[tuple[str, str, str], dict[int, dict[str, Any]]] = defaultdict(dict)
    for rec in simpy_records:
        key = (rec["study"], rec["cell"], rec["arm"])
        s = rec["seed"]
        simpy_grouped[key][s] = rec
        f_rec = frozen_map.get((rec["study"], rec["cell"], rec["arm"], s))
        if f_rec is None:
            raise RuntimeError(f"Missing frozen SeQUeNCe confirm record for {key} seed={s}")
        if rec["workload_sha256"] != f_rec["workload_sha256"]:
            raise RuntimeError(
                f"Workload SHA-256 mismatch on {key} seed={s}: SimPy={rec['workload_sha256']} vs Frozen={f_rec['workload_sha256']}"
            )
        frozen_grouped[key][s] = f_rec

    # Compute TOST equivalence across all matched (study, cell, arm, metric)
    tost_results: list[dict[str, Any]] = []
    paired_simpy_vs_seq_contrasts: list[PairedContrastResult] = []
    for (study, cell, arm) in sorted(simpy_grouped.keys()):
        s_map = simpy_grouped[(study, cell, arm)]
        f_map = frozen_grouped[(study, cell, arm)]
        common_s = sorted(set(s_map) & set(f_map))

        if study == "H1":
            metrics_spec = [
                ("completion_rate", 0.03, False),
                ("quality_qualified_rate", 0.03, False),
                ("mean_completed_process_fidelity", 0.005, False),
                ("mean_completed_latency_s", 0.05, True),
                ("attempts", 0.05, True),
            ]
        elif study == "H2":
            metrics_spec = [
                ("completion_rate", 0.03, False),
                ("quality_qualified_rate", 0.03, False),
                ("mean_completed_process_fidelity", 0.005, False),
                ("mean_completed_latency_s", 0.05, True),
            ]
        else:  # H4
            metrics_spec = [
                ("completion_rate", 0.03, False),
                ("mean_completed_latency_s", 0.05, True),
                ("mean_classical_msg_latency_s", 15e-9, False),
            ]

        for metric, margin, is_rel in metrics_spec:
            vals_s = {s: s_map[s].get(metric) for s in common_s}
            vals_f = {s: f_map[s].get(metric) for s in common_s}
            # Skip metrics that are all None (e.g., fidelity/latency if 0 completions)
            non_null = sum(1 for s in common_s if vals_s[s] is not None and vals_f[s] is not None)
            if non_null < 2:
                continue
            tost = compute_tost_equivalence(
                vals_s,
                vals_f,
                margin=margin,
                is_relative_margin=is_rel,
                n_resamples=n_resamples,
                seed=BOOTSTRAP_SEED,
            )
            tost_entry = {
                "evidence_class": "EC-3",
                "study": study,
                "cell": cell,
                "arm": arm,
                "metric": metric,
                **tost,
            }
            tost_results.append(tost_entry)
            paired_simpy_vs_seq_contrasts.append(
                paired_contrast(
                    vals_s,
                    vals_f,
                    contrast_id=f"simpy_vs_seq::{study}::{cell}::{arm}::{metric}",
                    family=f"R5_simpy_vs_seq_{study}",
                    metric=metric,
                    arm_a=f"simpy:{arm}",
                    arm_b=f"sequence:{arm}",
                    evidence_class="EC-3",
                    n_resamples=n_resamples,
                    seed=BOOTSTRAP_SEED,
                )
            )

    # Headline directional & significance concordance check (SimPy internal contrasts vs SeQUeNCe internal contrasts)
    concordance_specs = [
        ("H1_C10_collapse", "H1", "slow_lowF", "always_purify", "always_raw", "completion_rate", "negative"),
        ("H1_crossover95_joint_vs_raw_qual", "H1", "fast_crossover95_congested", "joint_gate_plus_admission", "always_raw", "quality_qualified_rate", "positive"),
        ("H1_crossover95_joint_vs_purify_qual", "H1", "fast_crossover95_congested", "joint_gate_plus_admission", "always_purify", "quality_qualified_rate", "positive"),
        ("H1_crossover95_joint_vs_purify_att", "H1", "fast_crossover95_congested", "joint_gate_plus_admission", "always_purify", "attempts", "negative"),
        ("H2_zipf_0dB_global_vs_link", "H2", "m4_2E_zipf_1.5_l0p0dB", "pure_global_pool", "pure_per_link", "completion_rate", "positive"),
        ("H2_zipf_0p5dB_tiered_vs_global", "H2", "m4_2E_zipf_1.5_l0p5dB", "tiered_hybrid", "pure_global_pool", "completion_rate", "positive"),
        ("H4_c05_1ch_vs_wired_msg", "H4", "c05_4x4_2mhz_1hop", "winoc_1ch_all", "wired_xy", "mean_classical_msg_latency_s", "positive"),
        ("H4_m8_fdma8_vs_wired_msg", "H4", "m8_2mhz_bg50k", "hybrid_plane_sep_fdma8", "wired_xy", "mean_classical_msg_latency_s", "negative"),
    ]
    concordance_rows: list[dict[str, Any]] = []
    policy_contrasts: list[PairedContrastResult] = []
    for cid, study, cell, arm_a, arm_b, metric, expected_sign in concordance_specs:
        if (study, cell, arm_a) not in simpy_grouped or (study, cell, arm_b) not in simpy_grouped:
            continue
        sa = {s: r[metric] for s, r in simpy_grouped[(study, cell, arm_a)].items()}
        sb = {s: r[metric] for s, r in simpy_grouped[(study, cell, arm_b)].items()}
        fa = {s: r[metric] for s, r in frozen_grouped[(study, cell, arm_a)].items()}
        fb = {s: r[metric] for s, r in frozen_grouped[(study, cell, arm_b)].items()}
        pc_s = paired_contrast(
            sa, sb, contrast_id=f"simpy::{cid}", family="R5_simpy_policy_concordance",
            metric=metric, arm_a=arm_a, arm_b=arm_b, evidence_class="EC-3",
            n_resamples=n_resamples, seed=BOOTSTRAP_SEED,
        )
        pc_f = paired_contrast(
            fa, fb, contrast_id=f"sequence::{cid}", family="R5_sequence_policy_concordance",
            metric=metric, arm_a=arm_a, arm_b=arm_b, evidence_class="EC-3",
            n_resamples=n_resamples, seed=BOOTSTRAP_SEED,
        )
        policy_contrasts.extend([pc_s, pc_f])
        sign_s = "positive" if (pc_s.delta_mean or 0.0) > 0.0 else "negative"
        sign_f = "positive" if (pc_f.delta_mean or 0.0) > 0.0 else "negative"
        concordance_rows.append({
            "contrast_id": cid,
            "evidence_class": "EC-3",
            "study": study,
            "cell": cell,
            "arm_a": arm_a,
            "arm_b": arm_b,
            "metric": metric,
            "expected_sign": expected_sign,
            "simpy_delta": pc_s.delta_mean,
            "simpy_wilcoxon_p": pc_s.wilcoxon_p,
            "sequence_delta": pc_f.delta_mean,
            "sequence_wilcoxon_p": pc_f.wilcoxon_p,
            "simpy_sign": sign_s,
            "sequence_sign": sign_f,
            "direction_concordant": bool(sign_s == sign_f == expected_sign),
        })

    # 3. Execute Native Photonic SeQUeNCe 1.3.0 Cross-Validation (EC-4, strictly serial!)
    if phase == "smoke":
        native_bk = run_native_sequence_bk_darkcount_check(
            dark_count_rates_hz=(0.0, 1e5),
            base_fidelities=(0.95,),
            trials_per_point=50,
            seed=2001,
        )
        native_meshes = {
            "m2_f99": run_native_sequence_mesh_crossval(
                mesh_side=2, num_requests=8, seeds=(2001, 2002), raw_bell_fidelity=0.99, excitation_rate_hz=200_000.0
            ),
        }
    else:
        native_bk = run_native_sequence_bk_darkcount_check(
            dark_count_rates_hz=(0.0, 1e3, 1e4, 1e5),
            base_fidelities=(0.99, 0.95, 0.90),
            trials_per_point=250,
            seed=2001,
        )
        native_meshes = {
            "m2_f99": run_native_sequence_mesh_crossval(
                mesh_side=2, num_requests=16, seeds=tuple(range(2001, 2011)), raw_bell_fidelity=0.99, excitation_rate_hz=200_000.0
            ),
            "m2_f95": run_native_sequence_mesh_crossval(
                mesh_side=2, num_requests=16, seeds=tuple(range(2001, 2011)), raw_bell_fidelity=0.95, excitation_rate_hz=200_000.0
            ),
            "m4_f99": run_native_sequence_mesh_crossval(
                mesh_side=4, num_requests=12, seeds=tuple(range(2001, 2007)), raw_bell_fidelity=0.99, excitation_rate_hz=200_000.0
            ),
            "m4_f95": run_native_sequence_mesh_crossval(
                mesh_side=4, num_requests=12, seeds=tuple(range(2001, 2007)), raw_bell_fidelity=0.95, excitation_rate_hz=200_000.0
            ),
        }

    # Combine raw_runs.jsonl with strictly segregated evidence_class labels
    native_raw_records: list[dict[str, Any]] = []
    for tag, mres in native_meshes.items():
        for row in mres["per_seed"]:
            native_raw_records.append({
                "run_id": f"r5_native_{phase}_{tag}_s{row['seed']}",
                "evidence_class": "EC-4",
                "backend": "SeQUeNCe 1.3.0 native photonic mesh",
                "study": "NATIVE_MESH",
                "cell": tag,
                "arm": "native_mesh_ec4",
                "seed": int(row["seed"]),
                "workload_sha256": row["workload_sha256"],
                "offered": int(row["offered"]),
                "completed": int(row["ec4_completed"]),
                "completion_rate": float(row["ec4_completion_rate"]),
                "mean_completed_latency_s": row["ec4_mean_latency_s"],
                "mean_completed_process_fidelity": row["ec4_mean_fidelity"],
                "ec3_ref_fidelity": row["ec3_mean_fidelity"],
                "ec4_minus_ec3_fidelity_diff": row["ec4_minus_ec3_fidelity_diff"],
                "predicted_total_fidelity_diff": row["predicted_total_fidelity_diff"],
                "residual_fidelity_diff_after_budget": row["residual_fidelity_diff_after_budget"],
                "native_photon_emissions": int(row["ec4_native_photon_emissions"]),
                "native_detector_notifications": int(row["ec4_native_detector_notifications"]),
                "storage_swap_cnots": int(row["ec4_storage_swap_cnots"]),
                "choi_trace_max_err": float(row["ec4_choi_trace_max_err"]),
                "choi_hermitian_max_err": float(row["ec4_choi_hermitian_max_err"]),
                "resource_leaks": int(row["ec4_resource_leaks"]),
            })

    all_raw = simpy_records + native_raw_records
    raw_sha = _write_jsonl_strict(out_dir / "raw_runs.jsonl", all_raw)

    total_leaks = (
        sum(r["resource_leaks"] for r in simpy_records)
        + int(native_bk["protocol_leaks"])
        + sum(int(m["resource_leaks"]) for m in native_meshes.values())
    )
    if total_leaks != 0:
        raise RuntimeError(f"R-NPJ-5b resource/protocol leaks detected: {total_leaks}")

    # Write summary.csv (segregated by evidence_class)
    csv_path = out_dir / "summary.csv"
    csv_fields = [
        "evidence_class",
        "study",
        "cell",
        "arm",
        "n_seeds",
        "completion_rate_mean",
        "completion_rate_ci95_lo",
        "completion_rate_ci95_hi",
        "quality_qualified_rate_mean",
        "latency_ms_mean",
        "latency_ms_ci95_lo",
        "latency_ms_ci95_hi",
        "process_fidelity_mean",
        "classical_msg_ns_mean",
        "total_resource_leaks",
    ]
    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=csv_fields)
        writer.writeheader()
        for (study, cell, arm) in sorted(simpy_grouped.keys()):
            grp = [simpy_grouped[(study, cell, arm)][s] for s in sorted(simpy_grouped[(study, cell, arm)])]
            cs_c = clustered_bootstrap_ci([r["completion_rate"] for r in grp], n_resamples=n_resamples, seed=BOOTSTRAP_SEED)
            cs_q = clustered_bootstrap_ci([r["quality_qualified_rate"] for r in grp], n_resamples=n_resamples, seed=BOOTSTRAP_SEED)
            cs_l = clustered_bootstrap_ci(
                [r["mean_completed_latency_s"] * 1e3 if r["mean_completed_latency_s"] is not None else None for r in grp],
                n_resamples=n_resamples,
                seed=BOOTSTRAP_SEED,
            )
            cs_f = clustered_bootstrap_ci(
                [r["mean_completed_process_fidelity"] for r in grp], n_resamples=n_resamples, seed=BOOTSTRAP_SEED
            )
            cs_m = clustered_bootstrap_ci(
                [r["mean_classical_msg_latency_s"] * 1e9 if r.get("mean_classical_msg_latency_s") is not None else None for r in grp],
                n_resamples=n_resamples,
                seed=BOOTSTRAP_SEED,
            )
            writer.writerow({
                "evidence_class": "EC-3",
                "study": study,
                "cell": cell,
                "arm": arm,
                "n_seeds": len(grp),
                "completion_rate_mean": _fmt_csv(cs_c.mean),
                "completion_rate_ci95_lo": _fmt_csv(cs_c.ci95_lo),
                "completion_rate_ci95_hi": _fmt_csv(cs_c.ci95_hi),
                "quality_qualified_rate_mean": _fmt_csv(cs_q.mean),
                "latency_ms_mean": _fmt_csv(cs_l.mean),
                "latency_ms_ci95_lo": _fmt_csv(cs_l.ci95_lo),
                "latency_ms_ci95_hi": _fmt_csv(cs_l.ci95_hi),
                "process_fidelity_mean": _fmt_csv(cs_f.mean),
                "classical_msg_ns_mean": _fmt_csv(cs_m.mean),
                "total_resource_leaks": sum(r["resource_leaks"] for r in grp),
            })
        for tag, mres in native_meshes.items():
            grp = mres["per_seed"]
            cs_c = clustered_bootstrap_ci([r["ec4_completion_rate"] for r in grp], n_resamples=n_resamples, seed=BOOTSTRAP_SEED)
            cs_l = clustered_bootstrap_ci(
                [r["ec4_mean_latency_s"] * 1e3 if r["ec4_mean_latency_s"] is not None else None for r in grp],
                n_resamples=n_resamples,
                seed=BOOTSTRAP_SEED,
            )
            cs_f = clustered_bootstrap_ci([r["ec4_mean_fidelity"] for r in grp], n_resamples=n_resamples, seed=BOOTSTRAP_SEED)
            writer.writerow({
                "evidence_class": "EC-4",
                "study": "NATIVE_MESH",
                "cell": tag,
                "arm": "native_mesh_ec4",
                "n_seeds": len(grp),
                "completion_rate_mean": _fmt_csv(cs_c.mean),
                "completion_rate_ci95_lo": _fmt_csv(cs_c.ci95_lo),
                "completion_rate_ci95_hi": _fmt_csv(cs_c.ci95_hi),
                "quality_qualified_rate_mean": "",
                "latency_ms_mean": _fmt_csv(cs_l.mean),
                "latency_ms_ci95_lo": _fmt_csv(cs_l.ci95_lo),
                "latency_ms_ci95_hi": _fmt_csv(cs_l.ci95_hi),
                "process_fidelity_mean": _fmt_csv(cs_f.mean),
                "classical_msg_ns_mean": "",
                "total_resource_leaks": int(mres["resource_leaks"]),
            })
    csv_sha = sha256_file(csv_path)

    # Write companion r5_tost_and_native_crossval.json
    n_tost_total = len(tost_results)
    n_tost_pass = sum(1 for r in tost_results if r["tost_equivalent"])
    tost_pass_rate = (n_tost_pass / n_tost_total) if n_tost_total > 0 else 0.0
    n_conc_total = len(concordance_rows)
    n_conc_pass = sum(1 for r in concordance_rows if r["direction_concordant"])
    conc_rate = (n_conc_pass / n_conc_total) if n_conc_total > 0 else 0.0

    r5_companion_sha = write_json_strict(
        out_dir / "r5_tost_and_native_crossval.json",
        {
            "schema_version": V3_SCHEMA_VERSION,
            "study_id": "EXP-NPJ-05B",
            "critique_id": "R-NPJ-5",
            "evidence_classes": ["EC-3", "EC-4"],
            "zero_import_isolation_audit": isolation_audit,
            "tost_summary": {
                "evidence_class": "EC-3",
                "total_tested_metrics": n_tost_total,
                "tost_passed_count": n_tost_pass,
                "tost_pass_rate": tost_pass_rate,
                "concordance_total": n_conc_total,
                "concordance_passed": n_conc_pass,
                "concordance_rate": conc_rate,
            },
            "tost_results": tost_results,
            "headline_policy_concordance": concordance_rows,
            "native_bk_darkcount_check": native_bk,
            "native_mesh_crossval": native_meshes,
        },
    )

    # Contrasts & kill criteria
    all_contrasts = apply_holm_bonferroni(paired_simpy_vs_seq_contrasts + policy_contrasts)
    neg_findings: list[dict[str, Any]] = []
    for r in tost_results:
        if not r["tost_equivalent"]:
            neg_findings.append({
                "id": f"NEG-NPJ-05-TOST-{r['study']}-{r['cell']}-{r['arm']}-{r['metric']}",
                "evidence_class": "EC-3",
                "title": f"TOST margin not cleared on {r['study']}/{r['cell']}/{r['arm']}/{r['metric']}",
                "summary": (
                    f"SimPy mean={r['mean_simpy']:.6g} vs SeQUeNCe mean={r['mean_sequence']:.6g} "
                    f"(delta={r['delta_mean']:+.4g}, 90% CI=[{r['ci90_lo']:+.4g}, {r['ci90_hi']:+.4g}], "
                    f"margin=+/-{r['effective_abs_margin']:.4g})."
                ),
            })
    neg_findings.append({
        "id": "NEG-NPJ-05-UPSTREAM-HOM",
        "evidence_class": "EC-4",
        "title": "Pinned SeQUeNCe 1.3.0 SingleAtomBSM omits partial two-photon HOM distinguishability",
        "summary": native_bk["upstream_model_audit"],
    })
    neg_findings.append({
        "id": "NEG-NPJ-05-EC4-SWAP-OVERHEAD",
        "evidence_class": "EC-4",
        "title": "Native photonic mesh incurs explicit 3-CNOT per-hop storage-SWAP + native BK cadence overhead vs EC-3",
        "summary": (
            "Across 2x2 and 4x4 meshes, native_mesh.py systematically exhibits lower CNOT process fidelity "
            "and longer latency than EC-3 due to 3 explicit noisy storage-SWAP CNOTs per hop (0.003/hop) "
            "plus longer native BarretKokA reset/drain attempt cadence, both accounted for quantitatively "
            "in the microscopic deviation budget."
        ),
    })

    max_choi_tr = max((m["max_choi_trace_err"] for m in native_meshes.values()), default=0.0)
    max_choi_hm = max((m["max_choi_hermitian_err"] for m in native_meshes.values()), default=0.0)
    kill_criteria = {
        "id": "KILL-NPJ-05",
        "passed": bool(
            isolation_audit["ok"]
            and total_leaks == 0
            and max_choi_tr <= 1e-9
            and max_choi_hm <= 1e-9
            and conc_rate == 1.0
            and (tost_pass_rate >= 0.90 if phase == "confirm" else True)
        ),
        "zero_import_isolation_passed": bool(isolation_audit["ok"]),
        "tost_pass_rate": tost_pass_rate,
        "tost_threshold_met": bool(tost_pass_rate >= 0.90),
        "policy_concordance_rate": conc_rate,
        "native_choi_verified": bool(max_choi_tr <= 1e-9 and max_choi_hm <= 1e-9),
        "resource_leaks": total_leaks,
    }

    contrasts_sha = write_json_strict(
        out_dir / "contrasts.json",
        {
            "schema_version": V3_SCHEMA_VERSION,
            "study_id": "EXP-NPJ-05B",
            "critique_id": "R-NPJ-5",
            "evidence_classes": ["EC-3", "EC-4"],
            "contrasts": [asdict(c) for c in all_contrasts],
            "tost_summary": {
                "total_tested": n_tost_total,
                "passed": n_tost_pass,
                "pass_rate": tost_pass_rate,
                "concordance_rate": conc_rate,
            },
            "kill_criteria": kill_criteria,
            "neg_findings": neg_findings,
        },
    )

    # Write R5_SUMMARY.md
    md_lines = [
        "# R-NPJ-5b Summary — Independent Pure-SimPy (`EC-3`) & Native Photonic SeQUeNCe (`EC-4`) Cross-Validation",
        "",
        f"- **Phase:** `{phase}` | **Schema:** `{V3_SCHEMA_VERSION}` | **Kill Criterion (`KILL-NPJ-05`):** `passed = {kill_criteria['passed']}`",
        f"- **Subprocess Zero-Import Isolation:** `ok = {isolation_audit['ok']}`, `forbidden_loaded = {isolation_audit['forbidden_loaded']}`, `simpy_loaded = {isolation_audit['simpy_loaded']}`",
        f"- **TOST Equivalence (`EC-3`):** `{n_tost_pass}/{n_tost_total}` (`{tost_pass_rate*100:.1f}%`) matched cell metrics strictly equivalent at $\\alpha=0.05$",
        f"- **Headline Policy Concordance (`EC-3`):** `{n_conc_pass}/{n_conc_total}` (`{conc_rate*100:.1f}%`) exact directional concordance across H1, H2, and H4",
        f"- **Native Photonic Audit (`EC-4`):** `protocol_leaks = {native_bk['protocol_leaks']}`, `max_choi_trace_err = {max_choi_tr:.2e}`, `max_choi_hermitian_err = {max_choi_hm:.2e}`, `resource_leaks = {total_leaks}`, `qpu_jobs_submitted = 0`",
        "",
        "## 1. Cross-Validator A: Pure-SimPy (`simpy==4.1.1`) vs. Frozen SeQUeNCe (`EC-3`, TOST Equivalence)",
        "",
        "| Study | Cell | Arm | Metric | `n` | SimPy Mean | SeQUeNCe Mean | $\\bar{\\Delta}$ | 90% CI | Margin | Wilcoxon $p$ | TOST Equiv? |",
        "| :--- | :--- | :--- | :--- | :-: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for r in tost_results:
        ci90 = f"[{r['ci90_lo']:+.4g}, {r['ci90_hi']:+.4g}]" if r["ci90_lo"] is not None else "None"
        wp = f"{r['wilcoxon_p']:.4g}" if r["wilcoxon_p"] is not None else "None"
        m_str = f"±{r['margin']*100:.1f}%" if r["is_relative_margin"] else f"±{r['margin']:.4g}"
        md_lines.append(
            f"| `{r['study']}` | `{r['cell']}` | `{r['arm']}` | `{r['metric']}` | {r['n_clusters']} | "
            f"{r['mean_simpy']:.5g} | {r['mean_sequence']:.5g} | {r['delta_mean']:+.4g} | {ci90} | {m_str} | {wp} | `{r['tost_equivalent']}` |"
        )

    md_lines.extend([
        "",
        "## 2. Headline Policy & Sign-Reversal Concordance (`EC-3`)",
        "",
        "| Contrast | Study | Cell | Metric | Expected Sign | SimPy $\\Delta$ ($p$) | SeQUeNCe $\\Delta$ ($p$) | Concordant? |",
        "| :--- | :--- | :--- | :--- | :---: | :---: | :---: | :---: |",
    ])
    for cr in concordance_rows:
        md_lines.append(
            f"| `{cr['contrast_id']}` | `{cr['study']}` | `{cr['cell']}` | `{cr['metric']}` | `{cr['expected_sign']}` | "
            f"{cr['simpy_delta']:+.4g} ({cr['simpy_wilcoxon_p']:.3g}) | {cr['sequence_delta']:+.4g} ({cr['sequence_wilcoxon_p']:.3g}) | `{cr['direction_concordant']}` |"
        )

    md_lines.extend([
        "",
        "## 3. Cross-Validator B: Native Photonic SeQUeNCe 1.3.0 (`EC-4`)",
        "",
        "### 3.1 Single-Link `SingleAtomBSM` + `Detector(dark_count)` Audit (`EC-4`)",
        "",
        "| $F_{\\text{base}}$ | $R_{\\text{dark}}$ (Hz) | Trials | $\\hat{p}_{\\text{gen}}$ [Wilson 95% CI] | R1 Pred. $p_{\\text{gen}}$ | Native $\\hat{F}_0$ | R1 Pred. $F_0$ | Photons | Detector Clicks |",
        "| :---: | :---: | :-: | :---: | :---: | :---: | :---: | --: | --: |",
    ])
    for rec in native_bk["records"]:
        nf_str = f"{rec['mean_native_fidelity']:.5f}" if rec["mean_native_fidelity"] is not None else "None"
        md_lines.append(
            f"| `{rec['base_fidelity']:.2f}` | `{rec['dark_count_rate_hz']:.0f}` | {rec['trials']} | "
            f"{rec['empirical_p_gen']:.3f} [{rec['empirical_p_gen_ci95_lo']:.3f}, {rec['empirical_p_gen_ci95_hi']:.3f}] | "
            f"{rec['r1_predicted_p_gen']:.3f} | {nf_str} | {rec['r1_predicted_fidelity']:.5f} | "
            f"{rec['native_photon_emissions']} | {rec['native_detector_clicks']} |"
        )

    md_lines.extend([
        "",
        "### 3.2 Native Photonic Multi-Core Mesh (`EC-4`) vs. Event-Network Engine (`EC-3`)",
        "",
        "| Mesh Cell | $n$ | EC-4 Comp. | EC-3 Comp. | EC-4 Fid. | EC-3 Fid. | Obs. $\\Delta F$ | Pred. Budget $\\Delta F$ (SWAP+Deph.) | Residual $\\Delta F$ | SWAP CNOTs | Native Photons | Max Choi Tr Err |",
        "| :--- | :-: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | --: | --: | :---: |",
    ])
    for tag, mres in native_meshes.items():
        sm = mres["summary"]
        md_lines.append(
            f"| `{tag}` | {mres['n_seeds']} | {sm['ec4_completion_rate_mean']*100:.1f}% | {sm['ec3_completion_rate_mean']*100:.1f}% | "
            f"{sm['ec4_mean_fidelity']:.5f} | {sm['ec3_mean_fidelity']:.5f} | {sm['ec4_minus_ec3_fidelity_diff_mean']:+.5f} | "
            f"{sm['predicted_total_fidelity_diff_mean']:+.5f} | {sm['residual_fidelity_diff_mean']:+.5f} | "
            f"{sm['total_storage_swap_cnots']} | {sm['total_native_photons']} | `{mres['max_choi_trace_err']:.2e}` |"
        )

    md_lines.extend(["", "## 4. Preserved Limitations & Negative Findings", ""])
    for nf in neg_findings:
        md_lines.append(f"- **`{nf['id']}` (`{nf['evidence_class']}`):** *{nf['title']}* — {nf['summary']}")
    md_lines.append("")

    md_text = "\n".join(md_lines)
    md_path = out_dir / "R5_SUMMARY.md"
    md_path.write_text(md_text, encoding="utf-8")
    md_sha = sha256_file(md_path)
    if phase == "confirm":
        (out_dir.parent / "R5_SUMMARY.md").write_text(md_text, encoding="utf-8")

    receipt = {
        "schema_version": V3_SCHEMA_VERSION,
        "ok": True,
        "study_id": "EXP-NPJ-05B",
        "critique_id": "R-NPJ-5",
        "phase": phase,
        "total_runs": len(all_raw),
        "simpy_ec3_runs": len(simpy_records),
        "native_ec4_mesh_runs": len(native_raw_records),
        "native_ec4_bk_trials": len(native_bk["records"]) * int(native_bk["trials_per_point"]),
        "tost_pass_rate": tost_pass_rate,
        "policy_concordance_rate": conc_rate,
        "resource_leaks": total_leaks,
        "wall_time_s": time.perf_counter() - started,
        "qpu_jobs_submitted": 0,
        "artifact_sha256s": {
            "PREFLIGHT_FREEZE.json": preflight_sha,
            "r5_tost_and_native_crossval.json": r5_companion_sha,
            "raw_runs.jsonl": raw_sha,
            "summary.csv": csv_sha,
            "contrasts.json": contrasts_sha,
            "R5_SUMMARY.md": md_sha,
        },
    }
    write_json_strict(out_dir / "receipt.json", receipt)
    return receipt


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run Wave 8 R-NPJ-4 (4 K 60 GHz Cryo-RF & Non-Ideal FDMA) and R-NPJ-5b (Pure-SimPy & Native Cross-Validation)."
    )
    parser.add_argument("--phase", choices=["smoke", "confirm"], required=True)
    parser.add_argument("--out-r4", type=Path, required=True)
    parser.add_argument("--out-r5", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()

    r4_rec = _run_r4_study(args.phase, args.out_r4, args.workers, args.overwrite)
    print(
        f"[R-NPJ-4 {args.phase}] complete: {r4_rec['total_runs']} runs, leaks={r4_rec['resource_leaks']}, "
        f"max_events_16x16={r4_rec['max_events_16x16']}, wall={r4_rec['wall_time_s']:.1f}s"
    )
    r5_rec = _run_r5_study(args.phase, args.out_r5, args.workers, args.overwrite)
    print(
        f"[R-NPJ-5b {args.phase}] complete: {r5_rec['total_runs']} runs (SimPy={r5_rec['simpy_ec3_runs']}, "
        f"NativeMesh={r5_rec['native_ec4_mesh_runs']}, NativeBK={r5_rec['native_ec4_bk_trials']}), "
        f"TOST={r5_rec['tost_pass_rate']*100:.1f}%, concordance={r5_rec['policy_concordance_rate']*100:.1f}%, "
        f"leaks={r5_rec['resource_leaks']}, wall={r5_rec['wall_time_s']:.1f}s"
    )


if __name__ == "__main__":
    main()
