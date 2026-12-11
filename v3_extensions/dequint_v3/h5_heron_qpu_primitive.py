"""H5 Superconducting Dynamic-Circuit Primitive Verification (EXP-DEQ-05, EC-7a).

Strictly additive module inside v3_extensions/dequint_v3/ (zero mutations to
frozen src/dequint_v2/ or v3_extensions/dequint_v3/r{1..6}_*).
"""

from __future__ import annotations

import hashlib
import math
from typing import Any, Mapping, Sequence

import numpy as np
from qiskit import QuantumCircuit, qasm3
from qiskit_aer import AerSimulator

from dequint_v2.stats import apply_holm_bonferroni, paired_contrast

PI = math.pi
HALF_PI = math.pi / 2.0

H5_ARMS: tuple[str, ...] = (
    "swap_chain_cnot",
    "telegate_cat_dynamic",
    "rendezvous_midpoint_dynamic",
)
H5_DISTANCES: tuple[int, ...] = (2, 4, 6)
H5_PROBES: tuple[str, ...] = ("00", "10", "+0", "+i+")
H5_BASES: tuple[str, ...] = ("Z", "X", "Y")

KINGSTON_PINNED_CHAIN: tuple[int, ...] = (110, 109, 108, 107, 106, 105, 117)
KINGSTON_CHAIN_CALIBRATION: dict[str, Any] = {
    "chain_qubits": list(KINGSTON_PINNED_CHAIN),
    "chain_edges": [[110, 109], [109, 108], [108, 107], [107, 106], [106, 105], [105, 117]],
    "edge_cz_errors": [0.00136, 0.00124, 0.00153, 0.00216, 0.00139, 0.00142],
    "qubit_measure2_errors": [0.00366, 0.00439, 0.01025, 0.01514, 0.00244, 0.00684, 0.00317],
    "qubit_readout_errors": [0.00488, 0.00525, 0.00916, 0.01221, 0.00916, 0.00671, 0.00317],
    "qubit_t2_us": [135.5, 205.6, 113.1, 240.5, 164.2, 219.8, 183.9],
}


def _add_h(qc: QuantumCircuit, q: int) -> None:
    qc.rz(HALF_PI, q)
    qc.sx(q)
    qc.rz(HALF_PI, q)


def _add_cnot(qc: QuantumCircuit, ctrl: int, tgt: int) -> None:
    _add_h(qc, tgt)
    qc.cz(ctrl, tgt)
    _add_h(qc, tgt)


def _add_zero_move(qc: QuantumCircuit, src: int, dst: int) -> None:
    _add_cnot(qc, src, dst)
    _add_cnot(qc, dst, src)


def _prep_probe(qc: QuantumCircuit, qa: int, qb: int, probe: str) -> None:
    if probe == "00":
        return
    if probe == "10":
        qc.x(qa)
    elif probe == "+0":
        _add_h(qc, qa)
    elif probe == "+i+":
        _add_h(qc, qa)
        qc.rz(HALF_PI, qa)
        _add_h(qc, qb)
    else:
        raise ValueError(f"Unsupported probe: {probe}")


def _rotate_meas_basis(qc: QuantumCircuit, qa: int, qb: int, basis: str) -> None:
    if basis == "Z":
        return
    if basis == "X":
        _add_h(qc, qa)
        _add_h(qc, qb)
    elif basis == "Y":
        qc.rz(-HALF_PI, qa)
        _add_h(qc, qa)
        qc.rz(-HALF_PI, qb)
        _add_h(qc, qb)
    else:
        raise ValueError(f"Unsupported basis: {basis}")


def ideal_cnot_endpoint_probs(probe: str, basis: str) -> dict[str, float]:
    sim = AerSimulator(method="density_matrix")
    qc = QuantumCircuit(2)
    _prep_probe(qc, 0, 1, probe)
    _add_cnot(qc, 0, 1)
    _rotate_meas_basis(qc, 0, 1, basis)
    qc.save_density_matrix(qubits=[0, 1])
    dm = np.asarray(sim.run(qc, shots=1).result().data(0)["density_matrix"])
    return {f"{i:02b}": float(max(0.0, np.real(dm[i, i]))) for i in range(4)}


