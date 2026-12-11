"""Comprehensive unit, exact-4Q-Qiskit, rho*, and parity tests for R-NPJ-1 (Barrett-Kok HOM & dark counts)."""

from __future__ import annotations

import math
from itertools import product

import numpy as np
import pytest
from qiskit import QuantumCircuit
from qiskit.quantum_info import DensityMatrix, Kraus, Operator, Pauli, partial_trace

from dequint.config import ModelConfig
from dequint.quantum import age_channel, compose_pauli, werner_channel
from dequint.workload import make_workload
from dequint_v2.h1_purification import (
    H1Config,
    PurificationGateNetwork,
    bbpssw_noisy,
    critical_rho_star,
)
from dequint_v2.stats import verify_all_offered_denominators
from dequint_v3.r1_photon_indistinguishability import (
    DARK_COUNT_PROB_GRID,
    DISTILLATION_MODES,
    HOM_VISIBILITY_GRID,
    BarrettKokOpticalParams,
    MicroscopicHeraldResult,
    MicroscopicPurificationNetwork,
    bbpssw_bell_diagonal_noisy,
    compute_barrett_kok_herald,
    microscopic_rho_star,
    run_r1_sensitivity_grid,
    verify_4q_density_matrix_distillation,
)

PAULIS_1Q = tuple(Operator(Pauli(label)).data for label in "IXYZ")


def _bell_basis_projectors() -> tuple[np.ndarray, ...]:
    """Return 4x4 rank-1 projectors in DEQUINT (I, X, Y, Z) = (Phi+, Psi+, Psi-, Phi-) order."""
    qc = QuantumCircuit(2)
    qc.h(0)
    qc.cx(0, 1)
    phi_plus = DensityMatrix.from_instruction(qc)
    return tuple(phi_plus.evolve(Operator(mat), [1]).data for mat in PAULIS_1Q)


BELL_PROJECTORS = _bell_basis_projectors()


def _bell_diagonal_density_qiskit(channel: tuple[float, float, float, float]) -> DensityMatrix:
    """Build exact 2-qubit Bell-diagonal DensityMatrix for DEQUINT (I, X, Y, Z) channel."""
    rho = np.zeros((4, 4), dtype=complex)
    for prob, proj in zip(channel, BELL_PROJECTORS):
        rho += float(prob) * proj
    return DensityMatrix(rho)


def _two_qubit_depolarizing_kraus(error: float) -> Kraus:
    """Exact 16-element Kraus representation of (1 - e) II + (e/15) sum_{P != II} P."""
    ops = []
    for i, j in product(range(4), repeat=2):
        prob = (1.0 - error) if (i, j) == (0, 0) else (error / 15.0)
        if prob > 0.0:
            ops.append(math.sqrt(prob) * np.kron(PAULIS_1Q[j], PAULIS_1Q[i]))
    return Kraus(ops)


def _independent_4q_distillation_qiskit(
    channel_a: tuple[float, float, float, float],
    channel_b: tuple[float, float, float, float],
    local_cnot_error: float,
    distillation_mode: str,
) -> tuple[np.ndarray, float]:
    """Independent 4-qubit Qiskit DensityMatrix reference for all 3 distillation modes.

    Qubit layout (Qiskit little-endian):
      q0 = A0, q1 = B0 (retained control pair)
      q2 = A1, q3 = B1 (sacrificed target pair)
    """
    if distillation_mode == "werner_twirled_bbpssw":
        ch_a = tuple(float(x) for x in werner_channel(float(channel_a[0])))
        ch_b = tuple(float(x) for x in werner_channel(float(channel_b[0])))
    elif distillation_mode in {"raw_nonwerner_bbpssw", "phase_aligned_dejmps"}:
        ch_a = tuple(float(x) for x in channel_a)
        ch_b = tuple(float(x) for x in channel_b)
    else:
        raise ValueError(f"Unknown distillation_mode: {distillation_mode}")

    rho = _bell_diagonal_density_qiskit(ch_b).tensor(_bell_diagonal_density_qiskit(ch_a))

    if distillation_mode == "phase_aligned_dejmps":
        pre = QuantumCircuit(4)
        for q in (0, 1, 2, 3):
            pre.h(q)
        rho = rho.evolve(pre)

    depol = _two_qubit_depolarizing_kraus(local_cnot_error)

    cx_a = QuantumCircuit(4)
    cx_a.cx(0, 2)
    rho = rho.evolve(cx_a).evolve(depol, [0, 2])

    cx_b = QuantumCircuit(4)
    cx_b.cx(1, 3)
    rho = rho.evolve(cx_b).evolve(depol, [1, 3])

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

    if distillation_mode == "phase_aligned_dejmps":
        post = QuantumCircuit(2)
        post.h(0)
        post.h(1)
        retained = retained.evolve(post)

    out_probs = np.array(
        [float(np.real(np.trace(retained.data @ proj))) for proj in BELL_PROJECTORS],
        dtype=np.float64,
    )
    return out_probs, p_acc


