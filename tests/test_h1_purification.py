"""Comprehensive unit, exact-quantum, parity, and adversarial tests for H1 purification."""

from __future__ import annotations

from itertools import product

import numpy as np
import pytest
from qiskit import QuantumCircuit
from qiskit.quantum_info import DensityMatrix, Kraus, Operator, Pauli, Statevector, partial_trace, state_fidelity

from dequint.config import ModelConfig
from dequint.network import Network as H0Network
from dequint.quantum import age_channel, bbpssw, werner_channel
from dequint.workload import Request, make_workload
from dequint_v2.h1_purification import (
    H1_MODES,
    H1Config,
    PurificationGateNetwork,
    bbpssw_noisy,
    critical_rho_star,
    net_hop_fidelity_delta,
)

PAULIS_1Q = tuple(Operator(Pauli(label)).data for label in "IXYZ")


def _bell_density_qiskit(fidelity: float) -> DensityMatrix:
    qc = QuantumCircuit(2)
    qc.h(0)
    qc.cx(0, 1)
    phi_plus = DensityMatrix.from_instruction(qc)
    probs = werner_channel(fidelity)
    rho = np.zeros((4, 4), dtype=complex)
    for p, mat in zip(probs, PAULIS_1Q):
        rho += p * phi_plus.evolve(Operator(mat), [1]).data
    return DensityMatrix(rho)


def _two_qubit_depolarizing_kraus(error: float) -> Kraus:
    """Exact 16-element Kraus representation of (1 - e) II + (e/15) sum_{P != II} P."""
    ops = []
    for i, j in product(range(4), repeat=2):
        prob = (1.0 - error) if (i, j) == (0, 0) else (error / 15.0)
        if prob > 0.0:
            ops.append(np.sqrt(prob) * np.kron(PAULIS_1Q[j], PAULIS_1Q[i]))
    return Kraus(ops)


def _independent_bbpssw_noisy_qiskit(
    fidelity_a: float,
    fidelity_b: float,
    local_cnot_error: float,
) -> tuple[float, float]:
    """Independent 4-qubit Qiskit DensityMatrix evolution of noisy bilateral-CNOT BBPSSW.

    Qubit layout (Qiskit little-endian):
      q0 = A0, q1 = B0 (retained pair)
      q2 = A1, q3 = B1 (sacrificed target pair)
    Applies CX(0, 2) + 2Q depolarizing(e_loc) on [0, 2], then CX(1, 3) + 2Q depolarizing(e_loc)
    on [1, 3], then explicitly projects Z-basis measurements on [2, 3] and accepts m_A == m_B.
    """
    rho = _bell_density_qiskit(fidelity_b).tensor(_bell_density_qiskit(fidelity_a))
    depol = _two_qubit_depolarizing_kraus(local_cnot_error)

    cx_a = QuantumCircuit(4)
    cx_a.cx(0, 2)
    rho = rho.evolve(cx_a).evolve(depol, [0, 2])

    cx_b = QuantumCircuit(4)
    cx_b.cx(1, 3)
    rho = rho.evolve(cx_b).evolve(depol, [1, 3])

    phi_plus_qc = QuantumCircuit(2)
    phi_plus_qc.h(0)
    phi_plus_qc.cx(0, 1)
    phi_plus = Statevector.from_instruction(phi_plus_qc)

    indices = np.arange(16)
    accepted_mat = np.zeros((4, 4), dtype=complex)
    p_acc = 0.0
    for bit in (0, 1):
        mask = (((indices >> 2) & 1) == bit) & (((indices >> 3) & 1) == bit)
        projected = rho.data * np.outer(mask, mask)
        prob = float(np.trace(projected).real)
        if prob > 0.0:
            p_acc += prob
            reduced = partial_trace(DensityMatrix(projected / prob), [2, 3])
            accepted_mat += prob * reduced.data

    retained = DensityMatrix(accepted_mat / p_acc)
    fid = float(state_fidelity(retained, phi_plus))
    return fid, p_acc


