"""Subprocess zero-import isolation, TOST equivalence, and native photonic SeQUeNCe tests for R-NPJ-5."""

from __future__ import annotations

import ast
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from dequint.config import ModelConfig
from dequint.workload import make_workload, workload_hash
from dequint_v2.h1_purification import H1Config, PurificationGateNetwork
from dequint_v2.h2_hybrid_bsm import H2Config, TieredBSMNetwork, make_skewed_workload
from dequint_v2.h4_winoc_crossover import H4CrossoverNetwork, H4FabricConfig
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
R5_SOURCE_PATH = REPO_ROOT / "v3_extensions" / "dequint_v3" / "r5_simpy_native_crossval.py"
FORBIDDEN_TOP_LEVEL_PKGS = ("sequence", "dequint", "dequint_v2")


def _is_forbidden_module(name: str) -> bool:
    return any(name == pkg or name.startswith(pkg + ".") for pkg in FORBIDDEN_TOP_LEVEL_PKGS)


def _extract_tost_pass_flag(res: dict) -> bool:
    for key in ("tost_equivalent", "equivalent", "passed", "tost_pass"):
        if key in res and isinstance(res[key], bool):
            return res[key]
    raise KeyError(f"Could not find TOST pass boolean in keys {sorted(res.keys())}")


def test_r5_ast_strictly_zero_forbidden_top_level_imports() -> None:
    """Static AST audit: top-level module scope of r5_simpy_native_crossval.py MUST NOT import
    sequence, dequint, or dequint_v2 (only lazy function-body imports inside native SeQUeNCe functions)."""
    tree = ast.parse(R5_SOURCE_PATH.read_text(encoding="utf-8"), filename=str(R5_SOURCE_PATH))
    forbidden_hits: list[tuple[int, str]] = []

    def _scan_non_function_stmts(stmts: list[ast.stmt]) -> None:
        for node in stmts:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if _is_forbidden_module(alias.name):
                        forbidden_hits.append((node.lineno, alias.name))
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                if _is_forbidden_module(mod):
                    forbidden_hits.append((node.lineno, mod))
            elif isinstance(node, (ast.If, ast.Try, ast.With, ast.For, ast.While, ast.ClassDef)):
                for child_list_name in ("body", "orelse", "finalbody"):
                    sub = getattr(node, child_list_name, None)
                    if isinstance(sub, list):
                        _scan_non_function_stmts(sub)
                if isinstance(node, ast.Try):
                    for handler in node.handlers:
                        _scan_non_function_stmts(handler.body)

    _scan_non_function_stmts(tree.body)
    assert forbidden_hits == [], f"Forbidden top-level imports in r5_simpy_native_crossval.py: {forbidden_hits}"