def _extract_rho_star(res: dict) -> float:
    """Extract solved rho* scalar from microscopic_rho_star() result dict."""
    for key in ("rho_star", "critical_rho_star"):
        if key in res:
            return float(res[key])
    raise KeyError(f"Expected 'rho_star' key in microscopic_rho_star output, got {sorted(res.keys())}")


def test_r1_constants_and_param_validation() -> None:
    assert HOM_VISIBILITY_GRID == (1.00, 0.98, 0.95, 0.92, 0.90, 0.85)
    assert DARK_COUNT_PROB_GRID == (0.0, 1e-5, 1e-4, 5e-4, 1e-3)
    assert DISTILLATION_MODES == frozenset(
        {"werner_twirled_bbpssw", "raw_nonwerner_bbpssw", "phase_aligned_dejmps"}
    )

    p = BarrettKokOpticalParams(
        v_hom=0.95,
        p_dark=1e-4,
        emission_efficiency=0.75,
        detector_efficiency=0.80,
        attenuation_db_per_m=0.01,
        link_length_m=0.001,
        extra_arm_loss_db=1.5,
        emitter_base_fidelity=0.99,
    ).validate()
    expected_eta = 0.75 * 0.80 * (10.0 ** (-(0.01 * 0.001 / 2.0 + 1.5) / 10.0))
    assert abs(p.eta_arm - expected_eta) <= 1e-15

    invalid_cases = [
        dict(v_hom=-0.01),
        dict(v_hom=1.01),
        dict(p_dark=-1e-6),
        dict(p_dark=0.5),
        dict(extra_arm_loss_db=-0.1),
        dict(emitter_base_fidelity=1.05),
        dict(emitter_base_fidelity=-0.1),
        dict(emission_efficiency=-0.1),
        dict(emission_efficiency=1.05),
        dict(detector_efficiency=-0.1),
        dict(detector_efficiency=1.05),
        dict(source_outage_probability=-0.1),
        dict(source_outage_probability=1.01),
    ]
    for kwargs in invalid_cases:
        with pytest.raises(ValueError):
            BarrettKokOpticalParams(**kwargs).validate()


@pytest.mark.parametrize("f_base", [0.70, 0.88, 0.95, 0.99, 1.00])
@pytest.mark.parametrize("outage", [0.0, 0.05])
def test_barrett_kok_ideal_limit_matches_frozen_model_config(f_base: float, outage: float) -> None:
    base = ModelConfig(
        raw_bell_fidelity=f_base,
        source_outage_probability=outage,
    )
    params = BarrettKokOpticalParams(
        v_hom=1.0,
        p_dark=0.0,
        emission_efficiency=base.emission_efficiency,
        detector_efficiency=base.detector_efficiency,
        attenuation_db_per_m=base.attenuation_db_per_m,
        link_length_m=base.link_length_m,
        extra_arm_loss_db=0.0,
        emitter_base_fidelity=f_base,
        source_outage_probability=outage,
    )
    res = compute_barrett_kok_herald(params)
    assert isinstance(res, MicroscopicHeraldResult)
    assert abs(res.p_gen - base.generation_success) <= 1e-12
    assert abs(res.p_gen_ideal_signal - base.generation_success) <= 1e-12
    assert abs(res.false_herald_fraction) <= 1e-12
    assert np.allclose(res.bell_channel_bk_only, (1.0, 0.0, 0.0, 0.0), atol=1e-12)
    assert np.allclose(res.bell_channel_total, werner_channel(f_base), atol=1e-12)
    assert abs(res.raw_bell_fidelity - f_base) <= 1e-12