def build_h5_logical_circuit(
    arm: str,
    distance: int,
    probe: str,
    basis: str,
    *,
    mutate_drop_z: bool = False,
    include_final_measures: bool = True,
) -> QuantumCircuit:
    if arm not in H5_ARMS:
        raise ValueError(f"Unknown arm: {arm}")
    if distance not in H5_DISTANCES:
        raise ValueError(f"Unsupported distance: {distance}")
    if probe not in H5_PROBES:
        raise ValueError(f"Unknown probe: {probe}")
    if basis not in H5_BASES:
        raise ValueError(f"Unknown basis: {basis}")

    n_q = distance + 1
    qa, qb = 0, distance
    n_mcm = (
        distance - 1
        if arm == "telegate_cat_dynamic"
        else (1 if arm == "rendezvous_midpoint_dynamic" else 0)
    )
    qc = QuantumCircuit(n_q, 2 + n_mcm)
    _prep_probe(qc, qa, qb, probe)

    if arm == "swap_chain_cnot":
        mid_l = distance // 2 - 1
        mid_r = distance // 2
        for i in range(0, mid_l):
            _add_zero_move(qc, i, i + 1)
        for i in range(distance, mid_r, -1):
            _add_zero_move(qc, i, i - 1)
        _add_cnot(qc, mid_l, mid_r)
        for i in range(mid_l, 0, -1):
            _add_zero_move(qc, i, i - 1)
        for i in range(mid_r, distance):
            _add_zero_move(qc, i, i + 1)
    elif arm == "telegate_cat_dynamic":
        for j in range(2, distance, 2):
            _add_h(qc, j)
        for j in range(0, distance, 2):
            _add_cnot(qc, j, j + 1)
        for j in range(1, distance, 2):
            _add_cnot(qc, j, j + 1)
        for idx, q in enumerate(range(1, distance)):
            if q % 2 == 1:
                _add_h(qc, q)
            qc.measure(q, 2 + idx)
        for idx, q in enumerate(range(1, distance)):
            if q % 2 == 1:
                if not mutate_drop_z:
                    with qc.if_test((qc.clbits[2 + idx], 1)):
                        qc.rz(PI, qa)
            else:
                with qc.if_test((qc.clbits[2 + idx], 1)):
                    qc.x(qb)
    elif arm == "rendezvous_midpoint_dynamic":
        m = distance // 2
        for i in range(0, m - 1):
            _add_zero_move(qc, i, i + 1)
        for i in range(distance, m + 1, -1):
            _add_zero_move(qc, i, i - 1)
        _add_h(qc, m)
        _add_cnot(qc, m, m + 1)
        _add_cnot(qc, m - 1, m)
        qc.measure(m, 2)
        if not mutate_drop_z:
            with qc.if_test((qc.clbits[2], 1)):
                qc.x(m + 1)
        for i in range(m - 1, 0, -1):
            _add_zero_move(qc, i, i - 1)
        for i in range(m + 1, distance):
            _add_zero_move(qc, i, i + 1)

    _rotate_meas_basis(qc, qa, qb, basis)
    if include_final_measures:
        qc.measure(qa, 0)
        qc.measure(qb, 1)
    return qc


def logical_to_pinned_physical_qasm3(qc: QuantumCircuit, physical_chain: Sequence[int]) -> str:
    if len(physical_chain) < qc.num_qubits:
        raise ValueError("physical_chain shorter than circuit qubits")
    raw = qasm3.dumps(qc)
    out_lines: list[str] = []
    pairs = sorted(((idx, int(physical_chain[idx])) for idx in range(qc.num_qubits)), key=lambda t: -t[0])
    for line in raw.splitlines():
        if line.strip().startswith("qubit["):
            continue
        cur = line
        for idx, pq in pairs:
            cur = cur.replace(f"q[{idx}]", f"${pq}")
        out_lines.append(cur)
    return "\n".join(out_lines) + "\n"


