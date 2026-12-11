#!/usr/bin/env python3
"""Programmatic TikZ / quantikz architectural plate builder for DEQUINT (Fig 1 & Fig 2).

Reads EVERY quantitative annotation from frozen confirmation JSONs (core & extended
confirmatory studies), runs independent algebraic / 4-qubit density-matrix (BBPSSW &
phase-aligned DEJMPS) / projective-branch Choi / Callen-Welton RF / topology conservation
checks, enforces 0/40 palette hex overlap against FORBIDDEN_HEXES, enforces 0 tracker or
defence jargon in rendered PDF text and .tex sources, enforces a HARD >= 7.0 pt print
font floor on EVERY single PDF glyph span (including math subscripts & superscripts) via
PyMuPDF, emits standalone TikZ .tex sources, compiles vector PDFs via pdflatex, and
immediately purges all LaTeX auxiliary debris.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[3]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from dequint_v2 import DEQUINT_COLORS, FORBIDDEN_HEXES  # noqa: E402
from dequint_v2.h1_purification import bbpssw_noisy, critical_rho_star  # noqa: E402
from dequint_v2.h2_hybrid_bsm import (  # noqa: E402
    allocate_equal_capacity_bsms,
    mesh_edge_count,
    partition_tile_clusters,
    switch_stages,
)
from dequint_v2.h3_multicore_compiler import DEFAULT_H3_CIRCUIT_SPECS  # noqa: E402
from dequint_v2.h4_winoc_crossover import analytical_classical_hop_latency_s  # noqa: E402

TIKZ_DIR = REPO_ROOT / "manuscript" / "master" / "tikz_src"
FIG_DIR = REPO_ROOT / "manuscript" / "master" / "figures"

DEBRIS_EXTS = (".aux", ".log", ".out", ".fls", ".fdb_latexmk", ".synctex.gz", ".toc", ".nav", ".snm")

STALE_TIKZ_FILES = (
    "fig1_dequint_v2_architecture.tex",
    "fig2_h1_h3_mechanisms.tex",
)
STALE_PDF_FILES = (
    "fig1_dequint_v2_architecture.pdf",
    "fig2_h1_h3_mechanisms.pdf",
)

TRACKER_JARGON_RE = re.compile(
    r"(?<![A-Za-z0-9])("
    r"H[0-9]a?|"
    r"EC[-_][1-7][ab]?|"
    r"C0[1-9]|C1[0-6]|"
    r"KILL[-_][A-Za-z0-9_-]+|NEG[-_][A-Za-z0-9_-]+|BAN[-_][A-Za-z0-9_-]+|"
    r"R[-_]NPJ[-_]?[0-9a-z]*|EXP[-_]NPJ[-_]?[0-9]*|"
    r"Wave[\s_]+\d+|Gate[\s_]+G-?\d+|"
    r"v[123]|V[123]|frozen\s+baseline|legacy|dequint-research"
    r")(?![A-Za-z0-9])"
)

MIN_FONT_FLOOR_PT = 7.0


def _load_json(rel_path: str) -> Any:
    path = REPO_ROOT / rel_path
    if not path.is_file():
        raise FileNotFoundError(f"Frozen artifact missing: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def _verify_palette_isolation() -> None:
    used = {h.upper() for h in DEQUINT_COLORS.values()}
    forbid = {h.upper() for h in FORBIDDEN_HEXES}
    overlap = used & forbid
    assert not overlap, f"DEQUINT_COLORS overlaps FORBIDDEN_HEXES: {sorted(overlap)}"
    assert len(forbid) == 40, f"Expected 40 forbidden hexes, found {len(forbid)}"


def _independent_bell_diag_4q_density_check(
    chan_a: tuple[float, float, float, float],
    chan_b: tuple[float, float, float, float],
    e_loc: float,
    mode: str = "werner_twirled_bbpssw",
) -> tuple[np.ndarray, float]:
    """Independent 4-qubit density-matrix replay of noisy bilateral-CNOT distillation.

    Supports:
      - werner_twirled_bbpssw: Werner-twirled inputs -> bilateral CX + 2Q depol -> Z-parity
      - raw_nonwerner_bbpssw: untwirled Bell-diagonal inputs -> bilateral CX + 2Q depol -> Z-parity
      - phase_aligned_dejmps: bilateral H^4 pre-rotation -> bilateral CX + 2Q depol -> Z-parity -> H^2 post
    Qubits ordered (A0, B0, A1, B1).
    """
    ket_phi_p = np.array([1, 0, 0, 1], dtype=np.complex128) / math.sqrt(2.0)
    ket_psi_p = np.array([0, 1, 1, 0], dtype=np.complex128) / math.sqrt(2.0)
    ket_psi_m = np.array([0, 1, -1, 0], dtype=np.complex128) / math.sqrt(2.0)
    ket_phi_m = np.array([1, 0, 0, -1], dtype=np.complex128) / math.sqrt(2.0)
    bell_kets = (ket_phi_p, ket_psi_p, ket_psi_m, ket_phi_m)  # (I, X, Y, Z)

    def make_dm(vec: tuple[float, float, float, float]) -> np.ndarray:
        if mode == "werner_twirled_bbpssw":
            f0 = vec[0]
            w = (1.0 - f0) / 3.0
            eff = (f0, w, w, w)
        else:
            eff = vec
        dm = np.zeros((4, 4), dtype=np.complex128)
        for p_k, ket in zip(eff, bell_kets):
            dm += float(p_k) * np.outer(ket, ket.conj())
        return dm

    rho = np.kron(make_dm(chan_a), make_dm(chan_b))

    H1 = np.array([[1, 1], [1, -1]], dtype=np.complex128) / math.sqrt(2.0)
    if mode == "phase_aligned_dejmps":
        H4 = np.kron(np.kron(H1, H1), np.kron(H1, H1))
        rho = H4 @ rho @ H4.conj().T

    def cx_4q(ctrl: int, tgt: int) -> np.ndarray:
        u = np.zeros((16, 16), dtype=np.complex128)
        for idx in range(16):
            bits = [(idx >> (3 - q)) & 1 for q in range(4)]
            if bits[ctrl] == 1:
                bits[tgt] ^= 1
            out = sum(b << (3 - q) for q, b in enumerate(bits))
            u[out, idx] = 1.0
        return u

    paulis_1q = [
        np.array([[1, 0], [0, 1]], dtype=np.complex128),
        np.array([[0, 1], [1, 0]], dtype=np.complex128),
        np.array([[0, -1j], [1j, 0]], dtype=np.complex128),
        np.array([[1, 0], [0, -1]], dtype=np.complex128),
    ]

    def apply_2q_depol(state: np.ndarray, q0: int, q1: int, err: float) -> np.ndarray:
        if err == 0.0:
            return state
        out = (1.0 - err) * state
        for p0 in range(4):
            for p1 in range(4):
                if p0 == 0 and p1 == 0:
                    continue
                op = np.array([[1.0]], dtype=np.complex128)
                for q in range(4):
                    if q == q0:
                        op = np.kron(op, paulis_1q[p0])
                    elif q == q1:
                        op = np.kron(op, paulis_1q[p1])
                    else:
                        op = np.kron(op, paulis_1q[0])
                out = out + (err / 15.0) * (op @ state @ op.conj().T)
        return out

    u_a = cx_4q(0, 2)  # CX(A0 -> A1)
    rho = apply_2q_depol(u_a @ rho @ u_a.conj().T, 0, 2, e_loc)
    u_b = cx_4q(1, 3)  # CX(B0 -> B1)
    rho = apply_2q_depol(u_b @ rho @ u_b.conj().T, 1, 3, e_loc)

    rho_4 = rho.reshape((4, 4, 4, 4))
    rho_keep = rho_4[:, 0, :, 0] + rho_4[:, 3, :, 3]
    p_acc = float(np.real(np.trace(rho_keep)))
    rho_norm = rho_keep / p_acc
    if mode == "phase_aligned_dejmps":
        H2 = np.kron(H1, H1)
        rho_norm = H2 @ rho_norm @ H2.conj().T

    out_vec = np.array(
        [float(np.real(ket.conj() @ rho_norm @ ket)) for ket in bell_kets],
        dtype=np.float64,
    )
    return out_vec, p_acc


def _independent_bbpssw_4q_density_check(f_a: float, f_b: float, e_loc: float) -> tuple[float, float]:
    wa = (1.0 - f_a) / 3.0
    wb = (1.0 - f_b) / 3.0
    out_vec, p_acc = _independent_bell_diag_4q_density_check(
        (f_a, wa, wa, wa), (f_b, wb, wb, wb), e_loc, mode="werner_twirled_bbpssw"
    )
    return float(out_vec[0]), p_acc


def _independent_cat_burst_k2_choi(mutate_drop_z: bool = False) -> tuple[float, float]:
    """Independent dense statevector/Choi replay of the drawn k=2 Cat-entangler burst circuit.

    Circuit wires: data (q_c=0, q_t1=1, q_t2=2), refs (r0=3, r1=4, r2=5), ancillas (c_A=6, c_B=7).
    """
    n_data = 3
    n_sr = 6
    n_tot = 8
    dim_sr = 1 << n_sr

    def apply_1q(sv: np.ndarray, q: int, mat: np.ndarray, nq: int) -> np.ndarray:
        t = sv.reshape([2] * nq)
        t = np.tensordot(mat, t, axes=([1], [q]))
        t = np.moveaxis(t, 0, q)
        return t.reshape(-1)

    def apply_cx(sv: np.ndarray, c: int, tg: int, nq: int) -> np.ndarray:
        t = sv.reshape([2] * nq).copy()
        idx_c1 = [slice(None)] * nq
        idx_c1[c] = 1
        sub = t[tuple(idx_c1)]
        sub = np.flip(sub, axis=tg if tg < c else tg - 1)
        t[tuple(idx_c1)] = sub
        return t.reshape(-1)

    H = np.array([[1, 1], [1, -1]], dtype=np.complex128) / math.sqrt(2.0)
    X = np.array([[0, 1], [1, 0]], dtype=np.complex128)
    Z = np.array([[1, 0], [0, -1]], dtype=np.complex128)

    psi_id = np.zeros(dim_sr, dtype=np.complex128)
    psi_id[0] = 1.0
    for i in range(n_data):
        psi_id = apply_1q(psi_id, n_data + i, H, n_sr)
        psi_id = apply_cx(psi_id, n_data + i, i, n_sr)
    psi_id = apply_cx(psi_id, 0, 1, n_sr)
    psi_id = apply_cx(psi_id, 0, 2, n_sr)
    rho_id = np.outer(psi_id, psi_id.conj())

    rho_out = np.zeros((dim_sr, dim_sr), dtype=np.complex128)
    for m_a in (0, 1):
        for m_b in (0, 1):
            sv = np.zeros(1 << n_tot, dtype=np.complex128)
            sv[0] = 1.0
            for i in range(n_data):
                sv = apply_1q(sv, n_data + i, H, n_tot)
                sv = apply_cx(sv, n_data + i, i, n_tot)
            sv = apply_1q(sv, 6, H, n_tot)
            sv = apply_cx(sv, 6, 7, n_tot)
            sv = apply_cx(sv, 0, 6, n_tot)
            t = sv.reshape((dim_sr, 2, 2))
            proj = np.zeros_like(t)
            proj[:, m_a, :] = t[:, m_a, :]
            sv = proj.reshape(-1)
            if m_a == 1:
                sv = apply_1q(sv, 7, X, n_tot)
            sv = apply_cx(sv, 7, 1, n_tot)
            sv = apply_cx(sv, 7, 2, n_tot)
            sv = apply_1q(sv, 7, H, n_tot)
            branch = sv.reshape((dim_sr, 2, 2))[:, m_a, m_b].copy()
            if m_b == 1 and not mutate_drop_z:
                branch = apply_1q(branch, 0, Z, n_sr)
            rho_out += np.outer(branch, branch.conj())

    max_choi_err = float((1 << n_data) * np.max(np.abs(rho_out - rho_id)))
    proc_fid = float(np.real(np.trace(rho_out @ rho_id)))
    return max_choi_err, proc_fid


def _independent_callen_welton_temp_k(freq_hz: float, temp_k: float) -> float:
    """Exact Callen-Welton quantum thermal noise temperature (K)."""
    h_planck = 6.62607015e-34
    k_boltz = 1.380649e-23
    x = (h_planck * freq_hz) / (k_boltz * temp_k)
    return (h_planck * freq_hz / k_boltz) * (0.5 + 1.0 / math.expm1(x))


def load_and_verify_metrics() -> dict[str, Any]:
    """Load all frozen v2 and v3 confirmation artifacts and run independent assertions."""
    _verify_palette_isolation()

    # --- Core Purification artifacts + independent 4-qubit density-matrix check ---
    h1_dev = _load_json("experiments/h1_v2/dev/dev_best_params.json")
    h1_ec1 = _load_json("experiments/h1_v2/confirm/ec1_rho_star_sweep.json")
    h1_ec2 = _load_json("experiments/h1_v2/confirm/ec2_bbpssw_noisy_check.json")
    h1_con = _load_json("experiments/h1_v2/confirm/contrasts.json")

    kappa = float(h1_dev["slack_multiplier_kappa"])
    shed_tol = float(h1_dev["fidelity_shed_tol"])
    dl_gamma = float(h1_dev["deadline_shed_gamma"])
    assert math.isclose(kappa, 1.1) and math.isclose(shed_tol, 0.02) and math.isclose(dl_gamma, 0.95)

    for row in h1_ec2["checks"]:
        f_ind, p_ind = _independent_bbpssw_4q_density_check(
            float(row["fidelity_a"]), float(row["fidelity_b"]), float(row["local_cnot_error"])
        )
        f_ana, p_ana = bbpssw_noisy(
            float(row["fidelity_a"]), float(row["fidelity_b"]), float(row["local_cnot_error"])
        )
        assert abs(f_ind - f_ana) < 1e-12 and abs(p_ind - p_ana) < 1e-12
        assert abs(f_ind - float(row["qiskit_fidelity"])) < 1e-12
        assert abs(p_ind - float(row["qiskit_p_acc"])) < 1e-12

    h1_ec2_max_err = float(h1_ec2["max_abs_err"])
    assert h1_ec2_max_err < 1e-12

    def _find_rho_star(f0: float) -> float:
        matches = [
            r["rho_star"]
            for r in h1_ec1["rows"]
            if math.isclose(r["raw_bell_fidelity"], f0)
            and math.isclose(r["local_cnot_error"], 0.0)
            and math.isclose(r["alpha_par"], 2.0)
        ]
        assert len(matches) == 1
        val = float(matches[0])
        assert abs(val - critical_rho_star(f0, alpha_par=2.0, local_cnot_error=0.0)) < 1e-8
        return val

    rho_star_92 = _find_rho_star(0.92)
    rho_star_95 = _find_rho_star(0.95)

    h1_by_id = {c["contrast_id"]: c for c in h1_con["contrasts"]}
    h1_c10_comp = h1_by_id["slow_lowF:coherence_gate_only_vs_always_purify:completion_rate"]
    h1_b_att_pur = h1_by_id["fast_borderF_free:joint_gate_plus_admission_vs_always_purify:attempts"]
    h1_c95_att_pur = h1_by_id["fast_crossover95_congested:joint_gate_plus_admission_vs_always_purify:attempts"]
    h1_c95_q_raw = h1_by_id["fast_crossover95_congested:joint_gate_plus_admission_vs_always_raw:quality_qualified_rate"]
    h1_c95_q_pur = h1_by_id["fast_crossover95_congested:joint_gate_plus_admission_vs_always_purify:quality_qualified_rate"]
    h1_highf_att_pur = h1_by_id["fast_highF_free:joint_gate_plus_admission_vs_always_purify:attempts"]
    assert h1_c10_comp["mean_a"] == 1.0 and abs(h1_c10_comp["mean_b"] - 0.5791667) < 1e-3
    assert abs(h1_c95_q_pur["delta_mean"] * 100.0 - 8.54) < 0.1
    assert abs(abs(h1_highf_att_pur["rom"]) * 100.0 - 44.35) < 0.1

    # --- Extended R1 microscopic HOM / dark-count + phase-aligned DEJMPS verification ---
    r1_ec12 = _load_json("v3_extensions/experiments/r1_photon_v3/confirm/r1_microscopic_ec1_ec2.json")
    r1_con = _load_json("v3_extensions/experiments/r1_photon_v3/confirm/contrasts.json")
    r1_dm_err = float(r1_ec12["ec2_max_abs_err"])
    assert r1_dm_err <= 1.5e-15 and r1_dm_err < 1e-12

    # Independently verify all 15 Bell-diagonal 4Q DM checks (twirled BBPSSW, raw, DEJMPS)
    for chk in r1_ec12["ec2_qiskit_dm_checks"]:
        ch_a = tuple(float(x) for x in chk["channel_a"])
        ch_b = tuple(float(x) for x in chk["channel_b"])
        out_ind, p_ind = _independent_bell_diag_4q_density_check(
            ch_a, ch_b, float(chk["local_cnot_error"]), mode=str(chk["distillation_mode"])
        )
        out_ref = np.asarray(chk["qiskit_bell"], dtype=np.float64)
        assert float(np.max(np.abs(out_ind - out_ref))) < 1e-12
        assert abs(p_ind - float(chk["qiskit_p_acc"])) < 1e-12

    r1_v95 = {
        r["distillation_mode"]: r
        for r in r1_ec12["ec1_sensitivity_rows"]
        if math.isclose(r["emitter_base_fidelity"], 0.99)
        and math.isclose(r["eta_arm_target"], 0.6)
        and math.isclose(r["local_cnot_error"], 0.002)
        and math.isclose(r["v_hom"], 0.95)
        and math.isclose(r["p_dark"], 1e-4)
    }
    assert set(r1_v95.keys()) == {"werner_twirled_bbpssw", "raw_nonwerner_bbpssw", "phase_aligned_dejmps"}
    r1_rho_dejmps = float(r1_v95["phase_aligned_dejmps"]["rho_star"])
    r1_rho_twirled = float(r1_v95["werner_twirled_bbpssw"]["rho_star"])
    r1_rho_raw = float(r1_v95["raw_nonwerner_bbpssw"]["rho_star"])
    r1_window_mult = r1_rho_dejmps / r1_rho_twirled
    assert r1_rho_raw == 0.0 and abs(r1_window_mult - 3.80) < 0.05

    r1_by_id = {c["contrast_id"]: c for c in r1_con["contrasts"]}
    r1_v95_dejmps_vs_tw = r1_by_id["fast_highF_free_v0p95_pd1e-4:joint_gate_dejmps_vs_joint_gate_plus_admission:quality_qualified_rate"]
    r1_v95_dejmps_vs_raw = r1_by_id["fast_highF_free_v0p95_pd1e-4:joint_gate_dejmps_vs_always_raw:quality_qualified_rate"]
    r1_qual_dejmps_pct = float(r1_v95_dejmps_vs_tw["mean_a"]) * 100.0
    r1_qual_twirled_pct = float(r1_v95_dejmps_vs_tw["mean_b"]) * 100.0
    r1_qual_raw_pct = float(r1_v95_dejmps_vs_raw["mean_b"]) * 100.0
    assert abs(r1_qual_dejmps_pct - 86.46) < 0.1 and abs(r1_qual_twirled_pct - 46.77) < 0.1

    # --- Tiered Hybrid BSM & Extended R2 Multi-Tile k=2..8 Crossover Scaling ---
    h2_ec1 = _load_json("experiments/h2_v2/confirm/ec1_switch_loss_bounds.json")
    h2_dev = _load_json("experiments/h2_v2/dev/dev_best_params.json")
    r2_con = _load_json("v3_extensions/experiments/r2_kstage_v3/confirm/contrasts.json")

    edges_map: dict[int, int] = {}
    max_ek_map: dict[int, int] = {}
    k_tiered_map: dict[int, int] = {}
    k_global_2e_map: dict[int, int] = {}
    for side in (4, 8, 16):
        e_cnt = mesh_edge_count(side)
        assert e_cnt == 2 * side * (side - 1)
        edges_map[side] = e_cnt
        clusters = partition_tile_clusters(side, tile_size=2)
        max_ek = max(len(v) for v in clusters.values())
        assert max_ek == 8, f"Expected max |E_k|=8 on {side}x{side}, got {max_ek}"
        max_ek_map[side] = max_ek
        alloc_2e = allocate_equal_capacity_bsms(side, "tiered_hybrid", 2 * e_cnt, beta_pool=0.5, tile_size=2)
        assert sum(alloc_2e["tier0_per_edge"].values()) + sum(alloc_2e["tier1_per_cluster"].values()) == 2 * e_cnt
        k_t = max(alloc_2e["stages_per_pool"].values())
        assert k_t == 3 and k_t == switch_stages(max_ek, max_ek)
        k_tiered_map[side] = k_t

        row_t = [
            r for r in h2_ec1["rows"]
            if r["mesh_side"] == side and r["architecture"] == "tiered_hybrid"
            and r["capacity_multiplier"] == 2 and math.isclose(r["stage_loss_db"], 0.5)
        ]
        assert len(row_t) == 1 and row_t[0]["edges"] == e_cnt and row_t[0]["max_switch_stages"] == 3
        row_g = [
            r for r in h2_ec1["rows"]
            if r["mesh_side"] == side and r["architecture"] == "pure_global_pool"
            and r["capacity_multiplier"] == 2 and math.isclose(r["stage_loss_db"], 0.5)
        ]
        assert len(row_g) == 1
        k_global_2e_map[side] = int(row_g[0]["max_switch_stages"])

    dual_arm_loss_0p5 = float([
        r["dual_arm_loss_db"] for r in h2_ec1["rows"]
        if r["mesh_side"] == 4 and r["architecture"] == "tiered_hybrid"
        and r["capacity_multiplier"] == 2 and math.isclose(r["stage_loss_db"], 0.5)
    ][0])
    assert math.isclose(dual_arm_loss_0p5, 3.0)
    spill_q = int(h2_dev["spillover_queue_threshold"])
    assert spill_q == 0

    r2_8x8_zipf = [
        item for item in r2_con["empirical_crossover_curves"]["quality_qualified_rate"]
        if item["mesh_side"] == 8 and item["skew_mode"] == "zipf_1.5"
    ]
    r2_tiered_arms = [float(it["L_sw_arm_star_db"]) for it in r2_8x8_zipf if it["geometry"] != "pure_global_pool"]
    r2_global_arm = [float(it["L_sw_arm_star_db"]) for it in r2_8x8_zipf if it["geometry"] == "pure_global_pool"][0]
    r2_arm_min = min(r2_tiered_arms)
    r2_arm_max = max(r2_tiered_arms)
    assert 1.24 <= r2_arm_min <= 1.26 and 1.37 <= r2_arm_max <= 1.39 and abs(r2_global_arm - 0.572) < 0.01

    # --- Multi-Core Compiler & Extended R3 MWPM-Decoded Surface-Code QEC ---
    h3_ec2 = _load_json("experiments/h3_v2/confirm/ec2_choi_checks.json")
    h3_dev = _load_json("experiments/h3_v2/dev/dev_best_params.json")
    h3_rec = _load_json("experiments/h3_v2/confirm/receipt.json")
    h3_con = _load_json("experiments/h3_v2/confirm/contrasts.json")
    h3_pre = _load_json("experiments/h3_v2/confirm/PREFLIGHT_FREEZE.json")
    r3_th = _load_json("v3_extensions/experiments/r3_decoded_qec_v3/confirm/r3_threshold_and_lambda.json")
    r3_rec = _load_json("v3_extensions/experiments/r3_decoded_qec_v3/confirm/receipt.json")

    ind_err_nom, ind_fid_nom = _independent_cat_burst_k2_choi(mutate_drop_z=False)
    ind_err_mut, ind_fid_mut = _independent_cat_burst_k2_choi(mutate_drop_z=True)
    assert ind_err_nom < 1e-12 and abs(ind_fid_nom - 1.0) < 1e-12
    assert ind_err_mut > 0.5 and abs(ind_fid_mut - 0.5) < 1e-12

    choi_k1_err = float(h3_ec2["checks"]["telegate_cnot_nominal"]["max_choi_error"])
    choi_k2_err = float(h3_ec2["checks"]["telegate_burst_k2_ctrl_nominal"]["max_choi_error"])
    choi_k2_mut_fid = float(h3_ec2["checks"]["telegate_burst_k2_ctrl_mutate_drop_z"]["process_fidelity"])
    assert choi_k1_err < 1e-12 and choi_k2_err < 1e-12 and abs(choi_k2_mut_fid - 0.5) < 1e-9

    w_dag = int(h3_dev["lookahead_window"])
    m_loc = int(h3_dev["min_amortized_local_gates"])
    b_max = int(h3_dev["max_burst_size"])
    assert (w_dag, m_loc, b_max) == (4, 2, 4)
    assert h3_rec["capacity_violations"] == 0 and h3_rec["illegal_cross_core_cx"] == 0
    assert h3_rec["resource_leaks"] == 0
    assert r3_rec["capacity_violations"] == 0 and r3_rec["illegal_cross_core_cx"] == 0
    assert r3_rec["resource_leaks"] == 0
    h3_total_runs = int(h3_rec["total_runs"])
    r3_total_runs = int(r3_rec["total_runs"])
    q_core_2x2 = int(DEFAULT_H3_CIRCUIT_SPECS["qft_16"]["q_core"])
    q_core_d5 = int(DEFAULT_H3_CIRCUIT_SPECS["surface_d5_r3"]["q_core"])
    q_core_tight = int([c["q_core"] for c in h3_pre["cells"] if c["cell_id"] == "qft_16_tight"][0])
    assert (q_core_tight, q_core_d5, q_core_2x2) == (4, 5, 6)

    h3_by_id = {c["contrast_id"]: c for c in h3_con["contrasts"]}
    qft16_vs_tg = h3_by_id["qft_16__epr__jprt_full_vs_telegate_only_static"]
    qft16_tight_vs_tg = h3_by_id["qft_16_tight__epr__jprt_full_vs_telegate_only_static"]
    assert math.isclose(qft16_vs_tg["mean_a"], 64.0) and math.isclose(qft16_vs_tg["mean_b"], 256.0)
    assert math.isclose(qft16_tight_vs_tg["mean_a"], 64.0) and math.isclose(qft16_tight_vs_tg["mean_b"], 256.0)

    r3_2x2_z = {
        int(dm["distance"]): dm["policies"]
        for dm in r3_th["distance_matrix"]
        if dm["grid_side"] == 2 and dm["memory_basis"] == "z"
    }
    assert set(r3_2x2_z.keys()) == {3, 5, 7}
    for d_val in (3, 5, 7):
        assert r3_2x2_z[d_val]["jprt_hook_safe"]["effective_distance"] == d_val
        assert r3_2x2_z[d_val]["jprt_hook_safe"]["distance_preserved"] is True
        assert r3_2x2_z[d_val]["jprt_full"]["distance_preserved"] is False

    ler_ratios = [
        float(r3_2x2_z[d]["jprt_full"]["decoded_ler"]) / float(r3_2x2_z[d]["jprt_hook_safe"]["decoded_ler"])
        for d in (3, 5, 7)
    ]
    r3_ler_ratio_min = min(ler_ratios)  # 5.46x at d=5
    r3_ler_ratio_max = max(ler_ratios)  # 28.00x at d=7
    assert abs(r3_ler_ratio_min - 5.46) < 0.05 and abs(r3_ler_ratio_max - 28.0) < 0.1

    epr_savs = [
        (1.0 - float(r3_2x2_z[d]["jprt_hook_safe"]["eprs_per_round"]) / float(r3_2x2_z[d]["telegate_only_static"]["eprs_per_round"])) * 100.0
        for d in (3, 5, 7)
    ]
    r3_epr_sav_min = min(epr_savs)  # 10.0%
    r3_epr_sav_max = max(epr_savs)  # 19.2%
    assert abs(r3_epr_sav_min - 10.0) < 0.1 and abs(r3_epr_sav_max - 19.23) < 0.1

    r3_th_2x2_z = {
        t["policy"]: float(t["threshold_d7_vs_d3"]) * 100.0
        for t in r3_th["seam_thresholds"]
        if t["grid_side"] == 2 and t["memory_basis"] == "z" and math.isclose(t["p_local"], 0.001)
    }
    r3_th_hook_safe = r3_th_2x2_z["jprt_hook_safe"]
    r3_th_full = r3_th_2x2_z["jprt_full"]
    assert abs(r3_th_hook_safe - 18.15) < 0.1 and abs(r3_th_full - 11.49) < 0.1

    # --- Classical WiNoC Crossover, Cryogenic Envelope & Extended R4 4K 60GHz RF Budget ---
    h4_ec1 = _load_json("experiments/h4_v2/confirm/analytical_crossover_ec1.json")
    h4_ec6 = _load_json("experiments/h4_v2/confirm/physical_envelope_ec6.json")
    h4_dev = _load_json("experiments/h4_v2/dev/dev_best_params.json")
    h4_con = _load_json("experiments/h4_v2/confirm/contrasts.json")
    r4_ec6 = _load_json("v3_extensions/experiments/r4_cryo_rf_v3/confirm/r4_cryo_rf_link_budget_ec6.json")
    r4_con = _load_json("v3_extensions/experiments/r4_cryo_rf_v3/confirm/contrasts.json")

    def _d_star(side: int, ch: int) -> int:
        rows = [
            r for r in h4_ec1["analytical_hop_thresholds"]
            if r["mesh_side"] == side and r["radio_channels"] == ch and r["bits"] == 128
        ]
        assert len(rows) == 1
        return int(rows[0]["d_star_fdma"])

    d_star_4_c8 = _d_star(4, 8)
    d_star_8_c8_dev = int(h4_dev["selected_d_star_8x8"])
    d_star_16_c16 = _d_star(16, 16)
    assert (d_star_4_c8, d_star_8_c8_dev, d_star_16_c16) == (2, 3, 3)

    hop_64_ns = analytical_classical_hop_latency_s(
        mesh_side=4, hop_distance=1, bits=64, radio_channels=8
    )["wired_xy_s"] * 1e9
    hop_128_ns = analytical_classical_hop_latency_s(
        mesh_side=4, hop_distance=1, bits=128, radio_channels=8
    )["wired_xy_s"] * 1e9
    ec1_128_1hop = [
        r for r in h4_ec1["hop_latency_curves_128b"]
        if r["mesh_side"] == 4 and r["hop_distance"] == 1 and r["radio_channels"] == 8
    ]
    assert len(ec1_128_1hop) == 1
    assert abs(hop_128_ns - ec1_128_1hop[0]["wired_xy_s"] * 1e9) < 1e-6
    assert abs(hop_64_ns - 6.005) < 0.01 and abs(hop_128_ns - 10.005) < 0.01

    h4_by_id = {c["contrast_id"]: c for c in h4_con["contrasts"]}
    h4_16_msg = h4_by_id["m16_2mhz_bg50k::hybrid_plane_sep_fdma16_vs_wired_xy::mean_classical_msg_latency_s"]
    h4_16_gate = h4_by_id["m16_2mhz_bg50k::hybrid_plane_sep_fdma16_vs_wired_xy::common_completed_latency_s"]
    msg_delta_ns = float(h4_16_msg["delta_mean"]) * 1e9
    gate_delta_us = float(h4_16_gate["delta_mean"]) * 1e6
    assert msg_delta_ns < -400.0 and gate_delta_us < -0.04

    al_gap_ghz = float(h4_ec6["al_cooper_pair_gap_ghz"])
    exact_al_ghz = (2.0 * 180e-6 * 1.602176634e-19) / 6.62607015e-34 / 1e9
    assert abs(al_gap_ghz - exact_al_ghz) < 0.01
    assert abs(float(r4_ec6["al_cooper_pair_gap_ghz"]) - al_gap_ghz) < 0.01

    # Independent Callen-Welton 60 GHz at 4 K check
    t_cw_exact = _independent_callen_welton_temp_k(60e9, 4.0)
    t_cw_json = float(r4_ec6["callen_welton_60ghz_4k_k"])
    assert abs(t_cw_exact - t_cw_json) < 1e-6

    c_close = r4_ec6["headline_corners"]["closing_eta030_10cm_6ghz_6dbfade"]
    c_fail = r4_ec6["headline_corners"]["failing_eta015_10cm_6ghz_6dbfade"]
    t_sys_k = float(c_close["system_noise_temp_k"])
    sinr_close_db = float(c_close["effective_sinr_db"])
    sinr_fail_db = float(c_fail["effective_sinr_db"])
    eta_close = float(c_close["antenna_efficiency"])
    eta_fail = float(c_fail["antenna_efficiency"])
    assert c_close["link_closes_per_1e3"] is True and c_fail["link_closes_per_1e3"] is False
    assert abs(t_sys_k - 34.171) < 0.01 and abs(sinr_close_db - 14.48) < 0.05 and abs(sinr_fail_db - 9.02) < 0.05

    # Verify non-ideal FDMA robustness at PER <= 10^-2 across all guard bands >= 0.70
    for cell_id in ("m8_2mhz_bg50k", "m16_2mhz_bg50k"):
        arms = r4_con["tolerance_by_cell"][cell_id]["surviving_quantum_crossover"]
        p1e2 = [a for a in arms if math.isclose(a["rf_packet_error_rate"], 0.01)]
        assert len(p1e2) == 3 and all(a["quantum_winoc_dominant"] and a["quantum_holm_confirmed"] for a in p1e2)

    rf_nom = {r["band_label"]: r for r in h4_ec6["rf_emi_sweep"] if r["scenario"] == "nominal"}
    rf_60 = rf_nom["60GHz_subgap"]
    rf_140 = rf_nom["140GHz_supergap"]
    assert rf_60["shielding_compliant"] is True and rf_140["shielding_compliant"] is False

    def _therm_row(side: int, cfg_label: str) -> dict[str, Any]:
        rows = [
            r for r in h4_ec6["thermal_sweep"]
            if r["scenario"] == "nominal"
            and r["mesh_side"] == side
            and r["architecture"] == "tiered_hybrid"
            and r["capacity_multiplier"] == 2
            and r["config_label"] == cfg_label
        ]
        assert len(rows) == 1
        return rows[0]

    th16_1k = _therm_row(16, "4K_piezo_1K_photonic_plane")
    th16_20mk = _therm_row(16, "4K_piezo")
    th4_rf_rej = _therm_row(4, "20mK_rf_rejected")
    th4_to_rej = _therm_row(4, "20mK_thermo_optic_rejected")
    th32_1k = _therm_row(32, "4K_piezo_1K_photonic_plane")
    assert th16_1k["feasible"] is True and th16_20mk["feasible"] is False and th32_1k["feasible"] is False

    area16 = [
        r for r in h4_ec6["area_sweep"]
        if r["scenario"] == "nominal"
        and r["mesh_side"] == 16
        and r["architecture"] == "tiered_hybrid"
        and r["capacity_multiplier"] == 2
    ][0]
    assert area16["fits_single_reticle"] is True

    return {
        "purif": {
            "kappa": kappa,
            "shed_tol": shed_tol,
            "dl_gamma": dl_gamma,
            "rho_star_92": rho_star_92,
            "rho_star_95": rho_star_95,
            "max_dm_err": h1_ec2_max_err,
            "r1_dm_err": r1_dm_err,
            "r1_rho_dejmps": r1_rho_dejmps,
            "r1_rho_twirled": r1_rho_twirled,
            "r1_window_mult": r1_window_mult,
            "r1_qual_dejmps_pct": r1_qual_dejmps_pct,
            "r1_qual_twirled_pct": r1_qual_twirled_pct,
            "r1_qual_raw_pct": r1_qual_raw_pct,
            "slow_before_pct": h1_c10_comp["mean_b"] * 100.0,
            "slow_after_pct": h1_c10_comp["mean_a"] * 100.0,
            "border_att_rom_pct": abs(h1_b_att_pur["rom"]) * 100.0,
            "c95_att_rom_pct": abs(h1_c95_att_pur["rom"]) * 100.0,
            "c95_q_gain_pp": h1_c95_q_raw["delta_mean"] * 100.0,
            "c95_q_vs_pur_pp": h1_c95_q_pur["delta_mean"] * 100.0,
            "highf_att_rom_pct": abs(h1_highf_att_pur["rom"]) * 100.0,
        },
        "bsm": {
            "edges_4": edges_map[4],
            "edges_8": edges_map[8],
            "edges_16": edges_map[16],
            "max_ek": max_ek_map[4],
            "k_tiered": k_tiered_map[4],
            "k_global_4": k_global_2e_map[4],
            "k_global_8": k_global_2e_map[8],
            "k_global_16": k_global_2e_map[16],
            "dual_arm_loss_0p5": dual_arm_loss_0p5,
            "spill_q": spill_q,
            "r2_arm_min": r2_arm_min,
            "r2_arm_max": r2_arm_max,
            "r2_global_arm": r2_global_arm,
        },
        "comp": {
            "w_dag": w_dag,
            "m_loc": m_loc,
            "b_max": b_max,
            "q_core_tight": q_core_tight,
            "q_core_2x2": q_core_2x2,
            "q_core_d5": q_core_d5,
            "total_runs": h3_total_runs,
            "r3_total_runs": r3_total_runs,
            "choi_k1_err": choi_k1_err,
            "choi_k2_err": choi_k2_err,
            "choi_k2_mut_fid": choi_k2_mut_fid,
            "qft16_jprt_epr": int(round(qft16_vs_tg["mean_a"])),
            "qft16_tg_epr": int(round(qft16_vs_tg["mean_b"])),
            "qft16_rom_pct": abs(qft16_vs_tg["rom"]) * 100.0,
            "r3_ler_ratio_min": r3_ler_ratio_min,
            "r3_ler_ratio_max": r3_ler_ratio_max,
            "r3_epr_sav_min": r3_epr_sav_min,
            "r3_epr_sav_max": r3_epr_sav_max,
            "r3_th_hook_safe": r3_th_hook_safe,
            "r3_th_full": r3_th_full,
        },
        "ctrl": {
            "d_star_4_c8": d_star_4_c8,
            "d_star_8_c8_dev": d_star_8_c8_dev,
            "d_star_16_c16": d_star_16_c16,
            "hop_64_ns": int(round(hop_64_ns)),
            "hop_128_ns": int(round(hop_128_ns)),
            "msg_delta_ns": msg_delta_ns,
            "gate_delta_us": gate_delta_us,
            "al_gap_ghz": al_gap_ghz,
            "t_cw_k": t_cw_json,
            "t_sys_k": t_sys_k,
            "eta_close": eta_close,
            "eta_fail": eta_fail,
            "sinr_close_db": sinr_close_db,
            "sinr_fail_db": sinr_fail_db,
            "shield_db": float(rf_60["stage_shielding_db"]),
            "rf60_leaked_dbm": float(rf_60["leaked_power_dbm"]),
            "rf60_stark_hz": float(rf_60["ac_stark_shift_hz"]),
            "th16_20mk_uw": float(th16_1k["stage_loads_w"]["20mK"]) * 1e6,
            "cap_20mk_uw": float(th16_1k["stage_capacities_w"]["20mK"]) * 1e6,
            "th16_20mk_util": float(th16_1k["stage_utilization"]["20mK"]),
            "th16_1k_mw": float(th16_1k["stage_loads_w"]["1K"]) * 1e3,
            "cap_1k_mw": float(th16_1k["stage_capacities_w"]["1K"]) * 1e3,
            "th16_1k_util": float(th16_1k["stage_utilization"]["1K"]),
            "th16_4k_w": float(th16_1k["stage_loads_w"]["4K"]),
            "cap_4k_w": float(th16_1k["stage_capacities_w"]["4K"]),
            "th16_4k_util": float(th16_1k["stage_utilization"]["4K"]),
            "n_max_1k_plane": int(th16_1k["n_max_cores"]),
            "th16_20mk_sw_mult": float(th16_20mk["stage_utilization"]["20mK"]),
            "th4_rf_rej_mult": float(th4_rf_rej["stage_utilization"]["20mK"]),
            "th4_to_rej_mult": float(th4_to_rej["stage_utilization"]["20mK"]),
            "area16_mm2": float(area16["total_routed_mm2"]),
            "reticle_mm2": float(h4_ec6["standard_reticle_mm2"]),
        },
    }


def _color_preamble() -> str:
    lines = ["% Locked DEQUINT Photonic-Blueprint Palette (0/40 overlap with sibling paper hexes)"]
    for name, hex_code in DEQUINT_COLORS.items():
        lines.append(f"\\definecolor{{deq_{name}}}{{HTML}}{{{hex_code.lstrip('#').upper()}}}")
    return "\n".join(lines)


def _math_size_preamble() -> str:
    """Enforce >= 7.5 pt TeX (>= 7.47 bp PDF) on EVERY math text, script, and scriptscript glyph."""
    return "\n".join([
        "% Hard >= 7.0 bp PDF glyph floor across all text, math, subscripts, and superscripts",
        r"\DeclareMathSizes{7.5}{7.5}{7.5}{7.5}",
        r"\DeclareMathSizes{8}{8}{7.5}{7.5}",
        r"\DeclareMathSizes{8.0}{8.0}{7.5}{7.5}",
        r"\DeclareMathSizes{8.5}{8.5}{7.5}{7.5}",
        r"\DeclareMathSizes{9}{9}{7.6}{7.5}",
        r"\DeclareMathSizes{9.0}{9.0}{7.6}{7.5}",
        r"\DeclareMathSizes{9.5}{9.5}{7.8}{7.5}",
        r"\DeclareMathSizes{10}{10}{8.0}{7.5}",
    ])


def _fmt_sci_tex(val: float) -> str:
    s = f"{val:.2e}"
    mant, exp = s.split("e")
    return rf"{mant}\!\times\!10^{{{int(exp)}}}"


def emit_fig1_tex(m: dict[str, Any]) -> str:
    """Emit Swiss-grid two-column hero plate: Fig 1 (Cryogenic Stack + Multi-Tile BSM + Control)."""
    bsm = m["bsm"]
    ctrl = m["ctrl"]
    colors = _color_preamble()
    math_sizes = _math_size_preamble()

    bar_4k_w_max = 1.85
    bar_1k_w_max = 1.55
    bar_20_w_max = 1.55
    bar_4k_w = round(bar_4k_w_max * ctrl["th16_4k_util"], 3)
    bar_1k_w = round(bar_1k_w_max * ctrl["th16_1k_util"], 3)
    bar_20_w = round(bar_20_w_max * ctrl["th16_20mk_util"], 3)
    pct_4k = int(round(ctrl["th16_4k_util"] * 100))
    pct_1k = int(round(ctrl["th16_1k_util"] * 100))
    pct_20 = int(round(ctrl["th16_20mk_util"] * 100))
    rf_rej_mult = int(ctrl["th4_rf_rej_mult"] // 100) * 100
    to_rej_mult = int(ctrl["th4_to_rej_mult"] // 1000) * 1000

    return rf"""\RequirePackage{{fix-cm}}