@pytest.mark.parametrize("v_hom", [1.0, 0.98, 0.95, 0.90, 0.85, 0.50, 0.0])
def test_barrett_kok_zero_dark_count_is_pure_z_noise(v_hom: float) -> None:
    params = BarrettKokOpticalParams(v_hom=v_hom, p_dark=0.0, emitter_base_fidelity=1.0)
    res = compute_barrett_kok_herald(params)
    expected_bk = ((1.0 + v_hom) / 2.0, 0.0, 0.0, (1.0 - v_hom) / 2.0)
    assert np.allclose(res.bell_channel_bk_only, expected_bk, atol=1e-12)
    assert np.allclose(res.bell_channel_total, expected_bk, atol=1e-12)
    assert abs(res.raw_bell_fidelity - (1.0 + v_hom) / 2.0) <= 1e-12
    assert abs(res.p_gen - res.p_gen_ideal_signal) <= 1e-12
    assert res.false_herald_fraction == pytest.approx(0.0, abs=1e-12)


def test_barrett_kok_dark_count_maximally_mixed_limit_as_eta_to_zero() -> None:
    params = BarrettKokOpticalParams(
        v_hom=1.0,
        p_dark=1e-3,
        emission_efficiency=1e-6,
        detector_efficiency=1e-3,
        emitter_base_fidelity=0.99,
    )
    res = compute_barrett_kok_herald(params)
    assert np.allclose(res.bell_channel_bk_only, (0.25, 0.25, 0.25, 0.25), atol=1e-4)
    assert np.allclose(res.bell_channel_total, (0.25, 0.25, 0.25, 0.25), atol=1e-4)
    assert res.false_herald_fraction > 0.999
    assert res.p_gen > res.p_gen_ideal_signal


def test_barrett_kok_exact_normalization_and_monotonicity_grid() -> None:
    for extra_loss in (0.0, 3.0, 6.0):
        for p_dark in DARK_COUNT_PROB_GRID:
            fids_vs_v = []
            for v_hom in HOM_VISIBILITY_GRID:
                params = BarrettKokOpticalParams(
                    v_hom=v_hom,
                    p_dark=p_dark,
                    extra_arm_loss_db=extra_loss,
                    emitter_base_fidelity=0.99,
                )
                res = compute_barrett_kok_herald(params)
                eta = params.eta_arm
                q0 = 2.0 * p_dark * (1.0 - p_dark)
                q1 = (1.0 - p_dark) * (eta + 2.0 * p_dark * (1.0 - eta))
                q2 = (1.0 - p_dark) * (
                    0.5 * (1.0 + v_hom) * eta * eta
                    + 2.0 * eta * (1.0 - eta)
                    + 2.0 * p_dark * (1.0 - eta) ** 2
                )
                p_gen_exp = 0.5 * (q1 * q1 + q0 * q2)
                a_term = (eta + 2.0 * p_dark * (1.0 - eta)) ** 2
                b_term = 2.0 * p_dark * (
                    0.5 * (1.0 + v_hom) * eta * eta
                    + 2.0 * eta * (1.0 - eta)
                    + 2.0 * p_dark * (1.0 - eta) ** 2
                )
                c_coh = (eta * eta) * ((1.0 - p_dark) ** 2) * v_hom
                bk_exp = np.array(
                    [
                        (a_term + c_coh) / (2.0 * (a_term + b_term)),
                        b_term / (2.0 * (a_term + b_term)),
                        b_term / (2.0 * (a_term + b_term)),
                        (a_term - c_coh) / (2.0 * (a_term + b_term)),
                    ],
                    dtype=np.float64,
                )
                tot_exp = compose_pauli(bk_exp, werner_channel(0.99))

                assert abs(res.p_gen - p_gen_exp) <= 1e-12
                assert np.allclose(res.bell_channel_bk_only, bk_exp, atol=1e-12)
                assert np.allclose(res.bell_channel_total, tot_exp, atol=1e-12)
                assert all(x >= 0.0 for x in res.bell_channel_bk_only)
                assert all(x >= 0.0 for x in res.bell_channel_total)
                assert abs(sum(res.bell_channel_bk_only) - 1.0) <= 1e-12
                assert abs(sum(res.bell_channel_total) - 1.0) <= 1e-12
                assert abs(res.bell_channel_bk_only[1] - res.bell_channel_bk_only[2]) <= 1e-12
                assert abs(res.raw_bell_fidelity - res.bell_channel_total[0]) <= 1e-15
                fids_vs_v.append(res.raw_bell_fidelity)

            # HOM_VISIBILITY_GRID is strictly decreasing -> raw_bell_fidelity strictly decreases
            assert all(fids_vs_v[i] > fids_vs_v[i + 1] for i in range(len(fids_vs_v) - 1))

        # Fixed V_HOM=0.95: increasing p_dark reduces fidelity, raises false_herald_fraction & p_gen
        fids_vs_pd, pgen_vs_pd, fh_vs_pd = [], [], []
        for p_dark in DARK_COUNT_PROB_GRID:
            res = compute_barrett_kok_herald(
                BarrettKokOpticalParams(v_hom=0.95, p_dark=p_dark, extra_arm_loss_db=extra_loss)
            )
            fids_vs_pd.append(res.raw_bell_fidelity)
            pgen_vs_pd.append(res.p_gen)
            fh_vs_pd.append(res.false_herald_fraction)
        assert all(fids_vs_pd[i] > fids_vs_pd[i + 1] for i in range(len(fids_vs_pd) - 1))
        assert all(pgen_vs_pd[i] < pgen_vs_pd[i + 1] for i in range(len(pgen_vs_pd) - 1))
        assert all(fh_vs_pd[i] < fh_vs_pd[i + 1] for i in range(len(fh_vs_pd) - 1))