def test_subprocess_enforced_zero_import_isolation_pure_simpy_engine() -> None:
    """Hard dynamic isolation test: execute Pure-SimPy workload generator, H1, H2, H4 engines,
    and TOST calculator in a clean Python subprocess and assert sequence/dequint/dequint_v2
    NEVER enter sys.modules."""
    script = """
import json
import sys
from dequint_v3.r5_simpy_native_crossval import (
    SimPyMeshParams,
    compute_tost_equivalence,
    simpy_generate_workload,
    simpy_run_h1,
    simpy_run_h2,
    simpy_run_h4,
)

w_unif, sha_u = simpy_generate_workload(4, 16, 10_000.0, 2001, 0.01, skew_mode="uniform")
w_zipf, sha_z = simpy_generate_workload(4, 16, 10_000.0, 2001, 0.01, skew_mode="zipf_1.5")

p_h1 = SimPyMeshParams(mesh_side=4, excitation_rate_hz=200_000.0, raw_bell_fidelity=0.95, deadline_s=0.01)
r_h1_raw = simpy_run_h1(p_h1, w_unif, mode="always_raw", seed=2001)
r_h1_pur = simpy_run_h1(p_h1, w_unif, mode="always_purify", seed=2001)
r_h1_jnt = simpy_run_h1(p_h1, w_unif, mode="joint_gate_plus_admission", seed=2001)

p_h2 = SimPyMeshParams(mesh_side=4, excitation_rate_hz=20_000.0, raw_bell_fidelity=0.99, deadline_s=0.01)
r_h2_pl = simpy_run_h2(p_h2, w_zipf, architecture="pure_per_link", stage_loss_db=0.25, reconfig_delay_s=10e-9, seed=2001)
r_h2_th = simpy_run_h2(p_h2, w_zipf, architecture="tiered_hybrid", stage_loss_db=0.25, reconfig_delay_s=10e-9, seed=2001)
r_h2_gp = simpy_run_h2(p_h2, w_zipf, architecture="pure_global_pool", stage_loss_db=0.25, reconfig_delay_s=10e-9, seed=2001)

p_h4 = SimPyMeshParams(mesh_side=4, excitation_rate_hz=2_000_000.0, raw_bell_fidelity=0.99, deadline_s=0.005)
r_h4_w = simpy_run_h4(
    p_h4, w_unif, fabric_mode="wired_xy", control_scope="h0_1hop_parity",
    radio_channels=1, hybrid_hop_threshold=2, background_syndrome_rate_hz=0.0, seed=2001
)
r_h4_r = simpy_run_h4(
    p_h4, w_unif, fabric_mode="winoc_1ch_all", control_scope="h0_1hop_parity",
    radio_channels=1, hybrid_hop_threshold=2, background_syndrome_rate_hz=0.0, seed=2001
)
r_h4_hyb = simpy_run_h4(
    p_h4, w_unif, fabric_mode="hybrid_plane_sep", control_scope="multihop_end_to_end",
    radio_channels=4, hybrid_hop_threshold=2, background_syndrome_rate_hz=10_000.0, seed=2001
)

tost = compute_tost_equivalence({i: 0.90 for i in range(10)}, {i: 0.901 for i in range(10)}, margin=0.03, n_resamples=2000)

leaked = sorted(
    m for m in sys.modules
    for pkg in ("sequence", "dequint", "dequint_v2")
    if m == pkg or m.startswith(pkg + ".")
)

summaries = [r["summary"] if "summary" in r else r for r in (r_h1_raw, r_h1_pur, r_h1_jnt, r_h2_pl, r_h2_th, r_h2_gp, r_h4_w, r_h4_r, r_h4_hyb)]
print(json.dumps({
    "leaked": leaked,
    "simpy_loaded": "simpy" in sys.modules,
    "sha_u_len": len(sha_u),
    "sha_z_len": len(sha_z),
    "all_zero_leaks": all(s.get("resource_leaks", 0) == 0 for s in summaries),
    "all_offered_16": all(s.get("offered") == 16 for s in summaries),
    "tost_keys": sorted(tost.keys()),
}))
"""
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    proc = subprocess.run(
        [sys.executable, "-B", "-c", script],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert proc.returncode == 0, f"Pure-SimPy isolation subprocess failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    payload = json.loads(proc.stdout.strip().splitlines()[-1])
    assert payload["leaked"] == [], f"ZERO-IMPORT VIOLATION: forbidden modules loaded: {payload['leaked']}"
    assert payload["simpy_loaded"] is True
    assert payload["sha_u_len"] == 64 and payload["sha_z_len"] == 64
    assert payload["all_zero_leaks"] is True
    assert payload["all_offered_16"] is True


@pytest.mark.parametrize("side", [4, 8])
@pytest.mark.parametrize("seed", [2001, 2002])
def test_simpy_generate_workload_sha256_matches_frozen_uniform_and_zipf(side: int, seed: int) -> None:
    # 1. Uniform parity with frozen dequint.workload.make_workload
    w_frozen_u = make_workload(side, 32, 10_000.0, seed=seed, deadline_s=0.01)
    w_simpy_u, sha_simpy_u = simpy_generate_workload(side, 32, 10_000.0, seed, 0.01, skew_mode="uniform")
    assert sha_simpy_u == workload_hash(w_frozen_u)
    assert len(w_simpy_u) == len(w_frozen_u)
    for r_f, r_s in zip(w_frozen_u, w_simpy_u):
        assert r_s["request_id"] == r_f.request_id
        assert tuple(r_s["source"]) == r_f.source
        assert tuple(r_s["destination"]) == r_f.destination
        assert abs(float(r_s["arrival_s"]) - r_f.arrival_s) <= 1e-15
        assert abs(float(r_s["deadline_s"]) - r_f.deadline_s) <= 1e-15

    # 2. Zipf 1.5 parity with frozen dequint_v2.h2_hybrid_bsm.make_skewed_workload
    w_frozen_z = make_skewed_workload(side, 32, 10_000.0, seed=seed, deadline_s=0.01, skew_mode="zipf_1.5")
    w_simpy_z, sha_simpy_z = simpy_generate_workload(
        side, 32, 10_000.0, seed, 0.01, skew_mode="zipf_1.5", zipf_alpha=1.5
    )
    assert sha_simpy_z == workload_hash(w_frozen_z)
    for r_f, r_s in zip(w_frozen_z, w_simpy_z):
        assert tuple(r_s["source"]) == r_f.source
        assert tuple(r_s["destination"]) == r_f.destination
        assert abs(float(r_s["arrival_s"]) - r_f.arrival_s) <= 1e-15


def test_compute_tost_equivalence_passes_equivalent_and_rejects_shifted() -> None:
    rng = np.random.default_rng(12345)
    seq_vals = {s: float(0.80 + rng.normal(0.0, 0.02)) for s in range(2001, 2021)}
    simpy_equiv = {s: float(v + rng.normal(0.0, 0.002)) for s, v in seq_vals.items()}
    simpy_shifted = {s: float(v + 0.08) for s, v in seq_vals.items()}

    res_pass = compute_tost_equivalence(simpy_equiv, seq_vals, margin=0.03, is_relative_margin=False, n_resamples=5000)
    res_fail = compute_tost_equivalence(simpy_shifted, seq_vals, margin=0.03, is_relative_margin=False, n_resamples=5000)
    assert _extract_tost_pass_flag(res_pass) is True
    assert _extract_tost_pass_flag(res_fail) is False

    # Relative margin mode (5%)
    simpy_rel_ok = {s: float(v * (1.0 + rng.normal(0.0, 0.005))) for s, v in seq_vals.items()}
    simpy_rel_bad = {s: float(v * 1.15) for s, v in seq_vals.items()}
    rel_pass = compute_tost_equivalence(simpy_rel_ok, seq_vals, margin=0.05, is_relative_margin=True, n_resamples=5000)
    rel_fail = compute_tost_equivalence(simpy_rel_bad, seq_vals, margin=0.05, is_relative_margin=True, n_resamples=5000)
    assert _extract_tost_pass_flag(rel_pass) is True
    assert _extract_tost_pass_flag(rel_fail) is False


def test_paired_simpy_vs_sequence_directional_and_tost_smoke_h1_h2_h4() -> None:
    """Paired cross-validation smoke across H1, H2, and H4 operating points (5 seeds)."""
    seeds = tuple(range(2001, 2006))

    # --- H1: C10 slow_lowF (always_purify degrades vs always_raw in BOTH engines) ---
    simpy_h1_raw, seq_h1_raw = {}, {}
    simpy_h1_pur_comp, seq_h1_pur_comp = [], []
    for seed in seeds:
        w_sp, _ = simpy_generate_workload(4, 32, 10_000.0, seed, 0.01, skew_mode="uniform")
        w_sq = make_workload(4, 32, 10_000.0, seed=seed, deadline_s=0.01)
        p_sp = SimPyMeshParams(mesh_side=4, excitation_rate_hz=20_000.0, raw_bell_fidelity=0.70, deadline_s=0.01)
        base_sq = ModelConfig(
            mesh_side=4, policy="adaptive", placement="free",
            excitation_rate_hz=20_000, raw_bell_fidelity=0.70, deadline_s=0.01,
        )
        r_sp_raw = simpy_run_h1(p_sp, w_sp, mode="always_raw", seed=seed)
        r_sp_pur = simpy_run_h1(p_sp, w_sp, mode="always_purify", seed=seed)
        r_sq_raw = PurificationGateNetwork(H1Config(base=base_sq, mode="always_raw"), w_sq, seed=seed).run()
        r_sq_pur = PurificationGateNetwork(H1Config(base=base_sq, mode="always_purify"), w_sq, seed=seed).run()
        s_sp_raw = r_sp_raw["summary"] if "summary" in r_sp_raw else r_sp_raw
        s_sp_pur = r_sp_pur["summary"] if "summary" in r_sp_pur else r_sp_pur
        assert s_sp_raw.get("resource_leaks", 0) == 0 and s_sp_pur.get("resource_leaks", 0) == 0
        simpy_h1_raw[seed] = float(s_sp_raw["mean_completed_process_fidelity"])
        seq_h1_raw[seed] = float(r_sq_raw["summary"]["mean_completed_process_fidelity"])
        simpy_h1_pur_comp.append(s_sp_pur["completion_rate"] - s_sp_raw["completion_rate"])
        seq_h1_pur_comp.append(r_sq_pur["summary"]["completion_rate"] - r_sq_raw["summary"]["completion_rate"])

    assert np.mean(simpy_h1_pur_comp) < 0.0 and np.mean(seq_h1_pur_comp) < 0.0
    tost_h1 = compute_tost_equivalence(simpy_h1_raw, seq_h1_raw, margin=0.02, n_resamples=5000)
    assert _extract_tost_pass_flag(tost_h1) is True

    # --- H2: 0.50 dB zipf_1.5 (tiered_hybrid beats pure_global_pool in BOTH engines + TOST on completion_rate) ---
    simpy_h2_comp, seq_h2_comp = {}, {}
    sp_h2_adv, sq_h2_adv = [], []
    for seed in seeds:
        w_sp, _ = simpy_generate_workload(4, 32, 10_000.0, seed, 0.01, skew_mode="zipf_1.5")
        w_sq = make_skewed_workload(4, 32, 10_000.0, seed=seed, deadline_s=0.01, skew_mode="zipf_1.5")
        p_sp = SimPyMeshParams(mesh_side=4, excitation_rate_hz=20_000.0, raw_bell_fidelity=0.99, deadline_s=0.01)
        base_sq = ModelConfig(
            mesh_side=4, policy="adaptive", placement="free",
            excitation_rate_hz=20_000, raw_bell_fidelity=0.99, deadline_s=0.01,
        )
        r_sp_th = simpy_run_h2(p_sp, w_sp, architecture="tiered_hybrid", stage_loss_db=0.50, reconfig_delay_s=10e-9, seed=seed)
        r_sp_gp = simpy_run_h2(p_sp, w_sp, architecture="pure_global_pool", stage_loss_db=0.50, reconfig_delay_s=10e-9, seed=seed)
        r_sq_th = TieredBSMNetwork(
            H2Config(base=base_sq, architecture="tiered_hybrid", capacity_multiplier=2, stage_loss_db=0.50, reconfig_delay_s=10e-9),
            w_sq, seed=seed,
        ).run()
        r_sq_gp = TieredBSMNetwork(
            H2Config(base=base_sq, architecture="pure_global_pool", capacity_multiplier=2, stage_loss_db=0.50, reconfig_delay_s=10e-9),
            w_sq, seed=seed,
        ).run()
        s_sp_th = r_sp_th["summary"] if "summary" in r_sp_th else r_sp_th
        s_sp_gp = r_sp_gp["summary"] if "summary" in r_sp_gp else r_sp_gp
        assert s_sp_th.get("resource_leaks", 0) == 0 and s_sp_gp.get("resource_leaks", 0) == 0
        simpy_h2_comp[seed] = float(s_sp_th["completion_rate"])
        seq_h2_comp[seed] = float(r_sq_th["summary"]["completion_rate"])
        # At 0.50 dB, tiered_hybrid has strictly lower latency than pure_global_pool in BOTH engines
        sp_h2_adv.append(float(s_sp_gp["mean_completed_latency_s"]) - float(s_sp_th["mean_completed_latency_s"]))
        sq_h2_adv.append(float(r_sq_gp["summary"]["mean_completed_latency_s"]) - float(r_sq_th["summary"]["mean_completed_latency_s"]))
    assert np.mean(sp_h2_adv) > 0.0 and np.mean(sq_h2_adv) > 0.0
    tost_h2 = compute_tost_equivalence(simpy_h2_comp, seq_h2_comp, margin=0.05, n_resamples=5000)
    assert _extract_tost_pass_flag(tost_h2) is True

    # --- H4: C05 1-hop parity (1ch radio slower than wired XY in BOTH engines) ---
    sp_deltas, sq_deltas = [], []
    for seed in seeds:
        w_sp, _ = simpy_generate_workload(4, 24, 10_000.0, seed, 0.005, skew_mode="uniform")
        w_sq = make_workload(4, 24, 10_000.0, seed=seed, deadline_s=0.005)
        p_sp = SimPyMeshParams(mesh_side=4, excitation_rate_hz=200_000.0, deadline_s=0.005)
        base_sq = ModelConfig(mesh_side=4, policy="midpoint", placement="free", excitation_rate_hz=200_000, deadline_s=0.005)

        sp_w = simpy_run_h4(p_sp, w_sp, fabric_mode="wired_xy", control_scope="h0_1hop_parity", radio_channels=1, hybrid_hop_threshold=2, background_syndrome_rate_hz=0.0, seed=seed)
        sp_r = simpy_run_h4(p_sp, w_sp, fabric_mode="winoc_1ch_all", control_scope="h0_1hop_parity", radio_channels=1, hybrid_hop_threshold=2, background_syndrome_rate_hz=0.0, seed=seed)
        sq_w = H4CrossoverNetwork(H4FabricConfig(base=base_sq, fabric_mode="wired_xy", control_scope="h0_1hop_parity", radio_channels=1), w_sq, seed=seed).run()
        sq_r = H4CrossoverNetwork(H4FabricConfig(base=base_sq, fabric_mode="winoc_1ch_all", control_scope="h0_1hop_parity", radio_channels=1), w_sq, seed=seed).run()

        s_sp_w = sp_w["summary"] if "summary" in sp_w else sp_w
        s_sp_r = sp_r["summary"] if "summary" in sp_r else sp_r
        assert s_sp_w.get("resource_leaks", 0) == 0 and s_sp_r.get("resource_leaks", 0) == 0
        sp_deltas.append(float(s_sp_r["mean_completed_latency_s"]) - float(s_sp_w["mean_completed_latency_s"]))
        sq_deltas.append(float(sq_r["summary"]["mean_completed_latency_s"]) - float(sq_w["summary"]["mean_completed_latency_s"]))
    assert np.mean(sp_deltas) > 0.0 and np.mean(sq_deltas) > 0.0


def test_native_sequence_single_atom_bsm_darkcount_check() -> None:
    res = run_native_sequence_bk_darkcount_check(
        dark_count_rates_hz=(0.0, 1e5),
        base_fidelities=(0.99,),
        trials_per_point=40,
        seed=2001,
    )
    assert isinstance(res, dict) and len(res) > 0
    if "evidence_class" in res:
        assert res["evidence_class"] == "EC-4"
    # Verify any records returned have valid fidelities and zero leaks
    rows = res.get("records", res.get("points", res.get("results", [])))
    assert isinstance(rows, list) and len(rows) >= 2
    for row in rows:
        assert row.get("resource_leaks", 0) == 0
        for k, v in row.items():
            if "fidelity" in k.lower() and isinstance(v, (int, float)) and not any(
                skip in k.lower() for skip in ("diff", "delta", "err", "std", "ci")
            ):
                assert 0.0 <= float(v) <= 1.0


def test_native_sequence_mesh_crossval_zero_leaks_and_choi_validity() -> None:
    res = run_native_sequence_mesh_crossval(
        mesh_side=2,
        num_requests=4,
        seeds=(2001,),
        raw_bell_fidelity=0.99,
        excitation_rate_hz=200_000.0,
    )
    assert isinstance(res, dict) and len(res) > 0
    assert res.get("resource_leaks", 0) == 0
    rows = res.get("per_seed", res.get("records", res.get("runs", [])))
    assert isinstance(rows, list) and len(rows) >= 1
    for row in rows:
        assert row.get("resource_leaks", 0) == 0
        assert row.get("native_resource_leaks", 0) == 0
        # Check native photons / detector events recorded
        photons = row.get("native_photons", row.get("photons", row.get("photon_count")))
        if photons is not None:
            assert int(photons) > 0
        choi_ok = row.get("choi_hermitian_trace1_ok", row.get("choi_ok", row.get("choi_valid")))
        if choi_ok is not None:
            assert choi_ok is True


def test_confirmatory_r5_tost_equivalence_artifact_passes_criteria() -> None:
    """Verify R-NPJ-5 confirm artifact exists and validates zero-import isolation, 100% H1/H2/H4
    directional concordance, TOST evaluations across all 3 studies, and native EC-4 zero-leak checks."""
    tost_json = (
        REPO_ROOT
        / "v3_extensions"
        / "experiments"
        / "r5_crossval_v3"
        / "confirm"
        / "r5_tost_and_native_crossval.json"
    )
    assert tost_json.is_file(), f"Missing R-NPJ-5 confirm artifact: {tost_json}"
    data = json.loads(
        tost_json.read_text(encoding="utf-8"),
        parse_constant=lambda tok: (_ for _ in ()).throw(ValueError(f"Non-finite constant {tok!r}")),
    )
    assert data["zero_import_isolation_audit"]["ok"] is True
    assert data["zero_import_isolation_audit"]["forbidden_loaded"] == []
    assert data["zero_import_isolation_audit"]["leaks"] == 0
    assert data["tost_summary"]["concordance_rate"] == 1.0
    assert data["tost_summary"]["concordance_passed"] == data["tost_summary"]["concordance_total"] >= 6
    assert data["tost_summary"]["tost_passed_count"] > 0
    studies_tested = {row["study"] for row in data["headline_policy_concordance"]}
    assert {"H1", "H2", "H4"} <= studies_tested
    assert data["native_bk_darkcount_check"]["protocol_leaks"] == 0