\documentclass[10pt,border=2pt]{{standalone}}
\usepackage[T1]{{fontenc}}
\usepackage{{tgtermes}}
\usepackage{{tgheros}}
\usepackage{{amsmath,amssymb}}
\usepackage{{xcolor}}
\usepackage{{tikz}}
\usetikzlibrary{{arrows.meta,calc,positioning,backgrounds,shapes.geometric}}

{colors}

{math_sizes}

\begin{{document}}
\begin{{tikzpicture}}[
  x=1cm, y=1cm,
  font=\sffamily\fontsize{{8.0}}{{9.4}}\selectfont,
  >=Stealth,
  panelbox/.style={{draw=deq_slate, line width=0.80pt, fill=deq_white}},
  solflow/.style={{->, line width=0.95pt, >=Stealth}},
  dashflow/.style={{->, line width=0.85pt, densely dashed, >=Stealth}},
]

% ============================================================================
% MASTER CANVAS (18.10 cm x 15.20 cm -> ~517 pt x 435 pt, exact 1:1 two-col)
% Hard >= 7.0 bp PDF glyph floor across ALL text & math sub/superscripts.
% ============================================================================
\path[fill=deq_white] (0,0) rectangle (18.10, 15.20);

% ============================================================================
% PANEL (a): Three-Tier Cryogenic Staging & Equal-Capacity Tiered Photonic BSM
% ============================================================================
\draw[panelbox] (0.00, 0.84) rectangle (10.78, 15.20);
\fill[deq_tint_canvas] (0.01, 14.52) rectangle (10.77, 15.19);
\fill[deq_cobalt] (0.00, 14.52) rectangle (0.12, 15.20);
\draw[deq_rule, line width=0.60pt] (0.00, 14.52) -- (10.78, 14.52);
\node[anchor=west, font=\rmfamily\bfseries\fontsize{{9.5}}{{10.5}}\selectfont, text=deq_ink]
  at (0.20, 14.86) {{(a) Cryogenic Staging \& Tiered Photonic BSM}};
