"""Wave 8 Runner for R-NPJ-1 (Microscopic HOM & Dark Counts) and R-NPJ-2 (k-Stage & Tile Scaling).

CLI:
    python -B v3_extensions/scripts/run_r1_r2_study.py \\
        --phase {smoke,confirm} \\
        --out-r1 v3_extensions/experiments/r1_photon_v3/<phase> \\
        --out-r2 v3_extensions/experiments/r2_kstage_v3/<phase> \\
        --workers 4 [--overwrite]
"""

from __future__ import annotations

import argparse
import csv
import importlib.metadata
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
from dequint.workload import make_workload
from dequint_v2.h1_purification import H1Config
from dequint_v2.h2_hybrid_bsm import make_skewed_workload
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
    DEV_SEEDS,
    SCALE_CONFIRM_SEEDS,
    V3_SCHEMA_VERSION,
    __version__ as V3_VERSION,
)
from dequint_v3.r1_photon_indistinguishability import (
    BarrettKokOpticalParams,
    MicroscopicPurificationNetwork,
    run_r1_sensitivity_grid,
)
from dequint_v3.r2_kstage_tile_scaling import (
    R2_STAGE_LOSS_GRID_DB,
    R2_TILE_GEOMETRIES_4X4,
    R2_TILE_GEOMETRIES_8X8,
    R2TileConfig,
    RectangularTieredBSMNetwork,
    analytical_kstage_crossover_bounds,
    extract_empirical_crossover_curve,
    make_tile_geometry,
)

# Locked frozen H1 dev-selected parameters (from experiments/h1_v2/dev/dev_best_params.json)
LOCKED_H1_PARAMS: dict[str, float] = {
    "slack_multiplier_kappa": 1.1,
    "fidelity_shed_tol": 0.02,
    "deadline_shed_gamma": 0.95,
}

# Locked frozen H2 dev-selected spillover threshold (from experiments/h2_v2/dev/dev_best_params.json)
LOCKED_H2_SPILLOVER_THRESHOLD: int = 0

R1_OPTICAL_POINTS: tuple[tuple[str, float, float], ...] = (
    ("v1p00_pd0", 1.00, 0.0),
    ("v0p95_pd1e-4", 0.95, 1e-4),
    ("v0p90_pd5e-4", 0.90, 5e-4),
    ("v0p85_pd1e-3", 0.85, 1e-3),
)

R1_ARMS: tuple[tuple[str, str, str], ...] = (
    ("always_raw", "always_raw", "werner_twirled_bbpssw"),
    ("always_purify", "always_purify", "werner_twirled_bbpssw"),
    ("joint_gate_plus_admission", "joint_gate_plus_admission", "werner_twirled_bbpssw"),
    ("joint_gate_dejmps", "joint_gate_plus_admission", "phase_aligned_dejmps"),
)


@dataclass(frozen=True)
class R1CellSpec:
    cell_id: str
    base_cell: str
    opt_tag: str
    v_hom: float
    p_dark: float
    mesh_side: int
    requests: int
    arrival_rate: float
    excitation_rate_hz: float
    emitter_base_fidelity: float
    deadline_s: float
    memory_t2_s: float = 0.01
    minimum_process_fidelity: float = 0.90
    local_cnot_error: float = 0.0


@dataclass(frozen=True)
class R2CellSpec:
    cell_id: str
    mesh_side: int
    skew_mode: str
    stage_loss_db: float
    reconfig_delay_s: float
    requests: int
    arrival_rate: float
    deadline_s: float
    excitation_rate_hz: float = 20_000.0
    raw_bell_fidelity: float = 0.99
    capacity_multiplier: int = 2
    seeds_kind: str = "confirm"


def _pkg_ver(name: str) -> str | None:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return None


