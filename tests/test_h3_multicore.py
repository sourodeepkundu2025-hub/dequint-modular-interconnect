"""Comprehensive capacity, Choi, Stim QEC, DAG, and SABRE tests for H3 multi-core compiler."""

from __future__ import annotations

from collections import Counter

import numpy as np
import pytest
from qiskit import QuantumCircuit
from qiskit.quantum_info import Statevector

from dequint.quantum import werner_channel
from dequint_v2.h3_multicore_compiler import (
    CHOI_TOLERANCE,
    VALID_POLICIES,
    CoreCapacityState,
    H3Config,
    build_h3_circuit,
    compose_path_epr_channel,
    default_h3_base_config,
    evaluate_clifford_stabilizer_fidelity,
    intra_core_coupling_map,
    partition_balanced_capacity,
    schedule_multicore_circuit,
    verify_telegate_burst_choi,
    verify_telegate_choi,
)


def _independent_cat_telegate_choi_check(k: int, *, drop_z: bool = False) -> float:
    """Independent Qiskit 2.2.3 reference-entangled Choi check for k-target control-shared telegate."""
    n_data = k + 1
    n_sr = 2 * n_data
    n_tot = n_sr + 2
    comm_a, comm_b = n_sr, n_sr + 1

    qc_ref = QuantumCircuit(n_sr)
    for i in range(n_data):
        qc_ref.h(n_data + i)
        qc_ref.cx(n_data + i, i)
    for j in range(1, n_data):
        qc_ref.cx(0, j)
    psi_ref = Statevector.from_instruction(qc_ref).data
    rho_ref = np.outer(psi_ref, psi_ref.conj())

    dim_sr = 1 << n_sr
    rho_out = np.zeros((dim_sr, dim_sr), dtype=np.complex128)
    for ma in (0, 1):
        for mb in (0, 1):
            qc1 = QuantumCircuit(n_tot)
            for i in range(n_data):
                qc1.h(n_data + i)
                qc1.cx(n_data + i, i)
            qc1.h(comm_a)
            qc1.cx(comm_a, comm_b)
            qc1.cx(0, comm_a)
            sv1 = Statevector.from_instruction(qc1).data.reshape((2, 2, dim_sr))
            proj = np.zeros_like(sv1)
            proj[:, ma, :] = sv1[:, ma, :]

            qc2 = QuantumCircuit(n_tot)
            if ma == 1:
                qc2.x(comm_b)
            for j in range(1, n_data):
                qc2.cx(comm_b, j)
            qc2.h(comm_b)
            sv2 = Statevector(proj.reshape(-1)).evolve(qc2).data.reshape((2, 2, dim_sr))
            branch = sv2[mb, ma, :].copy()
            if mb == 1 and not drop_z:
                qc3 = QuantumCircuit(n_sr)
                qc3.z(0)
                branch = Statevector(branch).evolve(qc3).data
            rho_out += np.outer(branch, branch.conj())

    return float(np.max(np.abs(rho_out - rho_ref)))


def _assert_trace_dag_and_coverage(circuit_spec: dict, result: dict) -> None:
    """Independently verify 1-to-1 source gate coverage and causal predecessor ordering."""
    ops = circuit_spec["operations"]
    op_by_id = {op["op_id"]: op for op in ops}
    trace = result["operation_trace"]
    seen_ids = [row["op_id"] for row in trace]
    assert len(seen_ids) == len(ops), "Duplicate or missing ops in trace"
    assert set(seen_ids) == set(op_by_id.keys()), "Trace does not cover all source gates 1-to-1"

    end_by_id = {row["op_id"]: row["end_s"] for row in trace}
    start_by_id = {row["op_id"]: row["start_s"] for row in trace}
    for row in trace:
        oid = row["op_id"]
        assert row["end_s"] >= row["start_s"] - 1e-12
        for pred in op_by_id[oid]["predecessors"]:
            assert end_by_id[pred] <= start_by_id[oid] + 1e-12, (
                f"DAG violation: pred {pred} ended at {end_by_id[pred]} > op {oid} start {start_by_id[oid]}"
            )