def exact_noiseless_tvd(
    arm: str,
    distance: int,
    probe: str,
    basis: str,
    *,
    mutate_drop_z: bool = False,
    n_branch_seeds: int = 6,
) -> float:
    ideal = ideal_cnot_endpoint_probs(probe, basis)
    if mutate_drop_z:
        qc = build_h5_logical_circuit(arm, distance, probe, basis, mutate_drop_z=True, include_final_measures=True)
        counts = AerSimulator().run(qc, shots=20000, seed_simulator=7).result().get_counts()
        marg = {"00": 0, "01": 0, "10": 0, "11": 0}
        for bs, cnt in counts.items():
            marg[bs[-2:]] += int(cnt)
        tot = sum(marg.values())
        probs = {k: v / tot for k, v in marg.items()}
        return 0.5 * sum(abs(probs[k] - ideal[k]) for k in marg)

    sim_dm = AerSimulator(method="density_matrix")
    qc = build_h5_logical_circuit(arm, distance, probe, basis, mutate_drop_z=False, include_final_measures=False)
    qc.save_density_matrix(qubits=[0, distance])
    max_tvd = 0.0
    for sd in range(1, n_branch_seeds + 1):
        dm = np.asarray(sim_dm.run(qc, shots=1, seed_simulator=sd).result().data(0)["density_matrix"])
        probs = {f"{i:02b}": float(max(0.0, np.real(dm[i, i]))) for i in range(4)}
        tvd = 0.5 * sum(abs(probs[k] - ideal[k]) for k in probs)
        if tvd > max_tvd:
            max_tvd = tvd
    return max_tvd

