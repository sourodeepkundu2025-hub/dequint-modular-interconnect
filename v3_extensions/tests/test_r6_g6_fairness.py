"""Unit & confirmatory-bundle contract tests for R6 (Gate 6 Symmetric Fairness Controls & Code-Parity Closure)."""

from __future__ import annotations

import csv
import hashlib
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Any

import pytest

from dequint_v2.h3_multicore_compiler import (
    H3Config,
    build_h3_circuit,
    default_h3_base_config,
    schedule_multicore_circuit,
)
from dequint_v3 import V3_SCHEMA_VERSION
from dequint_v3.r3_decoded_qec_mwpm import (
    R3QECConfig,
    build_compacted_rotated_surface_code,
)
from dequint_v3.r6_g6_fairness_controls import (
    R6_H3_LOCKED_PARAMS,
    analytical_hop_threshold_with_guard,
    build_explicit_ancilla_cat_qec_circuit,
    compute_n_max_cores_all_four_stages,
    compute_r1_registered_dejmps_contrasts,
    decode_explicit_ancilla_qec_mwpm,
    emit_enriched_r1_raw_runs,
    get_r6_h3_cells,
    run_symmetric_h3_circuit,
    validate_hook_safe_ancilla_burst,
    verify_analytical_d_star_against_des_and_r4,
)


REPO_ROOT = Path(__file__).resolve().parents[2]
R1_CONFIRM_RAW = REPO_ROOT / "v3_extensions" / "experiments" / "r1_photon_v3" / "confirm" / "raw_runs.jsonl"
R1_CONFIRM_PREFLIGHT = REPO_ROOT / "v3_extensions" / "experiments" / "r1_photon_v3" / "confirm" / "PREFLIGHT_FREEZE.json"
R4_CONFIRM_DIR = REPO_ROOT / "v3_extensions" / "experiments" / "r4_cryo_rf_v3" / "confirm"
R6_STUDY_DIR = REPO_ROOT / "v3_extensions" / "experiments" / "r6_g6_fairness_v3"
R6_CONFIRM_DIR = R6_STUDY_DIR / "confirm"


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_json_strict(path: Path) -> Any:
    def _reject(tok: str) -> Any:
        raise ValueError(f"Non-finite JSON constant {tok!r} in {path}")

    return json.loads(path.read_text(encoding="utf-8"), parse_constant=_reject)


# ---------------------------------------------------------------------------
# 1. G6-SYS-1: Symmetric Initial-Partitioner Controls & Frozen Parity
# ---------------------------------------------------------------------------


def test_symmetric_partitioner_exact_mapping_and_frozen_parity() -> None:
    cells = {c.cell_id: c for c in get_r6_h3_cells()}
    cell = cells["qft_16"]
    seed = 2001

    # All KL arms must receive identical initial_mapping
    kl_maps = []
    for pol in ("static_hh_cap", "telegate_only_static", "jprt_no_burst", "jprt_full"):
        res = run_symmetric_h3_circuit(
            cell=cell,
            policy=pol,
            partition_method="balanced_kl",
            intra_core_coupling="all_to_all",
            seed=seed,
            stim_shots=512,
        )
        s = res["summary"]
        assert s["completed"] is True
        assert s["capacity_violations"] == 0
        assert s["illegal_cross_core_cx"] == 0
        assert s["resource_leaks"] == 0
        assert s["intra_core_coupling"] == "all_to_all"
        assert s["partition_method"] == "balanced_kl"
        assert s["clifford_stabilizer_fidelity"] is None
        assert s["end_to_end_state_fidelity"] is None
        kl_maps.append(res["initial_mapping"])

    for mp in kl_maps[1:]:
        assert mp == kl_maps[0], "Symmetric KL arms received divergent initial partitions!"

    # Exact parity with frozen H3 scheduler: jprt_full@bh == frozen jprt_full
    spec = build_h3_circuit(cell.family, cell.param, seed=seed)
    base = default_h3_base_config(mesh_side=cell.mesh_side, q_comm=cell.q_comm)
    cfg_jf = H3Config(
        base=base,
        policy="jprt_full",
        mesh_side=cell.mesh_side,
        q_core=cell.q_core,
        q_comm=cell.q_comm,
        lookahead_window=R6_H3_LOCKED_PARAMS["lookahead_window"],
        min_amortized_local_gates=R6_H3_LOCKED_PARAMS["min_amortized_local_gates"],
        max_burst_size=R6_H3_LOCKED_PARAMS["max_burst_size"],
        deadline_s=cell.deadline_s,
    )
    frozen_jf = schedule_multicore_circuit(cfg_jf, spec, seed=seed, stim_shots=512)
    sym_jf_bh = run_symmetric_h3_circuit(
        cell=cell,
        policy="jprt_full",
        partition_method="burst_hypergraph",
        intra_core_coupling="all_to_all",
        seed=seed,
        stim_shots=512,
    )
    assert sym_jf_bh["initial_mapping"] == frozen_jf["initial_mapping"]
    assert sym_jf_bh["summary"]["total_epr_pairs"] == frozen_jf["summary"]["total_epr_pairs"]
    assert math.isclose(
        sym_jf_bh["summary"]["makespan_s"],
        frozen_jf["summary"]["makespan_s"],
        rel_tol=0.0,
        abs_tol=1e-12,
    )