def _assert_mapping_injective_and_bounded(mapping: dict, num_qubits: int, mesh_side: int, q_core: int) -> None:
    assert set(mapping.keys()) == set(range(num_qubits))
    counts = Counter(mapping.values())
    for core, cnt in counts.items():
        assert 0 <= core[0] < mesh_side and 0 <= core[1] < mesh_side
        assert cnt <= q_core


def test_core_capacity_state_invariants_overflow_and_swap() -> None:
    # 2x2 cores, q_core=2, 4 qubits placed 2 each on (0,0) and (0,1)
    init = {0: (0, 0), 1: (0, 0), 2: (0, 1), 3: (0, 1)}
    st = CoreCapacityState.from_mapping(2, 2, init)
    st.assert_invariants(4)
    assert st.vacant_slots((0, 0)) == 0
    assert st.vacant_slots((1, 0)) == 2

    # Moving into full core MUST raise RuntimeError
    with pytest.raises(RuntimeError, match="capacity"):
        st.move_qubit(0, (0, 1))

    # Capacity-preserving swap between full cores succeeds cleanly
    st.swap_qubits(0, 2)
    st.assert_invariants(4)
    assert st.qubit_to_core[0] == (0, 1)
    assert st.qubit_to_core[2] == (0, 0)
    assert st.max_occupancy() == 2

    # Moving into core with vacant slot succeeds
    st.move_qubit(0, (1, 0))
    st.assert_invariants(4)
    assert st.qubit_to_core[0] == (1, 0)

    # Corrupting occupancy > q_core must fail assert_invariants loudly
    st.core_to_qubits[(0, 0)].add(99)
    with pytest.raises(AssertionError):
        st.assert_invariants(4)


def test_choi_exactness_telegate_and_burst_plus_mutations() -> None:
    # Single-gate Cat-entangler telegate
    res1 = verify_telegate_choi(mutate_drop_z=False)
    assert res1["evidence_class"] == "EC-2"
    assert res1["passed"] is True
    assert res1["max_choi_error"] <= CHOI_TOLERANCE
    assert res1["h0_verify_channel_max_choi_error"] <= CHOI_TOLERANCE
    assert res1["process_fidelity"] == pytest.approx(1.0, abs=1e-12)
    assert _independent_cat_telegate_choi_check(k=1, drop_z=False) <= 1e-12

    # Mutation MUST fail loudly (> 0.1)
    mut1 = verify_telegate_choi(mutate_drop_z=True)
    assert mut1["passed"] is False
    assert mut1["max_choi_error"] > 0.1
    assert _independent_cat_telegate_choi_check(k=1, drop_z=True) > 0.1

    # k=2 and k=3 bursts (both control-shared and target-shared)
    for k in (2, 3):
        for mode in ("ctrl", "tgt"):
            res_b = verify_telegate_burst_choi(k=k, mode=mode, mutate_drop_z=False)
            assert res_b["passed"] is True
            assert res_b["epr_pairs_consumed"] == 1
            assert res_b["max_choi_error"] <= CHOI_TOLERANCE
            assert res_b["process_fidelity"] == pytest.approx(1.0, abs=1e-12)

            mut_b = verify_telegate_burst_choi(k=k, mode=mode, mutate_drop_z=True)
            assert mut_b["passed"] is False
            # Standard Choi-Jamiolkowski J = d * rho_choi has dimension-independent error 1.0 (ctrl) / 0.5 (tgt),
            # normalized Choi error is 2^{-(k+1)} (ctrl Z-dephasing) / 2^{-(k+2)} (tgt X-dephasing),
            # and process fidelity collapses from 1.0 to 0.5!
            assert mut_b["max_choi_error"] > 0.1
            assert mut_b["process_fidelity"] == pytest.approx(0.5, abs=1e-12)
            if "normalized_choi_max_error" in mut_b:
                expected_norm = 2.0 ** (-(k + 1)) if mode == "ctrl" else 2.0 ** (-(k + 2))
                assert mut_b["normalized_choi_max_error"] == pytest.approx(expected_norm, abs=1e-12)

    assert _independent_cat_telegate_choi_check(k=2, drop_z=False) <= 1e-12
    assert _independent_cat_telegate_choi_check(k=2, drop_z=True) > 0.1