\node[anchor=east, font=\sffamily\bfseries\fontsize{{8.0}}{{9.0}}\selectfont, text=deq_cerulean]
  at (10.64, 14.86) {{20 mK $\to$ 1 K $\to$ 4 K}};

% Outer dashed analytical cryostat envelope
\draw[deq_muted, densely dashed, line width=0.65pt] (0.14, 0.98) rectangle (10.64, 14.28);
\node[anchor=center, fill=deq_white, inner sep=2.2pt,
      font=\sffamily\fontsize{{8.0}}{{9.0}}\selectfont, text=deq_muted]
  at (5.39, 14.28) {{Nominal $16\!\times\!16$ ($N\!=\!256$), $2E$ Cryostat Envelope}};

% ----------------------------------------------------------------------------
% STAGE 1 (TOP): 4 K FLANGE & 60 GHz CALLEN-WELTON CRYO-RF LINK BUDGET
% ----------------------------------------------------------------------------
\draw[draw=deq_amber, fill=deq_tint_amber, line width=0.78pt] (0.26, 11.12) rectangle (10.52, 14.04);
\node[anchor=west, font=\sffamily\bfseries\fontsize{{8.5}}{{9.5}}\selectfont, text=deq_amber]
  at (0.38, 13.78) {{4 K Flange: Cryo-CMOS, WiNoC \& 60 GHz RF Link}};
\node[anchor=east, font=\sffamily\fontsize{{8.0}}{{9.0}}\selectfont, text=deq_slate]
  at (10.42, 13.78) {{Fiber: $10\,\mu$W}};