def test_symmetric_h3_rejects_invalid_controls() -> None:
    cell = get_r6_h3_cells()[0]
    with pytest.raises(ValueError, match="partition_method"):
        run_symmetric_h3_circuit(
            cell=cell, policy="jprt_full", partition_method="bad_part", intra_core_coupling="all_to_all", seed=2001
        )
    with pytest.raises(ValueError, match="intra_core_coupling"):
        run_symmetric_h3_circuit(
            cell=cell, policy="jprt_full", partition_method="balanced_kl", intra_core_coupling="ring_2d", seed=2001
        )


# ---------------------------------------------------------------------------
# 2. G6-SYS-5: Symmetric Intra-Core Coupling (`all_to_all` vs `line_1d`)
# ---------------------------------------------------------------------------


def test_symmetric_intra_core_coupling_all_to_all_and_line_1d() -> None:
    cells = {c.cell_id: c for c in get_r6_h3_cells()}
    cell = cells["qft_16"]
    seed = 2001

    sh_a2a = run_symmetric_h3_circuit(
        cell=cell, policy="static_hh_cap", partition_method="balanced_kl", intra_core_coupling="all_to_all", seed=seed
    )["summary"]
    isc_a2a = run_symmetric_h3_circuit(
        cell=cell, policy="intercore_sabre_cut", partition_method="balanced_kl", intra_core_coupling="all_to_all", seed=seed
    )["summary"]
    isc_1d = run_symmetric_h3_circuit(
        cell=cell, policy="intercore_sabre_cut", partition_method="balanced_kl", intra_core_coupling="line_1d", seed=seed
    )["summary"]
    jf_a2a = run_symmetric_h3_circuit(
        cell=cell, policy="jprt_full", partition_method="balanced_kl", intra_core_coupling="all_to_all", seed=seed
    )["summary"]
    jf_1d = run_symmetric_h3_circuit(
        cell=cell, policy="jprt_full", partition_method="balanced_kl", intra_core_coupling="line_1d", seed=seed
    )["summary"]

    # Under symmetric all_to_all, intercore_sabre_cut has 0 SWAPs and collapses identically to static_hh_cap
    assert isc_a2a["intra_core_swaps"] == 0
    assert jf_a2a["intra_core_swaps"] == 0
    assert isc_a2a["total_epr_pairs"] == sh_a2a["total_epr_pairs"]
    assert math.isclose(isc_a2a["makespan_s"], sh_a2a["makespan_s"], abs_tol=1e-12)

    # Under symmetric line_1d, BOTH intercore_sabre_cut and jprt_full pay positive Qiskit SABRE SWAPs
    assert isc_1d["intra_core_swaps"] > 0
    assert jf_1d["intra_core_swaps"] > 0
    assert jf_1d["total_epr_pairs"] < isc_1d["total_epr_pairs"]
    assert jf_1d["makespan_s"] < isc_1d["makespan_s"]
    assert jf_1d["capacity_violations"] == 0
    assert jf_1d["illegal_cross_core_cx"] == 0
    assert jf_1d["resource_leaks"] == 0