def test_r27_pauli_convolution_beats_scalar_metadata_shortcut() -> None:
    """R-27: multi-hop Werner entanglement swap uses exact Pauli convolution (0.72667), NOT scalar F_a*F_b (0.72)."""
    ch_a = werner_channel(0.80)
    ch_b = werner_channel(0.90)
    composed = compose_path_epr_channel([ch_a, ch_b], swap_pauli_error=0.0)
    expected_exact = 0.80 * 0.90 + (1.0 - 0.80) * (1.0 - 0.90) / 3.0  # 0.7266666666666667
    naive_scalar = 0.80 * 0.90  # 0.72
    assert abs(float(composed[0]) - expected_exact) <= 1e-12
    assert abs(float(composed[0]) - naive_scalar) > 0.006
    assert abs(float(np.sum(composed)) - 1.0) <= 1e-12


def test_surface_code_compaction_and_stim_noiseless_verification() -> None:
    d3 = build_h3_circuit("surface_code", 3, seed=1001)
    assert d3["num_qubits"] == 17  # 9 data + 8 ancilla compacted!
    assert d3["is_clifford"] is True
    assert set(d3["active_map"].values()) == set(range(17))
    assert d3["stim_circuit"] is not None

    d5 = build_h3_circuit("surface_code", 5, seed=1001)
    assert d5["num_qubits"] == 49  # 25 data + 24 ancilla compacted!
    assert d5["is_clifford"] is True
    assert set(d5["active_map"].values()) == set(range(49))

    # Noiseless Stim sampling must produce strictly 0.0 detector and logical-Z errors
    for spec in (d3, d5):
        eval0 = evaluate_clifford_stabilizer_fidelity(spec, [], seed=2001, shots=1024)
        assert eval0["surface_code_logical_error_rate"] == 0.0
        assert eval0["surface_code_detector_error_rate"] == 0.0
        assert eval0["clifford_stabilizer_fidelity"] == 1.0
        assert eval0["end_to_end_state_fidelity"] is None

    # Noiseless GHZ must achieve 1.0 stabilizer fidelity
    ghz = build_h3_circuit("ghz", 16, seed=1001)
    assert ghz["num_qubits"] == 16 and ghz["is_clifford"] is True
    eval_ghz = evaluate_clifford_stabilizer_fidelity(ghz, [], seed=2001, shots=1024)
    assert eval_ghz["clifford_stabilizer_fidelity"] == 1.0

    # Non-Clifford QFT & QAOA must ALWAYS return None fidelities
    for fam in ("qft", "qaoa_3reg"):
        spec = build_h3_circuit(fam, 16, seed=1001)
        assert spec["is_clifford"] is False
        ev_nc = evaluate_clifford_stabilizer_fidelity(spec, [], seed=2001, shots=512)
        assert ev_nc["clifford_stabilizer_fidelity"] is None
        assert ev_nc["end_to_end_state_fidelity"] is None
        assert ev_nc["surface_code_logical_error_rate"] is None


def test_pinned_1d_line_coupling_map_for_intercore_sabre_cut() -> None:
    """DEF-W1-05: intercore_sabre_cut intra-core graph is strictly 1D linear chain 0-1-...-(q_core-1)."""
    for q_core in (4, 5, 6):
        cmap = intra_core_coupling_map(q_core)
        edges = set(cmap.get_edges())
        expected = {(i, i + 1) for i in range(q_core - 1)} | {(i + 1, i) for i in range(q_core - 1)}
        assert edges == expected
        # Non-adjacent endpoints (0, q_core - 1) must NOT be directly connected
        assert (0, q_core - 1) not in edges

    spec = build_h3_circuit("qft", 16, seed=1001)
    cfg = H3Config(
        base=default_h3_base_config(mesh_side=2),
        policy="intercore_sabre_cut",
        mesh_side=2,
        q_core=6,
    )
    res = schedule_multicore_circuit(cfg, spec, seed=1001)
    s = res["summary"]
    assert s["completed"] is True
    assert s["intra_core_coupling"] == "line_1d"
    assert s["capacity_violations"] == 0
    assert s["illegal_cross_core_cx"] == 0
    assert s["resource_leaks"] == 0
    assert s["intra_core_swaps"] > 0  # 1D line routing on QFT-16 requires local SWAPs
    assert s["end_to_end_state_fidelity"] is None


