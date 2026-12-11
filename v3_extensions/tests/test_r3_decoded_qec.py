"""Comprehensive Stim DEM, PyMatching MWPM, fault-distance, and Track 3B tests for R-NPJ-3."""

from __future__ import annotations

from collections import Counter

import pytest

from dequint_v3.r3_decoded_qec_mwpm import (
    R3_DISTANCES,
    R3_EPR_INFIDELITY_GRID,
    R3_LOCAL_ERROR_GRID,
    R3_POLICIES,
    R3QECConfig,
    build_compacted_rotated_surface_code,
    build_multicore_qec_stim_circuit,
    compute_suppression_lambda,
    decode_multicore_qec_mwpm,
    estimate_seam_threshold,
    is_seam_burst_hook_safe,
    partition_surface_code_2d_grid,
    run_timeline_coupled_qec_mwpm,
    wilson_binomial_ci,
)


def test_r3_constants_and_config_validation() -> None:
    assert R3_POLICIES == (
        "monolithic_ref",
        "static_hh_cap",
        "telegate_only_static",
        "jprt_full",
        "jprt_hook_safe",
    )
    assert R3_DISTANCES == (3, 5, 7)
    assert R3_EPR_INFIDELITY_GRID == (0.002, 0.005, 0.01, 0.02, 0.03, 0.05)
    assert R3_LOCAL_ERROR_GRID == (0.001, 0.002, 0.003)

    cfg = R3QECConfig(distance=5).validate()
    assert cfg.effective_rounds == 5

    for kwargs in (
        dict(distance=4),
        dict(memory_basis="y"),
        dict(policy="unknown_policy"),
        dict(p_local=-0.01),
        dict(epr_infidelity=1.1),
        dict(shots=0),
    ):
        with pytest.raises(ValueError):
            R3QECConfig(**kwargs).validate()


@pytest.mark.parametrize("distance,expected_qubits", [(3, 17), (5, 49), (7, 97)])
@pytest.mark.parametrize("memory_basis", ["z", "x"])
def test_compacted_rotated_surface_code_and_2d_grid_partition(
    distance: int, expected_qubits: int, memory_basis: str
) -> None:
    spec = build_compacted_rotated_surface_code(distance, memory_basis=memory_basis)
    assert spec["num_qubits"] == expected_qubits
    assert len(spec["data_qubits"]) == distance * distance
    assert len(spec["x_ancillas"]) + len(spec["z_ancillas"]) == distance * distance - 1
    assert set(spec["active_map"].values()) == set(range(expected_qubits))
    assert set(spec["qubit_coords"].keys()) == set(range(expected_qubits))

    # Deterministic 2D grid partitioning on 2x2 and 4x4
    for grid_side in (2, 4):
        q2c = partition_surface_code_2d_grid(spec, grid_side)
        assert set(q2c.keys()) == set(range(expected_qubits))
        for core in q2c.values():
            assert 0 <= core[0] < grid_side and 0 <= core[1] < grid_side
        counts = Counter(q2c.values())
        assert len(counts) >= 2
        # Verify balanced occupancy (not all qubits collapsed into one core)
        assert max(counts.values()) < expected_qubits


def test_is_seam_burst_hook_safe_css_symmetry() -> None:
    coords = {
        0: (1.0, 1.0),
        1: (3.0, 1.0),  # horizontal pair with 0: same y, different x
        2: (1.0, 3.0),  # vertical pair with 0: same x, different y
        3: (3.0, 3.0),  # diagonal pair with 0: different x and y
    }
    # X-stabilizer (mode='ctrl'): hook-safe iff identical y-coordinate (horizontal)
    assert is_seam_burst_hook_safe("X", [0, 1], coords) is True
    assert is_seam_burst_hook_safe("X", [0, 2], coords) is False
    assert is_seam_burst_hook_safe("X", [0, 3], coords) is False

    # Z-stabilizer (mode='tgt'): hook-safe iff identical x-coordinate (vertical)
    assert is_seam_burst_hook_safe("Z", [0, 2], coords) is True
    assert is_seam_burst_hook_safe("Z", [0, 1], coords) is False
    assert is_seam_burst_hook_safe("Z", [0, 3], coords) is False


@pytest.mark.parametrize("distance", [3, 5, 7])
@pytest.mark.parametrize("memory_basis", ["z", "x"])
@pytest.mark.parametrize("policy", ["monolithic_ref", "telegate_only_static", "jprt_full", "jprt_hook_safe"])
def test_noiseless_zero_nondeterministic_detectors_and_zero_errors(
    distance: int, memory_basis: str, policy: str
) -> None:
    cfg = R3QECConfig(
        distance=distance,
        rounds=distance,
        memory_basis=memory_basis,
        grid_side=2,
        policy=policy,
        p_local=0.0,
        epr_infidelity=0.0,
        idle_dephasing_prob=0.0,
        shots=10_000,
        seed=2001,
    )
    built = build_multicore_qec_stim_circuit(cfg)
    # Default allow_gauge_detectors=False MUST succeed -> strictly zero non-deterministic detectors!
    dem = built["noisy_circuit"].detector_error_model()
    assert dem.num_detectors > 0

    res = decode_multicore_qec_mwpm(cfg)
    assert res["evidence_class"] == "EC-5"
    assert res["logical_errors"] == 0
    assert res["decoded_ler"] == 0.0
    assert res["mean_detector_rate"] == 0.0
    assert res["raw_undecoded_obs_rate"] == 0.0