@pytest.mark.parametrize(
    "fa,fb",
    [
        (1.0, 1.0),
        (0.95, 0.95),
        (0.88, 0.88),
        (0.80, 0.80),
        (0.90, 0.65),
        (0.70, 0.70),
        (0.50, 0.50),
        (0.25, 0.25),
        (0.20, 0.95),
    ],
)
def test_bbpssw_noisy_zero_error_matches_frozen_h0_exact(fa: float, fb: float) -> None:
    f_ref, p_ref = bbpssw(fa, fb)
    f_v2, p_v2 = bbpssw_noisy(fa, fb, local_cnot_error=0.0)
    assert abs(f_v2 - f_ref) <= 1e-12
    assert abs(p_v2 - p_ref) <= 1e-12


@pytest.mark.parametrize("e_loc", [0.0, 0.002, 0.005, 0.05, 0.25, 0.75, 1.0])
@pytest.mark.parametrize("fa,fb", [(0.92, 0.92), (0.88, 0.79), (0.70, 0.66), (0.50, 0.85)])
def test_bbpssw_noisy_matches_independent_4qubit_qiskit_density_matrix(
    fa: float, fb: float, e_loc: float
) -> None:
    f_code, p_code = bbpssw_noisy(fa, fb, local_cnot_error=e_loc)
    f_qk, p_qk = _independent_bbpssw_noisy_qiskit(fa, fb, local_cnot_error=e_loc)
    assert abs(f_code - f_qk) <= 1e-12, f"Fidelity mismatch at ({fa},{fb},{e_loc}): {f_code} vs {f_qk}"
    assert abs(p_code - p_qk) <= 1e-12, f"Acceptance mismatch at ({fa},{fb},{e_loc}): {p_code} vs {p_qk}"
    assert 0.0 <= f_code <= 1.0
    assert 0.0 < p_code <= 1.0


def test_bbpssw_noisy_monotonicity_and_validation() -> None:
    fids = [bbpssw_noisy(0.90, 0.90, local_cnot_error=e)[0] for e in (0.0, 0.002, 0.005, 0.02, 0.1)]
    assert all(fids[i] > fids[i + 1] for i in range(len(fids) - 1))

    for bad in (-0.01, 1.01, float("nan"), float("inf")):
        with pytest.raises(ValueError):
            bbpssw_noisy(0.90, 0.90, local_cnot_error=bad)
        with pytest.raises(ValueError):
            bbpssw_noisy(bad, 0.90, local_cnot_error=0.0)


@pytest.mark.parametrize(
    "f0,expected_rho_star",
    [
        (0.70, 0.03862),
        (0.85, 0.03640),
        (0.88, 0.03231),
        (0.92, 0.02463),
        (0.95, 0.01699),
    ],
)
def test_analytical_rho_star_matches_numerical_quantum_py_and_flips_sign(
    f0: float, expected_rho_star: float
) -> None:
    rho_star = critical_rho_star(f0, alpha_par=2.0, local_cnot_error=0.0)
    assert abs(rho_star - expected_rho_star) < 5e-5

    # Exact cross-check against frozen dequint.quantum primitives at multiple rho values
    t2 = 0.01
    for rho in (0.5 * rho_star, 0.9 * rho_star, rho_star, 1.1 * rho_star, 2.0 * rho_star):
        tau_raw = rho * t2
        # Pair 1 ages at both endpoints (2 * tau_raw) while Pair 2 is generated
        f1_num = float(age_channel(werner_channel(f0), 2.0 * tau_raw, t2)[0])
        f_pur_num, p_acc_num = bbpssw(f1_num, f0)
        tau_pur_num = (2.0 * tau_raw) / p_acc_num
        f_hop_raw_num = float(age_channel(werner_channel(f0), tau_raw, t2)[0])
        f_hop_pur_num = float(age_channel(werner_channel(f_pur_num), tau_pur_num, t2)[0])
        delta_num = f_hop_pur_num - f_hop_raw_num

        res = net_hop_fidelity_delta(f0, rho, alpha_par=2.0, local_cnot_error=0.0)
        assert abs(res["f1_aged"] - f1_num) <= 1e-12
        assert abs(res["f_pur"] - f_pur_num) <= 1e-12
        assert abs(res["p_acc"] - p_acc_num) <= 1e-12
        assert abs(res["f_hop_raw"] - f_hop_raw_num) <= 1e-12
        assert abs(res["f_hop_pur"] - f_hop_pur_num) <= 1e-12
        assert abs(res["delta_f_hop"] - delta_num) <= 1e-12

    # Sign flip verification strictly across rho*
    below = net_hop_fidelity_delta(f0, 0.9 * rho_star, alpha_par=2.0)["delta_f_hop"]
    at_root = net_hop_fidelity_delta(f0, rho_star, alpha_par=2.0)["delta_f_hop"]
    above = net_hop_fidelity_delta(f0, 1.1 * rho_star, alpha_par=2.0)["delta_f_hop"]
    assert below > 0.0
    assert abs(at_root) < 1e-8
    assert above < 0.0