% 4 K thermal utilization bar (left)
\fill[deq_white] (0.38, 13.24) rectangle ({0.38 + bar_4k_w_max:.2f}, 13.48);
\draw[deq_slate, line width=0.48pt] (0.38, 13.24) rectangle ({0.38 + bar_4k_w_max:.2f}, 13.48);
\fill[deq_amber] (0.38, 13.24) rectangle ({0.38 + bar_4k_w:.3f}, 13.48);
\node[anchor=west, font=\sffamily\bfseries\fontsize{{8.0}}{{9.0}}\selectfont, text=deq_ink]
  at ({0.46 + bar_4k_w_max:.2f}, 13.36) {{${ctrl["th16_4k_w"]:.3f}/{ctrl["cap_4k_w"]:.1f}\,$W ({pct_4k}\%)}};

\node[anchor=north west, text width=4.86cm, font=\sffamily\fontsize{{8.0}}{{10.2}}\selectfont, text=deq_ink, align=left]
  at (0.38, 13.10) {{%
    FDMA WiNoC ($2\,$pJ/b)\\
    SNSPD readout ($25\,\mu$W/det)\\
    Passive lines: $0.5\,$mW/core\\
    $N_{{\max}}={ctrl["n_max_1k_plane"]}$ ($32\!\times\!32$ infeasible)}};

% Right sub-column: Callen-Welton 60 GHz PASS vs Super-Gap / Low-eta REJECT
\draw[draw=deq_viridian, fill=deq_tint_viridian, line width=0.62pt] (5.38, 12.24) rectangle (10.40, 13.52);
\node[anchor=center, text width=4.84cm, font=\sffamily\fontsize{{8.0}}{{9.8}}\selectfont, text=deq_viridian, align=center]
  at (7.89, 12.88) {{%
    \textbf{{60 GHz Sub-Gap Link PASS}}\\
    $T_{{\mathrm{{CW}}}}\!=\!{ctrl["t_cw_k"]:.2f}\,$K, $T_{{\mathrm{{sys}}}}\!=\!{ctrl["t_sys_k"]:.1f}\,$K\\
    Closes: $\eta_{{\mathrm{{ant}}}}\!\ge\!{ctrl["eta_close"]:.2f}$, $\mathrm{{SINR}}\!\ge\!{ctrl["sinr_close_db"]:.1f}\,$dB}};

\draw[draw=deq_magenta, fill=deq_tint_magenta, line width=0.62pt] (5.38, 11.20) rectangle (10.40, 12.14);
\node[anchor=center, text width=4.84cm, font=\sffamily\fontsize{{8.0}}{{9.8}}\selectfont, text=deq_magenta, align=center]
  at (7.89, 11.67) {{%
    \textbf{{Reject:}} $140\,$GHz $> {ctrl["al_gap_ghz"]:.2f}\,$GHz Al gap\\
    $\eta_{{\mathrm{{ant}}}}\!=\!{ctrl["eta_fail"]:.2f}$ ($10\,$cm): $\mathrm{{SINR}}\!=\!{ctrl["sinr_fail_db"]:.1f}\,$dB}};

% --- Inter-Stage Shielding Pill (4 K <-> 1 K) ---
\draw[deq_slate, densely dashed, line width=0.80pt] (0.26, 10.80) -- (10.52, 10.80);
\draw[dashflow, deq_slate] (1.05, 11.12) -- (1.05, 10.48);
\draw[dashflow, deq_cerulean] (9.75, 10.48) -- (9.75, 11.12);
\node[fill=deq_white, inner sep=2.2pt, font=\sffamily\bfseries\fontsize{{8.0}}{{9.0}}\selectfont, text=deq_slate]
  at (5.39, 10.80) {{${ctrl["shield_db"]:.0f}\,$dB RF Shield (${ctrl["rf60_leaked_dbm"]:.0f}\,$dBm, ${ctrl["rf60_stark_hz"]:.2f}\,$Hz Stark)}};

% ----------------------------------------------------------------------------
% STAGE 2 (MIDDLE): 1 K STILL — STAGED PHOTONIC BSM & MULTI-TILE SWITCH FABRIC
% ----------------------------------------------------------------------------
\draw[draw=deq_cerulean, fill=deq_tint_cerulean, line width=0.78pt] (0.26, 5.56) rectangle (10.52, 10.48);
\node[anchor=west, font=\sffamily\bfseries\fontsize{{8.5}}{{9.5}}\selectfont, text=deq_cerulean]
  at (0.38, 10.22) {{1 K Still: SiPh / TFLN / BaTiO$_3$ BSM \& Switch Fabric}};

% Left sub-box: Actual Tier-1 3-Stage 2x2 Optical Butterfly Switch + BSM Pool
\draw[draw=deq_cerulean, fill=deq_white, line width=0.65pt] (0.38, 5.70) rectangle (5.74, 9.94);
\node[anchor=west, font=\sffamily\bfseries\fontsize{{8.0}}{{9.0}}\selectfont, text=deq_cerulean]
  at (0.48, 9.70) {{Tier-1 ($2\!\times\!2$ tile: $k\!=\!{bsm["k_tiered"]}$ const.)}};

% 8 tile-incident optical input ports
\foreach \i in {{0,...,7}} {{
  \pgfmathsetmacro{{\px}}{{0.64 + 0.44*\i}}
  \coordinate (IN\i) at (\px, 9.28);
  \fill[deq_cerulean] (IN\i) circle (0.048cm);
}}
\node[anchor=west, font=\sffamily\fontsize{{8.0}}{{9.0}}\selectfont, text=deq_muted]
  at (3.92, 9.28) {{8 links}};

% 3 stages of 2x2 BTO/TFLN EO MZI switches (8.0 pt inside 0.72 x 0.36 cm boxes)
\foreach \st/\sy in {{1/8.68, 2/7.92, 3/7.16}} {{
  \foreach \b in {{0,1,2,3}} {{
    \pgfmathsetmacro{{\bx}}{{0.86 + 0.88*\b}}
    \node[draw=deq_cerulean, fill=deq_tint_canvas, line width=0.55pt,
          minimum width=0.72cm, minimum height=0.36cm, inner sep=0pt,
          font=\sffamily\fontsize{{8.0}}{{8.6}}\selectfont, text=deq_ink]
      (SW\st-\b) at (\bx, \sy) {{$2\!\times\!2$}};
  }}
}}

% Right annotation stack beside stages
\node[anchor=west, text width=1.74cm, font=\sffamily\fontsize{{8.0}}{{9.8}}\selectfont, text=deq_slate, align=left]
  at (3.92, 7.92) {{%
    Cryo-BTO\\
    $<1\,$dB/stg\\
    $<10\,$pW\\
    $30\,$GHz}};

% Input wires into Stage 1
\foreach \b in {{0,1,2,3}} {{
  \pgfmathtruncatemacro{{\iA}}{{2*\b}}
  \pgfmathtruncatemacro{{\iB}}{{2*\b+1}}
  \draw[deq_cerulean, line width=0.55pt] (IN\iA) -- ($(SW1-\b.north)+(-0.15,0)$);
  \draw[deq_cerulean, line width=0.55pt] (IN\iB) -- ($(SW1-\b.north)+(0.15,0)$);
}}
% Butterfly Stage 1 -> Stage 2
\draw[deq_slate, line width=0.48pt] ($(SW1-0.south)+(-0.15,0)$) -- ($(SW2-0.north)+(-0.15,0)$);
\draw[deq_slate, line width=0.48pt] ($(SW1-0.south)+(0.15,0)$)  -- ($(SW2-1.north)+(-0.15,0)$);
\draw[deq_slate, line width=0.48pt] ($(SW1-1.south)+(-0.15,0)$) -- ($(SW2-0.north)+(0.15,0)$);
\draw[deq_slate, line width=0.48pt] ($(SW1-1.south)+(0.15,0)$)  -- ($(SW2-1.north)+(0.15,0)$);
\draw[deq_slate, line width=0.48pt] ($(SW1-2.south)+(-0.15,0)$) -- ($(SW2-2.north)+(-0.15,0)$);
\draw[deq_slate, line width=0.48pt] ($(SW1-2.south)+(0.15,0)$)  -- ($(SW2-3.north)+(-0.15,0)$);
\draw[deq_slate, line width=0.48pt] ($(SW1-3.south)+(-0.15,0)$) -- ($(SW2-2.north)+(0.15,0)$);
\draw[deq_slate, line width=0.48pt] ($(SW1-3.south)+(0.15,0)$)  -- ($(SW2-3.north)+(0.15,0)$);
% Butterfly Stage 2 -> Stage 3
\draw[deq_slate, line width=0.48pt] ($(SW2-0.south)+(-0.15,0)$) -- ($(SW3-0.north)+(-0.15,0)$);
\draw[deq_slate, line width=0.48pt] ($(SW2-0.south)+(0.15,0)$)  -- ($(SW3-2.north)+(-0.15,0)$);
\draw[deq_slate, line width=0.48pt] ($(SW2-1.south)+(-0.15,0)$) -- ($(SW3-1.north)+(-0.15,0)$);
\draw[deq_slate, line width=0.48pt] ($(SW2-1.south)+(0.15,0)$)  -- ($(SW3-3.north)+(-0.15,0)$);
\draw[deq_slate, line width=0.48pt] ($(SW2-2.south)+(-0.15,0)$) -- ($(SW3-0.north)+(0.15,0)$);
\draw[deq_slate, line width=0.48pt] ($(SW2-2.south)+(0.15,0)$)  -- ($(SW3-2.north)+(0.15,0)$);
\draw[deq_slate, line width=0.48pt] ($(SW2-3.south)+(-0.15,0)$) -- ($(SW3-1.north)+(0.15,0)$);
\draw[deq_slate, line width=0.48pt] ($(SW2-3.south)+(0.15,0)$)  -- ($(SW3-3.north)+(0.15,0)$);

% Tier-1 BSM Pool (MMI + 2 SNSPD)
\foreach \b in {{0,1,2,3}} {{
  \pgfmathsetmacro{{\bx}}{{0.86 + 0.88*\b}}
  \node[draw=deq_cobalt, fill=deq_tint_cobalt, line width=0.58pt,
        minimum width=0.74cm, minimum height=0.42cm, inner sep=0pt,
        font=\sffamily\bfseries\fontsize{{8.0}}{{8.6}}\selectfont, text=deq_cobalt]
    (BSM\b) at (\bx, 6.24) {{BSM}};
  \draw[deq_cobalt, line width=0.55pt, ->] (SW3-\b.south) -- (BSM\b.north);
}}
\node[anchor=west, text width=1.74cm, font=\sffamily\fontsize{{8.0}}{{9.4}}\selectfont, text=deq_ink, align=left]
  at (3.92, 6.24) {{\textbf{{Tier-1 Pool}}\\${bsm["dual_arm_loss_0p5"]:.1f}\,$dB dual}};

% Right column of 1 K stage: thermal bar + multi-tile k=2..8 invariant ceiling + reticle check
\fill[deq_white] (5.88, 9.64) rectangle ({5.88 + bar_1k_w_max:.2f}, 9.88);
\draw[deq_slate, line width=0.48pt] (5.88, 9.64) rectangle ({5.88 + bar_1k_w_max:.2f}, 9.88);
\fill[deq_cerulean] (5.88, 9.64) rectangle ({5.88 + bar_1k_w:.3f}, 9.88);
\node[anchor=west, font=\sffamily\bfseries\fontsize{{8.0}}{{9.0}}\selectfont, text=deq_ink]
  at ({5.94 + bar_1k_w_max:.2f}, 9.76) {{${ctrl["th16_1k_mw"]:.1f}/{ctrl["cap_1k_mw"]:.0f}\,$mW ({pct_1k}\%)}};

\node[anchor=west, font=\sffamily\fontsize{{8.0}}{{9.0}}\selectfont, text=deq_slate]
  at (5.88, 9.32) {{Still-isolated EO ($0\,\mu$W at $20\,$mK)}};

% Strict Equal-Capacity & Multi-Tile k=2..8 Ceiling Box
\draw[draw=deq_cobalt, fill=deq_white, line width=0.65pt] (5.88, 7.26) rectangle (10.40, 9.08);
\fill[deq_cobalt] (5.88, 7.26) rectangle (5.97, 9.08);
\node[anchor=west, text width=4.34cm, font=\sffamily\fontsize{{8.0}}{{10.0}}\selectfont, text=deq_ink, align=left]
  at (6.05, 8.17) {{%
    \textbf{{Multi-Tile Fabric ($k\!=\!2\text{{--}}8$):}}\\
    $S_{{\mathrm{{tot}}}}\!=\!S_{{\mathrm{{T0}}}}\!+\!S_{{\mathrm{{T1}}}}\!\in\!\{{E,2E\}}$\\
    Ceiling: \textbf{{${bsm["r2_arm_min"]:.2f}\text{{--}}{bsm["r2_arm_max"]:.2f}\,$dB/arm}}\\
    vs.\ global ${bsm["r2_global_arm"]:.2f}\,$dB ($k\!=\!{bsm["k_global_4"]}\text{{--}}{bsm["k_global_16"]}$)}};

% Reticle & N=256 feasibility box
\draw[draw=deq_viridian, fill=deq_tint_viridian, line width=0.62pt] (5.88, 5.70) rectangle (10.40, 7.12);
\node[anchor=west, text width=4.38cm, font=\sffamily\fontsize{{8.0}}{{10.4}}\selectfont, text=deq_viridian, align=left]
  at (5.98, 6.41) {{%
    \textbf{{Die: ${ctrl["area16_mm2"]:.1f} \le {ctrl["reticle_mm2"]:.0f}\,\mathrm{{mm}}^2$}}\\
    \textbf{{Feasible:}} $N\!=\!256$ ($N_{{\max}}\!=\!{ctrl["n_max_1k_plane"]}$)\\
    Tier-0 inline: $0$ stg, $0\,$dB sw.}};

% --- Inter-Stage Interface (20 mK <-> 1 K) ---
\draw[solflow, deq_cerulean, line width=1.10pt] (1.18, 4.94) -- (1.18, 5.56);
\node[anchor=west, fill=deq_white, inner sep=1.8pt,
      font=\sffamily\bfseries\fontsize{{8.0}}{{9.0}}\selectfont, text=deq_cerulean]
  at (1.28, 5.25) {{Overflow ($q_e > {bsm["spill_q"]}$) $\to$ Tier-1}};

\draw[dashflow, deq_violet] (6.30, 4.94) -- (6.30, 5.56);
\draw[dashflow, deq_cerulean] (6.60, 5.56) -- (6.60, 4.94);
\node[anchor=west, fill=deq_white, inner sep=1.8pt,
      font=\sffamily\fontsize{{8.0}}{{9.0}}\selectfont, text=deq_slate]
  at (6.72, 5.25) {{Passive Telecom Fibers}};

% ----------------------------------------------------------------------------
% STAGE 3 (BOTTOM): 20 mK MIXING CHAMBER — MODULAR QPU PLANE
% ----------------------------------------------------------------------------
\draw[draw=deq_violet, fill=deq_tint_violet, line width=0.78pt] (0.26, 1.12) rectangle (10.52, 4.94);
\node[anchor=west, font=\sffamily\bfseries\fontsize{{8.5}}{{9.5}}\selectfont, text=deq_violet]
  at (0.38, 4.68) {{20 mK Mixing Chamber: Modular QPU Plane (Passive)}};

% 4x4 Multi-core 2D mesh (left)
\fill[deq_tint_cerulean] (0.40, 2.86) rectangle (1.92, 4.20);
\draw[deq_cerulean, densely dashed, line width=0.75pt] (0.40, 2.86) rectangle (1.92, 4.20);