# ---------------------------------------------------------------------------
# 3. G6-SYS-6 / G6-STAT-2: Registered R1 DEJMPS Attempts Holm Contrasts
# ---------------------------------------------------------------------------


def test_r1_registered_dejmps_attempts_holm_contrasts() -> None:
    res = compute_r1_registered_dejmps_contrasts(R1_CONFIRM_RAW, n_resamples=2_000, seed=20261205)
    assert res["total_r1_rows_audited"] == 640
    assert res["qpu_jobs_submitted"] == 0
    by_cid = {c["contrast_id"]: c for c in res["extended_contrasts"]}

    # Uncongested V=0.95 (-5.37%) and Congested V=0.95 (-75.81%) BOTH Holm-significant
    c_uncong_95 = by_cid["fast_highF_free_v0p95_pd1e-4:joint_gate_dejmps_vs_always_purify:epr_attempts_total"]
    c_cong_95 = by_cid["fast_crossover95_congested_v0p95_pd1e-4:joint_gate_dejmps_vs_always_purify:epr_attempts_total"]
    c_uncong_90 = by_cid["fast_highF_free_v0p90_pd5e-4:joint_gate_dejmps_vs_always_purify:epr_attempts_total"]
    c_cong_90 = by_cid["fast_crossover95_congested_v0p90_pd5e-4:joint_gate_dejmps_vs_always_purify:epr_attempts_total"]

    assert math.isclose(c_uncong_95["rom"], -0.05365, abs_tol=2e-3)
    assert c_uncong_95["holm_p_adj"] < 0.005
    assert c_uncong_95["global_all88_holm_p_adj"] < 0.005
    assert c_uncong_95["emitter_base_fidelity"] == 0.98

    assert math.isclose(c_cong_95["rom"], -0.7581, abs_tol=2e-3)
    assert c_cong_95["holm_p_adj"] < 0.001
    assert c_cong_95["global_all88_holm_p_adj"] < 0.001
    assert c_cong_95["emitter_base_fidelity"] == 0.95

    assert c_uncong_90["rom"] < -0.15 and c_uncong_90["holm_p_adj"] < 0.001
    assert c_cong_90["rom"] < -0.65 and c_cong_90["holm_p_adj"] < 0.001


# ---------------------------------------------------------------------------
# 4. G6-SYS-7: Explicit-Ancilla Physical Cat-Entangler Stim MWPM
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("basis", ("z", "x"))
@pytest.mark.parametrize("policy", ("telegate_only_static", "jprt_full", "jprt_hook_safe"))
def test_explicit_ancilla_cat_entangler_noiseless_zero_errors(basis: str, policy: str) -> None:
    cfg = R3QECConfig(
        distance=3,
        rounds=3,
        memory_basis=basis,
        grid_side=2,
        policy=policy,
        p_local=0.0,
        epr_infidelity=0.0,
        shots=2_000,
        seed=2001,
    )
    built = build_explicit_ancilla_cat_qec_circuit(cfg)
    assert built["num_comm_ancilla_qubits"] >= 2
    circ_str = str(built["noisy_circuit"])
    assert "rec[-1]" in circ_str, "Explicit-ancilla circuit must contain classical feedforward gates"

    res = decode_explicit_ancilla_qec_mwpm(cfg, compare_track3a=False)
    assert res["logical_errors"] == 0
    assert res["mean_detector_rate"] == 0.0