def test_noiseless_static_hh_cap_also_zero_errors() -> None:
    cfg = R3QECConfig(
        distance=3,
        rounds=3,
        memory_basis="z",
        grid_side=2,
        policy="static_hh_cap",
        p_local=0.0,
        epr_infidelity=0.0,
        idle_dephasing_prob=0.0,
        shots=10_000,
        seed=2001,
    )
    built = build_multicore_qec_stim_circuit(cfg)
    _ = built["noisy_circuit"].detector_error_model()
    res = decode_multicore_qec_mwpm(cfg)
    assert res["logical_errors"] == 0
    assert res["decoded_ler"] == 0.0
    assert res["mean_detector_rate"] == 0.0


@pytest.mark.parametrize("distance", [3, 5, 7])
@pytest.mark.parametrize("grid_side", [2, 4])
@pytest.mark.parametrize("memory_basis", ["z", "x"])
def test_jprt_hook_safe_preserves_exact_full_fault_distance_everywhere(
    distance: int, grid_side: int, memory_basis: str
) -> None:
    """Contract 5.2: jprt_hook_safe MUST achieve effective_distance == distance for ALL d in {3,5,7},
    grid_side in {2,4}, and memory_basis in {'z','x'}!"""
    cfg = R3QECConfig(
        distance=distance,
        rounds=distance,
        memory_basis=memory_basis,
        grid_side=grid_side,
        policy="jprt_hook_safe",
        p_local=0.001,
        epr_infidelity=0.01,
        shots=2_000,
        seed=2001,
    )
    built = build_multicore_qec_stim_circuit(cfg)
    err = built["noisy_circuit"].shortest_graphlike_error()
    assert len(err) == distance, (
        f"jprt_hook_safe lost fault distance on d={distance}, grid={grid_side}x{grid_side}, "
        f"basis={memory_basis}: got d_eff={len(err)} != {distance}"
    )

    res = decode_multicore_qec_mwpm(cfg)
    assert res["effective_distance"] == distance
    assert res["distance_preserved"] is True


@pytest.mark.parametrize(
    "distance,memory_basis",
    [(3, "z"), (5, "z"), (7, "z"), (5, "x"), (7, "x")],
)
def test_jprt_full_drops_fault_distance_due_to_hook_parallel_bursts(
    distance: int, memory_basis: str
) -> None:
    """Contract 5.2: unrestricted jprt_full MUST demonstrably drop effective_distance < distance."""
    cfg = R3QECConfig(
        distance=distance,
        rounds=distance,
        memory_basis=memory_basis,
        grid_side=2,
        policy="jprt_full",
        p_local=0.001,
        epr_infidelity=0.01,
        shots=2_000,
        seed=2001,
    )
    built = build_multicore_qec_stim_circuit(cfg)
    d_eff = len(built["noisy_circuit"].shortest_graphlike_error())
    assert d_eff < distance, (
        f"Expected jprt_full hook-error fault-distance drop (< {distance}) on d={distance}, "
        f"basis={memory_basis}, got d_eff={d_eff}"
    )

    res = decode_multicore_qec_mwpm(cfg)
    assert res["effective_distance"] == d_eff
    assert res["distance_preserved"] is False


def test_jprt_hook_safe_epr_savings_mwpm_decoding_and_subthreshold_suppression() -> None:
    common = dict(grid_side=2, memory_basis="z", p_local=0.001, epr_infidelity=0.01, shots=25_000, seed=2001)

    res_tele_d5 = decode_multicore_qec_mwpm(R3QECConfig(distance=5, policy="telegate_only_static", **common))
    res_full_d5 = decode_multicore_qec_mwpm(R3QECConfig(distance=5, policy="jprt_full", **common))
    res_safe_d5 = decode_multicore_qec_mwpm(R3QECConfig(distance=5, policy="jprt_hook_safe", **common))
    res_safe_d3 = decode_multicore_qec_mwpm(R3QECConfig(distance=3, policy="jprt_hook_safe", **common))
    res_mono_d5 = decode_multicore_qec_mwpm(R3QECConfig(distance=5, policy="monolithic_ref", **common))

    # Evidence class and exact fault distances
    for r in (res_tele_d5, res_full_d5, res_safe_d5, res_safe_d3, res_mono_d5):
        assert r["evidence_class"] == "EC-5"
        assert 0.0 <= r["decoded_ler_ci95_lo"] <= r["decoded_ler"] <= r["decoded_ler_ci95_hi"] <= 1.0
        # MWPM decoding should strictly outperform raw undecoded observable flip rate
        assert r["decoded_ler"] < r["raw_undecoded_obs_rate"]

    assert res_mono_d5["effective_distance"] == 5
    assert res_tele_d5["effective_distance"] == 5
    assert res_safe_d5["effective_distance"] == 5
    assert res_full_d5["effective_distance"] < 5

    # >= 10% seam EPR reduction vs telegate_only_static while blocking hook-parallel bursts
    assert res_safe_d5["bursts_per_round"] > 0
    assert res_safe_d5["hook_blocked_bursts_per_round"] > 0
    epr_savings = 1.0 - (res_safe_d5["eprs_per_round"] / res_tele_d5["eprs_per_round"])
    assert epr_savings >= 0.10, f"Expected >= 10% seam EPR savings, got {epr_savings:.4%}"

    # jprt_hook_safe decisively beats jprt_full in MWPM-decoded LER at d=5
    assert res_safe_d5["decoded_ler"] < res_full_d5["decoded_ler"]
    assert res_safe_d5["decoded_ler_ci95_hi"] < res_full_d5["decoded_ler_ci95_lo"]

    # Sub-threshold suppression: d=5 beats d=3 for jprt_hook_safe
    assert res_safe_d5["decoded_ler"] < res_safe_d3["decoded_ler"]