def build_counterbalanced_h5_manifest(
    *,
    physical_chain: Sequence[int] = KINGSTON_PINNED_CHAIN,
    shots: int = 1536,
    backend_name: str = "ibm_kingston",
    quota_remaining_seconds: float = 508.0,
) -> tuple[dict[str, Any], dict[str, Any]]:
    cells: list[tuple[int, str, str]] = [
        (d, p, b) for d in H5_DISTANCES for p in H5_PROBES for b in H5_BASES
    ]
    latin = [
        (H5_ARMS[0], H5_ARMS[1], H5_ARMS[2]),
        (H5_ARMS[1], H5_ARMS[2], H5_ARMS[0]),
        (H5_ARMS[2], H5_ARMS[0], H5_ARMS[1]),
    ]
    schedule_tuples: list[tuple[str, int, str, str]] = []
    for idx in range(18):
        d, p, b = cells[idx]
        for arm in latin[idx % 3]:
            schedule_tuples.append((arm, d, p, b))
    for idx in range(18, 36):
        d, p, b = cells[idx]
        partner = 35 - idx
        for arm in reversed(latin[partner % 3]):
            schedule_tuples.append((arm, d, p, b))

    circuits_meta: list[dict[str, Any]] = []
    isa_circuits: list[dict[str, Any]] = []
    max_tvd_all = 0.0
    total_shots = 108 * int(shots)
    estimated_qpu_seconds = round(2.0 + total_shots * 72.0e-6, 3)

    for seq_idx, (arm, d, probe, basis) in enumerate(schedule_tuples):
        qc = build_h5_logical_circuit(arm, d, probe, basis, include_final_measures=True)
        qasm_phys = logical_to_pinned_physical_qasm3(qc, physical_chain[: d + 1])
        qasm_sha = hashlib.sha256(qasm_phys.encode("utf-8")).hexdigest()
        tvd = exact_noiseless_tvd(arm, d, probe, basis)
        max_tvd_all = max(max_tvd_all, tvd)
        ideal = ideal_cnot_endpoint_probs(probe, basis)

        ops_raw = dict(qc.count_ops())
        if_else_cnt = int(ops_raw.pop("if_else", 0))
        native_counts = {k: int(v) for k, v in sorted(ops_raw.items())}
        active_phys = list(physical_chain[: d + 1])

        base_rec = {
            "index": seq_idx,
            "circuit_id": f"c{seq_idx:03d}_{arm}_d{d}_{probe}_{basis}",
            "arm": arm,
            "distance": d,
            "probe": probe,
            "basis": basis,
            "active_physical_qubits": active_phys,
            "endpoint_control_qubit": active_phys[0],
            "endpoint_target_qubit": active_phys[-1],
            "mid_circuit_measurements": (
                d - 1 if arm == "telegate_cat_dynamic" else (1 if arm == "rendezvous_midpoint_dynamic" else 0)
            ),
            "if_else_blocks": if_else_cnt,
            "cz_count": int(native_counts.get("cz", 0)),
            "two_qubit_depth": int(qc.depth(lambda inst: inst.operation.num_qubits == 2)),
            "total_depth": int(qc.depth()),
            "gate_counts": native_counts,
            "ideal_endpoint_probs": ideal,
            "noiseless_tvd": float(tvd),
            "qasm3_sha256": qasm_sha,
        }
        circuits_meta.append(base_rec)
        isa_rec = dict(base_rec)
        isa_rec["qasm3"] = qasm_phys
        isa_circuits.append(isa_rec)

    mut_drop_z_tvd = exact_noiseless_tvd("telegate_cat_dynamic", 6, "+0", "X", mutate_drop_z=True)
    if mut_drop_z_tvd <= 0.25:
        raise RuntimeError(f"Mutation guard failed: TVD={mut_drop_z_tvd}")

    interleaved_schedule = [rec["arm"] for rec in circuits_meta]
    isa_bundle_sha256 = hashlib.sha256(
        "\n".join(rec["qasm3_sha256"] for rec in isa_circuits).encode("utf-8")
    ).hexdigest()

    preflight = {
        "schema_version": "2.0",
        "experiment_id": "EXP-DEQ-05",
        "evidence_class": "EC-7a",
        "hardware_modality": "superconducting",
        "processor_family": "IBM Heron r2",
        "backend_name": backend_name,
        "account_alias": "ibm-quantum-account",
        "optimization_level": 0,
        "qpu_jobs_submitted": 0,
        "qpu_submission_authorized": False,
        "num_circuits": len(circuits_meta),
        "shots_per_circuit": int(shots),
        "total_shots": int(total_shots),
        "estimated_qpu_seconds": estimated_qpu_seconds,
        "qpu_time_cap_s": 20.0,
        "quota_remaining_seconds": float(quota_remaining_seconds),
        "quota_safety_multiplier_required": 2.0,
        "max_tvd": float(max_tvd_all),
        "mutation_drop_z_check": {
            "arm": "telegate_cat_dynamic",
            "distance": 6,
            "probe": "+0",
            "basis": "X",
            "observed_mutation_tvd": round(float(mut_drop_z_tvd), 6),
            "threshold_min": 0.25,
            "passed": bool(mut_drop_z_tvd > 0.25),
        },
        "pinned_chain": KINGSTON_CHAIN_CALIBRATION,
        "interleaved_schedule": interleaved_schedule,
        "isa_bundle_sha256": isa_bundle_sha256,
        "circuits": circuits_meta,
    }
    isa_manifest = {
        "schema_version": "2.0",
        "experiment_id": "EXP-DEQ-05",
        "evidence_class": "EC-7a",
        "hardware_modality": "superconducting",
        "backend_name": backend_name,
        "optimization_level": 0,
        "qpu_jobs_submitted": 0,
        "num_circuits": len(isa_circuits),
        "shots_per_circuit": int(shots),
        "estimated_qpu_seconds": estimated_qpu_seconds,
        "quota_remaining_seconds": float(quota_remaining_seconds),
        "max_tvd": float(max_tvd_all),
        "isa_bundle_sha256": isa_bundle_sha256,
        "interleaved_schedule": interleaved_schedule,
        "circuits": isa_circuits,
    }
    return preflight, isa_manifest