\foreach \r in {{0,1,2,3}} {{
  \foreach \c in {{0,1,2,3}} {{
    \pgfmathsetmacro{{\cx}}{{0.72 + 0.78*\c}}
    \pgfmathsetmacro{{\cy}}{{3.90 - 0.68*\r}}
    \coordinate (M-\c-\r) at (\cx, \cy);
  }}
}}
\foreach \r in {{0,1,2,3}} {{
  \foreach \c in {{0,1,2}} {{
    \pgfmathtruncatemacro{{\cn}}{{\c+1}}
    \draw[deq_rule, line width=0.82pt] (M-\c-\r) -- (M-\cn-\r);
  }}
}}
\foreach \r in {{0,1,2}} {{
  \foreach \c in {{0,1,2,3}} {{
    \pgfmathtruncatemacro{{\rn}}{{\r+1}}
    \draw[deq_rule, line width=0.82pt] (M-\c-\r) -- (M-\c-\rn);
  }}
}}
% Exact 8 tile-incident links in cerulean
\foreach \a/\b in {{M-0-0/M-1-0, M-0-1/M-1-1, M-0-0/M-0-1, M-1-0/M-1-1,
                    M-1-0/M-2-0, M-1-1/M-2-1, M-0-1/M-0-2, M-1-1/M-1-2}} {{
  \draw[deq_cerulean, line width=1.18pt] (\a) -- (\b);
}}
% Tier-0 inline BSM diamonds on representative edges
\foreach \a/\b in {{M-0-0/M-1-0, M-2-0/M-3-0, M-3-1/M-3-2, M-0-2/M-1-2}} {{
  \path (\a) -- (\b) node[midway, diamond, draw=deq_cobalt, fill=deq_tint_cobalt,
      line width=0.65pt, inner sep=0.95pt, minimum size=0.19cm] {{}};
}}
% 16 QPU cores (8.0 pt Q)
\foreach \r in {{0,1,2,3}} {{
  \foreach \c in {{0,1,2,3}} {{
    \ifnum\r<2
      \ifnum\c<2
        \node[draw=deq_cobalt, fill=deq_tint_cobalt, line width=0.72pt,
              minimum width=0.40cm, minimum height=0.38cm, inner sep=0pt,
              font=\sffamily\bfseries\fontsize{{8.0}}{{8.4}}\selectfont, text=deq_cobalt]
          at (M-\c-\r) {{Q}};
      \else
        \node[draw=deq_slate, fill=deq_white, line width=0.58pt,
              minimum width=0.40cm, minimum height=0.38cm, inner sep=0pt,
              font=\sffamily\fontsize{{8.0}}{{8.4}}\selectfont, text=deq_slate]
          at (M-\c-\r) {{Q}};
      \fi
    \else
      \node[draw=deq_slate, fill=deq_white, line width=0.58pt,
            minimum width=0.40cm, minimum height=0.38cm, inner sep=0pt,
            font=\sffamily\fontsize{{8.0}}{{8.4}}\selectfont, text=deq_slate]
        at (M-\c-\r) {{Q}};
    \fi
  }}
}}
\node[anchor=west, font=\sffamily\bfseries\fontsize{{8.0}}{{9.0}}\selectfont, text=deq_cerulean]
  at (0.38, 1.34) {{$2\!\times\!2$ tile: $\max |E_k|={bsm["max_ek"]}$}};

% Macro-to-Micro Core Zoom Callout
\draw[draw=deq_cobalt, fill=deq_white, line width=0.68pt] (3.52, 1.56) rectangle (5.74, 4.22);
\fill[deq_tint_cobalt] (3.53, 3.84) rectangle (5.73, 4.21);
\draw[deq_cobalt, line width=0.45pt] (3.52, 3.84) -- (5.74, 3.84);
\node[font=\sffamily\bfseries\fontsize{{8.0}}{{9.0}}\selectfont, text=deq_cobalt]
  at (4.63, 4.03) {{Core Anatomy}};
\draw[deq_cobalt, densely dashed, line width=0.55pt] (3.26, 3.90) -- (3.52, 4.03);

% Hollow data qubits (2x2 left) + solid comm qubits (2 right) + inline T0 diamond
\foreach \dr/\dc in {{0/0, 0/1, 1/0, 1/1}} {{
  \pgfmathsetmacro{{\qx}}{{3.84 + 0.44*\dc}}
  \pgfmathsetmacro{{\qy}}{{3.54 - 0.44*\dr}}
  \draw[deq_cobalt, fill=deq_white, line width=0.8pt] (\qx, \qy) circle (0.105cm);
}}
\draw[deq_rule, line width=0.65pt] (3.945, 3.54) -- (4.175, 3.54);
\draw[deq_rule, line width=0.65pt] (3.945, 3.10) -- (4.175, 3.10);
\draw[deq_rule, line width=0.65pt] (3.84, 3.435) -- (3.84, 3.205);
\draw[deq_rule, line width=0.65pt] (4.28, 3.435) -- (4.28, 3.205);

\foreach \cr in {{0,1}} {{
  \pgfmathsetmacro{{\cy}}{{3.54 - 0.44*\cr}}
  \draw[deq_cobalt, line width=0.65pt] (4.385, \cy) -- (4.76, \cy);
  \fill[deq_cobalt] (4.86, \cy) circle (0.105cm);
  \draw[deq_cerulean, line width=0.72pt] (4.965, \cy) -- (5.36, \cy);
}}
\node[diamond, draw=deq_cobalt, fill=deq_tint_cobalt, line width=0.65pt, inner sep=0.95pt, minimum size=0.21cm]
  at (5.44, 3.54) {{}};
\node[diamond, draw=deq_cobalt, fill=deq_tint_cobalt, line width=0.65pt, inner sep=0.95pt, minimum size=0.21cm]
  at (5.44, 3.10) {{}};

\node[anchor=north west, text width=2.04cm, font=\sffamily\fontsize{{8.0}}{{9.6}}\selectfont, text=deq_ink, align=left]
  at (3.60, 2.82) {{Hollow: data\\Filled: comm\\T0 ($0\,$dB)}};

% Right column of 20 mK stage: thermal bar + coherence anchors + explicit rejections
\fill[deq_white] (5.88, 4.14) rectangle ({5.88 + bar_20_w_max:.2f}, 4.38);
\draw[deq_slate, line width=0.48pt] (5.88, 4.14) rectangle ({5.88 + bar_20_w_max:.2f}, 4.38);
\fill[deq_violet] (5.88, 4.14) rectangle ({5.88 + bar_20_w:.3f}, 4.38);
\node[anchor=west, font=\sffamily\bfseries\fontsize{{8.0}}{{9.0}}\selectfont, text=deq_ink]
  at ({5.94 + bar_20_w_max:.2f}, 4.26) {{${ctrl["th16_20mk_uw"]:.1f}/{ctrl["cap_20mk_uw"]:.0f}\,\mu$W ({pct_20}\%)}};

\draw[draw=deq_rule, fill=deq_white, line width=0.58pt] (5.88, 2.68) rectangle (10.40, 3.98);
\node[anchor=west, text width=4.34cm, font=\sffamily\fontsize{{8.0}}{{9.8}}\selectfont, text=deq_ink, align=left]
  at (5.97, 3.33) {{%
    \textbf{{Host $T_2$ Reference Bounds:}}\\
    SC $0.5\text{{--}}1\,$ms \textbar\ Er:CaWO$_4$ $10\,$ms\\
    Bare Er:YSO $3.3\,\mu$s (tight $\rho^*$)}};

\draw[draw=deq_magenta, fill=deq_tint_magenta, line width=0.62pt] (5.88, 1.24) rectangle (10.40, 2.54);
\node[anchor=west, text width=4.34cm, font=\sffamily\fontsize{{8.0}}{{9.8}}\selectfont, text=deq_magenta, align=left]
  at (5.97, 1.89) {{%
    \textbf{{Rejected at 20 mK:}}\\
    RF $>{rf_rej_mult:,}\!\times$ \textbar\ Thermo $>37\mathrm{{k}}\!\times$\\
    Un-staged sw.: ${ctrl["th16_20mk_sw_mult"]:.2f}\!\times$ cap}};


% ============================================================================
% PANEL (b): Plane-Separated Classical Control Fabric
% ============================================================================
\draw[panelbox] (10.98, 0.84) rectangle (18.10, 15.20);
\fill[deq_tint_canvas] (10.99, 14.52) rectangle (18.09, 15.19);
\fill[deq_amber] (10.98, 14.52) rectangle (11.10, 15.20);
\draw[deq_rule, line width=0.60pt] (10.98, 14.52) -- (18.10, 14.52);
\node[anchor=west, font=\rmfamily\bfseries\fontsize{{9.5}}{{10.5}}\selectfont, text=deq_ink]
  at (11.18, 14.86) {{(b) Plane-Separated Classical Control}};

% Top Control-Plane Classifier
\node[draw=deq_ink, fill=deq_tint_canvas, line width=0.75pt,
      minimum width=6.74cm, minimum height=1.10cm, align=center,
      font=\sffamily\fontsize{{8.0}}{{10.0}}\selectfont, text=deq_ink]
  (CLS) at (14.54, 13.78) {{\textbf{{Control-Plane Traffic Classifier}}\\Manhattan $d = \|\mathbf{{x}}_s - \mathbf{{x}}_t\|_1$ \& frame class}};

% Branch arrows + clean pills
\draw[solflow, deq_cobalt] (12.82, 13.23) -- (12.82, 12.34);
\draw[solflow, deq_amber]  (16.26, 13.23) -- (16.26, 12.34);
\node[anchor=center, fill=deq_white, inner sep=1.8pt,
      font=\sffamily\bfseries\fontsize{{8.0}}{{9.0}}\selectfont, text=deq_cobalt]
  at (12.82, 12.80) {{$d=1$ or $d < d^*$}};
\node[anchor=center, fill=deq_white, inner sep=1.8pt,
      font=\sffamily\bfseries\fontsize{{8.0}}{{9.0}}\selectfont, text=deq_amber]
  at (16.26, 12.80) {{$d \ge d^*$ multi-hop}};

% Left Column: 1-Hop Wired XY Edge Plane
\draw[draw=deq_cobalt, fill=deq_white, line width=0.72pt] (11.16, 6.72) rectangle (14.48, 12.32);
\fill[deq_tint_cobalt] (11.17, 11.74) rectangle (14.47, 12.31);
\draw[deq_cobalt, line width=0.48pt] (11.16, 11.74) -- (14.48, 11.74);
\node[font=\sffamily\bfseries\fontsize{{8.0}}{{9.0}}\selectfont, text=deq_cobalt]
  at (12.82, 12.03) {{Wired XY Edge Plane}};

% Mini 3x3 XY mesh
\foreach \r in {{0,1,2}} {{
  \foreach \c in {{0,1,2}} {{
    \pgfmathsetmacro{{\wx}}{{11.94 + 0.88*\c}}
    \pgfmathsetmacro{{\wy}}{{11.14 - 0.78*\r}}
    \coordinate (W-\c-\r) at (\wx, \wy);
  }}
}}
\foreach \r in {{0,1,2}} {{
  \draw[deq_rule, line width=0.82pt] (W-0-\r) -- (W-2-\r);
}}
\foreach \c in {{0,1,2}} {{
  \draw[deq_rule, line width=0.82pt] (W-\c-0) -- (W-\c-2);
}}
\draw[->, deq_cobalt, line width=1.45pt, >=Stealth] (W-0-0) -- (W-1-0);
\node[above, font=\sffamily\bfseries\fontsize{{8.0}}{{8.8}}\selectfont, text=deq_cobalt]
  at ($(W-0-0)!0.5!(W-1-0)+(0,0.06)$) {{1-hop}};
\draw[->, deq_slate, line width=0.95pt, >=Stealth] (W-1-1) -- (W-2-1) -- (W-2-2);
\foreach \r in {{0,1,2}} {{
  \foreach \c in {{0,1,2}} {{
    \fill[deq_white] (W-\c-\r) circle (0.115cm);
    \draw[deq_cobalt, line width=0.68pt] (W-\c-\r) circle (0.115cm);
  }}
}}
\fill[deq_cobalt] (W-0-0) circle (0.06cm);
\fill[deq_cobalt] (W-1-0) circle (0.06cm);

\node[anchor=north, text width=3.14cm, font=\sffamily\fontsize{{8.0}}{{10.6}}\selectfont, text=deq_ink, align=center]
  at (12.82, 9.20) {{%
    \textbf{{Barrett-Kok Heralds}}\\
    Always 1-hop wire\\
    Zero radio MAC wait\\
    64 b: ${ctrl["hop_64_ns"]}\,$ns\\
    128 b: ${ctrl["hop_128_ns"]}\,$ns}};

% Right Column: C-Channel FDMA WiNoC Rings
\draw[draw=deq_amber, fill=deq_white, line width=0.72pt] (14.62, 6.72) rectangle (17.92, 12.32);
\fill[deq_tint_amber] (14.63, 11.74) rectangle (17.91, 12.31);
\draw[deq_amber, line width=0.48pt] (14.62, 11.74) -- (17.92, 11.74);
\node[font=\sffamily\bfseries\fontsize{{8.0}}{{9.0}}\selectfont, text=deq_amber]
  at (16.27, 12.03) {{$C$-Ch.\ FDMA WiNoC}};

% 3 stacked orthogonal FDMA frequency token rings
\foreach \k/\ry/\lbl in {{0/11.28/ch 0 ($f_0$), 1/10.52/ch 1 ($f_1$), 2/9.48/ch $C\!-\!1$}} {{
  \draw[deq_amber, line width=0.85pt] (15.42, \ry) ellipse (0.58cm and 0.20cm);
  \draw[->, deq_amber, line width=0.88pt, >=Stealth] (15.34, \ry+0.20) -- (15.52, \ry+0.20);
  \foreach \ang in {{20, 90, 160, 220, 310}} {{
    \fill[deq_amber] ({{15.42 + 0.58*cos(\ang)}}, {{\ry + 0.20*sin(\ang)}}) circle (0.042cm);
  }}
  \node[anchor=west, font=\sffamily\fontsize{{8.0}}{{8.8}}\selectfont, text=deq_slate]
    at (16.06, \ry) {{\lbl}};
}}
\node[font=\sffamily\fontsize{{8.5}}{{9.0}}\selectfont, text=deq_muted] at (15.42, 10.02) {{$\vdots$}};

\node[anchor=north, text width=3.14cm, font=\sffamily\fontsize{{8.0}}{{10.6}}\selectfont, text=deq_ink, align=center]
  at (16.27, 9.10) {{%
    \textbf{{Pauli FF \& Sync}}\\
    $M_{{\mathrm{{ch}}}}\!=\!\lceil N/C\rceil\!\le\!16$\\
    $\mathrm{{ch}}\!=\!i\bmod C$\\
    $60\,$GHz sub-gap\\
    \textbf{{\textcolor{{deq_viridian}}{{$\mathrm{{PER}}\!\le\!10^{{-2}}$ safe}}}}}};

% Convergence arrows
\draw[solflow, deq_cobalt] (12.82, 6.72) -- (12.82, 6.18);
\draw[solflow, deq_amber]  (16.27, 6.72) -- (16.27, 6.18);

% Analytical & Calibrated Crossover Table (8.0 pt crisp)
\draw[draw=deq_rule, fill=deq_tint_canvas, line width=0.65pt] (11.16, 3.32) rectangle (17.92, 6.16);
\node[anchor=west, font=\sffamily\bfseries\fontsize{{8.0}}{{9.0}}\selectfont, text=deq_ink]
  at (11.30, 5.88) {{Analytical \& Calibrated Scaling ($128\,$b Frame)}};