def test_rho_star_edge_cases_and_monotonicity() -> None:
    assert critical_rho_star(0.50) == 0.0
    assert critical_rho_star(0.40) == 0.0
    assert critical_rho_star(1.00) == 0.0
    # High local CNOT error kills purification even at rho -> 0
    assert critical_rho_star(0.92, local_cnot_error=0.05) == 0.0
    # Parallel pair servers (alpha_par=1.5) strictly widens purification window vs sequential (2.0)
    assert critical_rho_star(0.88, alpha_par=1.5) > critical_rho_star(0.88, alpha_par=2.0)
    # Local CNOT noise shrinks rho*
    assert critical_rho_star(0.88, local_cnot_error=0.002) < critical_rho_star(0.88, local_cnot_error=0.0)


def test_def_w1_04_override_of_h0_080_threshold_in_always_purify_and_adaptive() -> None:
    """DEF-W1-04: always_purify and adaptive modes MUST NOT be silently skipped when F0 > 0.80."""
    base = ModelConfig(
        mesh_side=4,
        policy="adaptive",
        placement="free",
        excitation_rate_hz=200_000,
        raw_bell_fidelity=0.88,  # strictly > default purification_threshold=0.80!
        purification_threshold=0.80,
        memory_t2_s=0.01,
        deadline_s=0.01,
        minimum_process_fidelity=0.90,
    )
    reqs = make_workload(4, 16, 10_000, seed=1001, deadline_s=0.01)

    res_always = PurificationGateNetwork(
        H1Config(base=base, mode="always_purify"), reqs, seed=1001, run_id="t_always"
    ).run()
    assert res_always["summary"]["evidence_class"] == "EC-3"
    assert res_always["summary"]["resource_leaks"] == 0
    assert res_always["summary"]["purification_attempts"] > 0
    assert res_always["summary"]["purified_hops"] > 0
    assert res_always["summary"]["raw_hops"] == 0

    for mode in ("coherence_gate_only", "joint_gate_plus_admission"):
        res_adapt = PurificationGateNetwork(
            H1Config(base=base, mode=mode), reqs, seed=1001, run_id=f"t_{mode}"
        ).run()
        assert res_adapt["summary"]["resource_leaks"] == 0
        assert res_adapt["summary"]["purification_attempts"] > 0, f"{mode} was blocked by 0.80 guard!"
        assert res_adapt["summary"]["purified_hops"] > 0