def test_wilson_ci_suppression_lambda_and_seam_threshold_helpers() -> None:
    # Wilson score binomial CI boundary checks
    rate0, lo0, hi0 = wilson_binomial_ci(0, 10_000)
    assert rate0 == 0.0
    assert 0.0 <= lo0 <= rate0 <= hi0 <= 1.0
    assert hi0 < 0.001

    rate_mid, lo_mid, hi_mid = wilson_binomial_ci(100, 10_000)
    assert rate_mid == pytest.approx(0.01, abs=1e-12)
    assert 0.0 < lo_mid < rate_mid < hi_mid < 1.0

    rate1, lo1, hi1 = wilson_binomial_ci(10_000, 10_000)
    assert rate1 == 1.0
    assert lo1 > 0.999
    assert hi1 <= 1.0 + 1e-12

    # Suppression factor Lambda = p_L(d) / p_L(d+2)
    lam_pos = compute_suppression_lambda(
        0.010, 0.002, errors_lo=500, errors_hi=100, shots_lo=50_000, shots_hi=50_000
    )
    lam_val = lam_pos.get("lambda_hat", lam_pos.get("lambda", lam_pos.get("lambda_est")))
    assert lam_val is not None and abs(float(lam_val) - 5.0) < 1e-9
    assert float(lam_pos["lambda_ci95_lo"]) < 5.0 < float(lam_pos["lambda_ci95_hi"])

    # Zero-error denominator must return None cleanly for point estimate with valid lower bound
    lam_zero = compute_suppression_lambda(
        0.010, 0.0, errors_lo=500, errors_hi=0, shots_lo=50_000, shots_hi=50_000
    )
    lam_zero_val = lam_zero.get("lambda_hat", lam_zero.get("lambda", lam_zero.get("lambda_est")))
    assert lam_zero_val is None
    assert lam_zero["lambda_ci95_lo"] is not None and float(lam_zero["lambda_ci95_lo"]) > 1.0

    # Synthetic threshold crossing at epr_infidelity = 0.025
    synthetic = []
    for infid in (0.005, 0.01, 0.02, 0.03, 0.05):
        for d, slope in ((3, 1.0), (5, 2.0), (7, 3.0)):
            ler = 0.05 + slope * (infid - 0.025)
            synthetic.append(
                {
                    "policy": "jprt_hook_safe",
                    "p_local": 0.001,
                    "grid_side": 2,
                    "memory_basis": "z",
                    "distance": d,
                    "epr_infidelity": infid,
                    "decoded_ler": max(1e-6, ler),
                }
            )
    th = estimate_seam_threshold(
        synthetic, policy="jprt_hook_safe", p_local=0.001, grid_side=2, memory_basis="z"
    )
    assert th["evidence_class"] == "EC-5"
    assert abs(float(th["threshold_d7_vs_d3"]) - 0.025) < 1e-6
    assert abs(float(th["threshold_d5_vs_d3"]) - 0.025) < 1e-6
    assert abs(float(th["threshold_d7_vs_d5"]) - 0.025) < 1e-6


@pytest.mark.parametrize("policy", ["telegate_only_static", "jprt_hook_safe"])
def test_track3b_timeline_coupled_qec_mwpm_enforces_capacity_and_zero_leaks(policy: str) -> None:
    res = run_timeline_coupled_qec_mwpm(
        distance=3,
        grid_side=2,
        q_core=6,
        policy=policy,
        excitation_rate_hz=200_000.0,
        memory_t2_s=0.01,
        raw_bell_fidelity=0.99,
        seed=2001,
        shots=5_000,
    )
    assert res["evidence_class"] == "EC-5"
    assert res["capacity_violations"] == 0
    assert res["illegal_cross_core_cx"] == 0
    assert res["resource_leaks"] == 0
    assert res["round_duration_s"] > 0.0
    assert res["round_t2_ratio"] > 0.0
    assert 0.0 <= res["decoded_ler_ci95_lo"] <= res["decoded_ler"] <= res["decoded_ler_ci95_hi"] <= 1.0
    if "effective_distance" in res:
        assert res["effective_distance"] == 3