@pytest.mark.parametrize("policy", VALID_POLICIES)
def test_all_nine_h3_policies_on_qft16_invariants_and_null_fidelity(policy: str) -> None:
    spec = build_h3_circuit("qft", 16, seed=1001)
    cfg = H3Config(
        base=default_h3_base_config(mesh_side=2),
        policy=policy,
        mesh_side=2,
        q_core=6,
    )
    res = schedule_multicore_circuit(cfg, spec, seed=1001)
    s = res["summary"]

    assert s["evidence_class"] == "EC-5"
    assert s["completed"] is True
    assert s["max_core_occupancy"] <= 6
    assert s["capacity_violations"] == 0
    assert s["illegal_cross_core_cx"] == 0
    assert s["dag_order_violations"] == 0
    assert s["resource_leaks"] == 0
    assert s["source_gate_coverage"] == 1.0
    assert s["total_epr_pairs"] > 0
    assert s["intercore_cuts"] > 0
    # Strict non-Clifford null-fidelity enforcement
    assert s["end_to_end_state_fidelity"] is None
    assert s["clifford_stabilizer_fidelity"] is None
    assert s["surface_code_logical_error_rate"] is None

    # Recreated baseline explicit tagging
    if policy in {"telegate_only_static", "time_slice_repartition"}:
        assert s["is_recreated_baseline"] is True
        assert s["recreated_baseline_label"] != ""
    else:
        assert s["is_recreated_baseline"] is False

    _assert_mapping_injective_and_bounded(res["initial_mapping"], 16, 2, 6)
    _assert_mapping_injective_and_bounded(res["final_mapping"], 16, 2, 6)
    _assert_trace_dag_and_coverage(spec, res)


def test_tight_packing_q_core_4_cold_victim_eviction_swap_charges_return_hops() -> None:
    """DEF-W1-01: qft_16 on 2x2 at q_core=4 (0 vacant slots!) succeeds via cold_victim swap charging return hops."""
    spec = build_h3_circuit("qft", 16, seed=1001)
    base = default_h3_base_config(mesh_side=2)

    for policy in ("static_hh_cap", "queue_rendezvous_cap"):
        cfg = H3Config(base=base, policy=policy, mesh_side=2, q_core=4, deadline_s=1.0)
        res = schedule_multicore_circuit(cfg, spec, seed=1001)
        s = res["summary"]
        assert s["completed"] is True
        assert s["max_core_occupancy"] == 4
        assert s["capacity_violations"] == 0
        assert s["illegal_cross_core_cx"] == 0
        assert s["resource_leaks"] == 0
        assert s["eviction_swaps"] > 0
        assert len(res["eviction_log"]) > 0
        for ev in res["eviction_log"]:
            assert ev["incoming"] != ev["cold_victim"]
            assert ev["forward_hops"] > 0
            assert ev["return_hops"] > 0
        _assert_mapping_injective_and_bounded(res["final_mapping"], 16, 2, 4)
        _assert_trace_dag_and_coverage(spec, res)

    # jprt_full uses telegate (0 vacant slots needed!) and avoids eviction thrashing
    res_jprt = schedule_multicore_circuit(
        H3Config(base=base, policy="jprt_full", mesh_side=2, q_core=4, deadline_s=1.0),
        spec,
        seed=1001,
    )
    assert res_jprt["summary"]["completed"] is True
    assert res_jprt["summary"]["capacity_violations"] == 0
    assert res_jprt["summary"]["telegate_ops"] > 0
    assert res_jprt["summary"]["telegate_bursts"] > 0
    assert res_jprt["summary"]["eviction_swaps"] < res["summary"]["eviction_swaps"]


