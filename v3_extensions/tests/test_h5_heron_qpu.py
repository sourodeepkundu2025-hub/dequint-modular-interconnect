"""Unit tests for H5 Heron r2 superconducting dynamic-circuit primitive verification."""
from __future__ import annotations
import json
from dequint_v3.h5_heron_qpu_primitive import (
    H5_ARMS, H5_BASES, H5_DISTANCES, H5_PROBES, KINGSTON_PINNED_CHAIN,
    analyze_h5_hardware_results, build_counterbalanced_h5_manifest,
    build_h5_logical_circuit, exact_noiseless_tvd, logical_to_pinned_physical_qasm3,
)

def test_h5_all_108_circuits_exact_noiseless_tvd_zero() -> None:
    max_tvd = 0.0
    for arm in H5_ARMS:
        for d in H5_DISTANCES:
            for probe in H5_PROBES:
                for basis in H5_BASES:
                    max_tvd = max(max_tvd, exact_noiseless_tvd(arm, d, probe, basis, n_branch_seeds=4))
    assert max_tvd <= 1e-12

def test_h5_mutation_drop_z_fails_loudly() -> None:
    assert exact_noiseless_tvd("telegate_cat_dynamic", 6, "+0", "X", mutate_drop_z=True) > 0.25

def test_h5_telegate_cat_constant_two_qubit_depth_and_pinned_qasm3() -> None:
    for d in H5_DISTANCES:
        qc = build_h5_logical_circuit("telegate_cat_dynamic", d, "+i+", "Y")
        assert qc.depth(lambda inst: inst.operation.num_qubits == 2) == 2
        assert qc.count_ops()["cz"] == d
        qasm = logical_to_pinned_physical_qasm3(qc, KINGSTON_PINNED_CHAIN[: d + 1])
        assert "OPENQASM 3.0;" in qasm and f"${KINGSTON_PINNED_CHAIN[0]}" in qasm and "qubit[" not in qasm

def test_h5_counterbalanced_interleaved_schedule_zero_skew() -> None:
    preflight, isa = build_counterbalanced_h5_manifest(shots=1536, quota_remaining_seconds=508.0)
    assert preflight["qpu_jobs_submitted"] == 0 and preflight["num_circuits"] == 108
    assert preflight["max_tvd"] <= 1e-12 and preflight["estimated_qpu_seconds"] <= 20.0
    assert preflight["estimated_qpu_seconds"] * 2.0 <= preflight["quota_remaining_seconds"]
    seq = preflight["interleaved_schedule"]
    for arm in H5_ARMS:
        pos = [i for i, a in enumerate(seq) if a == arm]
        assert len(pos) == 36 and abs(sum(pos) / len(pos) - 53.5) < 1e-12
    assert isa["isa_bundle_sha256"] == preflight["isa_bundle_sha256"]

def test_h5_analyzer_redacts_job_id_and_computes_holm_contrasts() -> None:
    preflight, _ = build_counterbalanced_h5_manifest(shots=512, quota_remaining_seconds=508.0)
    synth_counts = []
    for meta in preflight["circuits"]:
        ideal = meta["ideal_endpoint_probs"]
        cnts, rem, items = {}, 512, list(ideal.items())
        for k, p in items[:-1]:
            c = int(round(p * 512))
            if c > 0:
                cnts["0" * meta["mid_circuit_measurements"] + k] = c
                rem -= c
        if rem > 0:
            cnts["0" * meta["mid_circuit_measurements"] + items[-1][0]] = rem
        synth_counts.append(cnts)
    res = analyze_h5_hardware_results(
        preflight, synth_counts, job_id_raw="SYNTHETIC_SECRET_JOB_1234567890",
        actual_qpu_seconds=12.5, quota_remaining_after_seconds=495.5, completed_utc="2026-12-06T03:00:00Z",
    )
    assert "SYNTHETIC_SECRET_JOB_1234567890" not in json.dumps(res)
    assert len(res["job_id_sha256"]) == 64 and res["qpu_jobs_submitted"] == 1 and len(res["contrasts"]) == 24
    for row in res["summary_by_arm_distance"].values():
        assert row["hellinger_mean"] > 0.999