\draw[deq_rule, line width=0.5pt] (11.16, 5.60) -- (17.92, 5.60);
\node[anchor=north, font=\sffamily\fontsize{{8.0}}{{11.4}}\selectfont, text=deq_ink]
  at (14.54, 5.46) {{%
    \begin{{tabular}}{{@{{}}lccc@{{}}}}
      \textbf{{Mesh ($N$)}} & \textbf{{$C$}} & \textbf{{$M_{{\mathrm{{ch}}}}$}} & \textbf{{Cutoff $d^*$}} \\
      \hline
      $4\!\times\!4$ ($16$)    & $8$  & $2$  & ${ctrl["d_star_4_c8"]}$ (Analyt.) \\
      $8\!\times\!8$ ($64$)    & $8$  & $8$  & ${ctrl["d_star_8_c8_dev"]}$ (Calib.) \\
      $16\!\times\!16$ ($256$) & $16$ & $16$ & ${ctrl["d_star_16_c16"]}$ (Analyt.) \\
    \end{{tabular}}}};

\draw[solflow, deq_viridian] (14.54, 3.32) -- (14.54, 2.86);

% Bottom Sink: Pauli Feed-Forward & QEC Decoder
\draw[draw=deq_viridian, fill=deq_tint_viridian, line width=0.72pt] (11.16, 1.00) rectangle (17.92, 2.84);
\fill[deq_viridian] (11.16, 1.00) rectangle (11.27, 2.84);
\node[anchor=west, text width=6.42cm, font=\sffamily\fontsize{{8.0}}{{10.8}}\selectfont, text=deq_ink, align=left]
  at (11.38, 1.92) {{%
    \textbf{{Pauli $Z/X$ Corrections \& QEC Decoder}}\\
    $16\!\times\!16, C\!=\!16$ vs.\ Wired XY ($\eta_{{\mathrm{{guard}}}}\!\ge\!0.70$):\\
    \textbf{{\textcolor{{deq_viridian}}{{${ctrl["msg_delta_ns"]:.0f}\,$ns}}}} msg \;\textbar\; \textbf{{\textcolor{{deq_viridian}}{{${ctrl["gate_delta_us"]:.3f}\,\mu$s}}}} gate}};


% ============================================================================
% BOTTOM UNIFIED LEGEND STRIP (8.0 pt crisp print floor)
% ============================================================================
\draw[draw=deq_rule, fill=deq_tint_canvas, line width=0.65pt] (0.00, 0.00) rectangle (18.10, 0.66);

\draw[solflow, deq_ink] (0.16, 0.33) -- (0.68, 0.33);
\node[anchor=west, font=\sffamily\fontsize{{8.0}}{{9.0}}\selectfont, text=deq_ink]
  at (0.74, 0.33) {{\textbf{{Solid:}} Sim./Exact}};

\draw[dashflow, deq_slate] (3.86, 0.33) -- (4.38, 0.33);
\node[anchor=west, font=\sffamily\fontsize{{8.0}}{{9.0}}\selectfont, text=deq_slate]
  at (4.44, 0.33) {{\textbf{{Dashed:}} Analyt. Env.}};

\draw[deq_cobalt, fill=deq_white, line width=0.8pt] (8.40, 0.33) circle (0.09cm);
\node[anchor=west, font=\sffamily\fontsize{{8.0}}{{9.0}}\selectfont, text=deq_ink]
  at (8.56, 0.33) {{Data qubit}};

\fill[deq_cobalt] (10.58, 0.33) circle (0.09cm);
\node[anchor=west, font=\sffamily\fontsize{{8.0}}{{9.0}}\selectfont, text=deq_ink]
  at (10.74, 0.33) {{Comm qubit}};

\node[diamond, draw=deq_cobalt, fill=deq_tint_cobalt, line width=0.65pt, inner sep=0.95pt, minimum size=0.19cm]
  at (13.02, 0.33) {{}};
\node[anchor=west, font=\sffamily\fontsize{{8.0}}{{9.0}}\selectfont, text=deq_ink]
  at (13.18, 0.33) {{Tier-0 BSM}};

\fill[deq_viridian] (15.26, 0.22) rectangle (15.48, 0.44);
\node[anchor=west, font=\sffamily\fontsize{{8.0}}{{9.0}}\selectfont, text=deq_ink]
  at (15.54, 0.33) {{Pass}};

\fill[deq_magenta] (16.58, 0.22) rectangle (16.80, 0.44);
\node[anchor=west, font=\sffamily\fontsize{{8.0}}{{9.0}}\selectfont, text=deq_ink]
  at (16.86, 0.33) {{Reject}};

\end{{tikzpicture}}
\end{{document}}
"""


def emit_fig2_tex(m: dict[str, Any]) -> str:
    """Emit Swiss-grid two-column hero plate: Fig 2 (Adaptive Purification + Hook-Safe JPRT & Circuits)."""
    pur = m["purif"]
    comp = m["comp"]
    colors = _color_preamble()
    math_sizes = _math_size_preamble()

    r1_err_tex = _fmt_sci_tex(pur["r1_dm_err"])
    choi_k1_tex = _fmt_sci_tex(comp["choi_k1_err"])
    choi_k2_tex = _fmt_sci_tex(comp["choi_k2_err"])

    return rf"""\RequirePackage{{fix-cm}}
\documentclass[10pt,border=2pt]{{standalone}}
\usepackage[T1]{{fontenc}}
\usepackage{{tgtermes}}
\usepackage{{tgheros}}
\usepackage{{amsmath,amssymb}}
\usepackage{{xcolor}}
\usepackage{{tikz}}
\usetikzlibrary{{arrows.meta,calc,positioning,backgrounds,shapes.geometric,quantikz}}

{colors}

{math_sizes}

% Pre-render quantikz circuits in lrbox (preserves & catcode, strictly >= 7.5 pt ALL glyphs!)
\newsavebox{{\bbpsswbox}}
\newsavebox{{\catburstbox}}
% Cohesive raised Z^{{m_B}} macro keeping m and B at >= 7.5 pt (>= 7.47 bp) without baseline drop
\newcommand{{\ZmB}}{{Z^{{\raisebox{{1.5pt}}{{$\scriptstyle m\mkern-0.5mu\raisebox{{-1.1pt}}{{$\scriptscriptstyle B$}}$}}}}}}

\begin{{document}}

\begin{{lrbox}}{{\bbpsswbox}}%
\sffamily\fontsize{{8.0}}{{9.4}}\selectfont
\begin{{quantikz}}[row sep={{0.54cm,between origins}}, column sep=0.14cm, thin lines]
  \lstick{{$A_0$}} & \gate[style={{fill=deq_tint_cerulean, draw=deq_cerulean, densely dashed}}]{{H}} & \ctrl{{1}} & \gate[wires=2, style={{fill=deq_tint_magenta, draw=deq_magenta, inner xsep=1.6pt}}]{{\mathcal{{E}}_{{\mathrm{{dep}}}}}} & \gate[style={{fill=deq_tint_cerulean, draw=deq_cerulean, densely dashed}}]{{H}} & \qw \rstick{{Keep}} \\
  \lstick{{$A_1$}} & \gate[style={{fill=deq_tint_cerulean, draw=deq_cerulean, densely dashed}}]{{H}} & \targ{{}}  & \qw & \meter[fill=deq_tint_amber, draw=deq_amber]{{}} & \cw \rstick{{$m_A$}} \\
  \lstick{{$B_0$}} & \gate[style={{fill=deq_tint_cerulean, draw=deq_cerulean, densely dashed}}]{{H}} & \ctrl{{1}} & \gate[wires=2, style={{fill=deq_tint_magenta, draw=deq_magenta, inner xsep=1.6pt}}]{{\mathcal{{E}}_{{\mathrm{{dep}}}}}} & \gate[style={{fill=deq_tint_cerulean, draw=deq_cerulean, densely dashed}}]{{H}} & \qw \rstick{{Keep}} \\
  \lstick{{$B_1$}} & \gate[style={{fill=deq_tint_cerulean, draw=deq_cerulean, densely dashed}}]{{H}} & \targ{{}}  & \qw & \meter[fill=deq_tint_amber, draw=deq_amber]{{}} & \cw \rstick{{$m_B$}}
\end{{quantikz}}%
\end{{lrbox}}%
\begin{{lrbox}}{{\catburstbox}}%
\sffamily\fontsize{{8.0}}{{9.4}}\selectfont
\begin{{quantikz}}[row sep={{0.52cm,between origins}}, column sep=0.11cm, thin lines]
  \lstick{{$q_c$}}         & \qw & \qw       & \ctrl{{1}} & \qw & \qw & \qw & \qw & \qw & \qw & \gate[style={{fill=deq_tint_viridian, draw=deq_viridian}}]{{Z}} & \qw \\
  \lstick{{$c_A\ket{{0}}$}} & \gate[style={{fill=deq_tint_cobalt, draw=deq_cobalt}}]{{H}} & \ctrl{{1}} & \targ{{}} & \meter[fill=deq_tint_amber, draw=deq_amber]{{}} & \cwbend{{1}} \\
  \lstick{{$c_B\ket{{0}}$}} & \qw & \targ{{}} & \qw & \qw & \gate[style={{fill=deq_tint_cerulean, draw=deq_cerulean}}]{{X}} & \ctrl{{1}} & \ctrl{{2}} & \gate[style={{fill=deq_tint_cobalt, draw=deq_cobalt}}]{{H}} & \meter[fill=deq_tint_amber, draw=deq_amber]{{}} & \cwbend{{-2}} \\
  \lstick{{$q_{{t1}}$}}     & \qw & \qw       & \qw & \qw & \qw & \targ{{}} & \qw & \qw & \qw & \qw & \qw \\
  \lstick{{$q_{{t2}}$}}     & \qw & \qw       & \qw & \qw & \qw & \qw & \targ{{}} & \qw & \qw & \qw & \qw
\end{{quantikz}}%
\end{{lrbox}}%
\begin{{tikzpicture}}[
  x=1cm, y=1cm,
  font=\sffamily\fontsize{{8.0}}{{9.4}}\selectfont,
  >=Stealth,
  panelbox/.style={{draw=deq_slate, line width=0.80pt, fill=deq_white}},
  solflow/.style={{->, line width=0.95pt, >=Stealth}},
  dashflow/.style={{->, line width=0.85pt, densely dashed, >=Stealth}},
]

% ============================================================================
% MASTER CANVAS (18.10 cm x 16.70 cm -> ~517 pt x 478 pt, exact 1:1 two-col)
% Hard >= 7.0 bp PDF glyph floor across ALL text, circuits & math scripts.
% ============================================================================
\path[fill=deq_white] (0,0) rectangle (18.10, 16.70);

% ============================================================================
% PANEL (a): Observable-State Adaptive Purification & Phase-Aligned DEJMPS
% ============================================================================
\draw[panelbox] (0.00, 9.16) rectangle (18.10, 16.70);
\fill[deq_tint_canvas] (0.01, 16.02) rectangle (18.09, 16.69);
\fill[deq_cerulean] (0.00, 16.02) rectangle (0.12, 16.70);
\draw[deq_rule, line width=0.60pt] (0.00, 16.02) -- (18.10, 16.02);
\node[anchor=west, font=\rmfamily\bfseries\fontsize{{9.5}}{{10.5}}\selectfont, text=deq_ink]
  at (0.20, 16.36) {{(a) Observable-State Adaptive Purification \& Phase-Aligned Circuit}};
\node[anchor=east, font=\sffamily\bfseries\fontsize{{8.0}}{{9.0}}\selectfont, text=deq_cerulean]
  at (17.92, 16.36) {{4-Qubit DM \& Event Sim.}};

% --- Left half (x=0.18..9.18): Top Observable-State Bar + Two Generous Stage Cards ---
\draw[draw=deq_cobalt, fill=deq_tint_cobalt, line width=0.70pt] (0.18, 14.92) rectangle (9.18, 15.84);
\fill[deq_cobalt] (0.18, 14.92) rectangle (0.28, 15.84);
\node[anchor=west, text width=8.72cm, font=\sffamily\fontsize{{8.0}}{{10.0}}\selectfont, text=deq_ink, align=left]
  at (0.38, 15.38) {{%
    \textbf{{\textcolor{{deq_cobalt}}{{Observable State (Zero Oracle):}}}}\;
    $\rho_{{\mathrm{{eff}}}}(e) = (\tau_{{\mathrm{{raw}}}}/\hat{{T}}_2)(1+q_e)$\\
    Inputs: $(V_{{\mathrm{{HOM}}}},\,p_{{\mathrm{{dark}}}})$ $Z$-biased state, slack $t_{{\mathrm{{rem}}}}$, $F_{{\min}}$, $e_{{\mathrm{{loc}}}}$}};

% Arrow from Observable State -> Stage 1
\draw[solflow, deq_ink] (2.14, 14.92) -- (2.14, 14.60);

% Stage 1: Early Admission Filter (width = 3.92 cm)
\draw[draw=deq_amber, fill=deq_tint_amber, line width=0.72pt] (0.18, 11.82) rectangle (4.10, 14.60);
\fill[deq_amber] (0.18, 14.22) rectangle (4.10, 14.60);
\node[font=\sffamily\bfseries\fontsize{{8.0}}{{9.0}}\selectfont, text=deq_white]
  at (2.14, 14.41) {{Stage 1: Admission Filter}};
\node[anchor=center, text width=3.74cm, font=\sffamily\fontsize{{8.0}}{{10.2}}\selectfont, text=deq_ink, align=center]
  at (2.14, 13.02) {{%
    Geodesic meetings $m$:\\
    $\max_m \hat{{F}}_{{\mathrm{{best}}}} < F_{{\min}}\!-\!\delta_{{\mathrm{{tol}}}}$\\
    \textbf{{OR}}\; $\min_m \hat{{T}}_0 > \gamma\,t_{{\mathrm{{rem}}}}$\\
    \textcolor{{deq_slate}}{{$\delta_{{\mathrm{{tol}}}}={pur["shed_tol"]:.2f},\;\gamma={pur["dl_gamma"]:.2f}$}}}};

% Arrow: Stage 1 -> Stage 2 (generous 0.72 cm gap!)
\draw[solflow, deq_viridian] (4.10, 13.20) -- (4.82, 13.20);
\node[above, font=\sffamily\bfseries\fontsize{{8.0}}{{9.0}}\selectfont, text=deq_viridian]
  at (4.46, 13.26) {{Pass}};

% Stage 2: Coherence & Basis Gate (width = 4.36 cm)
\draw[draw=deq_cerulean, fill=deq_tint_cerulean, line width=0.72pt] (4.82, 11.82) rectangle (9.18, 14.60);
\fill[deq_cerulean] (4.82, 14.22) rectangle (9.18, 14.60);
\node[font=\sffamily\bfseries\fontsize{{8.0}}{{9.0}}\selectfont, text=deq_white]
  at (7.00, 14.41) {{Stage 2: Coherence \& Basis}};
\node[anchor=west, text width=4.16cm, font=\sffamily\fontsize{{8.0}}{{10.6}}\selectfont, text=deq_ink, align=left]
  at (4.94, 13.02) {{%
    1.\ $\rho_{{\mathrm{{eff}}}}\!<\!\rho^*(F_0;\,V_{{\mathrm{{HOM}}}},p_d)$\\
    2.\ $\hat{{F}}_0\!<\!F_{{\min}}\!+\!\delta_F$ \& $\hat{{F}}_1\!>\!\hat{{F}}_0$\\
    3.\ $t_{{\mathrm{{rem}}}}\!\ge\!\kappa\,\hat{{T}}_1$ ($\kappa={pur["kappa"]:.1f}$)\\
    \textbf{{\textcolor{{deq_cobalt}}{{DEJMPS: ${pur["r1_window_mult"]:.1f}\!\times$ wider $\rho^*$}}}}}};