@pytest.mark.parametrize(
    "mode",
    ["werner_twirled_bbpssw", "raw_nonwerner_bbpssw", "phase_aligned_dejmps"],
)
@pytest.mark.parametrize("e_loc", [0.0, 0.002, 0.05])
@pytest.mark.parametrize(
    "ch_a,ch_b",
    [
        ((0.95, 0.0, 0.0, 0.05), (0.95, 0.0, 0.0, 0.05)),
        ((0.92, 0.01, 0.01, 0.06), (0.88, 0.03, 0.02, 0.07)),
        ((0.85, 0.02, 0.02, 0.11), (0.90, 0.01, 0.03, 0.06)),
    ],
)
def test_4qubit_qiskit_density_matrix_distillation_exact_all_modes(
    mode: str,
    e_loc: float,
    ch_a: tuple[float, float, float, float],
    ch_b: tuple[float, float, float, float],
) -> None:
    out_code, p_code = bbpssw_bell_diagonal_noisy(
        ch_a, ch_b, local_cnot_error=e_loc, distillation_mode=mode
    )
    out_qk, p_qk = _independent_4q_distillation_qiskit(ch_a, ch_b, e_loc, mode)

    assert out_code.shape == (4,)
    assert np.all(out_code >= -1e-15)
    assert abs(float(np.sum(out_code)) - 1.0) <= 1e-12
    assert float(np.max(np.abs(out_code - out_qk))) <= 1e-12
    assert abs(p_code - p_qk) <= 1e-12

    # Module-level EC-2 verifier must also pass to < 1e-12
    cert = verify_4q_density_matrix_distillation(
        ch_a, ch_b, local_cnot_error=e_loc, distillation_mode=mode
    )
    assert cert["evidence_class"] == "EC-2"
    assert cert["max_bell_error"] < 1e-12
    assert abs(cert["p_acc_error"]) < 1e-12

    # Werner-twirled mode must match frozen dequint_v2.h1_purification.bbpssw_noisy to < 1e-12
    if mode == "werner_twirled_bbpssw":
        f_v2, p_v2 = bbpssw_noisy(ch_a[0], ch_b[0], local_cnot_error=e_loc)
        assert abs(float(out_code[0]) - f_v2) <= 1e-12
        assert abs(p_code - p_v2) <= 1e-12


def test_distillation_mode_physics_raw_degrades_z_bias_and_dejmps_beats_werner() -> None:
    # Pure Z-biased HOM state at V_HOM=0.90, p_dark=0, F_base=1.0 -> (0.95, 0, 0, 0.05)
    herald = compute_barrett_kok_herald(
        BarrettKokOpticalParams(v_hom=0.90, p_dark=0.0, emitter_base_fidelity=1.0)
    )
    ch = herald.bell_channel_total
    assert abs(ch[0] - 0.95) <= 1e-12

    out_raw, _ = bbpssw_bell_diagonal_noisy(
        ch, ch, local_cnot_error=0.002, distillation_mode="raw_nonwerner_bbpssw"
    )
    out_werner, _ = bbpssw_bell_diagonal_noisy(
        ch, ch, local_cnot_error=0.002, distillation_mode="werner_twirled_bbpssw"
    )
    out_dejmps, _ = bbpssw_bell_diagonal_noisy(
        ch, ch, local_cnot_error=0.002, distillation_mode="phase_aligned_dejmps"
    )

    # Untwirled Z-BBPSSW actively degrades pure Z-biased HOM states (~0.9036 < 0.95)
    assert float(out_raw[0]) < 0.92
    # Werner-twirled BBPSSW improves over raw input (> 0.95)
    assert float(out_werner[0]) > 0.95
    # Phase-aligned DEJMPS purifies Z-bias directly and strongly outperforms Werner twirling (~0.9955)
    assert float(out_dejmps[0]) > float(out_werner[0])
    assert float(out_dejmps[0]) > 0.99