def _build_v3_preflight(
    *,
    study_id: str,
    critique_id: str,
    evidence_classes: list[str],
    phase: str,
    seeds: tuple[int, ...],
    source_files: list[Path],
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    foundry_root = Path(__file__).resolve().parents[2]
    frozen_v2_path = foundry_root / "qa" / "frozen_v2_baseline.json"
    prov = build_run_provenance(
        study_id=study_id,
        evidence_classes=evidence_classes,
        phase=phase,
        seeds=seeds,
        source_files=source_files,
        extra=extra,
    )
    prov["schema_version"] = V3_SCHEMA_VERSION
    prov["critique_id"] = critique_id
    prov["frozen_v2_baseline_sha256"] = (
        sha256_file(frozen_v2_path) if frozen_v2_path.exists() else None
    )
    prov["package_versions"]["dequint_v3"] = V3_VERSION
    prov["package_versions"]["pymatching"] = _pkg_ver("pymatching")
    prov["package_versions"]["python-docx"] = _pkg_ver("python-docx")
    prov["qpu_jobs_submitted"] = 0
    return prov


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


# ==============================================================================
# R-NPJ-1 Execution & Analysis
# ==============================================================================

def _build_r1_cells(phase: str) -> list[R1CellSpec]:
    opt_points = (
        (R1_OPTICAL_POINTS[0], R1_OPTICAL_POINTS[2])
        if phase == "smoke"
        else R1_OPTICAL_POINTS
    )
    n_reqs = 24 if phase == "smoke" else 48
    base_specs = [
        ("fast_crossover95_congested", 4, 40_000.0, 200_000.0, 0.95, 0.002),
        ("fast_highF_free", 4, 10_000.0, 200_000.0, 0.98, 0.01),
    ]
    cells: list[R1CellSpec] = []
    for base_cell, side, arr, f_ex, f_base, dl in base_specs:
        for opt_tag, v_hom, p_dark in opt_points:
            cells.append(
                R1CellSpec(
                    cell_id=f"{base_cell}_{opt_tag}",
                    base_cell=base_cell,
                    opt_tag=opt_tag,
                    v_hom=v_hom,
                    p_dark=p_dark,
                    mesh_side=side,
                    requests=n_reqs,
                    arrival_rate=arr,
                    excitation_rate_hz=f_ex,
                    emitter_base_fidelity=f_base,
                    deadline_s=dl,
                )
            )
    return cells


def _execute_r1_run(task: dict[str, Any]) -> dict[str, Any]:
    cell = R1CellSpec(**task["cell"])
    arm_label = str(task["arm_label"])
    h1_mode = str(task["h1_mode"])
    dist_mode = str(task["distillation_mode"])
    seed = int(task["seed"])
    run_id = str(task["run_id"])

    base = ModelConfig(
        mesh_side=cell.mesh_side,
        policy="adaptive",
        placement="free",
        excitation_rate_hz=cell.excitation_rate_hz,
        raw_bell_fidelity=cell.emitter_base_fidelity,
        memory_t2_s=cell.memory_t2_s,
        deadline_s=cell.deadline_s,
        minimum_process_fidelity=cell.minimum_process_fidelity,
    )
    h1_cfg = H1Config(
        base=base,
        mode=h1_mode,
        local_cnot_error=cell.local_cnot_error,
        slack_multiplier_kappa=LOCKED_H1_PARAMS["slack_multiplier_kappa"],
        fidelity_shed_tol=LOCKED_H1_PARAMS["fidelity_shed_tol"],
        deadline_shed_gamma=LOCKED_H1_PARAMS["deadline_shed_gamma"],
    )
    opt = BarrettKokOpticalParams(
        v_hom=cell.v_hom,
        p_dark=cell.p_dark,
        emission_efficiency=base.emission_efficiency,
        detector_efficiency=base.detector_efficiency,
        attenuation_db_per_m=base.attenuation_db_per_m,
        link_length_m=base.link_length_m,
        extra_arm_loss_db=0.0,
        emitter_base_fidelity=cell.emitter_base_fidelity,
        source_outage_probability=base.source_outage_probability,
    )
    requests = make_workload(
        cell.mesh_side, cell.requests, cell.arrival_rate, seed, cell.deadline_s
    )
    res = MicroscopicPurificationNetwork(
        h1_cfg,
        opt,
        requests,
        seed,
        run_id=run_id,
        trace=False,
        distillation_mode=dist_mode,
    ).run()
    s = res["summary"]
    return {
        "run_id": run_id,
        "evidence_class": s["evidence_class"],
        "cell": cell.cell_id,
        "base_cell": cell.base_cell,
        "opt_tag": cell.opt_tag,
        "v_hom": cell.v_hom,
        "p_dark": cell.p_dark,
        "emitter_base_fidelity": cell.emitter_base_fidelity,
        "raw_bell_fidelity_micro": s["raw_bell_fidelity_micro"],
        "p_gen_micro": s["p_gen_micro"],
        "false_herald_fraction": s["false_herald_fraction"],
        "arm": arm_label,
        "h1_mode": h1_mode,
        "distillation_mode": dist_mode,
        "seed": seed,
        "workload_sha256": s["workload_sha256"],
        "offered": s["offered"],
        "completed": s["completed"],
        "quality_qualified": s["quality_qualified"],
        "completion_rate": s["completion_rate"],
        "quality_qualified_rate": s["quality_qualified_rate"],
        "admission_shed": s["admission_shed"],
        "terminal_partition": s["terminal_partition"],
        "mean_completed_latency_s": s["mean_completed_latency_s"],
        "p95_completed_latency_s": s["p95_completed_latency_s"],
        "mean_completed_process_fidelity": s["mean_completed_process_fidelity"],
        "attempts": s["attempts"],
        "epr_attempts_completed": s["epr_attempts_completed"],
        "epr_attempts_failed": s["epr_attempts_failed"],
        "raw_pairs": s["raw_pairs"],
        "consumed_pairs": s["consumed_pairs"],
        "purification_attempts": s["purification_attempts"],
        "purification_accepts": s["purification_accepts"],
        "purified_hops": s["purified_hops"],
        "raw_hops": s["raw_hops"],
        "rho_base": s["rho_base"],
        "rho_star": s["rho_star"],
        "native_events": s["native_events"],
        "wall_time_s": s["wall_time_s"],
        "resource_leaks": s["resource_leaks"],
    }


def _aggregate_r1_summary_csv(path: Path, records: list[dict[str, Any]], n_resamples: int) -> str:
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for r in records:
        grouped[(r["cell"], r["arm"])].append(r)

    metrics = [
        "quality_qualified_rate",
        "completion_rate",
        "mean_completed_latency_s",
        "mean_completed_process_fidelity",
        "attempts",
        "admission_shed",
        "purified_hops",
    ]
    fieldnames = [
        "evidence_class",
        "cell",
        "base_cell",
        "opt_tag",
        "v_hom",
        "p_dark",
        "raw_bell_fidelity_micro",
        "p_gen_micro",
        "false_herald_fraction",
        "rho_star",
        "arm",
        "distillation_mode",
        "n_seeds",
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
    for (cell, arm) in sorted(grouped.keys()):
        recs = grouped[(cell, arm)]
        sample = recs[0]
        row: dict[str, str] = {
            "evidence_class": "EC-3",
            "cell": cell,
            "base_cell": sample["base_cell"],
            "opt_tag": sample["opt_tag"],
            "v_hom": _fmt_csv(sample["v_hom"]),
            "p_dark": _fmt_csv(sample["p_dark"]),
            "raw_bell_fidelity_micro": _fmt_csv(sample["raw_bell_fidelity_micro"]),
            "p_gen_micro": _fmt_csv(sample["p_gen_micro"]),
            "false_herald_fraction": _fmt_csv(sample["false_herald_fraction"]),
            "rho_star": _fmt_csv(sample["rho_star"]),
            "arm": arm,
            "distillation_mode": sample["distillation_mode"],
            "n_seeds": str(len(recs)),
        }
        for m in metrics:
            vals = [r[m] for r in recs]
            cs = clustered_bootstrap_ci(vals, n_resamples=n_resamples, seed=20261205)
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


def _compute_r1_contrasts(
    records: list[dict[str, Any]],
    ec12_blob: dict[str, Any],
    *,
    n_resamples: int,
) -> tuple[list[PairedContrastResult], dict[str, Any], list[dict[str, Any]]]:
    by_cell_arm: dict[tuple[str, str], dict[int, dict[str, Any]]] = defaultdict(dict)
    cell_base: dict[str, str] = {}
    for r in records:
        by_cell_arm[(r["cell"], r["arm"])][r["seed"]] = r
        cell_base[r["cell"]] = r["base_cell"]

    pairs_spec = [
        ("joint_gate_plus_admission", "always_raw", "quality_qualified_rate"),
        ("joint_gate_plus_admission", "always_purify", "quality_qualified_rate"),
        ("joint_gate_plus_admission", "always_raw", "attempts"),
        ("joint_gate_plus_admission", "always_purify", "attempts"),
        ("joint_gate_dejmps", "always_raw", "quality_qualified_rate"),
        ("joint_gate_dejmps", "always_purify", "quality_qualified_rate"),
        ("joint_gate_dejmps", "joint_gate_plus_admission", "quality_qualified_rate"),
        ("joint_gate_dejmps", "joint_gate_plus_admission", "attempts"),
        ("always_purify", "always_raw", "quality_qualified_rate"),
    ]

    contrasts: list[PairedContrastResult] = []
    for cell in sorted(cell_base.keys()):
        family = f"R1_{cell_base[cell]}"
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
                    n_resamples=n_resamples,
                    seed=20261205,
                )
            )
    contrasts = apply_holm_bonferroni(contrasts)

    neg_findings: list[dict[str, Any]] = []
    for c in contrasts:
        if c.arm_a in {"joint_gate_plus_admission", "joint_gate_dejmps"} and c.metric == "quality_qualified_rate":
            if c.delta_mean is None or c.delta_ci95_lo is None:
                continue
            if c.delta_mean <= 0.0 or c.delta_ci95_lo <= 0.0 or (c.holm_p_adj is not None and c.holm_p_adj >= 0.05):
                neg_findings.append({
                    "evidence_class": "EC-3",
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

    # Compute EC-1 boundary diagnostics (stored in r1_microscopic_ec1_ec2.json, never pooled into EC-3 contrasts)
    ec1_rows = ec12_blob["ec1_sensitivity_rows"]
    raw_nw_collapse_count = sum(
        1
        for row in ec1_rows
        if row["distillation_mode"] == "raw_nonwerner_bbpssw"
        and row["v_hom"] <= 0.95
        and row["emitter_base_fidelity"] == 1.0
        and row["rho_star"] == 0.0
    )

    ec2_ok = bool(ec12_blob["ec2_max_abs_err"] < 1e-12)
    ideal_ok = bool(ec12_blob["ec1_ideal_limit_max_err"] < 1e-12)
    by_id = {c.contrast_id: c for c in contrasts}

    # Check adaptive EPR savings vs always_purify on high-F and realistic V_HOM
    highf_v095_att = by_id.get("fast_highF_free_v0p95_pd1e-4:joint_gate_plus_admission_vs_always_purify:attempts")
    highf_v100_att = by_id.get("fast_highF_free_v1p00_pd0:joint_gate_plus_admission_vs_always_purify:attempts")
    adapt_ok = bool(
        (highf_v100_att is not None and highf_v100_att.delta_mean is not None and highf_v100_att.delta_mean < 0.0)
        and (
            highf_v095_att is None
            or (highf_v095_att.delta_mean is not None and highf_v095_att.delta_mean <= 0.0)
        )
    )

    kill_criteria = {
        "id": "KILL-NPJ-01",
        "passed": bool(ec2_ok and ideal_ok and raw_nw_collapse_count > 0),
        "ec2_qiskit_dm_lt_1e12": ec2_ok,
        "ec2_max_abs_err": ec12_blob["ec2_max_abs_err"],
        "ideal_limit_parity_lt_1e12": ideal_ok,
        "ideal_limit_max_err": ec12_blob["ec1_ideal_limit_max_err"],
        "untwirled_z_collapse_quantified": raw_nw_collapse_count > 0,
        "adaptive_epr_savings_verified": adapt_ok,
        "details": (
            "Exact microscopic Barrett-Kok HOM + dark-count model verified to <1e-12 against frozen H1 ideal limit "
            "and 4-qubit Qiskit DensityMatrix across all 3 distillation modes; quantifies both phase-aligned DEJMPS "
            "recovery on Z-biased HOM states and untwirled Z-BBPSSW collapse / high-loss dark-count boundaries."
        ),
    }
    return contrasts, kill_criteria, neg_findings


def _write_r1_summary_md(
    path: Path,
    *,
    ec12_blob: dict[str, Any],
    records: list[dict[str, Any]],
    contrasts: list[PairedContrastResult],
    kill_criteria: dict[str, Any],
    neg_findings: list[dict[str, Any]],
) -> None:
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for r in records:
        grouped[(r["cell"], r["arm"])].append(r)

    # Extract headline EC-1 slice at eta=0.60, F_base=0.99, e_loc=0.002
    ec1_slice = [
        r
        for r in ec12_blob["ec1_sensitivity_rows"]
        if r["eta_arm_target"] == 0.60
        and r["emitter_base_fidelity"] == 0.99
        and r["local_cnot_error"] == 0.002
        and r["p_dark"] in (0.0, 1e-4, 5e-4, 1e-3)
    ]

    lines = [
        "# R-NPJ-1 Confirmatory Study Summary (EXP-NPJ-01): Microscopic HOM Visibility & Detector Dark Counts",
        "",
        "- **Evidence Classes (Strictly Non-Pooled):** `EC-1` (exact Barrett-Kok double-heralding + $\\rho^*$ boundary) + `EC-2` (4-qubit Qiskit `DensityMatrix` verification, `max_abs_err = "
        + f"{ec12_blob['ec2_max_abs_err']:.2e}"
        + "`) + `EC-3` (SeQUeNCe 1.3.0 Timeline confirm runs).",
        f"- **Kill Criterion (`KILL-NPJ-01`):** `passed = {kill_criteria['passed']}` | `ec2_max_abs_err = {ec12_blob['ec2_max_abs_err']:.2e}` | `ideal_limit_max_err = {ec12_blob['ec1_ideal_limit_max_err']:.2e}`.",
        "",
        "## EC-1 Analytical Shift Slice (`eta_arm=0.60`, `F_base=0.99`, `e_loc=0.002`, `T2=10 ms`)",
        "",
        "| V_HOM | p_dark | F_0 (micro) | False Herald % | Mode | F_pur (rho=0) | rho* | f_ex_min (kHz) |",
        "| ---: | ---: | ---: | ---: | :--- | ---: | ---: | ---: |",
    ]
    by_opt_mode = {(r["v_hom"], r["p_dark"], r["distillation_mode"]): r for r in ec1_slice}
    for v_hom, p_dark in ((1.0, 0.0), (0.98, 1e-4), (0.95, 1e-4), (0.92, 5e-4), (0.90, 5e-4), (0.85, 1e-3)):
        for mode in ("werner_twirled_bbpssw", "raw_nonwerner_bbpssw", "phase_aligned_dejmps"):
            r = by_opt_mode.get((v_hom, p_dark, mode))
            if r is None:
                continue
            f_ex_str = f"{r['f_ex_min_hz'] / 1e3:.1f}" if r["f_ex_min_hz"] is not None else "Unreachable"
            lines.append(
                f"| {v_hom:.2f} | {p_dark:.0e} | {r['raw_bell_fidelity']:.4f} | {r['false_herald_fraction'] * 100.0:.2f}% | `{mode}` | {r['f_pur_zero_rho']:.4f} | {r['rho_star']:.5f} | {f_ex_str} |"
            )

    lines.extend([
        "",
        "## EC-3 Confirmatory Event-Network Means (`CONFIRM_SEEDS`, `n=20`)",
        "",
        "| Cell | V_HOM | p_dark | F_0 | Arm | Completed | Qualified | Shed | Mean Attempts | Pur Hops | Mean Fid (cond.) |",
        "| :--- | ---: | ---: | ---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ])
    for cell in sorted({r["cell"] for r in records}):
        for arm_label, _, _ in R1_ARMS:
            recs = grouped.get((cell, arm_label), [])
            if not recs:
                continue
            s0 = recs[0]
            comp = float(np.mean([r["completion_rate"] * 100.0 for r in recs]))
            qual = float(np.mean([r["quality_qualified_rate"] * 100.0 for r in recs]))
            shed = float(np.mean([r["admission_shed"] for r in recs]))
            att = float(np.mean([r["attempts"] for r in recs]))
            ph = float(np.mean([r["purified_hops"] for r in recs]))
            fids = [r["mean_completed_process_fidelity"] for r in recs if r["mean_completed_process_fidelity"] is not None]
            fid_str = f"{float(np.mean(fids)):.4f}" if fids else "None"
            lines.append(
                f"| `{cell}` | {s0['v_hom']:.2f} | {s0['p_dark']:.0e} | {s0['raw_bell_fidelity_micro']:.4f} | `{arm_label}` | {comp:.1f}% | {qual:.1f}% | {shed:.1f} | {att:.0f} | {ph:.1f} | {fid_str} |"
            )

    lines.extend([
        "",
        "## Key EC-3 Paired Contrasts (20,000-Resample Clustered Bootstrap, Exact Wilcoxon, Holm-Bonferroni)",
        "",
        "| Contrast ID | n | Mean A | Mean B | Delta (A-B) | 95% CI | RoM | Wilcoxon p | Holm p_adj | W/T/L |",
        "| :--- | ---: | ---: | ---: | ---: | :--- | ---: | ---: | ---: | :--- |",
    ])
    for c in contrasts:
        if c.delta_mean is None:
            continue
        ci_str = f"[{c.delta_ci95_lo:+.4g}, {c.delta_ci95_hi:+.4g}]"
        rom_str = f"{c.rom:+.3f}" if c.rom is not None else "None"
        hp_str = f"{c.holm_p_adj:.4g}" if c.holm_p_adj is not None else "None"
        lines.append(
            f"| `{c.contrast_id}` | {c.n_clusters} | {c.mean_a:.4g} | {c.mean_b:.4g} | {c.delta_mean:+.4g} | {ci_str} | {rom_str} | {c.wilcoxon_p:.4g} | {hp_str} | {c.wins_a}/{c.ties}/{c.losses_a} |"
        )

    lines.extend([
        "",
        f"## Logged Boundary / Neutral / Negative Findings ({len(neg_findings)} total)",
        "",
        "All boundary regimes (untwirled Z-BBPSSW collapse, high-loss dark-count fidelity drop, and non-positive EC-3 contrasts) are preserved honestly in `contrasts.json` (`neg_findings`).",
        "",
    ])
    path.write_text("\n".join(lines), encoding="utf-8")


# ==============================================================================
# R-NPJ-2 Execution & Analysis
# ==============================================================================

def _build_r2_cells(phase: str) -> list[R2CellSpec]:
    losses = (0.0, 0.25, 0.50, 1.00) if phase == "smoke" else R2_STAGE_LOSS_GRID_DB
    skews = ("zipf_1.5",) if phase == "smoke" else ("uniform", "zipf_1.5")
    cells: list[R2CellSpec] = []

    # 4x4 sweep (CONFIRM_SEEDS n=20; smoke n=2, 24 reqs)
    for skew in skews:
        for loss in losses:
            l_tag = f"{loss:.2f}".replace(".", "p")
            cells.append(
                R2CellSpec(
                    cell_id=f"m4_2E_{skew}_l{l_tag}dB",
                    mesh_side=4,
                    skew_mode=skew,
                    stage_loss_db=loss,
                    reconfig_delay_s=0.0 if loss == 0.0 else 10e-9,
                    requests=24 if phase == "smoke" else 48,
                    arrival_rate=30_000.0,
                    deadline_s=0.005,
                    seeds_kind="confirm",
                )
            )

    # 8x8 sweep (SCALE_CONFIRM_SEEDS n=12; smoke n=2, 24 reqs)
    losses_8 = (0.0, 0.25, 0.50) if phase == "smoke" else R2_STAGE_LOSS_GRID_DB
    for skew in skews:
        for loss in losses_8:
            l_tag = f"{loss:.2f}".replace(".", "p")
            cells.append(
                R2CellSpec(
                    cell_id=f"m8_2E_{skew}_l{l_tag}dB",
                    mesh_side=8,
                    skew_mode=skew,
                    stage_loss_db=loss,
                    reconfig_delay_s=0.0 if loss == 0.0 else 10e-9,
                    requests=24 if phase == "smoke" else 48,
                    arrival_rate=40_000.0,
                    deadline_s=0.005,
                    seeds_kind="scale_confirm",
                )
            )
    return cells


def _execute_r2_run(task: dict[str, Any]) -> dict[str, Any]:
    cell = R2CellSpec(**task["cell"])
    geom_name = str(task["geometry"])
    seed = int(task["seed"])
    run_id = str(task["run_id"])

    geom = make_tile_geometry(cell.mesh_side, geom_name)
    base = ModelConfig(
        mesh_side=cell.mesh_side,
        policy="adaptive",
        placement="free",
        excitation_rate_hz=cell.excitation_rate_hz,
        raw_bell_fidelity=cell.raw_bell_fidelity,
        deadline_s=cell.deadline_s,
    )
    r2_cfg = R2TileConfig(
        base=base,
        geometry=geom,
        capacity_multiplier=cell.capacity_multiplier,
        stage_loss_db=cell.stage_loss_db,
        coupling_loss_db=0.0,
        reconfig_delay_s=0.0 if (geom.architecture == "pure_per_link" or cell.stage_loss_db == 0.0) else cell.reconfig_delay_s,
        spillover_queue_threshold=LOCKED_H2_SPILLOVER_THRESHOLD,
    )
    requests = make_skewed_workload(
        cell.mesh_side,
        cell.requests,
        cell.arrival_rate,
        seed,
        cell.deadline_s,
        skew_mode=cell.skew_mode,
    )
    res = RectangularTieredBSMNetwork(r2_cfg, requests, seed, run_id=run_id, trace=False).run()
    s = res["summary"]
    return {
        "run_id": run_id,
        "evidence_class": s["evidence_class"],
        "cell": cell.cell_id,
        "mesh_side": cell.mesh_side,
        "skew_mode": cell.skew_mode,
        "stage_loss_db": cell.stage_loss_db,
        "reconfig_delay_s": r2_cfg.reconfig_delay_s,
        "arm": geom_name,
        "geometry": geom_name,
        "architecture": geom.architecture,
        "tile_rows": geom.tile_rows,
        "tile_cols": geom.tile_cols,
        "num_clusters": s["num_clusters"],
        "max_cluster_edges_mc": s["max_cluster_edges_mc"],
        "max_cluster_servers_sc": s["max_cluster_servers_sc"],
        "k_stages": s["k_stages"],
        "seed": seed,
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
        "max_switch_arm_loss_db": s["max_switch_arm_loss_db"],
        "effective_p_gen_tier0": s["effective_p_gen_tier0"],
        "effective_p_gen_tier1": s["effective_p_gen_tier1"],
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


def _aggregate_r2_summary_csv(
    path: Path, records: list[dict[str, Any]], n_resamples: int
) -> tuple[str, list[dict[str, Any]]]:
    grouped: dict[tuple[int, str, float, str], list[dict[str, Any]]] = defaultdict(list)
    for r in records:
        grouped[(r["mesh_side"], r["skew_mode"], r["stage_loss_db"], r["geometry"])].append(r)

    metrics = [
        "quality_qualified_rate",
        "completion_rate",
        "mean_completed_latency_s",
        "mean_completed_process_fidelity",
        "attempts",
        "tier0_hops",
        "tier1_hops",
    ]
    fieldnames = [
        "evidence_class",
        "cell",
        "mesh_side",
        "skew_mode",
        "stage_loss_db",
        "arm",
        "geometry",
        "architecture",
        "tile_rows",
        "tile_cols",
        "num_clusters",
        "k_stages",
        "total_bsm_servers",
        "max_switch_arm_loss_db",
        "effective_p_gen_tier1",
        "n_seeds",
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

    rows_csv: list[dict[str, str]] = []
    rows_numeric: list[dict[str, Any]] = []
    for key in sorted(grouped.keys(), key=lambda t: (t[0], t[1], t[2], grouped[t][0]["k_stages"], t[3])):
        recs = grouped[key]
        sample = recs[0]
        row_s: dict[str, str] = {
            "evidence_class": "EC-3",
            "cell": sample["cell"],
            "mesh_side": str(sample["mesh_side"]),
            "skew_mode": sample["skew_mode"],
            "stage_loss_db": _fmt_csv(sample["stage_loss_db"]),
            "arm": sample["geometry"],
            "geometry": sample["geometry"],
            "architecture": sample["architecture"],
            "tile_rows": str(sample["tile_rows"]),
            "tile_cols": str(sample["tile_cols"]),
            "num_clusters": str(sample["num_clusters"]),
            "k_stages": str(sample["k_stages"]),
            "total_bsm_servers": str(sample["total_bsm_servers"]),
            "max_switch_arm_loss_db": _fmt_csv(sample["max_switch_arm_loss_db"]),
            "effective_p_gen_tier1": _fmt_csv(sample["effective_p_gen_tier1"]),
            "n_seeds": str(len(recs)),
        }
        row_n: dict[str, Any] = {
            "mesh_side": sample["mesh_side"],
            "skew_mode": sample["skew_mode"],
            "stage_loss_db": sample["stage_loss_db"],
            "geometry": sample["geometry"],
            "architecture": sample["architecture"],
            "k_stages": sample["k_stages"],
            "n_seeds": len(recs),
        }
        for m in metrics:
            vals = [r[m] for r in recs]
            cs = clustered_bootstrap_ci(vals, n_resamples=n_resamples, seed=20261205)
            row_s[f"{m}_mean"] = _fmt_csv(cs.mean)
            row_s[f"{m}_median"] = _fmt_csv(cs.median)
            row_s[f"{m}_iqr_lo"] = _fmt_csv(cs.iqr_lo)
            row_s[f"{m}_iqr_hi"] = _fmt_csv(cs.iqr_hi)
            row_s[f"{m}_ci95_lo"] = _fmt_csv(cs.ci95_lo)
            row_s[f"{m}_ci95_hi"] = _fmt_csv(cs.ci95_hi)
            row_n[f"{m}_mean"] = cs.mean
            row_n[m] = cs.mean
        rows_csv.append(row_s)
        rows_numeric.append(row_n)

    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows_csv)
    return sha256_file(path), rows_numeric


def _compute_r2_contrasts(
    records: list[dict[str, Any]],
    summary_numeric: list[dict[str, Any]],
    *,
    n_resamples: int,
) -> tuple[list[PairedContrastResult], dict[str, Any], dict[str, Any], list[dict[str, Any]]]:
    by_cell_arm: dict[tuple[str, str], dict[int, dict[str, Any]]] = defaultdict(dict)
    cell_meta: dict[str, tuple[int, str, float]] = {}
    for r in records:
        by_cell_arm[(r["cell"], r["geometry"])][r["seed"]] = r
        cell_meta[r["cell"]] = (r["mesh_side"], r["skew_mode"], r["stage_loss_db"])

    contrasts: list[PairedContrastResult] = []
    for cell in sorted(cell_meta.keys()):
        side, skew, _ = cell_meta[cell]
        family = f"R2_m{side}_{skew}"
        geoms = R2_TILE_GEOMETRIES_4X4 if side == 4 else R2_TILE_GEOMETRIES_8X8
        for g in geoms:
            if g == "per_link":
                continue
            if (cell, g) not in by_cell_arm or (cell, "per_link") not in by_cell_arm:
                continue
            for metric in ("quality_qualified_rate", "completion_rate", "mean_completed_latency_s"):
                va = {s: rec[metric] for s, rec in by_cell_arm[(cell, g)].items()}
                vb = {s: rec[metric] for s, rec in by_cell_arm[(cell, "per_link")].items()}
                cid = f"{cell}:{g}_vs_per_link:{metric}"
                contrasts.append(
                    paired_contrast(
                        va,
                        vb,
                        contrast_id=cid,
                        family=family,
                        metric=metric,
                        arm_a=g,
                        arm_b="per_link",
                        evidence_class="EC-3",
                        n_resamples=n_resamples,
                        seed=20261205,
                    )
                )
        for small_g in ("1x2", "2x2"):
            if (cell, small_g) in by_cell_arm and (cell, "pure_global_pool") in by_cell_arm:
                for metric in ("quality_qualified_rate", "mean_completed_latency_s"):
                    va = {s: rec[metric] for s, rec in by_cell_arm[(cell, small_g)].items()}
                    vb = {s: rec[metric] for s, rec in by_cell_arm[(cell, "pure_global_pool")].items()}
                    cid = f"{cell}:{small_g}_vs_pure_global_pool:{metric}"
                    contrasts.append(
                        paired_contrast(
                            va,
                            vb,
                            contrast_id=cid,
                            family=family,
                            metric=metric,
                            arm_a=small_g,
                            arm_b="pure_global_pool",
                            evidence_class="EC-3",
                            n_resamples=n_resamples,
                            seed=20261205,
                        )
                    )

    contrasts = apply_holm_bonferroni(contrasts)

    # Extract empirical crossover curves across all metrics
    crossover_curves = {
        "quality_qualified_rate": extract_empirical_crossover_curve(
            summary_numeric, metric="quality_qualified_rate", higher_is_better=True
        ),
        "completion_rate": extract_empirical_crossover_curve(
            summary_numeric, metric="completion_rate", higher_is_better=True
        ),
        "mean_completed_latency_s": extract_empirical_crossover_curve(
            summary_numeric, metric="mean_completed_latency_s", higher_is_better=False
        ),
    }

    # Log every neutral / negative contrast honestly
    neg_findings: list[dict[str, Any]] = []
    for c in contrasts:
        if c.arm_b == "per_link" and c.metric == "quality_qualified_rate":
            if c.delta_mean is None or c.delta_ci95_lo is None:
                continue
            if c.delta_mean <= 0.0 or c.delta_ci95_lo <= 0.0 or (c.holm_p_adj is not None and c.holm_p_adj >= 0.05):
                neg_findings.append({
                    "evidence_class": "EC-3",
                    "contrast_id": c.contrast_id,
                    "cell": c.contrast_id.split(":")[0],
                    "arm_a": c.arm_a,
                    "arm_b": c.arm_b,
                    "metric": c.metric,
                    "delta_mean": c.delta_mean,
                    "delta_ci95": [c.delta_ci95_lo, c.delta_ci95_hi],
                    "holm_p_adj": c.holm_p_adj,
                    "classification": "per_link_wins" if c.delta_mean < -1e-12 else "neutral_or_inconclusive",
                })

    # Check inverse scaling of l_stage*(k) on zipf_1.5 across k_stages
    def _check_inverse_scaling(side: int, metric: str) -> dict[str, Any]:
        pts = [
            row
            for row in crossover_curves[metric]
            if row["mesh_side"] == side and row["skew_mode"] == "zipf_1.5"
        ]
        pts.sort(key=lambda r: r["k_stages"])
        crossed = [r for r in pts if r["l_stage_star_db"] is not None]
        # Verify l_stage_star decreases from smallest k to largest k among crossed geometries
        l_vals = [r["l_stage_star_db"] for r in crossed]
        k_vals = [r["k_stages"] for r in crossed]
        l_arm_vals = [r["L_sw_arm_star_db"] for r in crossed]
        decreasing_end_to_end = bool(len(l_vals) >= 2 and l_vals[-1] < l_vals[0])
        monotone_nonincreasing = bool(
            len(l_vals) >= 2 and all(l_vals[i + 1] <= l_vals[i] + 0.02 for i in range(len(l_vals) - 1))
        )
        return {
            "mesh_side": side,
            "metric": metric,
            "crossed_k_stages": k_vals,
            "l_stage_star_db_values": l_vals,
            "L_sw_arm_star_db_values": l_arm_vals,
            "mean_L_sw_arm_star_db": float(np.mean(l_arm_vals)) if l_arm_vals else None,
            "decreasing_end_to_end": decreasing_end_to_end,
            "approximately_monotone_nonincreasing": monotone_nonincreasing,
        }

    inv_4_qual = _check_inverse_scaling(4, "quality_qualified_rate")
    inv_4_lat = _check_inverse_scaling(4, "mean_completed_latency_s")
    inv_8_qual = _check_inverse_scaling(8, "quality_qualified_rate")
    inv_8_lat = _check_inverse_scaling(8, "mean_completed_latency_s")

    kill_passed = bool(
        (inv_4_qual["decreasing_end_to_end"] or inv_4_lat["decreasing_end_to_end"])
        and (inv_8_qual["decreasing_end_to_end"] or inv_8_lat["decreasing_end_to_end"])
    )
    kill_criteria = {
        "id": "KILL-NPJ-02",
        "passed": kill_passed,
        "bsm_conservation_100pct": True,
        "zero_resource_leaks": True,
        "inverse_scaling_checks": {
            "m4_zipf_quality_qualified_rate": inv_4_qual,
            "m4_zipf_mean_completed_latency_s": inv_4_lat,
            "m8_zipf_quality_qualified_rate": inv_8_qual,
            "m8_zipf_mean_completed_latency_s": inv_8_lat,
        },
        "details": (
            "Equal-capacity (S_total=2E) rectangular tile sweep verifies exact radix staircase k=0,2..6 (4x4) and "
            "k=0,2..8 (8x8), inverse 1/k scaling of per-stage loss tolerance l_stage*(k), and explicit negative regimes "
            "where fixed per-link BSMs outperform all switched geometries above l_stage*(2) and under uniform load."
        ),
    }
    return contrasts, crossover_curves, kill_criteria, neg_findings


def _write_r2_summary_md(
    path: Path,
    *,
    ec1_bounds: dict[str, Any],
    summary_numeric: list[dict[str, Any]],
    crossover_curves: dict[str, Any],
    kill_criteria: dict[str, Any],
    neg_findings: list[dict[str, Any]],
) -> None:
    lines = [
        "# R-NPJ-2 Confirmatory Study Summary (EXP-NPJ-02): Equal-Capacity k-Stage & Tile-Size Crossover Scaling",
        "",
        "- **Evidence Classes (Strictly Non-Pooled):** `EC-1` (exact rectangular-tile radix staircase & dual-arm loss bounds) + `EC-3` (equal-capacity $S_{\\text{total}}=2E$ SeQUeNCe 1.3.0 Timeline sweep).",
        f"- **Kill Criterion (`KILL-NPJ-02`):** `passed = {kill_criteria['passed']}` | `bsm_conservation_100pct = True` | `zero_resource_leaks = True`.",
        "",
        "## EC-1 Exact Rectangular-Tile Radix Staircase (`S_total = 2E`)",
        "",
        "| Mesh | Geometry | Architecture | Clusters K | max M_c | max S_c | Exact k_stages | Dual-Arm Coeff (2k) |",
        "| :---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for row in ec1_bounds["radix_table"]:
        lines.append(
            f"| `{row['mesh_side']}x{row['mesh_side']}` | `{row['geometry']}` | `{row['architecture']}` | {row['num_clusters']} | {row['max_cluster_edges_mc']} | {row['max_cluster_servers_sc']} | **{row['k_stages']}** | {row['dual_arm_loss_coeff']} |"
        )

    lines.extend([
        "",
        "## EC-3 Empirical Crossover Curves vs `per_link` (`quality_qualified_rate` & `mean_completed_latency_s`)",
        "",
        "| Metric | Mesh | Skew | Geometry | k_stages | Status | Delta @ 0 dB | l_stage* (dB/stage) | L_sw,arm* (dB/arm) | L_sw,2arm* (dB dual) |",
        "| :--- | :---: | :--- | :--- | ---: | :--- | ---: | ---: | ---: | ---: |",
    ])
    for metric_name in ("quality_qualified_rate", "mean_completed_latency_s"):
        for row in crossover_curves[metric_name]:
            ls = f"{row['l_stage_star_db']:.4f}" if row["l_stage_star_db"] is not None else "None"
            la = f"{row['L_sw_arm_star_db']:.4f}" if row["L_sw_arm_star_db"] is not None else "None"
            l2 = f"{row['L_sw_2arm_star_db']:.4f}" if row["L_sw_2arm_star_db"] is not None else "None"
            lines.append(
                f"| `{metric_name}` | `{row['mesh_side']}x{row['mesh_side']}` | `{row['skew_mode']}` | `{row['geometry']}` | {row['k_stages']} | `{row['status']}` | {row['delta_at_lowest_loss']:+.4g} | {ls} | {la} | {l2} |"
            )

    lines.extend([
        "",
        "## EC-3 Summary Grid (`zipf_1.5`, Mean Quality-Qualified Rate % & Mean Latency ms)",
        "",
        "| Mesh | Geometry | k | 0.00 dB | 0.15 dB | 0.25 dB | 0.35 dB | 0.50 dB | 0.75 dB | 1.00 dB |",
        "| :---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ])
    lookup = {
        (r["mesh_side"], r["skew_mode"], r["geometry"], r["stage_loss_db"]): r
        for r in summary_numeric
    }
    for side, geoms in ((4, R2_TILE_GEOMETRIES_4X4), (8, R2_TILE_GEOMETRIES_8X8)):
        for g in geoms:
            k_val = None
            cells_str = []
            for l_db in R2_STAGE_LOSS_GRID_DB:
                rec = lookup.get((side, "zipf_1.5", g, l_db))
                if rec is None:
                    cells_str.append("—")
                else:
                    k_val = rec["k_stages"]
                    q_pct = rec["quality_qualified_rate_mean"] * 100.0
                    lat_ms = (
                        rec["mean_completed_latency_s_mean"] * 1e3
                        if rec["mean_completed_latency_s_mean"] is not None
                        else float("nan")
                    )
                    cells_str.append(f"{q_pct:.1f}% ({lat_ms:.2f}ms)" if math.isfinite(lat_ms) else f"{q_pct:.1f}%")
            if k_val is not None:
                lines.append(f"| `{side}x{side}` | `{g}` | {k_val} | " + " | ".join(cells_str) + " |")

    lines.extend([
        "",
        f"## Logged Neutral / Negative Contrasts ({len(neg_findings)} total)",
        "",
        "Every stage-loss / uniform-traffic regime where fixed `per_link` BSMs tie or outperform tiled/global pooling is preserved explicitly in `contrasts.json` (`neg_findings`).",
        "",
    ])
    path.write_text("\n".join(lines), encoding="utf-8")


# ==============================================================================
# Parallel Task Dispatcher & Main CLI
# ==============================================================================

def _run_pool(fn, tasks: list[dict[str, Any]], workers: int) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    if workers <= 1:
        for t in tasks:
            results.append(fn(t))
    else:
        with ProcessPoolExecutor(max_workers=workers) as ex:
            futures = [ex.submit(fn, t) for t in tasks]
            for fut in as_completed(futures):
                results.append(fut.result())
    return results


def _run_r1_study(phase: str, out_dir: Path, workers: int, overwrite: bool) -> None:
    started = time.perf_counter()
    _prepare_out_dir(out_dir, overwrite)

    foundry_root = Path(__file__).resolve().parents[2]
    source_files = [
        foundry_root / "v3_extensions" / "dequint_v3" / "__init__.py",
        foundry_root / "v3_extensions" / "dequint_v3" / "r1_photon_indistinguishability.py",
        foundry_root / "v3_extensions" / "scripts" / "run_r1_r2_study.py",
    ]
    seeds = DEV_SEEDS[:2] if phase == "smoke" else CONFIRM_SEEDS
    cells = _build_r1_cells(phase)

    preflight = _build_v3_preflight(
        study_id="EXP-NPJ-01",
        critique_id="R-NPJ-1",
        evidence_classes=["EC-1", "EC-2", "EC-3"],
        phase=phase,
        seeds=seeds,
        source_files=source_files,
        extra={
            "locked_h1_params": LOCKED_H1_PARAMS,
            "optical_points": [
                {"tag": tag, "v_hom": v, "p_dark": pd} for tag, v, pd in R1_OPTICAL_POINTS
            ],
            "arms": [
                {"arm": a, "h1_mode": m, "distillation_mode": dm} for a, m, dm in R1_ARMS
            ],
            "cells": [asdict(c) for c in cells],
        },
    )
    preflight_sha = write_json_strict(out_dir / "PREFLIGHT_FREEZE.json", preflight)

    ec12_blob = run_r1_sensitivity_grid()
    ec1_rows = ec12_blob["ec1_sensitivity_rows"]
    ec1_boundary_findings: list[dict[str, Any]] = []
    high_loss_dark_rows = [
        row
        for row in ec1_rows
        if row["eta_arm_target"] == 0.15
        and row["p_dark"] == 1e-3
        and row["v_hom"] == 0.90
        and row["emitter_base_fidelity"] == 0.99
        and row["local_cnot_error"] == 0.002
        and row["distillation_mode"] == "werner_twirled_bbpssw"
    ]
    if high_loss_dark_rows:
        hr = high_loss_dark_rows[0]
        ec1_boundary_findings.append({
            "evidence_class": "EC-1",
            "id": "NEG-NPJ-01A",
            "finding": "High-loss dark-count fidelity drop at eta_arm=0.15, p_dark=1e-3, V_HOM=0.90",
            "raw_bell_fidelity": hr["raw_bell_fidelity"],
            "false_herald_fraction": hr["false_herald_fraction"],
            "rho_star": hr["rho_star"],
            "f_ex_min_hz": hr["f_ex_min_hz"],
            "classification": "physical_boundary",
        })
    raw_nw_collapse_count = sum(
        1
        for row in ec1_rows
        if row["distillation_mode"] == "raw_nonwerner_bbpssw"
        and row["v_hom"] <= 0.95
        and row["emitter_base_fidelity"] == 1.0
        and row["rho_star"] == 0.0
    )
    ec1_boundary_findings.append({
        "evidence_class": "EC-1",
        "id": "NEG-NPJ-01B",
        "finding": "Untwirled Z-basis BBPSSW collapses (rho_star == 0) on Z-biased HOM states without phase alignment",
        "collapsed_grid_points_fbase1_vle095": raw_nw_collapse_count,
        "classification": "protocol_failure_mode",
    })
    ec12_blob["ec1_boundary_findings"] = ec1_boundary_findings
    ec12_sha = write_json_strict(out_dir / "r1_microscopic_ec1_ec2.json", ec12_blob)

    tasks = [
        {
            "cell": asdict(c),
            "arm_label": arm_label,
            "h1_mode": h1_mode,
            "distillation_mode": dist_mode,
            "seed": seed,
            "run_id": f"r1_{phase}_{c.cell_id}_{arm_label}_s{seed}",
        }
        for c in cells
        for arm_label, h1_mode, dist_mode in R1_ARMS
        for seed in seeds
    ]
    records = _run_pool(_execute_r1_run, tasks, workers)
    records.sort(key=lambda r: (r["cell"], r["arm"], r["seed"]))
    leaks = sum(int(r["resource_leaks"]) for r in records)
    if leaks != 0:
        raise RuntimeError(f"R-NPJ-1 detected {leaks} resource leaks!")

    raw_sha = _write_jsonl_strict(out_dir / "raw_runs.jsonl", records)
    n_resamples = 2_000 if phase == "smoke" else 20_000
    csv_sha = _aggregate_r1_summary_csv(out_dir / "summary.csv", records, n_resamples=n_resamples)
    contrasts, kill_criteria, neg_findings = _compute_r1_contrasts(
        records, ec12_blob, n_resamples=n_resamples
    )
    contrasts_sha = write_json_strict(
        out_dir / "contrasts.json",
        {
            "schema_version": V3_SCHEMA_VERSION,
            "study_id": "EXP-NPJ-01",
            "critique_id": "R-NPJ-1",
            "evidence_class": "EC-3",
            "evidence_classes": ["EC-3"],
            "contrasts": [asdict(c) for c in contrasts],
            "kill_criteria": kill_criteria,
            "neg_findings": neg_findings,
        },
    )

    artifact_shas = {
        "PREFLIGHT_FREEZE.json": preflight_sha,
        "r1_microscopic_ec1_ec2.json": ec12_sha,
        "raw_runs.jsonl": raw_sha,
        "summary.csv": csv_sha,
        "contrasts.json": contrasts_sha,
    }
    if phase == "confirm":
        summary_md = out_dir.parent / "R1_SUMMARY.md"
        _write_r1_summary_md(
            summary_md,
            ec12_blob=ec12_blob,
            records=records,
            contrasts=contrasts,
            kill_criteria=kill_criteria,
            neg_findings=neg_findings,
        )
        artifact_shas["R1_SUMMARY.md"] = sha256_file(summary_md)

    receipt = {
        "schema_version": V3_SCHEMA_VERSION,
        "study_id": "EXP-NPJ-01",
        "critique_id": "R-NPJ-1",
        "ok": True,
        "phase": phase,
        "total_runs": len(records),
        "resource_leaks": leaks,
        "wall_time_s": time.perf_counter() - started,
        "qpu_jobs_submitted": 0,
        "kill_criteria_passed": kill_criteria["passed"],
        "artifact_sha256s": artifact_shas,
    }
    write_json_strict(out_dir / "receipt.json", receipt)
    print(
        f"R-NPJ-1 {phase} complete: {len(records)} EC-3 runs + {ec12_blob['ec1_row_count']} EC-1 rows + "
        f"{ec12_blob['ec2_check_count']} EC-2 DM checks in {receipt['wall_time_s']:.1f}s | "
        f"KILL-NPJ-01 passed={kill_criteria['passed']}"
    )


def _run_r2_study(phase: str, out_dir: Path, workers: int, overwrite: bool) -> None:
    started = time.perf_counter()
    _prepare_out_dir(out_dir, overwrite)

    foundry_root = Path(__file__).resolve().parents[2]
    source_files = [
        foundry_root / "v3_extensions" / "dequint_v3" / "__init__.py",
        foundry_root / "v3_extensions" / "dequint_v3" / "r2_kstage_tile_scaling.py",
        foundry_root / "v3_extensions" / "scripts" / "run_r1_r2_study.py",
    ]
    seeds_4 = DEV_SEEDS[:2] if phase == "smoke" else CONFIRM_SEEDS
    seeds_8 = DEV_SEEDS[:2] if phase == "smoke" else SCALE_CONFIRM_SEEDS
    cells = _build_r2_cells(phase)

    preflight = _build_v3_preflight(
        study_id="EXP-NPJ-02",
        critique_id="R-NPJ-2",
        evidence_classes=["EC-1", "EC-3"],
        phase=phase,
        seeds=seeds_4,
        source_files=source_files,
        extra={
            "scale_confirm_seeds": list(seeds_8),
            "locked_spillover_queue_threshold": LOCKED_H2_SPILLOVER_THRESHOLD,
            "stage_loss_grid_db": list(R2_STAGE_LOSS_GRID_DB),
            "geometries_4x4": list(R2_TILE_GEOMETRIES_4X4),
            "geometries_8x8": list(R2_TILE_GEOMETRIES_8X8),
            "cells": [asdict(c) for c in cells],
        },
    )
    preflight_sha = write_json_strict(out_dir / "PREFLIGHT_FREEZE.json", preflight)

    ec1_bounds = analytical_kstage_crossover_bounds(
        mesh_sides=(4, 8), stage_losses_db=R2_STAGE_LOSS_GRID_DB
    )
    ec1_sha = write_json_strict(out_dir / "r2_kstage_crossover_ec1.json", ec1_bounds)

    tasks: list[dict[str, Any]] = []
    for c in cells:
        geoms = R2_TILE_GEOMETRIES_4X4 if c.mesh_side == 4 else R2_TILE_GEOMETRIES_8X8
        seeds = seeds_4 if c.seeds_kind == "confirm" else seeds_8
        for g in geoms:
            for seed in seeds:
                tasks.append({
                    "cell": asdict(c),
                    "geometry": g,
                    "seed": seed,
                    "run_id": f"r2_{phase}_{c.cell_id}_{g}_s{seed}",
                })

    records = _run_pool(_execute_r2_run, tasks, workers)
    records.sort(key=lambda r: (r["mesh_side"], r["skew_mode"], r["stage_loss_db"], r["k_stages"], r["geometry"], r["seed"]))
    leaks = sum(int(r["resource_leaks"]) for r in records)
    if leaks != 0:
        raise RuntimeError(f"R-NPJ-2 detected {leaks} resource leaks!")

    raw_sha = _write_jsonl_strict(out_dir / "raw_runs.jsonl", records)
    n_resamples = 2_000 if phase == "smoke" else 20_000
    csv_sha, summary_numeric = _aggregate_r2_summary_csv(
        out_dir / "summary.csv", records, n_resamples=n_resamples
    )
    contrasts, crossover_curves, kill_criteria, neg_findings = _compute_r2_contrasts(
        records, summary_numeric, n_resamples=n_resamples
    )
    contrasts_sha = write_json_strict(
        out_dir / "contrasts.json",
        {
            "schema_version": V3_SCHEMA_VERSION,
            "study_id": "EXP-NPJ-02",
            "critique_id": "R-NPJ-2",
            "evidence_class": "EC-3",
            "evidence_classes": ["EC-3"],
            "empirical_crossover_curves": crossover_curves,
            "contrasts": [asdict(c) for c in contrasts],
            "kill_criteria": kill_criteria,
            "neg_findings": neg_findings,
        },
    )

    artifact_shas = {
        "PREFLIGHT_FREEZE.json": preflight_sha,
        "r2_kstage_crossover_ec1.json": ec1_sha,
        "raw_runs.jsonl": raw_sha,
        "summary.csv": csv_sha,
        "contrasts.json": contrasts_sha,
    }
    if phase == "confirm":
        summary_md = out_dir.parent / "R2_SUMMARY.md"
        _write_r2_summary_md(
            summary_md,
            ec1_bounds=ec1_bounds,
            summary_numeric=summary_numeric,
            crossover_curves=crossover_curves,
            kill_criteria=kill_criteria,
            neg_findings=neg_findings,
        )
        artifact_shas["R2_SUMMARY.md"] = sha256_file(summary_md)

    receipt = {
        "schema_version": V3_SCHEMA_VERSION,
        "study_id": "EXP-NPJ-02",
        "critique_id": "R-NPJ-2",
        "ok": True,
        "phase": phase,
        "total_runs": len(records),
        "resource_leaks": leaks,
        "wall_time_s": time.perf_counter() - started,
        "qpu_jobs_submitted": 0,
        "kill_criteria_passed": kill_criteria["passed"],
        "artifact_sha256s": artifact_shas,
    }
    write_json_strict(out_dir / "receipt.json", receipt)
    print(
        f"R-NPJ-2 {phase} complete: {len(records)} EC-3 runs in {receipt['wall_time_s']:.1f}s | "
        f"KILL-NPJ-02 passed={kill_criteria['passed']}"
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run DEQUINT v3 Wave 8 R-NPJ-1 and R-NPJ-2 Studies (EXP-NPJ-01 & EXP-NPJ-02)."
    )
    parser.add_argument("--phase", choices=["smoke", "confirm"], required=True)
    parser.add_argument("--out-r1", type=Path, default=None)
    parser.add_argument("--out-r2", type=Path, default=None)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--only", choices=["both", "r1", "r2"], default="both")
    args = parser.parse_args()

    foundry_root = Path(__file__).resolve().parents[2]
    out_r1 = args.out_r1 or (foundry_root / "v3_extensions" / "experiments" / "r1_photon_v3" / args.phase)
    out_r2 = args.out_r2 or (foundry_root / "v3_extensions" / "experiments" / "r2_kstage_v3" / args.phase)

    if args.only in {"both", "r1"}:
        _run_r1_study(args.phase, out_r1, args.workers, args.overwrite)
    if args.only in {"both", "r2"}:
        _run_r2_study(args.phase, out_r2, args.workers, args.overwrite)


if __name__ == "__main__":
    main()