def marginalize_endpoint_counts(counts: Mapping[str, int]) -> dict[str, int]:
    marg = {"00": 0, "01": 0, "10": 0, "11": 0}
    for raw_bs, cnt in counts.items():
        bs = raw_bs.replace(" ", "").replace("0x", "")
        if len(bs) < 2:
            bs = bs.zfill(2)
        key = bs[-2:]
        if key not in marg:
            raise ValueError(f"Unexpected endpoint bitstring: {raw_bs!r} -> {key!r}")
        marg[key] += int(cnt)
    return marg


def hellinger_fidelity_from_probs(p: Mapping[str, float], q: Mapping[str, float]) -> float:
    keys = ("00", "01", "10", "11")
    bc = sum(math.sqrt(max(0.0, float(p.get(k, 0.0))) * max(0.0, float(q.get(k, 0.0)))) for k in keys)
    return float(min(1.0, max(0.0, bc * bc)))


def total_variation_distance(p: Mapping[str, float], q: Mapping[str, float]) -> float:
    keys = ("00", "01", "10", "11")
    return float(0.5 * sum(abs(float(p.get(k, 0.0)) - float(q.get(k, 0.0))) for k in keys))


def endpoint_pauli_expectations(probs: Mapping[str, float]) -> dict[str, float]:
    p00, p01, p10, p11 = (float(probs.get(k, 0.0)) for k in ("00", "01", "10", "11"))
    return {
        "exp_a": float((p00 + p10) - (p01 + p11)),
        "exp_b": float((p00 + p01) - (p10 + p11)),
        "exp_ab": float((p00 + p11) - (p01 + p10)),
    }


def finite_shot_ideal_hellinger_ceiling(
    ideal_probs: Mapping[str, float],
    shots: int,
    *,
    n_mc: int = 2000,
    seed: int = 202605,
) -> float:
    rng = np.random.default_rng(seed)
    keys = ("00", "01", "10", "11")
    p_vec = np.array([max(0.0, float(ideal_probs.get(k, 0.0))) for k in keys], dtype=float)
    p_vec = p_vec / p_vec.sum()
    draws = rng.multinomial(int(shots), p_vec, size=int(n_mc)) / float(shots)
    bc = np.sum(np.sqrt(draws * p_vec[None, :]), axis=1)
    return float(np.mean(bc * bc))


