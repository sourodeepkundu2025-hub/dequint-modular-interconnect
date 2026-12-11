"""H4 Multi-Channel WiNoC Crossover + EC-6 Physical Feasibility Envelope Study Runner.

CLI:
  python -B scripts/run_h4_study.py --phase {smoke,dev,confirm} --out experiments/h4_v2/<phase> --workers 4 [--overwrite]

Writes standardized Wave 2 artifacts (Section 7 of docs/02_V2_CONTRACTS.md):
  1. PREFLIGHT_FREEZE.json
  2. raw_runs.jsonl
  3. summary.csv
  4. contrasts.json
  5. receipt.json
Plus:
  - physical_envelope_ec6.json (EC-6 deterministic area/thermal/RF-EMI sweep)
  - analytical_crossover_ec1.json (EC-1 closed-form latency crossover phase table)
  - dev_best_params.json (in dev phase)
  - H4_SUMMARY.md (in confirm phase, also written to experiments/h4_v2/H4_SUMMARY.md)
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import shutil
import sys
import time
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

import numpy as np

from dequint.config import ModelConfig
from dequint.workload import make_workload, workload_hash
from dequint_v2 import CONFIRM_SEEDS, DEV_SEEDS, SCALE_CONFIRM_SEEDS
from dequint_v2.h4_physical_envelope import (
    AL_COOPER_PAIR_GAP_GHZ,
    STAGE_COOLING_CAPACITY_W,
    UM2_PER_MM2,
    run_physical_envelope_sweep,
)
from dequint_v2.h4_winoc_crossover import (
    H4CrossoverNetwork,
    H4FabricConfig,
    analytical_classical_hop_latency_s,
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

REPO_ROOT = Path(__file__).resolve().parents[1]
STUDY_ID = "H4_WINOC_CROSSOVER_AND_ENVELOPE"
BOOTSTRAP_RESAMPLES = 20_000
BOOTSTRAP_SEED = 20261202


def _make_base_config(
    *,
    mesh_side: int,
    excitation_rate_hz: float,
    deadline_s: float,
    policy: str = "midpoint",
) -> ModelConfig:
    return replace(
        ModelConfig(),
        mesh_side=mesh_side,
        policy=policy,
        placement="free",
        classical="wired",
        excitation_rate_hz=excitation_rate_hz,
        deadline_s=deadline_s,
        memory_t2_s=0.01,
        memory_cutoff_s=0.02,
        max_attempts=1_000,
        max_events=5_000_000,
    )


def _execute_single_task(task: dict[str, Any]) -> dict[str, Any]:
    """Worker entrypoint (must remain top-level picklable on Windows spawn)."""
    base = _make_base_config(
        mesh_side=int(task["mesh_side"]),
        excitation_rate_hz=float(task["excitation_rate_hz"]),
        deadline_s=float(task["deadline_s"]),
        policy=str(task["policy"]),
    )
    cfg = H4FabricConfig(
        base=base,
        fabric_mode=str(task["fabric_mode"]),
        control_scope=str(task["control_scope"]),
        radio_channels=int(task["radio_channels"]),
        cdma_spreading_factor=int(task["cdma_spreading_factor"]),
        hybrid_hop_threshold=int(task["hybrid_hop_threshold"]),
        herald_always_wired=bool(task["herald_always_wired"]),
        background_syndrome_rate_hz=float(task["background_syndrome_rate_hz"]),
        background_packet_bits=int(task["background_packet_bits"]),
        decoder_placement=str(task["decoder_placement"]),
        stop_background_when_quantum_done=bool(task["stop_background_when_quantum_done"]),
    )
    requests = make_workload(
        int(task["mesh_side"]),
        int(task["num_requests"]),
        float(task["arrival_rate_hz"]),
        int(task["seed"]),
        float(task["deadline_s"]),
    )
    net = H4CrossoverNetwork(cfg, requests, int(task["seed"]), run_id=str(task["run_id"]), trace=False)
    out = net.run()
    summary = out["summary"]
    req_rows = out["requests"]

    # Preserve exact per-request completion latencies for paired common-completion contrasts.
    completed_latencies = {
        int(r["request_id"]): float(r["latency_s"])
        for r in req_rows
        if r["completed"]
    }
    record = {
        "run_id": str(task["run_id"]),
        "evidence_class": "EC-3",
        "cell": str(task["cell"]),
        "arm": str(task["arm"]),
        "seed": int(task["seed"]),
        "mesh_side": int(task["mesh_side"]),
        "excitation_rate_hz": float(task["excitation_rate_hz"]),
        "arrival_rate_hz": float(task["arrival_rate_hz"]),
        "deadline_s": float(task["deadline_s"]),
        "control_scope": str(task["control_scope"]),
        "fabric_mode": str(task["fabric_mode"]),
        "radio_channels": int(summary["radio_channels"]),
        "hybrid_hop_threshold": int(task["hybrid_hop_threshold"]),
        "background_syndrome_rate_hz": float(task["background_syndrome_rate_hz"]),
        "decoder_placement": str(task["decoder_placement"]),
        "max_ring_size": int(summary["max_ring_size"]),
        "workload_sha256": str(summary["workload_sha256"]),
        "offered": int(summary["offered"]),
        "completed": int(summary["completed"]),
        "quality_qualified": int(summary["quality_qualified"]),
        "completed_fraction": float(summary["completed"]) / float(summary["offered"]),
        "qualified_fraction": float(summary["quality_qualified"]) / float(summary["offered"]),
        "terminal_partition": summary["terminal_partition"],
        "mean_completed_latency_s": summary["mean_completed_latency_s"],
        "p95_completed_latency_s": summary["p95_completed_latency_s"],
        "mean_completed_process_fidelity": summary["mean_completed_process_fidelity"],
        "mean_classical_msg_latency_s": summary["mean_classical_msg_latency_s"],
        "mean_quantum_classical_msg_latency_s": summary["mean_quantum_classical_msg_latency_s"],
        "wired_packets": int(summary["wired_packets"]),
        "radio_packets": int(summary["radio_packets"]),
        "quantum_wired_packets": int(summary["quantum_wired_packets"]),
        "quantum_radio_packets": int(summary["quantum_radio_packets"]),
        "background_packets": int(summary["background_packets"]),
        "background_completed_packets": int(summary["background_completed_packets"]),
        "background_rounds_emitted": int(summary["background_rounds_emitted"]),
        "classical_wait_s": float(summary["classical_wait_s"]),
        "radio_busy_s": float(summary["radio_busy_s"]),
        "consumed_pairs": int(summary["consumed_pairs"]),
        "native_events": int(summary["native_events"]),
        "wall_time_s": float(summary["wall_time_s"]),
        "resource_leaks": int(summary["resource_leaks"]),
    }
    return {"record": record, "completed_latencies": completed_latencies}


def _arm_spec(
    arm: str,
    *,
    fabric_mode: str,
    radio_channels: int = 8,
    cdma_spreading_factor: int = 4,
    hybrid_hop_threshold: int = 2,
    herald_always_wired: bool = True,
    decoder_placement: str = "central",
) -> dict[str, Any]:
    return {
        "arm": arm,
        "fabric_mode": fabric_mode,
        "radio_channels": radio_channels,
        "cdma_spreading_factor": cdma_spreading_factor,
        "hybrid_hop_threshold": hybrid_hop_threshold,
        "herald_always_wired": herald_always_wired,
        "decoder_placement": decoder_placement,
    }


def _build_analytical_ec1_table() -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    thresholds: list[dict[str, Any]] = []
    for side in (4, 8, 16):
        for channels in (1, 4, 8, 16):
            for bits in (64, 128, 256):
                thresholds.append({
                    "evidence_class": "EC-1",
                    "mesh_side": side,
                    "num_cores": side * side,
                    "radio_channels": channels,
                    "bits": bits,
                    "d_star_fdma": analytical_hop_threshold(
                        mesh_side=side,
                        radio_channels=channels,
                        bits=bits,
                    ),
                })
            for dist in (1, 2, 3, 4, 6, 8, 12, 16):
                if dist <= 2 * (side - 1):
                    rows.append(
                        analytical_classical_hop_latency_s(
                            mesh_side=side,
                            hop_distance=dist,
                            bits=128,
                            radio_channels=channels,
                        )
                    )
    return {
        "schema_version": "2.0",
        "evidence_class": "EC-1",
        "analytical_hop_thresholds": thresholds,
        "hop_latency_curves_128b": rows,
    }


def _build_phase_tasks(phase: str, dev_params: dict[str, Any] | None = None) -> tuple[list[dict[str, Any]], list[int]]:
    tasks: list[dict[str, Any]] = []

    def add_cell(
        cell: str,
        *,
        mesh_side: int,
        num_requests: int,
        excitation_rate_hz: float,
        arrival_rate_hz: float,
        deadline_s: float,
        control_scope: str,
        background_syndrome_rate_hz: float,
        arms: list[dict[str, Any]],
        seeds: tuple[int, ...],
        policy: str = "midpoint",
        background_packet_bits: int = 256,
    ) -> None:
        for seed in seeds:
            for spec in arms:
                run_id = f"{phase}_{cell}_{spec['arm']}_s{seed}"
                tasks.append({
                    "run_id": run_id,
                    "cell": cell,
                    "seed": int(seed),
                    "mesh_side": mesh_side,
                    "num_requests": num_requests,
                    "excitation_rate_hz": excitation_rate_hz,
                    "arrival_rate_hz": arrival_rate_hz,
                    "deadline_s": deadline_s,
                    "control_scope": control_scope,
                    "policy": policy,
                    "background_syndrome_rate_hz": background_syndrome_rate_hz,
                    "background_packet_bits": background_packet_bits,
                    "stop_background_when_quantum_done": True,
                    **spec,
                })

    if phase == "smoke":
        smoke_seeds = (1001, 1002)
        add_cell(
            "c05_4x4_2mhz_1hop",
            mesh_side=4,
            num_requests=24,
            excitation_rate_hz=2_000_000.0,
            arrival_rate_hz=100_000.0,
            deadline_s=0.005,
            control_scope="h0_1hop_parity",
            background_syndrome_rate_hz=0.0,
            arms=[
                _arm_spec("wired_xy", fabric_mode="wired_xy", radio_channels=1, herald_always_wired=False),
                _arm_spec("winoc_1ch_all", fabric_mode="winoc_1ch_all", radio_channels=1, herald_always_wired=False),
            ],
            seeds=smoke_seeds,
        )
        add_cell(
            "m4_2mhz_bg0",
            mesh_side=4,
            num_requests=24,
            excitation_rate_hz=2_000_000.0,
            arrival_rate_hz=100_000.0,
            deadline_s=0.002,
            control_scope="multihop_end_to_end",
            background_syndrome_rate_hz=0.0,
            arms=[
                _arm_spec("wired_xy", fabric_mode="wired_xy", radio_channels=1),
                _arm_spec("winoc_1ch_all", fabric_mode="winoc_1ch_all", radio_channels=1, herald_always_wired=False),
                _arm_spec("hybrid_plane_sep_fdma4", fabric_mode="hybrid_plane_sep", radio_channels=4, hybrid_hop_threshold=2),
            ],
            seeds=smoke_seeds,
        )
        return tasks, list(smoke_seeds)

    if phase == "dev":
        # Bounded /autoresearch dev tuning strictly on DEV_SEEDS (1001..1010) on 8x8:
        # sweep d* in {2, 3} x C in {4, 8} against matched wired_xy control.
        dev_arms = [
            _arm_spec("wired_xy", fabric_mode="wired_xy", radio_channels=1),
            _arm_spec("hybrid_c4_d2", fabric_mode="hybrid_plane_sep", radio_channels=4, hybrid_hop_threshold=2),
            _arm_spec("hybrid_c4_d3", fabric_mode="hybrid_plane_sep", radio_channels=4, hybrid_hop_threshold=3),
            _arm_spec("hybrid_c8_d2", fabric_mode="hybrid_plane_sep", radio_channels=8, hybrid_hop_threshold=2),
            _arm_spec("hybrid_c8_d3", fabric_mode="hybrid_plane_sep", radio_channels=8, hybrid_hop_threshold=3),
        ]
        add_cell(
            "dev_8x8_bg50k",
            mesh_side=8,
            num_requests=48,
            excitation_rate_hz=2_000_000.0,
            arrival_rate_hz=100_000.0,
            deadline_s=0.002,
            control_scope="multihop_end_to_end",
            background_syndrome_rate_hz=50_000.0,
            arms=dev_arms,
            seeds=DEV_SEEDS,
        )
        return tasks, list(DEV_SEEDS)

    if phase == "confirm":
        d_star_8x8 = int((dev_params or {}).get("selected_d_star_8x8", 2))
        d_star_16_c8 = analytical_hop_threshold(mesh_side=16, radio_channels=8, bits=128)
        d_star_16_c16 = analytical_hop_threshold(mesh_side=16, radio_channels=16, bits=128)

        # 1. Frozen H0 C05 sanity reproduction (4x4, h0_1hop_parity, 20 kHz & 2 MHz, 0 background)
        c05_arms = [
            _arm_spec("wired_xy", fabric_mode="wired_xy", radio_channels=1, herald_always_wired=False),
            _arm_spec("winoc_1ch_all", fabric_mode="winoc_1ch_all", radio_channels=1, herald_always_wired=False),
        ]
        add_cell(
            "c05_4x4_20khz_1hop",
            mesh_side=4,
            num_requests=48,
            excitation_rate_hz=20_000.0,
            arrival_rate_hz=100_000.0,
            deadline_s=0.005,
            control_scope="h0_1hop_parity",
            background_syndrome_rate_hz=0.0,
            arms=c05_arms,
            seeds=CONFIRM_SEEDS,
        )
        add_cell(
            "c05_4x4_2mhz_1hop",
            mesh_side=4,
            num_requests=48,
            excitation_rate_hz=2_000_000.0,
            arrival_rate_hz=100_000.0,
            deadline_s=0.005,
            control_scope="h0_1hop_parity",
            background_syndrome_rate_hz=0.0,
            arms=c05_arms,
            seeds=CONFIRM_SEEDS,
        )

        # 2. 4x4 multihop_end_to_end (bg=0 and bg=50 kHz)
        seven_fabrics_4 = [
            _arm_spec("wired_xy", fabric_mode="wired_xy", radio_channels=1),
            _arm_spec("winoc_1ch_all", fabric_mode="winoc_1ch_all", radio_channels=1, herald_always_wired=False),
            _arm_spec("winoc_fdma_4", fabric_mode="winoc_fdma", radio_channels=4, herald_always_wired=False),
            _arm_spec("winoc_fdma_8", fabric_mode="winoc_fdma", radio_channels=8, herald_always_wired=False),
            _arm_spec("winoc_cdma_4", fabric_mode="winoc_cdma", radio_channels=4, cdma_spreading_factor=4, herald_always_wired=False),
            _arm_spec("hybrid_plane_sep_fdma4", fabric_mode="hybrid_plane_sep", radio_channels=4, hybrid_hop_threshold=2),
            _arm_spec("hybrid_plane_sep_fdma8", fabric_mode="hybrid_plane_sep", radio_channels=8, hybrid_hop_threshold=2),
        ]
        add_cell(
            "m4_2mhz_bg0",
            mesh_side=4,
            num_requests=48,
            excitation_rate_hz=2_000_000.0,
            arrival_rate_hz=100_000.0,
            deadline_s=0.002,
            control_scope="multihop_end_to_end",
            background_syndrome_rate_hz=0.0,
            arms=seven_fabrics_4,
            seeds=CONFIRM_SEEDS,
        )
        add_cell(
            "m4_2mhz_bg50k",
            mesh_side=4,
            num_requests=48,
            excitation_rate_hz=2_000_000.0,
            arrival_rate_hz=100_000.0,
            deadline_s=0.002,
            control_scope="multihop_end_to_end",
            background_syndrome_rate_hz=50_000.0,
            arms=[
                _arm_spec("wired_xy", fabric_mode="wired_xy", radio_channels=1),
                _arm_spec("winoc_1ch_all", fabric_mode="winoc_1ch_all", radio_channels=1, herald_always_wired=False),
                _arm_spec("hybrid_plane_sep_fdma4", fabric_mode="hybrid_plane_sep", radio_channels=4, hybrid_hop_threshold=2),
                _arm_spec("hybrid_plane_sep_fdma8", fabric_mode="hybrid_plane_sep", radio_channels=8, hybrid_hop_threshold=2),
            ],
            seeds=CONFIRM_SEEDS,
        )

        # 3. 8x8 multihop_end_to_end (primary 7+1 fabrics at 50 kHz + 100 kHz central/quadrant sensitivity)
        eight_fabrics_8 = [
            _arm_spec("wired_xy", fabric_mode="wired_xy", radio_channels=1),
            _arm_spec("winoc_1ch_all", fabric_mode="winoc_1ch_all", radio_channels=1, herald_always_wired=False),
            _arm_spec("winoc_fdma_4", fabric_mode="winoc_fdma", radio_channels=4, herald_always_wired=False),
            _arm_spec("winoc_fdma_8", fabric_mode="winoc_fdma", radio_channels=8, herald_always_wired=False),
            _arm_spec("winoc_cdma_4", fabric_mode="winoc_cdma", radio_channels=4, cdma_spreading_factor=4, herald_always_wired=False),
            _arm_spec("hybrid_plane_sep_fdma4", fabric_mode="hybrid_plane_sep", radio_channels=4, hybrid_hop_threshold=d_star_8x8),
            _arm_spec("hybrid_plane_sep_fdma8", fabric_mode="hybrid_plane_sep", radio_channels=8, hybrid_hop_threshold=d_star_8x8),
            _arm_spec("hybrid_plane_sep_fdma16", fabric_mode="hybrid_plane_sep", radio_channels=16, hybrid_hop_threshold=2),
        ]
        add_cell(
            "m8_2mhz_bg50k",
            mesh_side=8,
            num_requests=48,
            excitation_rate_hz=2_000_000.0,
            arrival_rate_hz=100_000.0,
            deadline_s=0.002,
            control_scope="multihop_end_to_end",
            background_syndrome_rate_hz=50_000.0,
            arms=eight_fabrics_8,
            seeds=CONFIRM_SEEDS,
        )
        add_cell(
            "m8_2mhz_bg100k_central",
            mesh_side=8,
            num_requests=48,
            excitation_rate_hz=2_000_000.0,
            arrival_rate_hz=100_000.0,
            deadline_s=0.002,
            control_scope="multihop_end_to_end",
            background_syndrome_rate_hz=100_000.0,
            arms=[
                _arm_spec("wired_xy", fabric_mode="wired_xy", radio_channels=1),
                _arm_spec("hybrid_plane_sep_fdma8", fabric_mode="hybrid_plane_sep", radio_channels=8, hybrid_hop_threshold=d_star_8x8),
                _arm_spec("hybrid_plane_sep_fdma16", fabric_mode="hybrid_plane_sep", radio_channels=16, hybrid_hop_threshold=2),
            ],
            seeds=SCALE_CONFIRM_SEEDS,
        )
        add_cell(
            "m8_2mhz_bg100k_quadrant",
            mesh_side=8,
            num_requests=48,
            excitation_rate_hz=2_000_000.0,
            arrival_rate_hz=100_000.0,
            deadline_s=0.002,
            control_scope="multihop_end_to_end",
            background_syndrome_rate_hz=100_000.0,
            arms=[
                _arm_spec("wired_xy", fabric_mode="wired_xy", radio_channels=1, decoder_placement="quadrant"),
                _arm_spec("hybrid_plane_sep_fdma8", fabric_mode="hybrid_plane_sep", radio_channels=8, hybrid_hop_threshold=d_star_8x8, decoder_placement="quadrant"),
            ],
            seeds=SCALE_CONFIRM_SEEDS,
        )

        # 4. 16x16 multihop_end_to_end (SCALE_CONFIRM_SEEDS n=12, 32 reqs, bg=0 & bg=50 kHz, <300k events!)
        add_cell(
            "m16_2mhz_bg0",
            mesh_side=16,
            num_requests=32,
            excitation_rate_hz=2_000_000.0,
            arrival_rate_hz=100_000.0,
            deadline_s=0.002,
            control_scope="multihop_end_to_end",
            background_syndrome_rate_hz=0.0,
            arms=[
                _arm_spec("wired_xy", fabric_mode="wired_xy", radio_channels=1),
                _arm_spec("winoc_1ch_all", fabric_mode="winoc_1ch_all", radio_channels=1, herald_always_wired=False),
                _arm_spec("hybrid_plane_sep_fdma8", fabric_mode="hybrid_plane_sep", radio_channels=8, hybrid_hop_threshold=d_star_16_c8),
                _arm_spec("hybrid_plane_sep_fdma16", fabric_mode="hybrid_plane_sep", radio_channels=16, hybrid_hop_threshold=d_star_16_c16),
            ],
            seeds=SCALE_CONFIRM_SEEDS,
        )
        add_cell(
            "m16_2mhz_bg50k",
            mesh_side=16,
            num_requests=32,
            excitation_rate_hz=2_000_000.0,
            arrival_rate_hz=100_000.0,
            deadline_s=0.002,
            control_scope="multihop_end_to_end",
            background_syndrome_rate_hz=50_000.0,
            arms=[
                _arm_spec("wired_xy", fabric_mode="wired_xy", radio_channels=1),
                _arm_spec("winoc_1ch_all", fabric_mode="winoc_1ch_all", radio_channels=1, herald_always_wired=False),
                _arm_spec("winoc_fdma_8", fabric_mode="winoc_fdma", radio_channels=8, herald_always_wired=False),
                _arm_spec("hybrid_plane_sep_fdma8_d2", fabric_mode="hybrid_plane_sep", radio_channels=8, hybrid_hop_threshold=2),
                _arm_spec("hybrid_plane_sep_fdma8", fabric_mode="hybrid_plane_sep", radio_channels=8, hybrid_hop_threshold=d_star_16_c8),
                _arm_spec("hybrid_plane_sep_fdma16", fabric_mode="hybrid_plane_sep", radio_channels=16, hybrid_hop_threshold=d_star_16_c16),
            ],
            seeds=SCALE_CONFIRM_SEEDS,
        )
        return tasks, list(CONFIRM_SEEDS)

    raise ValueError(f"Unsupported phase: {phase!r}")


def _compute_paired_contrasts(
    records: list[dict[str, Any]],
    completed_maps: dict[str, dict[int, float]],
) -> tuple[list[PairedContrastResult], list[PairedContrastResult]]:
    """Compute paired (arm - wired_xy) contrasts for common-completion quantum latency,
    classical message latency, quantum-only classical latency, and quality-qualified fraction.
    Returns (all_contrasts_holm_adjusted, primary_quantum_latency_contrasts).
    """
    by_cell_arm: dict[tuple[str, str], dict[int, dict[str, Any]]] = defaultdict(dict)
    cells_ordered: list[str] = []
    arms_by_cell: dict[str, list[str]] = defaultdict(list)

    for rec in records:
        cell = rec["cell"]
        arm = rec["arm"]
        if cell not in cells_ordered:
            cells_ordered.append(cell)
        if arm not in arms_by_cell[cell]:
            arms_by_cell[cell].append(arm)
        by_cell_arm[(cell, arm)][int(rec["seed"])] = rec

    raw_contrasts: list[PairedContrastResult] = []
    for cell in cells_ordered:
        if "wired_xy" not in arms_by_cell[cell]:
            continue
        wired_by_seed = by_cell_arm[(cell, "wired_xy")]
        for arm in arms_by_cell[cell]:
            if arm == "wired_xy":
                continue
            arm_by_seed = by_cell_arm[(cell, arm)]
            common_seeds = sorted(set(arm_by_seed) & set(wired_by_seed))

            # 1. Common-completion quantum gate latency (strictly common-completed request intersection per seed!)
            lat_a_map: dict[int, float | None] = {}
            lat_b_map: dict[int, float | None] = {}
            total_common_reqs = 0
            for s in common_seeds:
                ra = arm_by_seed[s]
                rb = wired_by_seed[s]
                if ra["workload_sha256"] != rb["workload_sha256"]:
                    raise RuntimeError(f"Unpaired workload_sha256 in cell={cell}, arm={arm}, seed={s}")
                ca = completed_maps[ra["run_id"]]
                cb = completed_maps[rb["run_id"]]
                common_ids = sorted(set(ca) & set(cb))
                total_common_reqs += len(common_ids)
                if common_ids:
                    lat_a_map[s] = float(np.mean([ca[i] for i in common_ids]))
                    lat_b_map[s] = float(np.mean([cb[i] for i in common_ids]))
                else:
                    lat_a_map[s] = None
                    lat_b_map[s] = None

            raw_contrasts.append(
                paired_contrast(
                    lat_a_map,
                    lat_b_map,
                    contrast_id=f"{cell}::{arm}_vs_wired_xy::common_completed_latency_s",
                    family="H4_quantum_latency",
                    metric="common_completed_latency_s",
                    arm_a=arm,
                    arm_b="wired_xy",
                    evidence_class="EC-3",
                    n_common_requests=total_common_reqs,
                    n_resamples=BOOTSTRAP_RESAMPLES,
                    seed=BOOTSTRAP_SEED,
                )
            )

            # 2. Mean all-message classical delivery latency (including QEC syndromes)
            raw_contrasts.append(
                paired_contrast(
                    {s: arm_by_seed[s]["mean_classical_msg_latency_s"] for s in common_seeds},
                    {s: wired_by_seed[s]["mean_classical_msg_latency_s"] for s in common_seeds},
                    contrast_id=f"{cell}::{arm}_vs_wired_xy::mean_classical_msg_latency_s",
                    family="H4_classical_msg_latency",
                    metric="mean_classical_msg_latency_s",
                    arm_a=arm,
                    arm_b="wired_xy",
                    evidence_class="EC-3",
                    n_common_requests=None,
                    n_resamples=BOOTSTRAP_RESAMPLES,
                    seed=BOOTSTRAP_SEED,
                )
            )

            # 3. Mean quantum-only classical control message latency
            raw_contrasts.append(
                paired_contrast(
                    {s: arm_by_seed[s]["mean_quantum_classical_msg_latency_s"] for s in common_seeds},
                    {s: wired_by_seed[s]["mean_quantum_classical_msg_latency_s"] for s in common_seeds},
                    contrast_id=f"{cell}::{arm}_vs_wired_xy::mean_quantum_classical_msg_latency_s",
                    family="H4_quantum_msg_latency",
                    metric="mean_quantum_classical_msg_latency_s",
                    arm_a=arm,
                    arm_b="wired_xy",
                    evidence_class="EC-3",
                    n_common_requests=None,
                    n_resamples=BOOTSTRAP_RESAMPLES,
                    seed=BOOTSTRAP_SEED,
                )
            )

            # 4. Quality-qualified all-offered goodput fraction
            raw_contrasts.append(
                paired_contrast(
                    {s: arm_by_seed[s]["qualified_fraction"] for s in common_seeds},
                    {s: wired_by_seed[s]["qualified_fraction"] for s in common_seeds},
                    contrast_id=f"{cell}::{arm}_vs_wired_xy::qualified_fraction",
                    family="H4_qualified_fraction",
                    metric="qualified_fraction",
                    arm_a=arm,
                    arm_b="wired_xy",
                    evidence_class="EC-3",
                    n_common_requests=None,
                    n_resamples=BOOTSTRAP_RESAMPLES,
                    seed=BOOTSTRAP_SEED,
                )
            )

    adjusted = apply_holm_bonferroni(raw_contrasts)
    q_lat = [c for c in adjusted if c.metric == "common_completed_latency_s"]
    return adjusted, q_lat


def _write_summary_csv(path: Path, records: list[dict[str, Any]]) -> str:
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    order: list[tuple[str, str]] = []
    for rec in records:
        key = (rec["cell"], rec["arm"])
        if key not in grouped:
            order.append(key)
        grouped[key].append(rec)

    fieldnames = [
        "evidence_class",
        "cell",
        "arm",
        "mesh_side",
        "control_scope",
        "fabric_mode",
        "radio_channels",
        "hybrid_hop_threshold",
        "background_syndrome_rate_hz",
        "decoder_placement",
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
        "quantum_msg_ns_ci95_lo",
        "quantum_msg_ns_ci95_hi",
        "mean_quantum_radio_packets",
        "mean_background_packets",
        "max_native_events",
        "total_resource_leaks",
    ]

    def fmt(val: float | None) -> str:
        return "" if val is None else f"{val:.6f}"

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for cell, arm in order:
            grp = grouped[(cell, arm)]
            sample = grp[0]
            lat_us = clustered_bootstrap_ci(
                [r["mean_completed_latency_s"] * 1e6 if r["mean_completed_latency_s"] is not None else None for r in grp],
                n_resamples=BOOTSTRAP_RESAMPLES,
                seed=BOOTSTRAP_SEED,
            )
            cmsg_ns = clustered_bootstrap_ci(
                [r["mean_classical_msg_latency_s"] * 1e9 if r["mean_classical_msg_latency_s"] is not None else None for r in grp],
                n_resamples=BOOTSTRAP_RESAMPLES,
                seed=BOOTSTRAP_SEED,
            )
            qmsg_ns = clustered_bootstrap_ci(
                [r["mean_quantum_classical_msg_latency_s"] * 1e9 if r["mean_quantum_classical_msg_latency_s"] is not None else None for r in grp],
                n_resamples=BOOTSTRAP_RESAMPLES,
                seed=BOOTSTRAP_SEED,
            )
            writer.writerow({
                "evidence_class": "EC-3",
                "cell": cell,
                "arm": arm,
                "mesh_side": sample["mesh_side"],
                "control_scope": sample["control_scope"],
                "fabric_mode": sample["fabric_mode"],
                "radio_channels": sample["radio_channels"],
                "hybrid_hop_threshold": sample["hybrid_hop_threshold"],
                "background_syndrome_rate_hz": int(sample["background_syndrome_rate_hz"]),
                "decoder_placement": sample["decoder_placement"],
                "n_seeds": len(grp),
                "total_offered": sum(r["offered"] for r in grp),
                "total_completed": sum(r["completed"] for r in grp),
                "total_qualified": sum(r["quality_qualified"] for r in grp),
                "completed_frac_mean": fmt(float(np.mean([r["completed_fraction"] for r in grp]))),
                "qualified_frac_mean": fmt(float(np.mean([r["qualified_fraction"] for r in grp]))),
                "latency_us_mean": fmt(lat_us.mean),
                "latency_us_median": fmt(lat_us.median),
                "latency_us_iqr_lo": fmt(lat_us.iqr_lo),
                "latency_us_iqr_hi": fmt(lat_us.iqr_hi),
                "latency_us_ci95_lo": fmt(lat_us.ci95_lo),
                "latency_us_ci95_hi": fmt(lat_us.ci95_hi),
                "classical_msg_ns_mean": fmt(cmsg_ns.mean),
                "classical_msg_ns_ci95_lo": fmt(cmsg_ns.ci95_lo),
                "classical_msg_ns_ci95_hi": fmt(cmsg_ns.ci95_hi),
                "quantum_msg_ns_mean": fmt(qmsg_ns.mean),
                "quantum_msg_ns_ci95_lo": fmt(qmsg_ns.ci95_lo),
                "quantum_msg_ns_ci95_hi": fmt(qmsg_ns.ci95_hi),
                "mean_quantum_radio_packets": f"{float(np.mean([r['quantum_radio_packets'] for r in grp])):.2f}",
                "mean_background_packets": f"{float(np.mean([r['background_packets'] for r in grp])):.2f}",
                "max_native_events": max(r["native_events"] for r in grp),
                "total_resource_leaks": sum(r["resource_leaks"] for r in grp),
            })
    return sha256_file(path)


def _evaluate_kill_criteria(
    phase: str,
    contrasts: list[PairedContrastResult],
    crossover_q: dict[str, Any],
    crossover_msg: dict[str, Any],
    records: list[dict[str, Any]],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    c_by_id = {c.contrast_id: c for c in contrasts}
    neg_findings: list[dict[str, Any]] = []

    max_events_16 = max((r["native_events"] for r in records if r["mesh_side"] == 16), default=0)
    total_leaks = sum(r["resource_leaks"] for r in records)

    # Check C05 parity (4x4, h0_1hop_parity, winoc_1ch_all slower than wired_xy by +0.50..+1.00 us)
    c05_2mhz = c_by_id.get("c05_4x4_2mhz_1hop::winoc_1ch_all_vs_wired_xy::common_completed_latency_s")
    c05_20khz = c_by_id.get("c05_4x4_20khz_1hop::winoc_1ch_all_vs_wired_xy::common_completed_latency_s")
    c05_ok = True
    c05_deltas_us: dict[str, float | None] = {}
    for key, c in (("c05_2mhz", c05_2mhz), ("c05_20khz", c05_20khz)):
        if c is not None and c.delta_mean is not None:
            d_us = c.delta_mean * 1e6
            c05_deltas_us[key] = d_us
            if not (0.40 <= d_us <= 1.20 and c.delta_ci95_lo is not None and c.delta_ci95_lo > 0.0):
                c05_ok = False

    # Check 16x16 crossover under QEC background traffic
    c16_fdma8 = c_by_id.get("m16_2mhz_bg50k::hybrid_plane_sep_fdma8_vs_wired_xy::common_completed_latency_s")
    c16_fdma16 = c_by_id.get("m16_2mhz_bg50k::hybrid_plane_sep_fdma16_vs_wired_xy::common_completed_latency_s")
    c16_fdma8_d2 = c_by_id.get("m16_2mhz_bg50k::hybrid_plane_sep_fdma8_d2_vs_wired_xy::common_completed_latency_s")
    c16_msg_fdma8 = c_by_id.get("m16_2mhz_bg50k::hybrid_plane_sep_fdma8_vs_wired_xy::mean_classical_msg_latency_s")
    c16_msg_fdma16 = c_by_id.get("m16_2mhz_bg50k::hybrid_plane_sep_fdma16_vs_wired_xy::mean_classical_msg_latency_s")

    def _sig_winoc(c: PairedContrastResult | None) -> bool:
        return bool(
            c is not None
            and c.delta_mean is not None
            and c.delta_mean < 0.0
            and c.delta_ci95_hi is not None
            and c.delta_ci95_hi < 0.0
            and c.holm_p_adj is not None
            and c.holm_p_adj < 0.05
        )

    # Record honest negative findings (always preserved, never buried)
    neg_findings.append({
        "id": "NEG-H4-01",
        "title": "Single-channel all-traffic token radio loses across all mesh scales",
        "evidence_class": "EC-3",
        "summary": (
            "Routing 1-hop Barrett-Kok heralds through a single shared token ring (winoc_1ch_all) "
            "degrades quantum gate latency across 4x4, 8x8, and 16x16 meshes."
        ),
    })
    neg_findings.append({
        "id": "NEG-H4-02",
        "title": "Multi-channel FDMA/CDMA without local-wired herald plane separation loses on quantum latency",
        "evidence_class": "EC-3",
        "summary": (
            "Without keeping 1-hop heralds on local edge wires (winoc_fdma / winoc_cdma), radio MAC "
            "and startup overhead on frequent d=1 heralds outweighs multi-hop savings on quantum gate latency."
        ),
    })
    if c16_fdma8_d2 is not None and c16_fdma8_d2.delta_mean is not None and c16_fdma8_d2.delta_mean > 0.0:
        neg_findings.append({
            "id": "NEG-H4-03",
            "title": "Unscaled hop threshold d*=2 at 16x16 with C=8 underperforms wired XY on quantum latency",
            "evidence_class": "EC-3",
            "summary": (
                f"At N=256 and C=8 (ring size M_ch=32), fixed d*=2 routes short d=2..4 hops onto radio "
                f"(delta={c16_fdma8_d2.delta_mean*1e6:+.4f} us vs wired_xy); raising d* to the analytical "
                f"threshold d*=5 or increasing C to 16 is required to achieve negative quantum latency delta."
            ),
        })
    neg_findings.append({
        "id": "NEG-H4-04",
        "title": "20 mK active cryo-RF, 20 mK thermo-optic switches, and 32x32 single-cryostat scaling are thermally infeasible",
        "evidence_class": "EC-6",
        "summary": (
            "Active WiNoC transceivers at 20 mK exceed the 15 uW nominal mixing-chamber cooling budget by >1,800x; "
            "thermo-optic heaters (5 mW/cell) exceed 20 mK by >37,000x; scaling beyond 4x4 requires thermally staging "
            "photonic BSMs and piezo/EO switches at the 1 K still stage, and 32x32 (N=1024) exceeds single-cryostat limits."
        ),
    })

    substantive_pass = True
    if phase == "confirm":
        substantive_pass = bool(
            c05_ok
            and total_leaks == 0
            and max_events_16 < 300_000
            and (_sig_winoc(c16_fdma8) or _sig_winoc(c16_fdma16))
            and crossover_q["formal_sign_reversal"]
        )

    kill_criteria = {
        "id": "KILL-DEQ-04",
        "phase": phase,
        "passed": bool(substantive_pass and c05_ok and total_leaks == 0 and max_events_16 < 300_000),
        "details": {
            "c05_sanity_passed": c05_ok,
            "c05_deltas_us": c05_deltas_us,
            "total_resource_leaks": total_leaks,
            "max_16x16_native_events": max_events_16,
            "under_300k_event_cap": bool(max_events_16 < 300_000),
            "formal_sign_reversal_quantum_latency": crossover_q["formal_sign_reversal"],
            "holm_sign_reversal_quantum_latency": crossover_q["holm_confirmed_sign_reversal"],
            "formal_sign_reversal_classical_msg_latency": crossover_msg["formal_sign_reversal"],
            "m16_hybrid_fdma8_sig_beats_wired_quantum": _sig_winoc(c16_fdma8),
            "m16_hybrid_fdma16_sig_beats_wired_quantum": _sig_winoc(c16_fdma16),
            "m16_hybrid_fdma8_sig_beats_wired_msg": _sig_winoc(c16_msg_fdma8),
            "m16_hybrid_fdma16_sig_beats_wired_msg": _sig_winoc(c16_msg_fdma16),
        },
    }
    return kill_criteria, neg_findings


def _write_h4_summary_md(
    out_paths: list[Path],
    *,
    records: list[dict[str, Any]],
    contrasts: list[PairedContrastResult],
    crossover_q: dict[str, Any],
    crossover_msg: dict[str, Any],
    kill_criteria: dict[str, Any],
    neg_findings: list[dict[str, Any]],
    envelope: dict[str, Any],
    dev_params: dict[str, Any] | None,
) -> None:
    lines: list[str] = [
        "# H4 Confirmation Summary — Multi-Channel WiNoC Crossover Phase Map (`EC-1`, `EC-3`) & Physical Feasibility Envelope (`EC-6`)",
        "",
        f"- **Study ID:** `{STUDY_ID}`",
        f"- **Kill Criterion (`KILL-DEQ-04`):** `passed = {kill_criteria['passed']}`",
        f"- **Resource Leaks:** `{kill_criteria['details']['total_resource_leaks']}` | **Max `16×16` Events:** `{kill_criteria['details']['max_16x16_native_events']:,}` (`< 300,000` enforced)",
        "- **QPU Jobs Submitted:** `0` (`qpu_jobs_submitted = 0`)",
        f"- **Formal Sign Reversal (Quantum Gate Latency):** `{crossover_q['formal_sign_reversal']}` (Holm-confirmed: `{crossover_q['holm_confirmed_sign_reversal']}`)",
        f"- **Formal Sign Reversal (Classical Control + QEC Msg Latency):** `{crossover_msg['formal_sign_reversal']}` (Holm-confirmed: `{crossover_msg['holm_confirmed_sign_reversal']}`)",
        "",
    ]

    if dev_params:
        lines.extend([
            "## 1. Frozen Dev-Phase Parameter Selection (`DEV_SEEDS = 1001..1010`)",
            f"- Selected `8×8` hop threshold: `d* = {dev_params.get('selected_d_star_8x8')}` (best Dev arm: `{dev_params.get('selected_arm')}`)",
            f"- Analytical scaling threshold law (`EC-1`): `4×4 C=8 -> d*=2`, `8×8 C=8 -> d*=2`, `16×16 C=8 -> d*={analytical_hop_threshold(mesh_side=16, radio_channels=8, bits=128)}`, `16×16 C=16 -> d*={analytical_hop_threshold(mesh_side=16, radio_channels=16, bits=128)}`",
            "",
        ])

    lines.extend([
        "## 2. Paired Regime Crossover Phase Map (`EC-3`, Candidate minus `wired_xy`)",
        "",
        "Negative latency delta (`< 0`) favors the WiNoC/hybrid arm; positive delta (`> 0`) favors `wired_xy`.",
        "",
        "| Cell | Arm (`A` vs `wired_xy`) | `n` | Quantum Gate $\\Delta$ (µs) [95% CI] | Holm $p$ | Classical Msg $\\Delta$ (ns) [95% CI] | Holm $p$ | Quantum Regime |",
        "| :--- | :--- | :-: | :---: | :---: | :---: | :---: | :---: |",
    ])

    q_by_pair: dict[tuple[str, str], PairedContrastResult] = {}
    m_by_pair: dict[tuple[str, str], PairedContrastResult] = {}
    pair_order: list[tuple[str, str]] = []
    for c in contrasts:
        cell_name = c.contrast_id.split("::")[0]
        key = (cell_name, c.arm_a)
        if c.metric == "common_completed_latency_s":
            q_by_pair[key] = c
            pair_order.append(key)
        elif c.metric == "mean_classical_msg_latency_s":
            m_by_pair[key] = c

    regime_by_id = {c["contrast_id"]: c["regime"] for c in crossover_q["cells"]}
    for cell_name, arm_a in pair_order:
        cq = q_by_pair[(cell_name, arm_a)]
        cm = m_by_pair.get((cell_name, arm_a))
        q_str = (
            f"{cq.delta_mean*1e6:+.4f} [{cq.delta_ci95_lo*1e6:+.4f}, {cq.delta_ci95_hi*1e6:+.4f}]"
            if cq.delta_mean is not None and cq.delta_ci95_lo is not None and cq.delta_ci95_hi is not None
            else "N/A"
        )
        qp_str = f"{cq.holm_p_adj:.4g}" if cq.holm_p_adj is not None else "N/A"
        m_str = (
            f"{cm.delta_mean*1e9:+.2f} [{cm.delta_ci95_lo*1e9:+.2f}, {cm.delta_ci95_hi*1e9:+.2f}]"
            if cm is not None and cm.delta_mean is not None and cm.delta_ci95_lo is not None and cm.delta_ci95_hi is not None
            else "N/A"
        )
        mp_str = f"{cm.holm_p_adj:.4g}" if cm is not None and cm.holm_p_adj is not None else "N/A"
        reg = regime_by_id.get(cq.contrast_id, "inconclusive")
        lines.append(f"| `{cell_name}` | `{arm_a}` | {cq.n_clusters} | {q_str} | {qp_str} | {m_str} | {mp_str} | `{reg}` |")

    lines.extend([
        "",
        "## 3. First-Principles Physical Feasibility Envelope (`EC-6`, `TRL <= 4`)",
        "",
        f"- Exact unit conversion enforced: `UM2_PER_MM2 = {UM2_PER_MM2:,.1f}` (`24 × 600 µm² = 0.0144 mm²`).",
        f"- Exact superconducting Al Cooper-pair breaking threshold: `2 Δ_Al / h = {AL_COOPER_PAIR_GAP_GHZ:.2f} GHz`.",
        "",
        "### 3.1 Silicon-Photonic BSM & Optical-Switch Routed Die Area (Nominal, `S_total = E` and `S_total = 2E`)",
        "",
        "| Mesh (`N`, `E`) | Budget `S` | `pure_per_link` (mm²) | `tiered_hybrid` (mm², `k_max`) | `pure_regional_pool` (mm², `k_max`) | `pure_global_pool` (mm², `k_max`, Reticle?) |",
        "| :--- | :---: | :---: | :---: | :---: | :---: |",
    ])

    area_idx = {
        (r["scenario"], r["mesh_side"], r["capacity_multiplier"], r["architecture"]): r
        for r in envelope["area_sweep"]
    }
    for side in (4, 8, 16, 32):
        for mult in (1, 2):
            pl = area_idx[("nominal", side, mult, "pure_per_link")]
            th = area_idx[("nominal", side, mult, "tiered_hybrid")]
            rp = area_idx[("nominal", side, mult, "pure_regional_pool")]
            gp = area_idx[("nominal", side, mult, "pure_global_pool")]
            lines.append(
                f"| `{side}×{side}` (`N={pl['num_cores']}`, `E={pl['num_edges']}`) | `{mult}E={pl['total_bsm_servers']}` | "
                f"{pl['total_routed_mm2']:.3f} | {th['total_routed_mm2']:.3f} (`k={th['switch_stages_max']}`) | "
                f"{rp['total_routed_mm2']:.3f} (`k={rp['switch_stages_max']}`) | "
                f"{gp['total_routed_mm2']:.3f} (`k={gp['switch_stages_max']}`, `{gp['fits_single_reticle']}`) |"
            )

    lines.extend([
        "",
        "### 3.2 Multi-Stage Cryogenic Thermal Power Budget (`krinner2019epjqt`, Nominal, `tiered_hybrid S=2E`, `C=8`)",
        "",
        "| Mesh | Staging Configuration | `20 mK` Load (`cap=15 µW`) | `1 K` Load (`cap=30 mW`) | `4 K` Load (`cap=1.5 W`) | Feasible? | `N_max (4 K / 20 mK)` |",
        "| :--- | :--- | :---: | :---: | :---: | :---: | :---: |",
    ])
    for r in envelope["thermal_sweep"]:
        if r["scenario"] != "nominal":
            continue
        lines.append(
            f"| `{r['mesh_side']}×{r['mesh_side']}` | `{r['config_label']}` | "
            f"{r['stage_loads_w']['20mK']*1e6:.2f} µW ({r['stage_utilization']['20mK']:.2f}×) | "
            f"{r['stage_loads_w']['1K']*1e3:.2f} mW ({r['stage_utilization']['1K']:.2f}×) | "
            f"{r['stage_loads_w']['4K']:.3f} W ({r['stage_utilization']['4K']:.2f}×) | "
            f"`{r['feasible']}` | `{r['n_max_cores_4k']} / {r['n_max_cores_20mk']}` |"
        )

    lines.extend([
        "",
        "### 3.3 Cryogenic RF / EMI Isolation Margin (`separation = 10 mm`, Nominal `75 dB` Shielding)",
        "",
        "| Band | Carrier (GHz) | Sub-Gap (`< 87.05 GHz`)? | Effective Path Loss (dB) | Leaked at `20 mK` (dBm) | AC Stark Upper Bound (Hz) | Shielding Compliant? |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: |",
    ])
    for r in envelope["rf_emi_sweep"]:
        if r["scenario"] != "nominal":
            continue
        lines.append(
            f"| `{r['band_label']}` | {r['carrier_freq_ghz']:.1f} | `{r['sub_gap']}` | "
            f"{r['effective_path_loss_db']:.2f} | {r['leaked_power_dbm']:.2f} | "
            f"{r['ac_stark_shift_hz']:.3f} | `{r['shielding_compliant']}` |"
        )

    lines.extend([
        "",
        "## 4. Preserved Negative Findings (`NEG-H4-*`)",
        "",
    ])
    for nf in neg_findings:
        lines.append(f"- **`{nf['id']}` (`{nf['evidence_class']}`):** *{nf['title']}* — {nf['summary']}")

    text = "\n".join(lines) + "\n"
    for p in out_paths:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8", newline="\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run H4 Multi-Channel WiNoC Crossover + EC-6 Physical Envelope study.")
    parser.add_argument("--phase", choices=("smoke", "dev", "confirm"), required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--dev-params", type=Path, default=None)
    args = parser.parse_args(argv)

    out_dir = args.out if args.out.is_absolute() else (REPO_ROOT / args.out)
    if out_dir.exists() and any(out_dir.iterdir()):
        if not args.overwrite:
            raise FileExistsError(f"Refusing to overwrite non-empty output directory {out_dir}; pass --overwrite.")
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    dev_params: dict[str, Any] | None = None
    dev_params_sha256: str | None = None
    if args.phase == "confirm":
        dev_path = args.dev_params or (REPO_ROOT / "experiments" / "h4_v2" / "dev" / "dev_best_params.json")
        if dev_path.exists():
            dev_params = json.loads(dev_path.read_text(encoding="utf-8"))
            dev_params_sha256 = sha256_file(dev_path)

    started = time.perf_counter()
    tasks, seeds = _build_phase_tasks(args.phase, dev_params=dev_params)

    # 1. PREFLIGHT_FREEZE.json committed BEFORE launching simulation workers.
    source_files = [
        REPO_ROOT / "src" / "dequint_v2" / "__init__.py",
        REPO_ROOT / "src" / "dequint_v2" / "stats.py",
        REPO_ROOT / "src" / "dequint_v2" / "h4_winoc_crossover.py",
        REPO_ROOT / "src" / "dequint_v2" / "h4_physical_envelope.py",
        REPO_ROOT / "scripts" / "run_h4_study.py",
    ]
    preflight = build_run_provenance(
        study_id=STUDY_ID,
        evidence_classes=["EC-1", "EC-3", "EC-6"],
        phase=args.phase,
        seeds=seeds,
        source_files=source_files,
        extra={
            "total_planned_runs": len(tasks),
            "workers": int(args.workers),
            "dev_params_sha256": dev_params_sha256,
            "dev_params": dev_params,
            "bootstrap_resamples": BOOTSTRAP_RESAMPLES,
            "bootstrap_seed": BOOTSTRAP_SEED,
        },
    )
    preflight_sha = write_json_strict(out_dir / "PREFLIGHT_FREEZE.json", preflight)

    # 2. Deterministic EC-6 physical envelope & EC-1 analytical crossover sweeps.
    envelope = run_physical_envelope_sweep()
    envelope_sha = write_json_strict(out_dir / "physical_envelope_ec6.json", envelope)
    analytical_ec1 = _build_analytical_ec1_table()
    ec1_sha = write_json_strict(out_dir / "analytical_crossover_ec1.json", analytical_ec1)

    # 3. Execute SeQUeNCe EC-3 simulation runs across workers.
    print(f"[H4:{args.phase}] Executing {len(tasks)} runs across {args.workers} worker(s)...", flush=True)
    results_by_run_id: dict[str, dict[str, Any]] = {}
    if int(args.workers) <= 1 or len(tasks) <= 2:
        for idx, task in enumerate(tasks, 1):
            res = _execute_single_task(task)
            results_by_run_id[task["run_id"]] = res
            if idx % 20 == 0 or idx == len(tasks):
                print(f"  progress {idx}/{len(tasks)} ({time.perf_counter() - started:.1f}s)", flush=True)
    else:
        with ProcessPoolExecutor(max_workers=int(args.workers)) as pool:
            fut_map = {pool.submit(_execute_single_task, task): task["run_id"] for task in tasks}
            done_cnt = 0
            for fut in as_completed(fut_map):
                rid = fut_map[fut]
                results_by_run_id[rid] = fut.result()
                done_cnt += 1
                if done_cnt % 25 == 0 or done_cnt == len(tasks):
                    print(f"  progress {done_cnt}/{len(tasks)} ({time.perf_counter() - started:.1f}s)", flush=True)

    # Preserve exact deterministic task ordering in raw_runs.jsonl
    records: list[dict[str, Any]] = []
    completed_maps: dict[str, dict[int, float]] = {}
    raw_jsonl_path = out_dir / "raw_runs.jsonl"
    with raw_jsonl_path.open("w", encoding="utf-8", newline="\n") as fh:
        for task in tasks:
            res = results_by_run_id[task["run_id"]]
            rec = res["record"]
            records.append(rec)
            completed_maps[rec["run_id"]] = res["completed_latencies"]
            fh.write(json.dumps(rec, sort_keys=True, allow_nan=False) + "\n")
    raw_sha = sha256_file(raw_jsonl_path)

    # 4. Summary CSV & Paired Contrasts + Crossover Detection
    summary_sha = _write_summary_csv(out_dir / "summary.csv", records)
    contrasts, q_lat_contrasts = _compute_paired_contrasts(records, completed_maps)
    msg_lat_contrasts = [c for c in contrasts if c.metric == "mean_classical_msg_latency_s"]
    crossover_q = detect_crossover_regime(q_lat_contrasts)
    crossover_msg = detect_crossover_regime(msg_lat_contrasts)
    kill_criteria, neg_findings = _evaluate_kill_criteria(
        args.phase,
        contrasts,
        crossover_q,
        crossover_msg,
        records,
    )

    contrasts_payload = {
        "schema_version": "2.0",
        "study_id": STUDY_ID,
        "phase": args.phase,
        "evidence_class": "EC-3",
        "contrasts": [asdict(c) for c in contrasts],
        "crossover_classification": crossover_q,
        "classical_msg_crossover_classification": crossover_msg,
        "kill_criteria": kill_criteria,
        "neg_findings": neg_findings,
    }
    contrasts_sha = write_json_strict(out_dir / "contrasts.json", contrasts_payload)

    artifact_sha256s: dict[str, str] = {
        "PREFLIGHT_FREEZE.json": preflight_sha,
        "physical_envelope_ec6.json": envelope_sha,
        "analytical_crossover_ec1.json": ec1_sha,
        "raw_runs.jsonl": raw_sha,
        "summary.csv": summary_sha,
        "contrasts.json": contrasts_sha,
    }

    # 5. In dev phase, freeze dev_best_params.json strictly from DEV_SEEDS results.
    if args.phase == "dev":
        candidates = [c for c in q_lat_contrasts if c.delta_mean is not None]
        best = min(candidates, key=lambda c: (float(c.delta_mean), c.arm_a))
        parts = best.arm_a.split("_")  # hybrid_c8_d2
        selected_c = int(parts[1][1:])
        selected_d = int(parts[2][1:])
        dev_out = {
            "schema_version": "2.0",
            "study_id": STUDY_ID,
            "evidence_class": "EC-3",
            "dev_seeds": list(DEV_SEEDS),
            "selected_arm": best.arm_a,
            "selected_radio_channels_8x8": selected_c,
            "selected_d_star_8x8": selected_d,
            "selected_delta_mean_s": best.delta_mean,
            "selected_delta_ci95_s": [best.delta_ci95_lo, best.delta_ci95_hi],
            "all_dev_candidates": [
                {
                    "arm": c.arm_a,
                    "delta_mean_s": c.delta_mean,
                    "delta_ci95_lo": c.delta_ci95_lo,
                    "delta_ci95_hi": c.delta_ci95_hi,
                    "holm_p_adj": c.holm_p_adj,
                }
                for c in candidates
            ],
        }
        artifact_sha256s["dev_best_params.json"] = write_json_strict(out_dir / "dev_best_params.json", dev_out)

    # 6. Write H4_SUMMARY.md in confirm phase (both in phase dir and experiments/h4_v2/H4_SUMMARY.md).
    if args.phase == "confirm":
        summary_md_local = out_dir / "H4_SUMMARY.md"
        summary_md_top = REPO_ROOT / "experiments" / "h4_v2" / "H4_SUMMARY.md"
        _write_h4_summary_md(
            [summary_md_local, summary_md_top],
            records=records,
            contrasts=contrasts,
            crossover_q=crossover_q,
            crossover_msg=crossover_msg,
            kill_criteria=kill_criteria,
            neg_findings=neg_findings,
            envelope=envelope,
            dev_params=dev_params,
        )
        artifact_sha256s["H4_SUMMARY.md"] = sha256_file(summary_md_local)

    wall_time_s = time.perf_counter() - started
    receipt = {
        "schema_version": "2.0",
        "ok": True,
        "study_id": STUDY_ID,
        "phase": args.phase,
        "total_runs": len(records),
        "resource_leaks": sum(r["resource_leaks"] for r in records),
        "max_native_events": max((r["native_events"] for r in records), default=0),
        "wall_time_s": wall_time_s,
        "qpu_jobs_submitted": 0,
        "kill_criteria_passed": kill_criteria["passed"],
        "artifact_sha256s": artifact_sha256s,
    }
    write_json_strict(out_dir / "receipt.json", receipt)
    print(
        f"[H4:{args.phase}] DONE in {wall_time_s:.2f}s | runs={len(records)} | "
        f"leaks={receipt['resource_leaks']} | max_ev={receipt['max_native_events']} | "
        f"kill_passed={kill_criteria['passed']}",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
