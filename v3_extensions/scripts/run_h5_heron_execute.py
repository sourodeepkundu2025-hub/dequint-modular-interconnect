"""Stage 4-5 IBM Heron r2 Single-Job Execution & Analysis Script (EXP-DEQ-05, EC-7a).

Fail-closed gates enforced before any submission:
  1. Blind Gate 4 authorization JSON must exist with qpu_submission_authorized == true
     and matching isa_bundle_sha256.
  2. RESULTS.json must not already exist (zero accidental retries / double-spend).
  3. Live IBM Quantum account quota must satisfy estimated_qpu_seconds * 2.0 <= quota_remaining_seconds.
  4. All 108 frozen QASM3 circuits must preserve exact physical layout & CZ counts at
     optimization_level=0 against live ibm_kingston target.
  5. Raw runtime job ID is strictly hashed to job_id_sha256 before writing any file.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "v3_extensions"))
sys.path.insert(0, str(ROOT / "src"))

from qiskit import qasm3, transpile
from qiskit_ibm_runtime import QiskitRuntimeService, SamplerV2

from dequint_v3.h5_heron_qpu_primitive import (
    KINGSTON_PINNED_CHAIN,
    analyze_h5_hardware_results,
)


def _extract_live_chain_calibration(backend: Any, chain: tuple[int, ...]) -> dict[str, Any]:
    props = backend.properties()
    out: dict[str, Any] = {
        "backend_name": str(backend.name),
        "backend_version": str(getattr(backend, "backend_version", "unknown")),
        "hardware_modality": "superconducting",
        "processor_family": "IBM Heron r2",
        "fetched_utc": datetime.now(timezone.utc).isoformat(),
        "chain_qubits": list(chain),
        "chain_edges": [[chain[i], chain[i + 1]] for i in range(len(chain) - 1)],
        "edge_cz_errors": [],
        "qubit_readout_errors": [],
        "qubit_t1_us": [],
        "qubit_t2_us": [],
    }
    if props is not None:
        out["last_update_date_utc"] = (
            props.last_update_date.astimezone(timezone.utc).isoformat()
            if getattr(props, "last_update_date", None) is not None
            else None
        )
        for i in range(len(chain) - 1):
            u, v = chain[i], chain[i + 1]
            try:
                err = float(props.gate_error("cz", [u, v]))
            except Exception:
                try:
                    err = float(props.gate_error("cz", [v, u]))
                except Exception:
                    err = None
            out["edge_cz_errors"].append(round(err, 6) if err is not None else None)
        for q in chain:
            try:
                ro = float(props.readout_error(q))
            except Exception:
                ro = None
            try:
                t1 = float(props.t1(q)) * 1e6
            except Exception:
                t1 = None
            try:
                t2 = float(props.t2(q)) * 1e6
            except Exception:
                t2 = None
            out["qubit_readout_errors"].append(round(ro, 6) if ro is not None else None)
            out["qubit_t1_us"].append(round(t1, 2) if t1 is not None else None)
            out["qubit_t2_us"].append(round(t2, 2) if t2 is not None else None)
    return out


def _build_h5_markdown_summary(res: dict[str, Any]) -> str:
    lines = [
        "# EXP-DEQ-05 Physical IBM Heron r2 Hardware Summary (`EC-7a`, Superconducting)",
        "",
        f"- **Backend:** `{res['backend_name']}` (IBM Heron r2, `v{res['backend_version']}`, modality: `{res['hardware_modality']}`)",
        f"- **Pinned Chain (`7` qubits):** `{res['pinned_chain']['chain_qubits']}`",
        f"- **Job Receipt Digest (`job_id_sha256`):** `{res['job_id_sha256']}` (`qpu_jobs_submitted = {res['qpu_jobs_submitted']}`)",
        f"- **Execution & Quota:** `108` circuits x `{res['shots_per_circuit']}` shots = `{res['total_shots']}` total shots | `actual_qpu_seconds = {res['actual_qpu_seconds']} s` (cap `{res['qpu_time_cap_s']} s`) | quota remaining `{res['quota_remaining_before_seconds']} s -> {res['quota_remaining_after_seconds']} s`",
        f"- **Interleaving Drift Residual:** `r = {res['batch_order_drift_residual_r']}` (mirror-symmetric Latin-square schedule, exact `0.0` position skew)",
        "",
        "## Per-(Arm, Distance) Physical Hardware Metrics",
        "",
        "| Arm | $d$ | Hellinger $F_H$ | Ideal Ceiling | Bias-Adj. Ratio | Phase-Sens. $F_H$ | Mean TVD | Pauli MAE |",
        "| :--- | :-: | :-: | :-: | :-: | :-: | :-: | :-: |",
    ]
    for arm in ("swap_chain_cnot", "telegate_cat_dynamic", "rendezvous_midpoint_dynamic"):
        for d in (2, 4, 6):
            r = res["summary_by_arm_distance"][f"{arm}__d{d}"]
            lines.append(
                f"| `{arm}` | {d} | {r['hellinger_mean']:.4f} +/- {r['hellinger_std']:.4f} | "
                f"{r['ideal_ceiling_mean']:.4f} | {r['bias_adjusted_mean']:.4f} | "
                f"{r['phase_sensitive_hellinger_mean']:.4f} | {r['tvd_mean']:.4f} | {r['pauli_mae_mean']:.4f} |"
            )
    lines.extend([
        "",
        "## Workload-Clustered Paired Contrasts (20k Bootstrap + Exact Wilcoxon + Holm-Bonferroni)",
        "",
        "| Scope | Contrast | Metric | $n$ | Mean A | Mean B | Delta [95% CI] | RoM | Raw $p$ | Holm $p_{\\text{fam}}$ | Holm $p_{\\text{glob}}$ |",
        "| :--- | :--- | :--- | :-: | :-: | :-: | :---: | :-: | :-: | :-: | :-: |",
    ])
    for c in res["contrasts"]:
        rom_s = f"{c['rom']*100:+.2f}%" if c["rom"] is not None else "n/a"
        lines.append(
            f"| `{c['scope']}` | `{c['arm_a']}` vs `{c['arm_b']}` | `{c['metric']}` | {c['n_clusters']} | "
            f"{c['mean_a']:.4f} | {c['mean_b']:.4f} | {c['delta_mean']:+.4f} [{c['delta_ci95_lo']:+.4f}, {c['delta_ci95_hi']:+.4f}] | "
            f"{rom_s} | {c['wilcoxon_p']:.4g} | {c['holm_p_family']:.4g} | {c['holm_p_global']:.4g} |"
        )
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--verify-only", action="store_true", help="Check gates and transpile 108 circuits without submitting.")
    ap.add_argument("--execute-authorized", action="store_true", help="Submit the single owner-authorized SamplerV2 job.")
    args = ap.parse_args()

    exp_dir = ROOT / "v3_extensions" / "experiments" / "h5_heron_v3"
    preflight = json.loads((exp_dir / "PREFLIGHT.json").read_text(encoding="utf-8"))
    isa = json.loads((exp_dir / "ISA.json").read_text(encoding="utf-8"))
    auth_path = ROOT / "qa" / "h5_gate4_qasm3_authorization.json"
    if not auth_path.is_file():
        raise RuntimeError("Missing Gate 4 authorization JSON")
    auth = json.loads(auth_path.read_text(encoding="utf-8"))
    if not auth.get("qpu_submission_authorized", False) or auth.get("open_blocking_defects", 1) != 0:
        raise RuntimeError("Gate 4 authorization not granted")
    auth_sha = auth.get("isa_bundle_sha256") or auth.get("artifacts_audited", {}).get("isa_bundle_sha256")
    if auth_sha != isa["isa_bundle_sha256"]:
        raise RuntimeError("ISA bundle SHA mismatch against Gate 4 authorization")

    results_path = exp_dir / "RESULTS.json"
    if args.execute_authorized and results_path.exists():
        raise RuntimeError("RESULTS.json already exists — refusing duplicate QPU submission")

    service = QiskitRuntimeService(name=os.environ.get("IBM_QUANTUM_ACCOUNT", "ibm-quantum-account"))
    usage_before = service.usage()
    limit_s = float(usage_before.get("usage_limit_seconds", 600.0))
    consumed_before_s = float(usage_before.get("usage_consumed_seconds", 0.0))
    remaining_before_s = limit_s - consumed_before_s
    est_s = float(preflight["estimated_qpu_seconds"])
    if est_s > 20.0 or est_s * 2.0 > remaining_before_s:
        raise RuntimeError(f"Quota gate failed: est={est_s}s, rem={remaining_before_s}s")

    backend = service.backend("ibm_kingston")
    status = backend.status()
    if not status.operational:
        raise RuntimeError(f"ibm_kingston not operational: {status.status_msg}")

    live_cal = _extract_live_chain_calibration(backend, KINGSTON_PINNED_CHAIN)
    (exp_dir / "LIVE_KINGSTON_SNAPSHOT.json").write_text(
        json.dumps(live_cal, indent=2) + "\n", encoding="utf-8"
    )

    # Load all 108 frozen QASM3 strings and embed onto exact physical qubits [0..max_q] at opt_level=0
    transpiled = []
    for rec in isa["circuits"]:
        qasm_str = rec["qasm3"]
        if hashlib.sha256(qasm_str.encode("utf-8")).hexdigest() != rec["qasm3_sha256"]:
            raise RuntimeError(f"QASM3 SHA mismatch on circuit {rec['index']}")
        qc = qasm3.loads(qasm_str)
        tqc = transpile(
            qc,
            backend=backend,
            optimization_level=0,
            initial_layout=list(range(qc.num_qubits)),
            seed_transpiler=42,
        )
        ops = tqc.count_ops()
        if int(ops.get("cz", 0)) != int(rec["cz_count"]):
            raise RuntimeError(f"CZ mismatch on {rec['index']}: {ops.get('cz',0)} vs {rec['cz_count']}")
        if int(ops.get("if_else", 0)) != int(rec["if_else_blocks"]):
            raise RuntimeError(f"if_else mismatch on {rec['index']}")
        # Verify active physical qubits preserved verbatim
        touched = sorted({tqc.find_bit(q).index for inst in tqc.data for q in inst.qubits})
        expected_q = sorted(int(x) for x in rec["active_physical_qubits"])
        if touched != expected_q:
            raise RuntimeError(f"Physical qubit drift on {rec['index']}: {touched} vs {expected_q}")
        transpiled.append(tqc)

    print(
        f"VERIFY_108_OK backend={backend.name} v={live_cal['backend_version']} "
        f"pending={status.pending_jobs} rem_before={remaining_before_s:.1f}s "
        f"live_cz={live_cal['edge_cz_errors']} live_ro={live_cal['qubit_readout_errors']} "
        f"live_t2={live_cal['qubit_t2_us']}"
    )

    if args.verify_only or not args.execute_authorized:
        print("DRY_VERIFY_ONLY_EXIT_ZERO_JOBS_SUBMITTED")
        return 0

    shots = int(preflight["shots_per_circuit"])
    sampler = SamplerV2(mode=backend)
    job = sampler.run(transpiled, shots=shots)
    raw_job_id = str(job.job_id())
    job_sha = hashlib.sha256(raw_job_id.encode("utf-8")).hexdigest()
    print(f"SUBMITTED_SINGLE_JOB job_id_sha256={job_sha[:16]} circuits={len(transpiled)} shots={shots}", flush=True)

    result = job.result()
    completed_utc = datetime.now(timezone.utc).isoformat()
    metrics = job.metrics() or {}
    usage_metric = metrics.get("usage") or {}
    qpu_s = float(usage_metric.get("quantum_seconds", usage_metric.get("seconds", 0.0)))

    usage_after = service.usage()
    consumed_after_s = float(usage_after.get("usage_consumed_seconds", consumed_before_s + qpu_s))
    remaining_after_s = float(usage_after.get("usage_limit_seconds", limit_s)) - consumed_after_s
    if qpu_s <= 0.0 and consumed_after_s > consumed_before_s:
        qpu_s = consumed_after_s - consumed_before_s

    raw_counts = []
    for idx in range(len(transpiled)):
        pub_res = result[idx]
        c_dict = pub_res.data.c.get_counts()
        raw_counts.append({str(k): int(v) for k, v in c_dict.items()})

    # Refresh preflight quota snapshot for analyzer provenance without mutating frozen PREFLIGHT.json
    preflight_exec = dict(preflight)
    preflight_exec["quota_remaining_seconds"] = remaining_before_s
    preflight_exec["pinned_chain"] = live_cal

    analyzed = analyze_h5_hardware_results(
        preflight_exec,
        raw_counts,
        job_id_raw=raw_job_id,
        actual_qpu_seconds=qpu_s,
        quota_remaining_after_seconds=remaining_after_s,
        backend_version=live_cal["backend_version"],
        completed_utc=completed_utc,
    )
    results_path.write_text(json.dumps(analyzed, indent=2) + "\n", encoding="utf-8")
    (exp_dir / "H5_RESULTS_SUMMARY.md").write_text(
        _build_h5_markdown_summary(analyzed), encoding="utf-8"
    )
    print(
        f"H5_COMPLETE actual_qpu_s={analyzed['actual_qpu_seconds']} "
        f"rem_after={analyzed['quota_remaining_after_seconds']}s "
        f"drift_r={analyzed['batch_order_drift_residual_r']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