def test_h0_parity_and_c10_reproduction_at_slow_low_fidelity() -> None:
    """always_raw & always_purify match frozen H0 Network verbatim at F0=0.70 (C10 collapse)."""
    reqs = make_workload(4, 48, 10_000, seed=1001, deadline_s=0.01)
    base_raw = ModelConfig(
        mesh_side=4,
        policy="adaptive",
        placement="free",
        excitation_rate_hz=20_000,
        raw_bell_fidelity=0.70,
        purification_rounds=0,
        memory_t2_s=0.01,
        deadline_s=0.01,
        minimum_process_fidelity=0.90,
    )
    base_pur = ModelConfig(
        mesh_side=4,
        policy="adaptive",
        placement="free",
        excitation_rate_hz=20_000,
        raw_bell_fidelity=0.70,
        purification_rounds=1,
        memory_t2_s=0.01,
        deadline_s=0.01,
        minimum_process_fidelity=0.90,
    )

    h0_raw = H0Network(base_raw, reqs, seed=1001, run_id="h0_raw").run()
    v2_raw = PurificationGateNetwork(
        H1Config(base=base_raw, mode="always_raw"), reqs, seed=1001, run_id="v2_raw"
    ).run()
    assert v2_raw["summary"]["completed"] == h0_raw["summary"]["completed"]
    assert v2_raw["summary"]["quality_qualified"] == h0_raw["summary"]["quality_qualified"]
    assert v2_raw["summary"]["attempts"] == h0_raw["summary"]["attempts"]
    assert v2_raw["summary"]["mean_completed_process_fidelity"] == pytest.approx(
        h0_raw["summary"]["mean_completed_process_fidelity"], abs=1e-12
    )

    h0_pur = H0Network(base_pur, reqs, seed=1001, run_id="h0_pur").run()
    v2_pur = PurificationGateNetwork(
        H1Config(base=base_pur, mode="always_purify"), reqs, seed=1001, run_id="v2_pur"
    ).run()
    assert v2_pur["summary"]["completed"] == h0_pur["summary"]["completed"]
    assert v2_pur["summary"]["attempts"] == h0_pur["summary"]["attempts"]
    # C10 signature: unconditional purification at 20 kHz degrades completion & latency vs raw
    assert v2_pur["summary"]["completed"] < v2_raw["summary"]["completed"]
    assert v2_pur["summary"]["mean_completed_latency_s"] > v2_raw["summary"]["mean_completed_latency_s"]

    # Coherence gate detects rho > rho* at 20 kHz and bypasses purification completely
    v2_gate = PurificationGateNetwork(
        H1Config(base=base_raw, mode="coherence_gate_only"), reqs, seed=1001, run_id="v2_gate"
    ).run()
    assert v2_gate["summary"]["rho_base"] > v2_gate["summary"]["rho_star"]
    assert v2_gate["summary"]["purified_hops"] == 0
    assert v2_gate["summary"]["purification_attempts"] == 0


def test_admission_shedding_zero_epr_cost_and_all_offered_denominator() -> None:
    """Shedded requests consume 0 EPRs/memories and remain in the all-offered denominator."""
    base = ModelConfig(
        mesh_side=4,
        policy="adaptive",
        placement="free",
        excitation_rate_hz=20_000,
        raw_bell_fidelity=0.65,
        memory_t2_s=0.01,
        deadline_s=0.005,
        minimum_process_fidelity=0.90,
    )
    reqs = make_workload(4, 24, 10_000, seed=1002, deadline_s=0.005)

    for mode in ("admission_only", "joint_gate_plus_admission"):
        res = PurificationGateNetwork(
            H1Config(base=base, mode=mode), reqs, seed=1002, run_id=f"shed_{mode}", trace=True
        ).run()
        summary = res["summary"]
        rows = res["requests"]
        assert len(rows) == len(reqs) == summary["offered"]
        assert summary["admission_shed"] > 0
        assert sum(summary["terminal_partition"].values()) == summary["offered"]
        assert summary["resource_leaks"] == 0
        assert summary["quality_qualified_rate"] == pytest.approx(
            summary["quality_qualified"] / summary["offered"], abs=1e-15
        )
        assert summary["completion_rate"] == pytest.approx(
            summary["completed"] / summary["offered"], abs=1e-15
        )

        shed_rows = [r for r in rows if r["terminal_reason"] == "admission_shed_infeasible"]
        assert len(shed_rows) == summary["admission_shed"]
        for row in shed_rows:
            assert row["completed"] is False
            assert row["quality_qualified"] is False
            assert row["process_fidelity"] is None
            assert row["epr_attempts"] == 0
            assert row["raw_pairs"] == 0
            assert row["consumed_pairs"] == 0
            assert row["purification_attempts"] == 0
            assert row["quantum_queue_wait_s"] == 0.0