def test_microscopic_rho_star_parity_monotonicity_and_sign_flip() -> None:
    # 1. Exact parity with frozen H1 critical_rho_star at V_HOM=1.0, p_dark=0.0
    for f_base in (0.85, 0.92, 0.95):
        for e_loc in (0.0, 0.002):
            p = BarrettKokOpticalParams(v_hom=1.0, p_dark=0.0, emitter_base_fidelity=f_base)
            res = microscopic_rho_star(
                p, alpha_par=2.0, local_cnot_error=e_loc, distillation_mode="werner_twirled_bbpssw"
            )
            assert res["evidence_class"] == "EC-1"
            ref = critical_rho_star(f_base, alpha_par=2.0, local_cnot_error=e_loc)
            assert abs(_extract_rho_star(res) - ref) < 1e-7

    # 2. Monotonicity vs e_loc (higher local CNOT error strictly shrinks rho*)
    p_mid = BarrettKokOpticalParams(v_hom=0.92, p_dark=1e-4, emitter_base_fidelity=0.99)
    rho_e0 = _extract_rho_star(
        microscopic_rho_star(p_mid, local_cnot_error=0.0, distillation_mode="phase_aligned_dejmps")
    )
    rho_e2 = _extract_rho_star(
        microscopic_rho_star(p_mid, local_cnot_error=0.002, distillation_mode="phase_aligned_dejmps")
    )
    rho_e5 = _extract_rho_star(
        microscopic_rho_star(p_mid, local_cnot_error=0.005, distillation_mode="phase_aligned_dejmps")
    )
    assert rho_e0 > rho_e2 > rho_e5 > 0.0

    # 3. Phase-aligned DEJMPS widens rho* vs Werner-twirled BBPSSW on Z-biased HOM states;
    #    raw_nonwerner_bbpssw collapses to rho* == 0 on pure Z-biased states
    p_hom = BarrettKokOpticalParams(v_hom=0.90, p_dark=0.0, emitter_base_fidelity=0.99)
    rho_raw = _extract_rho_star(
        microscopic_rho_star(p_hom, local_cnot_error=0.002, distillation_mode="raw_nonwerner_bbpssw")
    )
    rho_werner = _extract_rho_star(
        microscopic_rho_star(p_hom, local_cnot_error=0.002, distillation_mode="werner_twirled_bbpssw")
    )
    rho_dejmps = _extract_rho_star(
        microscopic_rho_star(p_hom, local_cnot_error=0.002, distillation_mode="phase_aligned_dejmps")
    )
    assert rho_raw == 0.0
    assert rho_dejmps > rho_werner > 0.0

    # 4. Monotonicity vs V_HOM and p_dark in the sub-peak regime (F_base=0.72, low eta):
    #    lower V_HOM or higher p_dark degrades raw fidelity toward 0.5 and shrinks rho*
    rhos_vs_v = [
        _extract_rho_star(
            microscopic_rho_star(
                BarrettKokOpticalParams(v_hom=v, p_dark=0.0, emitter_base_fidelity=0.72),
                local_cnot_error=0.0,
                distillation_mode="werner_twirled_bbpssw",
            )
        )
        for v in (1.00, 0.95, 0.90, 0.85)
    ]
    assert all(rhos_vs_v[i] > rhos_vs_v[i + 1] for i in range(len(rhos_vs_v) - 1))

    rhos_vs_pd = [
        _extract_rho_star(
            microscopic_rho_star(
                BarrettKokOpticalParams(
                    v_hom=0.95, p_dark=pd, extra_arm_loss_db=6.0, emitter_base_fidelity=0.72
                ),
                local_cnot_error=0.0,
                distillation_mode="werner_twirled_bbpssw",
            )
        )
        for pd in (0.0, 1e-4, 5e-4, 1e-3)
    ]
    assert all(rhos_vs_pd[i] >= rhos_vs_pd[i + 1] for i in range(len(rhos_vs_pd) - 1))
    assert rhos_vs_pd[0] > rhos_vs_pd[-1]

    # 5. Exact root sign-flip verification via full Bell-diagonal aging
    t2 = 0.01
    herald = compute_barrett_kok_herald(p_mid)
    ch0 = np.asarray(herald.bell_channel_total, dtype=np.float64)
    for mult, expect_pos in ((0.85, True), (1.15, False)):
        tau_raw = mult * rho_e2 * t2
        ch1 = age_channel(ch0, 2.0 * tau_raw, t2)
        ch_pur, p_acc = bbpssw_bell_diagonal_noisy(
            ch1, ch0, local_cnot_error=0.002, distillation_mode="phase_aligned_dejmps"
        )
        f_hop_raw = float(age_channel(ch0, tau_raw, t2)[0])
        f_hop_pur = float(age_channel(ch_pur, (2.0 * tau_raw) / p_acc, t2)[0])
        if expect_pos:
            assert f_hop_pur > f_hop_raw
        else:
            assert f_hop_pur < f_hop_raw