% Downward Outcome 1: Early Shedding
\draw[solflow, deq_magenta] (2.14, 11.82) -- (2.14, 11.14);
\node[anchor=west, font=\sffamily\bfseries\fontsize{{8.0}}{{9.0}}\selectfont, text=deq_magenta]
  at (2.24, 11.48) {{Infeasible (Shed)}};

\draw[draw=deq_magenta, fill=deq_tint_magenta, line width=0.72pt] (0.18, 9.34) rectangle (4.10, 11.12);
\fill[deq_magenta] (0.18, 9.34) rectangle (0.28, 11.12);
\node[anchor=west, text width=3.68cm, font=\sffamily\fontsize{{8.0}}{{10.2}}\selectfont, text=deq_ink, align=left]
  at (0.36, 10.23) {{%
    \textbf{{\textcolor{{deq_magenta}}{{Early Shed (0 EPRs)}}}}\\
    Kept in \textbf{{all-offered}} denom.\\
    Saves ${pur["c95_att_rom_pct"]:.0f}\%\text{{--}}{pur["border_att_rom_pct"]:.0f}\%$ att.}};

% Downward Outcome 2: Direct Raw EPR Bypass
\draw[solflow, deq_cobalt] (7.00, 11.82) -- (7.00, 11.14);
\node[anchor=west, font=\sffamily\bfseries\fontsize{{8.0}}{{9.0}}\selectfont, text=deq_cobalt]
  at (7.10, 11.48) {{Bypass ($\rho_{{\mathrm{{eff}}}}\!\ge\!\rho^*$)}};

\draw[draw=deq_cobalt, fill=deq_tint_cobalt, line width=0.72pt] (4.82, 9.34) rectangle (9.18, 11.12);
\fill[deq_cobalt] (4.82, 9.34) rectangle (4.92, 11.12);
\node[anchor=west, text width=4.10cm, font=\sffamily\fontsize{{8.0}}{{10.2}}\selectfont, text=deq_ink, align=left]
  at (5.00, 10.23) {{%
    \textbf{{\textcolor{{deq_cobalt}}{{Direct Raw EPR Path}}}}\\
    Slow/low-$F_0$: ${pur["slow_before_pct"]:.1f}\%\!\to\!{pur["slow_after_pct"]:.0f}\%$\\
    $F_0\!=\!0.98$: \textbf{{-{pur["highf_att_rom_pct"]:.1f}\%}} att.}};

% Arrow: Stage 2 -> Right Distillation Circuit (generous 0.78 cm gap!)
\draw[solflow, deq_cerulean, line width=1.10pt] (9.18, 13.20) -- (9.96, 13.20);
\node[above, font=\sffamily\bfseries\fontsize{{8.0}}{{9.0}}\selectfont, text=deq_cerulean]
  at (9.57, 13.26) {{Purify}};

% --- Right half (x=9.96..17.92): Exact quantikz Phase-Aligned DEJMPS / BBPSSW Circuit ---
\draw[draw=deq_violet, fill=deq_white, line width=0.75pt] (9.96, 9.34) rectangle (17.92, 15.84);
\fill[deq_tint_violet] (9.97, 15.42) rectangle (17.91, 15.83);
\draw[deq_violet, line width=0.50pt] (9.96, 15.42) -- (17.92, 15.42);
\node[anchor=west, font=\sffamily\bfseries\fontsize{{8.0}}{{9.0}}\selectfont, text=deq_violet]
  at (10.08, 15.63) {{Noisy Bilateral-CNOT: DEJMPS (dashed $H$) vs.\ BBPSSW}};

% Soft Core A / Core B zone tints
\fill[deq_tint_cobalt, opacity=0.45]   (10.08, 13.26) rectangle (17.80, 15.30);
\fill[deq_tint_cerulean, opacity=0.45] (10.08, 11.14) rectangle (17.80, 13.18);
\node[anchor=north east, font=\sffamily\bfseries\fontsize{{8.0}}{{8.8}}\selectfont, text=deq_cobalt]
  at (17.74, 15.26) {{Core A}};
\node[anchor=south east, font=\sffamily\bfseries\fontsize{{8.0}}{{8.8}}\selectfont, text=deq_cerulean]
  at (17.74, 11.18) {{Core B}};

% Place quantikz circuit
\node[inner sep=0pt, anchor=west] (QBBP) at (10.22, 13.22) {{\usebox{{\bbpsswbox}}}};

% Coincidence Parity Box on the right (arrows anchored tightly right after m_A / m_B!)
\draw[draw=deq_amber, fill=deq_tint_amber, line width=0.65pt] (15.66, 12.32) rectangle (17.52, 14.12);
\node[font=\sffamily\fontsize{{8.0}}{{10.0}}\selectfont, text=deq_ink, align=center]
  at (16.59, 13.22) {{\textbf{{Parity}}\\$m_A\!=\!m_B$?\\Accept\\$\to F_{{\mathrm{{pur}}}}$}};
\draw[deq_amber, line width=0.75pt, ->] (14.72, 13.48) -- (15.64, 13.42);
\draw[deq_amber, line width=0.75pt, ->] (14.72, 12.40) -- (15.64, 12.96);

% Exact 4-qubit DM & Z-biased DEJMPS outcome strip (3 crisp single lines!)
\draw[draw=deq_viridian, fill=deq_tint_viridian, line width=0.60pt] (10.08, 9.46) rectangle (17.80, 11.02);
\node[anchor=west, text width=7.54cm, font=\sffamily\fontsize{{8.0}}{{10.8}}\selectfont, text=deq_ink, align=left]
  at (10.18, 10.24) {{%
    \textbf{{\textcolor{{deq_viridian}}{{4Q DM Err:}}}} $\le {r1_err_tex}$ \textbar\ $\lambda^2\!=\!(1\!-\!(16/15)e_{{\mathrm{{loc}}}})^2$\\
    \textbf{{\textcolor{{deq_cobalt}}{{$V\!=\!0.95, p_d\!=\!10^{{-4}}$:}}}} \textbf{{${pur["r1_qual_dejmps_pct"]:.1f}\%$}} DEJMPS vs.\ ${pur["r1_qual_twirled_pct"]:.1f}\%$ twirl\\
    \textbf{{\textcolor{{deq_cerulean}}{{Cong.\ $F_0\!=\!0.95$:}}}} \textbf{{\textcolor{{deq_viridian}}{{+${pur["c95_q_gain_pp"]:.1f}\,$pp}}}} raw \textbar\ \textbf{{\textcolor{{deq_viridian}}{{+${pur["c95_q_vs_pur_pp"]:.1f}\,$pp}}}} uncond.}};


% ============================================================================
% PANEL (b): Forced-Cut JPRT, CSS Hook-Safe Seam Gate & Cat-Entangler Burst
% ============================================================================
\draw[panelbox] (0.00, 0.84) rectangle (18.10, 8.90);
\fill[deq_tint_canvas] (0.01, 8.22) rectangle (18.09, 8.89);
\fill[deq_cobalt] (0.00, 8.22) rectangle (0.12, 8.90);
\draw[deq_rule, line width=0.60pt] (0.00, 8.22) -- (18.10, 8.22);
\node[anchor=west, font=\rmfamily\bfseries\fontsize{{9.5}}{{10.5}}\selectfont, text=deq_ink]
  at (0.20, 8.56) {{(b) Forced-Cut JPRT, CSS Hook-Safe Seam Gate \& Cat-Entangler Burst}};
\node[anchor=east, font=\sffamily\bfseries\fontsize{{8.0}}{{9.0}}\selectfont, text=deq_cobalt]
  at (17.92, 8.56) {{Exact Choi \& MWPM QEC}};

% --- Sub-block 1 (x=0.18..4.30): Burst-Aware Hypergraph Partition & DAG Window ---
\draw[draw=deq_cobalt, fill=deq_white, line width=0.72pt] (0.18, 2.24) rectangle (4.30, 8.04);
\fill[deq_tint_cobalt] (0.19, 7.64) rectangle (4.29, 8.03);
\draw[deq_cobalt, line width=0.48pt] (0.18, 7.64) -- (4.30, 7.64);
\node[font=\sffamily\bfseries\fontsize{{8.0}}{{9.0}}\selectfont, text=deq_cobalt]
  at (2.24, 7.84) {{Burst Hypergraph ($W\!=\!{comp["w_dag"]}$)}};

% Mini DAG strip at top (8.0 pt, generous spacing)
\node[draw=deq_slate, fill=deq_tint_canvas, line width=0.5pt, inner sep=1.6pt,
      font=\sffamily\fontsize{{8.0}}{{8.8}}\selectfont] (D1) at (1.05, 7.16) {{$\mathrm{{CX}}(q_c,t_1)$}};
\node[draw=deq_slate, fill=deq_tint_canvas, line width=0.5pt, inner sep=1.6pt,
      font=\sffamily\fontsize{{8.0}}{{8.8}}\selectfont] (D2) at (2.80, 7.16) {{$\mathrm{{CX}}(q_c,t_2)$}};
\node[draw=deq_slate, fill=deq_tint_canvas, line width=0.5pt, inner sep=1.6pt,
      font=\sffamily\fontsize{{8.0}}{{8.8}}\selectfont] (D3) at (3.94, 7.16) {{$\cdots$}};
\draw[->, deq_slate, line width=0.55pt] (D1.east) -- (D2.west);
\draw[->, deq_slate, line width=0.55pt] (D2.east) -- (D3.west);

% Two physical cores separated by forced-cut divider
\draw[draw=deq_cobalt, fill=deq_tint_cobalt, line width=0.65pt] (0.28, 2.92) rectangle (2.00, 6.14);
\node[font=\sffamily\bfseries\fontsize{{8.0}}{{8.8}}\selectfont, text=deq_cobalt] at (1.14, 5.88) {{Core A ($4/{comp["q_core_2x2"]}$)}};
\foreach \i/\ql/\st in {{0/$q_c$/1, 1/$q_1$/1, 2/$q_2$/1, 3/$q_3$/1, 4/$\cdot$/0, 5/$\cdot$/0}} {{
  \pgfmathtruncatemacro{{\col}}{{mod(\i,2)}}
  \pgfmathtruncatemacro{{\row}}{{\i/2}}
  \pgfmathsetmacro{{\qx}}{{0.73 + 0.82*\col}}
  \pgfmathsetmacro{{\qy}}{{5.26 - 0.84*\row}}
  \ifnum\st=1
    \node[draw=deq_cobalt, fill=deq_white, line width=0.58pt, minimum width=0.68cm, minimum height=0.48cm,
          font=\sffamily\fontsize{{8.0}}{{8.6}}\selectfont, text=deq_ink] (CA\i) at (\qx, \qy) {{\ql}};
  \else
    \node[draw=deq_rule, densely dashed, fill=deq_white, line width=0.48pt, minimum width=0.68cm, minimum height=0.48cm,
          font=\sffamily\fontsize{{8.0}}{{8.6}}\selectfont, text=deq_muted] (CA\i) at (\qx, \qy) {{\ql}};
  \fi
}}

\draw[draw=deq_cerulean, fill=deq_tint_cerulean, line width=0.65pt] (2.48, 2.92) rectangle (4.20, 6.14);
\node[font=\sffamily\bfseries\fontsize{{8.0}}{{8.8}}\selectfont, text=deq_cerulean] at (3.34, 5.88) {{Core B ($5/{comp["q_core_2x2"]}$)}};
\foreach \i/\ql/\st in {{0/$q_{{t1}}$/1, 1/$q_{{t2}}$/1, 2/$q_6$/1, 3/$q_7$/1, 4/$q_8$/1, 5/$\cdot$/0}} {{
  \pgfmathtruncatemacro{{\col}}{{mod(\i,2)}}
  \pgfmathtruncatemacro{{\row}}{{\i/2}}
  \pgfmathsetmacro{{\qx}}{{2.93 + 0.82*\col}}
  \pgfmathsetmacro{{\qy}}{{5.26 - 0.84*\row}}
  \ifnum\st=1
    \node[draw=deq_cerulean, fill=deq_white, line width=0.58pt, minimum width=0.68cm, minimum height=0.48cm,
          font=\sffamily\fontsize{{8.0}}{{8.6}}\selectfont, text=deq_ink] (CB\i) at (\qx, \qy) {{\ql}};
  \else
    \node[draw=deq_rule, densely dashed, fill=deq_white, line width=0.48pt, minimum width=0.68cm, minimum height=0.48cm,
          font=\sffamily\fontsize{{8.0}}{{8.6}}\selectfont, text=deq_muted] (CB\i) at (\qx, \qy) {{\ql}};
  \fi
}}

% Forced-cut divider
\draw[deq_magenta, densely dashed, line width=0.92pt] (2.24, 2.86) -- (2.24, 6.32);
\node[fill=deq_tint_magenta, draw=deq_magenta, line width=0.50pt, inner sep=1.8pt,
      font=\sffamily\bfseries\fontsize{{8.0}}{{8.8}}\selectfont, text=deq_magenta]
  at (2.24, 6.46) {{Forced Cut}};

\node[anchor=center, font=\sffamily\fontsize{{8.0}}{{8.8}}\selectfont, text=deq_ink]
  at (2.24, 2.56) {{$|V_c|\!\le\!Q_{{\mathrm{{core}}}}\!\in\!\{{{comp["q_core_tight"]},{comp["q_core_d5"]},{comp["q_core_2x2"]}\}}$, 0 illegal}};

% --- Sub-block 2 (x=4.50..9.48): Workload-Aware Routing & CSS Hook-Safe Gate ---
\draw[solflow, deq_ink] (4.30, 5.24) -- (4.50, 5.24);

\draw[draw=deq_slate, fill=deq_tint_canvas, line width=0.72pt] (4.50, 2.24) rectangle (9.48, 8.04);
\fill[deq_slate] (4.50, 7.64) rectangle (9.48, 8.04);
\node[font=\sffamily\bfseries\fontsize{{8.0}}{{9.0}}\selectfont, text=deq_white]
  at (6.99, 7.84) {{JPRT Flow ($m_{{\mathrm{{loc}}}}={comp["m_loc"]},\,B_{{\max}}={comp["b_max"]}$)}};

% Cost evaluation box (exact _choose_jprt_action full lookahead window W_DAG)
\draw[draw=deq_ink, fill=deq_white, line width=0.62pt] (4.62, 6.62) rectangle (9.36, 7.52);
\node[text width=4.60cm, font=\sffamily\fontsize{{8.0}}{{10.4}}\selectfont, text=deq_ink, align=center]
  at (6.99, 7.07) {{%
    \textbf{{Window $W_{{\mathrm{{DAG}}}}$ Cost}} (w/ victims)\\
    $\Delta\mathrm{{EPR}}(W_{{\mathrm{{DAG}}}})\!=\!E_{{\mathrm{{stay}}}}\!-\!E_{{\mathrm{{move}}}}$}};

% Branch 1: Lookahead W_DAG Migration (exact _choose_jprt_action guard, no |x|=1!)
\draw[solflow, deq_amber, line width=0.90pt] (6.99, 6.62) -- (6.99, 6.32);
\draw[draw=deq_amber, fill=deq_tint_amber, line width=0.68pt] (4.62, 5.36) rectangle (9.36, 6.30);
\node[anchor=west, text width=4.58cm, font=\sffamily\fontsize{{8.0}}{{10.4}}\selectfont, text=deq_ink, align=left]
  at (4.70, 5.83) {{%
    \textbf{{\textcolor{{deq_amber}}{{Lookahead $W_{{\mathrm{{DAG}}}}$ Migration}}}}\\
    $\Delta\mathrm{{EPR}}\!\ge\!\{{1,2\}}$, $\Delta\mathrm{{loc}}\!\ge\!{comp["m_loc"]}$ ($2h$ swap)}};