def test_zero_oracle_peek_and_t2_calibration_plant_isolation() -> None:
    """Future arrivals cannot influence earlier decisions; t2_calibration_scale never alters plant physics."""
    base = ModelConfig(
        mesh_side=4,
        policy="adaptive",
        placement="free",
        excitation_rate_hz=200_000,
        raw_bell_fidelity=0.88,
        memory_t2_s=0.01,
        deadline_s=0.01,
        minimum_process_fidelity=0.90,
    )
    r_early = Request(request_id=0, source=(0, 0), destination=(3, 3), arrival_s=0.0, deadline_s=0.005)
    r_future = Request(request_id=1, source=(0, 1), destination=(3, 2), arrival_s=0.008, deadline_s=0.013)

    cfg = H1Config(base=base, mode="joint_gate_plus_admission")
    solo = PurificationGateNetwork(cfg, [r_early], seed=2001, trace=True).run()
    with_future = PurificationGateNetwork(cfg, [r_early, r_future], seed=2001, trace=True).run()

    row_solo = solo["requests"][0]
    row_pair = [r for r in with_future["requests"] if r["request_id"] == 0][0]
    for key in (
        "meeting",
        "completed",
        "quality_qualified",
        "terminal_reason",
        "purify_planned",
        "latency_s",
        "process_fidelity",
        "epr_attempts",
        "purified_hops",
    ):
        assert row_solo[key] == row_pair[key], f"Oracle peek detected on field {key}!"

    # Trace explicitly marks observable-state-only decisions
    decision_events = [
        ev for ev in solo["events"] if ev["action"] in {"route_decision", "admission_shed"}
    ]
    assert decision_events and all(ev.get("observable_state_only") is True for ev in decision_events)

    # Plant physics isolation: in always_raw, t2_calibration_scale MUST NOT alter physical aging
    reqs = make_workload(4, 12, 10_000, seed=2002, deadline_s=0.01)
    r_nom = PurificationGateNetwork(
        H1Config(base=base, mode="always_raw", t2_calibration_scale=1.0), reqs, seed=2002
    ).run()
    r_mis = PurificationGateNetwork(
        H1Config(base=base, mode="always_raw", t2_calibration_scale=0.5), reqs, seed=2002
    ).run()
    assert r_nom["summary"]["mean_completed_process_fidelity"] == pytest.approx(
        r_mis["summary"]["mean_completed_process_fidelity"], abs=1e-15
    )
    assert r_nom["summary"]["completed"] == r_mis["summary"]["completed"]


@pytest.mark.parametrize("mode", sorted(H1_MODES))
def test_all_five_h1_modes_zero_resource_leaks_and_valid_fidelities(mode: str) -> None:
    base = ModelConfig(
        mesh_side=4,
        policy="adaptive",
        placement="restored",
        excitation_rate_hz=200_000,
        raw_bell_fidelity=0.92,
        memory_t2_s=0.01,
        deadline_s=0.01,
        minimum_process_fidelity=0.90,
    )
    reqs = make_workload(4, 16, 10_000, seed=1003, deadline_s=0.01)
    res = PurificationGateNetwork(H1Config(base=base, mode=mode), reqs, seed=1003).run()
    assert res["summary"]["resource_leaks"] == 0
    assert res["summary"]["offered"] == 16
    for row in res["requests"]:
        if row["completed"]:
            assert 0.0 <= row["process_fidelity"] <= 1.0
        else:
            assert row["process_fidelity"] is None