def analyze_h5_hardware_results(
    preflight: Mapping[str, Any],
    raw_circuit_counts: Sequence[Mapping[str, int]],
    *,
    job_id_raw: str,
    actual_qpu_seconds: float,
    quota_remaining_after_seconds: float,
    backend_version: str = "1.0.0",
    completed_utc: str = "",
) -> dict[str, Any]:
    circuits = list(preflight["circuits"])
    if len(raw_circuit_counts) != len(circuits):
        raise ValueError(f"Expected {len(circuits)} count dicts, got {len(raw_circuit_counts)}")

    shots = int(preflight["shots_per_circuit"])
    job_id_sha256 = hashlib.sha256(job_id_raw.encode("utf-8")).hexdigest()

    per_circuit: list[dict[str, Any]] = []
    for idx, (meta, raw_cnt) in enumerate(zip(circuits, raw_circuit_counts)):
        marg = marginalize_endpoint_counts(raw_cnt)
        tot = sum(marg.values())
        if tot <= 0:
            raise ValueError(f"Circuit {idx} has zero shots")
        obs_probs = {k: v / float(tot) for k, v in marg.items()}
        ideal_probs = meta["ideal_endpoint_probs"]
        fh = hellinger_fidelity_from_probs(obs_probs, ideal_probs)
        tvd = total_variation_distance(obs_probs, ideal_probs)
        fh_ideal = finite_shot_ideal_hellinger_ceiling(ideal_probs, tot, n_mc=2000, seed=202605 + idx)
        obs_exp = endpoint_pauli_expectations(obs_probs)
        ideal_exp = endpoint_pauli_expectations(ideal_probs)
        corr_err = abs(obs_exp["exp_ab"] - ideal_exp["exp_ab"])
        pauli_mae = (
            abs(obs_exp["exp_a"] - ideal_exp["exp_a"])
            + abs(obs_exp["exp_b"] - ideal_exp["exp_b"])
            + corr_err
        ) / 3.0
        per_circuit.append({
            "index": idx,
            "circuit_id": meta["circuit_id"],
            "arm": meta["arm"],
            "distance": int(meta["distance"]),
            "probe": meta["probe"],
            "basis": meta["basis"],
            "shots": int(tot),
            "endpoint_counts": marg,
            "observed_endpoint_probs": {k: round(v, 6) for k, v in obs_probs.items()},
            "ideal_endpoint_probs": {k: round(float(v), 6) for k, v in ideal_probs.items()},
            "hellinger_fidelity": round(fh, 6),
            "ideal_finite_shot_ceiling": round(fh_ideal, 6),
            "bias_adjusted_ratio": round(fh / fh_ideal if fh_ideal > 0 else 0.0, 6),
            "hardware_tvd": round(tvd, 6),
            "obs_exp_ab": round(obs_exp["exp_ab"], 6),
            "ideal_exp_ab": round(ideal_exp["exp_ab"], 6),
            "corr_abs_error": round(corr_err, 6),
            "pauli_mae": round(pauli_mae, 6),
        })

    summary_by_arm_distance: dict[str, dict[str, Any]] = {}
    for arm in H5_ARMS:
        for d in H5_DISTANCES:
            sub = [r for r in per_circuit if r["arm"] == arm and r["distance"] == d]
            fhs = np.array([r["hellinger_fidelity"] for r in sub], dtype=float)
            tvds = np.array([r["hardware_tvd"] for r in sub], dtype=float)
            maes = np.array([r["pauli_mae"] for r in sub], dtype=float)
            ceils = np.array([r["ideal_finite_shot_ceiling"] for r in sub], dtype=float)
            phase_sub = [r for r in sub if r["probe"] in ("+0", "+i+") or r["basis"] in ("X", "Y")]
            phase_fhs = np.array([r["hellinger_fidelity"] for r in phase_sub], dtype=float)
            summary_by_arm_distance[f"{arm}__d{d}"] = {
                "arm": arm,
                "distance": d,
                "n_circuits": len(sub),
                "hellinger_mean": round(float(np.mean(fhs)), 6),
                "hellinger_std": round(float(np.std(fhs, ddof=1)), 6),
                "ideal_ceiling_mean": round(float(np.mean(ceils)), 6),
                "bias_adjusted_mean": round(float(np.mean(fhs) / np.mean(ceils)), 6),
                "phase_sensitive_hellinger_mean": round(float(np.mean(phase_fhs)), 6),
                "tvd_mean": round(float(np.mean(tvds)), 6),
                "pauli_mae_mean": round(float(np.mean(maes)), 6),
            }

    from dataclasses import replace

    raw_results = []
    pair_specs = [
        ("telegate_cat_dynamic", "swap_chain_cnot"),
        ("rendezvous_midpoint_dynamic", "swap_chain_cnot"),
        ("telegate_cat_dynamic", "rendezvous_midpoint_dynamic"),
    ]
    for scope_name, dist_filter in [("all_d", H5_DISTANCES), ("d2", (2,)), ("d4", (4,)), ("d6", (6,))]:
        for arm_a, arm_b in pair_specs:
            map_a = {
                (r["distance"], r["probe"], r["basis"]): r
                for r in per_circuit
                if r["arm"] == arm_a and r["distance"] in dist_filter
            }
            map_b = {
                (r["distance"], r["probe"], r["basis"]): r
                for r in per_circuit
                if r["arm"] == arm_b and r["distance"] in dist_filter
            }
            keys = sorted(set(map_a) & set(map_b))
            for metric in ("hellinger_fidelity", "pauli_mae"):
                va = {i: float(map_a[k][metric]) for i, k in enumerate(keys)}
                vb = {i: float(map_b[k][metric]) for i, k in enumerate(keys)}
                res = paired_contrast(
                    va, vb,
                    contrast_id=f"h5_{scope_name}__{arm_a}_vs_{arm_b}__{metric}",
                    family=f"h5_{scope_name}_{metric}",
                    metric=metric, arm_a=arm_a, arm_b=arm_b, evidence_class="EC-7a",
                    n_resamples=20000, seed=20260501 + len(raw_results),
                )
                raw_results.append((scope_name, res))

    fam_adj = apply_holm_bonferroni([r for _, r in raw_results])
    glob_adj = apply_holm_bonferroni([replace(r, family="h5_global_all24") for _, r in raw_results])
    raw_contrasts: list[dict[str, Any]] = []
    for (scope_name, _), cf, cg in zip(raw_results, fam_adj, glob_adj):
        raw_contrasts.append({
            "contrast_id": cf.contrast_id,
            "scope": scope_name,
            "arm_a": cf.arm_a,
            "arm_b": cf.arm_b,
            "metric": cf.metric,
            "family": cf.family,
            "n_clusters": int(cf.n_clusters),
            "mean_a": round(float(cf.mean_a), 6) if cf.mean_a is not None else None,
            "mean_b": round(float(cf.mean_b), 6) if cf.mean_b is not None else None,
            "delta_mean": round(float(cf.delta_mean), 6) if cf.delta_mean is not None else None,
            "delta_ci95_lo": round(float(cf.delta_ci95_lo), 6) if cf.delta_ci95_lo is not None else None,
            "delta_ci95_hi": round(float(cf.delta_ci95_hi), 6) if cf.delta_ci95_hi is not None else None,
            "rom": round(float(cf.rom), 6) if cf.rom is not None else None,
            "wilcoxon_p": float(cf.wilcoxon_p) if cf.wilcoxon_p is not None else 1.0,
            "holm_p_family": float(cf.holm_p_adj) if cf.holm_p_adj is not None else 1.0,
            "significant_family": bool(cf.holm_p_adj is not None and cf.holm_p_adj < 0.05),
            "holm_p_global": float(cg.holm_p_adj) if cg.holm_p_adj is not None else 1.0,
            "significant_global": bool(cg.holm_p_adj is not None and cg.holm_p_adj < 0.05),
            "wins_a": int(cf.wins_a),
            "ties": int(cf.ties),
            "losses_a": int(cf.losses_a),
        })

    idxs_arr = np.array([r["index"] for r in per_circuit], dtype=float)
    resid = np.array([
        r["hellinger_fidelity"] - summary_by_arm_distance[f"{r['arm']}__d{r['distance']}"]["hellinger_mean"]
        for r in per_circuit
    ], dtype=float)
    drift_r = float(np.corrcoef(idxs_arr, resid)[0, 1]) if np.std(resid) > 1e-12 else 0.0

    return {
        "schema_version": "2.0",
        "experiment_id": "EXP-DEQ-05",
        "evidence_class": "EC-7a",
        "hardware_modality": "superconducting",
        "processor_family": "IBM Heron r2",
        "backend_name": preflight["backend_name"],
        "backend_version": backend_version,
        "account_alias": preflight["account_alias"],
        "completed_utc": completed_utc,
        "job_id_sha256": job_id_sha256,
        "qpu_jobs_submitted": 1,
        "optimization_level": 0,
        "num_circuits": len(per_circuit),
        "shots_per_circuit": shots,
        "total_shots": int(sum(r["shots"] for r in per_circuit)),
        "estimated_qpu_seconds": float(preflight["estimated_qpu_seconds"]),
        "actual_qpu_seconds": round(float(actual_qpu_seconds), 4),
        "qpu_time_cap_s": float(preflight["qpu_time_cap_s"]),
        "quota_remaining_before_seconds": float(preflight["quota_remaining_seconds"]),
        "quota_remaining_after_seconds": round(float(quota_remaining_after_seconds), 4),
        "isa_bundle_sha256": preflight["isa_bundle_sha256"],
        "pinned_chain": preflight["pinned_chain"],
        "interleaved_schedule": list(preflight["interleaved_schedule"]),
        "batch_order_drift_residual_r": round(drift_r, 6),
        "summary_by_arm_distance": summary_by_arm_distance,
        "contrasts": raw_contrasts,
        "circuits": per_circuit,
    }