def test_microscopic_purification_network_parity_and_optical_degradation() -> None:
    base = ModelConfig(
        mesh_side=4,
        policy="adaptive",
        placement="free",
        excitation_rate_hz=200_000,
        raw_bell_fidelity=0.95,
        memory_t2_s=0.01,
        deadline_s=0.005,
        minimum_process_fidelity=0.90,
    )
    reqs = make_workload(4, 24, 20_000, seed=2001, deadline_s=0.005)
    ideal_opt = BarrettKokOpticalParams(
        v_hom=1.0,
        p_dark=0.0,
        emission_efficiency=base.emission_efficiency,
        detector_efficiency=base.detector_efficiency,
        attenuation_db_per_m=base.attenuation_db_per_m,
        link_length_m=base.link_length_m,
        extra_arm_loss_db=0.0,
        emitter_base_fidelity=base.raw_bell_fidelity,
    )

    for mode in ("always_raw", "always_purify", "joint_gate_plus_admission"):
        h1_cfg = H1Config(base=base, mode=mode)
        ref = PurificationGateNetwork(h1_cfg, reqs, seed=2001, run_id=f"ref_{mode}").run()
        v3 = MicroscopicPurificationNetwork(
            h1_cfg, ideal_opt, reqs, seed=2001, run_id=f"v3_{mode}"
        ).run()
        s_ref, s_v3 = ref["summary"], v3["summary"]

        assert s_v3["evidence_class"] == "EC-3"
        assert s_v3["resource_leaks"] == 0
        verify_all_offered_denominators(v3["requests"], expected_offered=len(reqs))
        assert s_v3["completed"] == s_ref["completed"]
        assert s_v3["quality_qualified"] == s_ref["quality_qualified"]
        assert s_v3["attempts"] == s_ref["attempts"]
        assert s_v3["mean_completed_process_fidelity"] == pytest.approx(
            s_ref["mean_completed_process_fidelity"], abs=1e-12
        )

    # Degraded optical point (V_HOM=0.85, p_dark=1e-3) must measurably lower fidelity vs ideal
    degraded_opt = BarrettKokOpticalParams(
        v_hom=0.85,
        p_dark=1e-3,
        emission_efficiency=base.emission_efficiency,
        detector_efficiency=base.detector_efficiency,
        attenuation_db_per_m=base.attenuation_db_per_m,
        link_length_m=base.link_length_m,
        extra_arm_loss_db=0.0,
        emitter_base_fidelity=base.raw_bell_fidelity,
    )
    raw_cfg = H1Config(base=base, mode="always_raw")
    res_ideal = MicroscopicPurificationNetwork(raw_cfg, ideal_opt, reqs, seed=2001).run()
    res_deg = MicroscopicPurificationNetwork(raw_cfg, degraded_opt, reqs, seed=2001).run()
    assert res_deg["summary"]["resource_leaks"] == 0
    verify_all_offered_denominators(res_deg["requests"], expected_offered=len(reqs))
    assert (
        res_deg["summary"]["mean_completed_process_fidelity"]
        < res_ideal["summary"]["mean_completed_process_fidelity"]
    )


def test_run_r1_sensitivity_grid_smoke() -> None:
    grid = run_r1_sensitivity_grid()
    assert isinstance(grid, dict) and len(grid) > 0