% Branch 2: Cat-Entangler Telegate Burst (else -> 0 moves, connects right to quantikz!)
\draw[solflow, deq_cerulean, line width=0.95pt] (6.99, 5.36) -- (6.99, 5.06);
\draw[draw=deq_cerulean, fill=deq_tint_cerulean, line width=0.68pt] (4.62, 4.10) rectangle (9.36, 5.04);
\node[anchor=west, text width=4.58cm, font=\sffamily\fontsize{{8.0}}{{10.4}}\selectfont, text=deq_ink, align=left]
  at (4.70, 4.57) {{%
    \textbf{{\textcolor{{deq_cerulean}}{{Cat-Entangler Burst}}}} (0 moves)\\
    1 EPR covers $\le\!{comp["b_max"]}$ commuting CX}};

% Branch 3: CSS-Symmetric Hook-Safe Seam Gate (3 crisp single lines, generous height!)
\draw[solflow, deq_viridian, line width=0.90pt] (6.99, 4.10) -- (6.99, 3.80);
\draw[draw=deq_viridian, fill=deq_tint_viridian, line width=0.72pt] (4.62, 2.36) rectangle (9.36, 3.78);
\node[anchor=west, text width=4.58cm, font=\sffamily\fontsize{{8.0}}{{10.6}}\selectfont, text=deq_ink, align=left]
  at (4.70, 3.07) {{%
    \textbf{{\textcolor{{deq_viridian}}{{CSS Hook-Safe Seam Gate}}}}\\
    $X$-stab $dy\!=\!0$ \textbar\ $Z$-stab $dx\!=\!0$\\
    $d_{{\mathrm{{eff}}}}\!=\!3,5,7$ \textbar\ \textbf{{${comp["r3_ler_ratio_min"]:.1f}\text{{--}}{comp["r3_ler_ratio_max"]:.0f}\!\times$}} lower LER}};

% Left bottom confirmatory replay strip
\draw[draw=deq_cobalt, fill=deq_tint_cobalt, line width=0.65pt] (0.18, 1.00) rectangle (9.48, 2.06);
\fill[deq_cobalt] (0.18, 1.00) rectangle (0.28, 2.06);
\node[anchor=west, text width=9.04cm, font=\sffamily\fontsize{{8.0}}{{10.4}}\selectfont, text=deq_ink, align=left]
  at (0.38, 1.53) {{%
    \textbf{{Confirmatory Replay:}} 0 cap.\ viol.\ \textbar\ 0 leaks \textbar\ 0 illegal CX\\
    QFT-16: \textbf{{{comp["qft16_jprt_epr"]} vs.\ {comp["qft16_tg_epr"]} (-{comp["qft16_rom_pct"]:.0f}\%)}} \textbar\ QEC $2\!\times\!2$ $Z$: \textbf{{{comp["r3_th_hook_safe"]:.1f}\%}} th.\ (-${comp["r3_epr_sav_min"]:.0f}\text{{--}}{comp["r3_epr_sav_max"]:.0f}\%$ EPR)}};

% Arrow from Telegate Burst branch -> quantikz Cat-Entangler circuit
\draw[solflow, deq_cerulean, line width=1.10pt] (9.48, 4.57) -- (9.74, 4.57);

% --- Right half (x=9.74..17.92): Exact quantikz Cat-Entangler Burst Circuit ---
\draw[draw=deq_violet, fill=deq_white, line width=0.75pt] (9.74, 1.00) rectangle (17.92, 8.04);
\fill[deq_tint_violet] (9.75, 7.64) rectangle (17.91, 8.03);
\draw[deq_violet, line width=0.50pt] (9.74, 7.64) -- (17.92, 7.64);
\node[anchor=west, font=\sffamily\bfseries\fontsize{{8.0}}{{9.0}}\selectfont, text=deq_violet]
  at (9.86, 7.84) {{Cat-Entangler Telegate Burst ($k=2$ Targets, 1 Shared EPR)}};

% Soft Core A / Core B zone tints + exact k=2 fan-out CNOT highlight (zero X/H overlap!)
\fill[deq_tint_cobalt, opacity=0.45]   (9.86, 5.16) rectangle (17.80, 7.50);
\fill[deq_tint_cerulean, opacity=0.45] (9.86, 2.86) rectangle (17.80, 5.08);
\draw[draw=deq_cerulean, fill=deq_tint_cerulean, fill opacity=0.75, densely dashed, line width=0.55pt]
  (14.26, 3.24) rectangle (15.14, 5.04);
\node[anchor=north east, font=\sffamily\bfseries\fontsize{{8.0}}{{8.8}}\selectfont, text=deq_cobalt]
  at (17.74, 7.46) {{Core A}};
\node[anchor=south east, font=\sffamily\bfseries\fontsize{{8.0}}{{8.8}}\selectfont, text=deq_cerulean]
  at (17.74, 2.90) {{Core B}};

% Place pre-rendered quantikz circuit
\node[inner sep=0pt, anchor=center] (QCAT) at (13.84, 4.86) {{\usebox{{\catburstbox}}}};

% Clean non-overlapping phase badges
\node[anchor=north west, font=\sffamily\bfseries\fontsize{{8.0}}{{8.8}}\selectfont, text=deq_cobalt,
      fill=deq_white, inner sep=1.8pt, draw=deq_cobalt, line width=0.45pt]
  at (9.96, 7.42) {{1 EPR $\ket{{\Phi^+}}$}};
\node[anchor=north east, font=\sffamily\bfseries\fontsize{{8.0}}{{8.8}}\selectfont, text=deq_viridian,
      fill=deq_white, inner sep=1.8pt, draw=deq_viridian, line width=0.45pt]
  at (16.34, 7.42) {{Feed-forward $\ZmB$}};
\node[anchor=center, font=\sffamily\bfseries\fontsize{{8.0}}{{8.8}}\selectfont, text=deq_cerulean,
      fill=deq_white, inner sep=1.8pt, draw=deq_cerulean, line width=0.45pt]
  at (14.70, 2.74) {{$k=2$ Burst Fan-Out}};

% Exact Choi Verification footer (2 crisp single lines!)
\draw[draw=deq_viridian, fill=deq_tint_viridian, line width=0.60pt] (9.86, 1.12) rectangle (17.80, 2.24);
\node[anchor=west, text width=7.76cm, font=\sffamily\fontsize{{8.0}}{{11.2}}\selectfont, text=deq_ink, align=left]
  at (9.96, 1.68) {{%
    \textbf{{\textcolor{{deq_viridian}}{{Choi ($\le\!10^{{-12}}$):}}}}
    $k\!=\!1$: ${choi_k1_tex}$ \textbar\ $k\!=\!2$: ${choi_k2_tex}$\\
    Omitted $\ZmB$: fidelity drops to $F = {comp["choi_k2_mut_fid"]:.2f}$ (detected)}};


% ============================================================================
% BOTTOM UNIFIED LEGEND STRIP (8.0 pt print floor)
% ============================================================================
\draw[draw=deq_rule, fill=deq_tint_canvas, line width=0.65pt] (0.00, 0.00) rectangle (18.10, 0.66);

\draw[solflow, deq_ink] (0.16, 0.33) -- (0.68, 0.33);
\node[anchor=west, font=\sffamily\fontsize{{8.0}}{{9.0}}\selectfont, text=deq_ink]
  at (0.74, 0.33) {{\textbf{{Solid:}} Protocol Flow}};

\draw[deq_magenta, densely dashed, line width=0.92pt] (4.30, 0.33) -- (4.82, 0.33);
\node[anchor=west, font=\sffamily\fontsize{{8.0}}{{9.0}}\selectfont, text=deq_magenta]
  at (4.88, 0.33) {{\textbf{{Dashed:}} Forced Cut}};

\fill[deq_cerulean] (8.16, 0.22) rectangle (8.38, 0.44);
\node[anchor=west, font=\sffamily\fontsize{{8.0}}{{9.0}}\selectfont, text=deq_ink]
  at (8.44, 0.33) {{Purify / Burst}};

\fill[deq_amber] (10.94, 0.22) rectangle (11.16, 0.44);
\node[anchor=west, font=\sffamily\fontsize{{8.0}}{{9.0}}\selectfont, text=deq_ink]
  at (11.22, 0.33) {{Filter / Teledata}};

\fill[deq_viridian] (14.12, 0.22) rectangle (14.34, 0.44);
\node[anchor=west, font=\sffamily\fontsize{{8.0}}{{9.0}}\selectfont, text=deq_ink]
  at (14.40, 0.33) {{Safe / Exact}};

\fill[deq_magenta] (16.46, 0.22) rectangle (16.68, 0.44);
\node[anchor=west, font=\sffamily\fontsize{{8.0}}{{9.0}}\selectfont, text=deq_ink]
  at (16.74, 0.33) {{Shed}};

\end{{tikzpicture}}
\end{{document}}
"""


def purge_latex_debris(directory: Path) -> int:
    removed = 0
    for ext in DEBRIS_EXTS:
        for f in directory.glob(f"*{ext}"):
            f.unlink(missing_ok=True)
            removed += 1
    return removed


def remove_stale_legacy_outputs() -> list[str]:
    removed: list[str] = []
    for name in STALE_TIKZ_FILES:
        p = TIKZ_DIR / name
        if p.exists():
            p.unlink()
            removed.append(str(p.relative_to(REPO_ROOT)))
    for name in STALE_PDF_FILES:
        p = FIG_DIR / name
        if p.exists():
            p.unlink()
            removed.append(str(p.relative_to(REPO_ROOT)))
    return removed


def audit_pdf_text_and_fonts(pdf_path: Path) -> dict[str, Any]:
    """Run PyMuPDF audit for zero tracker/defence jargon and HARD >= 7.0 pt floor on ALL spans."""
    import pymupdf  # type: ignore

    doc = pymupdf.open(str(pdf_path))
    try:
        assert len(doc) == 1, f"Expected 1 page in {pdf_path.name}, got {len(doc)}"
        page = doc[0]
        rect = page.rect
        text = page.get_text("text") or ""
        hits = [m.group(0) for m in TRACKER_JARGON_RE.finditer(text)]
        assert not hits, f"Tracker/defence jargon leaked into {pdf_path.name}: {hits}"

        all_sizes: list[float] = []
        sub_floor_spans: list[dict[str, Any]] = []
        d = page.get_text("dict")
        for blk in d.get("blocks", []):
            for line in blk.get("lines", []):
                for span in line.get("spans", []):
                    s_txt = (span.get("text") or "").strip()
                    if not s_txt:
                        continue
                    sz = round(float(span.get("size", 0.0)), 2)
                    all_sizes.append(sz)
                    if sz < MIN_FONT_FLOOR_PT:
                        sub_floor_spans.append({
                            "size_pt": sz,
                            "font": str(span.get("font", "")),
                            "text": s_txt[:40],
                        })

        min_all_pt = min(all_sizes) if all_sizes else 0.0
        assert not sub_floor_spans, (
            f"Sub-{MIN_FONT_FLOOR_PT}pt glyph spans detected in {pdf_path.name} "
            f"(min={min_all_pt}pt, count={len(sub_floor_spans)}): {sub_floor_spans[:10]}"
        )
        return {
            "width_pt": round(float(rect.width), 1),
            "height_pt": round(float(rect.height), 1),
            "tracker_hits": len(hits),
            "sub_7pt_spans": len(sub_floor_spans),
            "min_all_font_pt": min_all_pt,
            "max_font_pt": max(all_sizes) if all_sizes else 0.0,
        }
    finally:
        doc.close()


def compile_tex(tex_path: Path, out_pdf_path: Path) -> dict[str, Any]:
    out_pdf_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "pdflatex",
        "-interaction=nonstopmode",
        "-halt-on-error",
        f"-output-directory={tex_path.parent}",
        str(tex_path),
    ]
    proc = subprocess.run(
        cmd,
        cwd=str(tex_path.parent),
        capture_output=True,
        text=True,
        check=False,
    )
    compiled_pdf = tex_path.with_suffix(".pdf")
    if proc.returncode != 0 or not compiled_pdf.is_file():
        tail = "\n".join((proc.stdout + "\n" + proc.stderr).splitlines()[-45:])
        purge_latex_debris(tex_path.parent)
        raise RuntimeError(f"pdflatex failed for {tex_path.name} (rc={proc.returncode}):\n{tail}")

    shutil.move(str(compiled_pdf), str(out_pdf_path))
    debris_removed = purge_latex_debris(tex_path.parent)
    raw = out_pdf_path.read_bytes()
    pdf_audit = audit_pdf_text_and_fonts(out_pdf_path)
    return {
        "file": out_pdf_path.name,
        "path": str(out_pdf_path),
        "bytes": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "debris_removed": debris_removed,
        **pdf_audit,
    }


def main() -> int:
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
    TIKZ_DIR.mkdir(parents=True, exist_ok=True)
    FIG_DIR.mkdir(parents=True, exist_ok=True)

    metrics = load_and_verify_metrics()
    removed_stale = remove_stale_legacy_outputs()

    fig1_tex = TIKZ_DIR / "fig1_modular_interconnect_architecture.tex"
    fig2_tex = TIKZ_DIR / "fig2_purification_and_compiler_mechanisms.tex"
    fig1_tex.write_text(emit_fig1_tex(metrics), encoding="utf-8")
    fig2_tex.write_text(emit_fig2_tex(metrics), encoding="utf-8")

    # Verify 0/40 sibling forbidden hex codes and 0 tracker jargon in emitted .tex files
    forbid = {h.lstrip("#").upper() for h in FORBIDDEN_HEXES}
    for tf in (fig1_tex, fig2_tex):
        txt = tf.read_text(encoding="utf-8")
        txt_up = txt.upper()
        for fh in forbid:
            assert fh not in txt_up, f"Forbidden hex #{fh} leaked into {tf.name}!"
        tex_hits = [m.group(0) for m in TRACKER_JARGON_RE.finditer(txt)]
        assert not tex_hits, f"Tracker/defence jargon leaked into {tf.name}: {tex_hits}"

    res1 = compile_tex(fig1_tex, FIG_DIR / "fig1_modular_interconnect_architecture.pdf")
    res2 = compile_tex(fig2_tex, FIG_DIR / "fig2_purification_and_compiler_mechanisms.pdf")

    for d in (TIKZ_DIR, FIG_DIR):
        for ext in DEBRIS_EXTS:
            leftovers = list(d.glob(f"*{ext}"))
            assert not leftovers, f"Leftover LaTeX debris in {d}: {leftovers}"

    summary = {
        "ok": True,
        "removed_stale": removed_stale,
        "algebraic_checks": {
            "palette_overlap": 0,
            "bbpssw_4q_density_matrix_all6_match": True,
            "bell_diag_dejmps_4q_dm_all15_match": True,
            "cat_burst_k2_choi_match": True,
            "cat_burst_k2_drop_z_mutation_detected": True,
            "tile_partition_and_capacity_conservation": True,
            "multi_tile_k2_to_8_ceiling_verified": True,
            "css_hook_safe_mwpm_qec_verified": True,
            "callen_welton_60ghz_4k_exact": True,
            "al_gap_exact": True,
            "nonideal_fdma_per_1e2_verified": True,
            "all_glyph_spans_ge_7pt": True,
        },
        "outputs": [res1, res2],
    }
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