@pytest.mark.parametrize("d", (3, 5))
@pytest.mark.parametrize("basis", ("z", "x"))
def test_explicit_ancilla_hook_safe_preserves_exact_physical_distance(d: int, basis: str) -> None:
    cfg_hs = R3QECConfig(
        distance=d,
        rounds=d,
        memory_basis=basis,
        grid_side=2,
        policy="jprt_hook_safe",
        p_local=0.001,
        epr_infidelity=0.01,
        shots=2_000,
        seed=2001,
    )
    res_hs = decode_explicit_ancilla_qec_mwpm(cfg_hs, compare_track3a=True)
    assert res_hs["effective_distance_phys"] == d
    assert res_hs["distance_preserved_phys"] is True
    assert res_hs["distance_parity_with_track3a"] is True

    if basis == "z":
        cfg_full = R3QECConfig(
            distance=d,
            rounds=d,
            memory_basis="z",
            grid_side=2,
            policy="jprt_full",
            p_local=0.001,
            epr_infidelity=0.01,
            shots=2_000,
            seed=2001,
        )
        res_full = decode_explicit_ancilla_qec_mwpm(cfg_full, compare_track3a=True)
        assert res_full["effective_distance_phys"] < d


# ---------------------------------------------------------------------------
# 5. G6-SYS-8: Exact Propagation + eta_guard Analytical d* Formula
# ---------------------------------------------------------------------------


def test_analytical_hop_threshold_with_guard_exact_shifts_and_validation() -> None:
    # 8x8, C=8, b=128 shifts from legacy d*=2 to exact d*=3 at eta_guard=0.85
    r_100 = analytical_hop_threshold_with_guard(num_nodes=64, radio_channels=8, eta_guard=1.0, payload_bits=128)
    r_085 = analytical_hop_threshold_with_guard(num_nodes=64, radio_channels=8, eta_guard=0.85, payload_bits=128)
    assert r_100["d_star_exact"] == 2 and r_100["d_star_legacy_h4"] == 2
    assert r_085["d_star_exact"] == 3 and r_085["d_star_legacy_h4"] == 2
    assert r_085["crossover_inequality_verified"] is True

    # Dirty input rejection
    with pytest.raises(ValueError):
        analytical_hop_threshold_with_guard(num_nodes=12, radio_channels=4, eta_guard=1.0)
    with pytest.raises(ValueError):
        analytical_hop_threshold_with_guard(num_nodes=64, radio_channels=8, eta_guard=0.0)
    with pytest.raises(ValueError):
        analytical_hop_threshold_with_guard(num_nodes=64, radio_channels=8, eta_guard=1.1)
    with pytest.raises(ValueError):
        analytical_hop_threshold_with_guard(num_nodes=64, radio_channels=8, eta_guard=1.0, rf_packet_error_rate=1.0)


def test_analytical_d_star_108_cell_des_agreement() -> None:
    res = verify_analytical_d_star_against_des_and_r4(R4_CONFIRM_DIR)
    assert res["total_analytical_cells"] == 108
    assert res["unit_guard_total"] == 36
    assert res["unit_guard_shifts_vs_legacy"] == 0
    assert res["nonunit_guard_total"] == 72
    assert res["nonunit_guard_shifts_vs_legacy"] == 23
    assert res["all_inequalities_verified"] is True
    assert res["des_in_mesh_exact_matches"] == res["des_in_mesh_cells_checked"] == 108
    assert res["des_nonunit_in_mesh_exact_matches"] == res["des_nonunit_in_mesh_checked"] == 72
    assert res["r4_confirm_arms_audited"] == 24
    assert res["r4_confirm_latency_contrasts_audited"] == 72


# ---------------------------------------------------------------------------
# 6. Confirmatory Bundle Contract Verification (r6_g6_fairness_v3/confirm/)
# ---------------------------------------------------------------------------