def test_surface_codes_ghz_and_qaoa_end_to_end_scheduling() -> None:
    # QAOA-16 (non-Clifford -> fidelity must be None)
    qaoa = build_h3_circuit("qaoa_3reg", 16, seed=1001)
    res_qaoa = schedule_multicore_circuit(
        H3Config(base=default_h3_base_config(mesh_side=2), policy="jprt_full", mesh_side=2, q_core=6),
        qaoa, seed=1001,
    )
    assert res_qaoa["summary"]["completed"] is True
    assert res_qaoa["summary"]["end_to_end_state_fidelity"] is None
    assert res_qaoa["summary"]["capacity_violations"] == 0
    _assert_trace_dag_and_coverage(qaoa, res_qaoa)

    # GHZ-16 (Clifford -> Stim stabilizer fidelity in (0, 1])
    ghz = build_h3_circuit("ghz", 16, seed=1001)
    res_ghz = schedule_multicore_circuit(
        H3Config(base=default_h3_base_config(mesh_side=2), policy="jprt_full", mesh_side=2, q_core=6),
        ghz, seed=1001, stim_shots=2048,
    )
    assert res_ghz["summary"]["completed"] is True
    assert 0.0 < res_ghz["summary"]["clifford_stabilizer_fidelity"] <= 1.0
    assert res_ghz["summary"]["capacity_violations"] == 0

    # Rotated surface code d=3 (17 active qubits, 2x2, q_core=6)
    sc3 = build_h3_circuit("surface_code", 3, seed=1001)
    res_sc3 = schedule_multicore_circuit(
        H3Config(base=default_h3_base_config(mesh_side=2), policy="jprt_full", mesh_side=2, q_core=6),
        sc3, seed=1001, stim_shots=2048,
    )
    s3 = res_sc3["summary"]
    assert s3["completed"] is True
    assert s3["capacity_violations"] == 0
    assert s3["illegal_cross_core_cx"] == 0
    assert 0.0 <= s3["surface_code_logical_error_rate"] <= 1.0
    assert s3["surface_code_round_duration_s"] > 0.0
    assert s3["end_to_end_state_fidelity"] is None
    _assert_trace_dag_and_coverage(sc3, res_sc3)

    # Rotated surface code d=5 (49 active qubits, 4x4, q_core=5)
    sc5 = build_h3_circuit("surface_code", 5, seed=1001)
    res_sc5 = schedule_multicore_circuit(
        H3Config(base=default_h3_base_config(mesh_side=4), policy="jprt_full", mesh_side=4, q_core=5, deadline_s=1.0),
        sc5, seed=1001, stim_shots=1024,
    )
    s5 = res_sc5["summary"]
    assert s5["completed"] is True
    assert s5["max_core_occupancy"] <= 5
    assert s5["capacity_violations"] == 0
    assert s5["illegal_cross_core_cx"] == 0
    assert 0.0 <= s5["surface_code_logical_error_rate"] <= 1.0
    assert s5["surface_code_round_duration_s"] > 0.0
    _assert_trace_dag_and_coverage(sc5, res_sc5)


def test_forced_cut_contract_rejects_monolithic_fit() -> None:
    ghz_small = build_h3_circuit("ghz", 6, seed=1001)
    cfg = H3Config(base=default_h3_base_config(mesh_side=2), policy="jprt_full", mesh_side=2, q_core=6)
    with pytest.raises(ValueError, match="Forced-cut"):
        schedule_multicore_circuit(cfg, ghz_small, seed=1001)

    with pytest.raises(ValueError, match="Insufficient chip capacity"):
        partition_balanced_capacity(ghz_small["operations"], 20, mesh_side=2, q_core=4)