def test_r6_confirm_bundle_complete_and_verified() -> None:
    assert R6_CONFIRM_DIR.is_dir(), f"Missing confirm directory: {R6_CONFIRM_DIR}"
    assert (R6_STUDY_DIR / "R6_SUMMARY.md").is_file(), "Missing parent R6_SUMMARY.md"

    preflight = _load_json_strict(R6_CONFIRM_DIR / "PREFLIGHT_FREEZE.json")
    assert preflight["schema_version"] == V3_SCHEMA_VERSION
    assert preflight["qpu_jobs_submitted"] == 0

    receipt = _load_json_strict(R6_CONFIRM_DIR / "receipt.json")
    assert receipt["ok"] is True
    assert receipt["qpu_jobs_submitted"] == 0
    assert receipt["resource_leaks"] == 0
    assert receipt["capacity_violations"] == 0
    assert receipt["illegal_cross_core_cx"] == 0
    assert receipt["total_runs"] == 2_496

    for rel_name, expected_sha in receipt["artifact_sha256s"].items():
        candidates = [R6_CONFIRM_DIR / rel_name, R6_STUDY_DIR / rel_name, REPO_ROOT / rel_name]
        target = next((c for c in candidates if c.is_file()), None)
        assert target is not None, f"Missing receipt artifact {rel_name}"
        assert _sha256_file(target) == expected_sha, f"Receipt SHA mismatch on {target}"

    # Verify exact initial_mapping_sha256 symmetry across all policies within each (cell, seed, partition_method)
    raw_lines = [l for l in (R6_CONFIRM_DIR / "raw_runs.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    assert len(raw_lines) == 2_496
    map_shas: dict[tuple[str, int, str], set[str]] = defaultdict(set)
    for line in raw_lines:
        row = json.loads(line)
        assert row["resource_leaks"] == 0
        assert row["capacity_violations"] == 0
        assert row["illegal_cross_core_cx"] == 0
        assert sum(row["terminal_partition"].values()) == row["offered"]
        map_shas[(row["cell"], int(row["seed"]), row["partition_method"])].add(row["initial_mapping_sha256"])
    for key, shas in map_shas.items():
        assert len(shas) == 1, f"Asymmetric initial mapping within {key}: {shas}"

    # Verify explicit-ancilla QEC confirm artifact
    qec = _load_json_strict(R6_CONFIRM_DIR / "r6_explicit_ancilla_qec_mwpm.json")
    assert qec["noiseless_passed"] == qec["noiseless_total"] == 18
    assert qec["hook_safe_distance_preserved_count"] == qec["hook_safe_total_count"] == 12
    assert qec["headline_shots"] == 50_000

    # Verify R1 DEJMPS confirm artifact
    r1 = _load_json_strict(R6_CONFIRM_DIR / "r6_r1_dejmps_registered_contrasts.json")
    assert r1["total_r1_rows_audited"] == 640
    assert r1["n_resamples"] == 20_000

    # Verify d* confirm artifact
    ds = _load_json_strict(R6_CONFIRM_DIR / "r6_dstar_guard_verification.json")
    assert ds["unit_guard_shifts_vs_legacy"] == 0
    assert ds["nonunit_guard_shifts_vs_legacy"] == 23
    assert ds["des_nonunit_in_mesh_exact_matches"] == 72

    # Verify summary.csv finite
    with (R6_CONFIRM_DIR / "summary.csv").open("r", encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
        assert len(rows) == 9 * 16
        for r in rows:
            for v in r.values():
                if v is not None:
                    assert v.strip().lower() not in {"nan", "inf", "-inf", "+inf"}


# ---------------------------------------------------------------------------
# 7. Minor P2 Closures: G6-SYS-9, G6-SYS-10, G6-SYS-11
# ---------------------------------------------------------------------------


def test_g6_sys_9_four_stage_n_max_cores_presets_and_custom_intermediate_loads() -> None:
    # 1. Across all 3 presets (tiered_hybrid, 1K photonic plane, 4K RF), 20mK binds at 200 / 300 / 400
    expected_20mk = {"conservative": 200, "nominal": 300, "optimistic": 400}
    for scen, exp_n in expected_20mk.items():
        res = compute_n_max_cores_all_four_stages(
            mesh_side=8,
            radio_channels=8,
            aggregate_bitrate_bps=64 * 0.5e9,
            scenario=scen,
            rf_stage="4K",
            switch_tech="piezo_eo",
            switch_stage="1K",
            architecture="tiered_hybrid",
        )
        assert res["binding_stage"] == "20mK"
        assert res["n_max_cores"] == exp_n
        assert res["n_max_cores"] == res["frozen_h4_n_max_cores"]
        assert res["intermediate_stage_binds"] is False
        assert set(res["n_max_cores_by_stage"].keys()) == {"20mK", "100mK", "1K", "4K"}

    # 2. Elevated custom 100mK load reduces n_max_cores strictly below legacy 2-stage ceiling (300)
    res_100mk = compute_n_max_cores_all_four_stages(
        mesh_side=8,
        radio_channels=8,
        aggregate_bitrate_bps=64 * 0.5e9,
        scenario="nominal",
        rf_stage="4K",
        switch_tech="piezo_eo",
        switch_stage="1K",
        architecture="tiered_hybrid",
        extra_per_core_load_w={"100mK": 4.0e-6},  # 5 uW/core total at 100mK => 400 uW / 5 uW = 80 cores
    )
    assert res_100mk["binding_stage"] == "100mK"
    assert res_100mk["n_max_cores_100mk"] == 80
    assert res_100mk["n_max_cores"] == 80
    assert res_100mk["legacy_2stage_n_max_cores"] == 300
    assert res_100mk["intermediate_stage_binds"] is True

    # 3. Elevated custom 1K optical/SNSPD load reduces n_max_cores strictly below legacy 2-stage ceiling
    res_1k = compute_n_max_cores_all_four_stages(
        mesh_side=8,
        radio_channels=8,
        aggregate_bitrate_bps=64 * 0.5e9,
        scenario="nominal",
        rf_stage="4K",
        switch_tech="piezo_eo",
        switch_stage="1K",
        architecture="tiered_hybrid",
        extra_per_core_load_w={"1K": 0.5e-3},  # ~558 uW/core at 1K => 30 mW / 558 uW = 53 cores
    )
    assert res_1k["binding_stage"] == "1K"
    assert 40 <= res_1k["n_max_cores_1k"] <= 60
    assert res_1k["n_max_cores"] == res_1k["n_max_cores_1k"] < res_1k["legacy_2stage_n_max_cores"]
    assert res_1k["intermediate_stage_binds"] is True


def test_g6_sys_10_validate_hook_safe_ancilla_burst_positive_and_negative() -> None:
    spec = build_compacted_rotated_surface_code(3, 3, memory_basis="z")
    x_anc = set(spec["x_ancillas"])
    z_anc = set(spec["z_ancillas"])
    data_q = spec["data_qubits"][0]
    x_q = spec["x_ancillas"][0]
    z_q = spec["z_ancillas"][0]

    # Positive: valid X-ancilla ctrl burst & Z-ancilla tgt burst
    ok_x = validate_hook_safe_ancilla_burst(
        {"mode": "ctrl", "shared_qubit": x_q, "cx_ops": [10, 11]}, x_anc, z_anc
    )
    assert ok_x["valid"] is True and ok_x["stabilizer_type"] == "X" and ok_x["is_verified_ancilla"] is True

    ok_z = validate_hook_safe_ancilla_burst(
        {"mode": "tgt", "shared_qubit": z_q, "cx_ops": [20, 21]}, x_anc, z_anc
    )
    assert ok_z["valid"] is True and ok_z["stabilizer_type"] == "Z" and ok_z["is_verified_ancilla"] is True

    # Positive: single-gate telegate (non-burst) always allowed even on data qubit
    ok_single = validate_hook_safe_ancilla_burst(
        {"mode": "ctrl", "shared_qubit": data_q, "cx_ops": [10]}, x_anc, z_anc
    )
    assert ok_single["valid"] is True and ok_single["is_burst"] is False

    # Negative: data-qubit-centered multi-target bursts MUST be rejected in both modes
    bad_data_ctrl = validate_hook_safe_ancilla_burst(
        {"mode": "ctrl", "shared_qubit": data_q, "cx_ops": [10, 11]}, x_anc, z_anc
    )
    assert bad_data_ctrl["valid"] is False and "data_qubit_centered_burst_rejected" in bad_data_ctrl["reason"]
    with pytest.raises(ValueError, match="data_qubit_centered_burst_rejected"):
        validate_hook_safe_ancilla_burst(
            {"mode": "tgt", "shared_qubit": data_q, "cx_ops": [10, 11]}, x_anc, z_anc, strict=True
        )

    # Negative: role-mismatched ancilla (Z-ancilla used in ctrl mode or X-ancilla in tgt mode) MUST be rejected
    bad_role = validate_hook_safe_ancilla_burst(
        {"mode": "ctrl", "shared_qubit": z_q, "cx_ops": [10, 11]}, x_anc, z_anc
    )
    assert bad_role["valid"] is False and "ancilla_role_mismatch" in bad_role["reason"]
    with pytest.raises(ValueError, match="ancilla_role_mismatch"):
        validate_hook_safe_ancilla_burst(
            {"mode": "tgt", "shared_qubit": x_q, "cx_ops": [10, 11]}, x_anc, z_anc, strict=True
        )

    # Negative: hook-parallel remote targets rejected when qubit_coords provided
    coords = spec["qubit_coords"]
    # Pick two data qubits with different y-coordinates (hook-parallel for X-stabilizer)
    d_pair_diff_y = None
    for q1 in spec["data_qubits"]:
        for q2 in spec["data_qubits"]:
            if q1 < q2 and abs(coords[q1][1] - coords[q2][1]) > 1e-6:
                d_pair_diff_y = [q1, q2]
                break
        if d_pair_diff_y is not None:
            break
    assert d_pair_diff_y is not None
    bad_hook = validate_hook_safe_ancilla_burst(
        {"mode": "ctrl", "shared_qubit": x_q, "cx_ops": [10, 11]},
        x_anc,
        z_anc,
        qubit_coords=coords,
        remote_qubits=d_pair_diff_y,
    )
    assert bad_hook["valid"] is False and "hook_parallel_burst_rejected" in bad_hook["reason"]


def test_g6_sys_11_enriched_r1_raw_runs_640_exact_parity(tmp_path: Path) -> None:
    enriched_confirm = R6_CONFIRM_DIR / "r1_raw_runs_enriched.jsonl"
    assert enriched_confirm.is_file(), f"Missing enriched R1 JSONL: {enriched_confirm}"

    # Verify confirm artifact SHA matches receipt and all 640 rows match frozen raw_runs + PREFLIGHT_FREEZE
    raw_rows = [json.loads(l) for l in R1_CONFIRM_RAW.read_text(encoding="utf-8").splitlines() if l.strip()]
    enr_rows = [json.loads(l) for l in enriched_confirm.read_text(encoding="utf-8").splitlines() if l.strip()]
    preflight = _load_json_strict(R1_CONFIRM_PREFLIGHT)
    cell_meta = {str(c["cell_id"]): c for c in preflight["cells"]}

    assert len(raw_rows) == 640
    assert len(enr_rows) == 640

    for orig, enr in zip(raw_rows, enr_rows):
        for k, v in orig.items():
            assert enr[k] == v, f"Field {k!r} diverged between frozen R1 and enriched copy"
        cm = cell_meta[str(orig["cell"])]
        assert math.isclose(enr["emitter_base_fidelity"], float(cm["emitter_base_fidelity"]), abs_tol=1e-12)
        assert math.isclose(enr["v_hom"], float(cm["v_hom"]), abs_tol=1e-12)
        assert math.isclose(enr["p_dark"], float(cm["p_dark"]), abs_tol=1e-12)
        assert math.isclose(enr["raw_bell_fidelity"], float(orig["raw_bell_fidelity_micro"]), abs_tol=1e-12)
        assert enr["epr_attempts_total"] == int(orig["attempts"])
        assert 0.0 <= enr["emitter_base_fidelity"] <= 1.0
        assert 0.0 <= enr["raw_bell_fidelity"] <= 1.0

    # Verify emit_enriched_r1_raw_runs reproduces identical SHA deterministically into tmp_path
    re_out = tmp_path / "r1_recheck.jsonl"
    re_info = emit_enriched_r1_raw_runs(R1_CONFIRM_RAW, R1_CONFIRM_PREFLIGHT, re_out)
    assert re_info["rows_written"] == 640
    assert re_info["sha256"] == _sha256_file(enriched_confirm)
