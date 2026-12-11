"""R-NPJ-1: Microscopic Barrett-Kok two-photon HOM visibility & detector dark-count model.

Evidence classes (strictly non-pooled):
- EC-1: Exact microscopic Barrett-Kok double-heralding probabilities, Bell-diagonal states,
        and shifted coherence boundary rho*(F0; e_loc, V_HOM, p_dark) + f_ex_min.
- EC-2: Exact closed-form noisy bilateral-CNOT Bell-diagonal distillation verified to < 1e-12
        against independent 4-qubit Qiskit DensityMatrix evolution across all 3 modes
        (werner_twirled_bbpssw, raw_nonwerner_bbpssw, phase_aligned_dejmps).
- EC-3: Resource-aware SeQUeNCe Timeline discrete-event simulation composing/subclassing
        frozen `dequint_v2.h1_purification.PurificationGateNetwork` with zero edits to `src/`.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from numbers import Real
from typing import Any

import numpy as np
from scipy.optimize import brentq

from dequint.quantum import (
    age_channel,
    compose_pauli,
    gate_process_fidelity,
    identity_channel,
    werner_channel,
)
from dequint.routing import edge_key, xy_path
from dequint.workload import Request
from dequint_v2.h1_purification import (
    H1Config,
    PurificationGateNetwork,
    bbpssw_noisy,
    critical_rho_star,
)

HOM_VISIBILITY_GRID: tuple[float, ...] = (1.00, 0.98, 0.95, 0.92, 0.90, 0.85)
DARK_COUNT_PROB_GRID: tuple[float, ...] = (0.0, 1e-5, 1e-4, 5e-4, 1e-3)
DISTILLATION_MODES: frozenset[str] = frozenset({
    "werner_twirled_bbpssw",
    "raw_nonwerner_bbpssw",
    "phase_aligned_dejmps",
})


def _check_real(value: float, name: str) -> float:
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, Real):
        raise ValueError(f"{name} must be a real number, got {value!r}")
    val = float(value)
    if not math.isfinite(val):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return val


def _check_prob(value: float, name: str) -> float:
    val = _check_real(value, name)
    if not (0.0 <= val <= 1.0):
        raise ValueError(f"{name} must be in [0, 1], got {value!r}")
    return val


def _check_nonneg(value: float, name: str) -> float:
    val = _check_real(value, name)
    if val < 0.0:
        raise ValueError(f"{name} must be >= 0, got {value!r}")
    return val


def _check_pos(value: float, name: str) -> float:
    val = _check_real(value, name)
    if val <= 0.0:
        raise ValueError(f"{name} must be > 0, got {value!r}")
    return val


def _validate_bell_channel(channel: Sequence[float], name: str = "channel") -> np.ndarray:
    arr = np.asarray(channel, dtype=np.float64)
    if arr.shape != (4,):
        raise ValueError(f"{name} must have shape (4,), got {arr.shape}")
    if not np.all(np.isfinite(arr)):
        raise ValueError(f"{name} contains non-finite values")
    if np.any(arr < -1e-12) or np.any(arr > 1.0 + 1e-12):
        raise ValueError(f"{name} entries must lie in [0, 1], got {arr.tolist()}")
    arr = np.clip(arr, 0.0, 1.0)
    total = float(arr.sum())
    if abs(total - 1.0) > 1e-12:
        raise ValueError(f"{name} probabilities must sum to 1 (got {total})")
    return arr / total


@dataclass(frozen=True)
class BarrettKokOpticalParams:
    v_hom: float = 1.00                # Hong-Ou-Mandel two-photon visibility in [0, 1]
    p_dark: float = 0.0                # per-window, per-detector dark-count probability in [0, 0.5)
    emission_efficiency: float = 0.75
    detector_efficiency: float = 0.80
    attenuation_db_per_m: float = 0.01
    link_length_m: float = 0.001
    extra_arm_loss_db: float = 0.0     # optional optical switch / coupling loss per arm (dB)
    emitter_base_fidelity: float = 0.99
    source_outage_probability: float = 0.0

    def validate(self) -> BarrettKokOpticalParams:
        _check_prob(self.v_hom, "v_hom")
        p_d = _check_real(self.p_dark, "p_dark")
        if not (0.0 <= p_d < 0.5):
            raise ValueError(f"p_dark must be in [0, 0.5), got {self.p_dark!r}")
        _check_prob(self.emission_efficiency, "emission_efficiency")
        _check_prob(self.detector_efficiency, "detector_efficiency")
        _check_nonneg(self.attenuation_db_per_m, "attenuation_db_per_m")
        _check_nonneg(self.link_length_m, "link_length_m")
        _check_nonneg(self.extra_arm_loss_db, "extra_arm_loss_db")
        _check_prob(self.emitter_base_fidelity, "emitter_base_fidelity")
        _check_prob(self.source_outage_probability, "source_outage_probability")
        return self

    @property
    def eta_arm(self) -> float:
        arm_loss_db = 0.5 * self.attenuation_db_per_m * self.link_length_m + self.extra_arm_loss_db
        return float(
            self.emission_efficiency * self.detector_efficiency * (10.0 ** (-arm_loss_db / 10.0))
        )

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["eta_arm"] = self.eta_arm
        return data


@dataclass(frozen=True)
class MicroscopicHeraldResult:
    v_hom: float
    p_dark: float
    eta_arm: float
    emitter_base_fidelity: float
    p_gen: float                       # total double-herald probability (true + false heralds)
    p_gen_ideal_signal: float          # 0.5 * eta_arm^2 * (1 - p_out)
    false_herald_fraction: float       # fraction of heralds containing a dark-count trigger
    bell_channel_bk_only: tuple[float, float, float, float]   # (I, X, Y, Z) optical BK channel
    bell_channel_total: tuple[float, float, float, float]     # composed with emitter Werner(F_base)
    raw_bell_fidelity: float           # bell_channel_total[0]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def compute_barrett_kok_herald(params: BarrettKokOpticalParams) -> MicroscopicHeraldResult:
    """Exact microscopic Barrett-Kok double-heralding probability and Bell-diagonal state.

    Matches `ModelConfig.generation_success` and `emitter_base_fidelity` to < 1e-12 when
    `v_hom == 1.0`, `p_dark == 0.0`, and `extra_arm_loss_db == 0.0`.
    """
    p = params.validate()
    eta = p.eta_arm
    p_d = float(p.p_dark)
    v = float(p.v_hom)
    one_minus_pd = 1.0 - p_d
    one_minus_eta = 1.0 - eta
    avail = 1.0 - float(p.source_outage_probability)

    # Conditional single-click probabilities for two threshold detectors at a 50:50 beamsplitter.
    q0 = 2.0 * p_d * one_minus_pd
    q1 = one_minus_pd * (eta + 2.0 * p_d * one_minus_eta)
    q2 = one_minus_pd * (
        0.5 * (1.0 + v) * (eta * eta)
        + 2.0 * eta * one_minus_eta
        + 2.0 * p_d * (one_minus_eta * one_minus_eta)
    )

    p_gen = 0.5 * (q1 * q1 + q0 * q2) * avail
    p_gen_ideal_signal = 0.5 * (eta * eta) * avail

    # Factored optical Barrett-Kok Bell-diagonal components after removing common (1 - p_d)^2.
    a_term = (eta + 2.0 * p_d * one_minus_eta) ** 2
    b_term = 2.0 * p_d * (
        0.5 * (1.0 + v) * (eta * eta)
        + 2.0 * eta * one_minus_eta
        + 2.0 * p_d * (one_minus_eta * one_minus_eta)
    )
    c_coh = (eta * eta) * (one_minus_pd * one_minus_pd) * v

    denom = a_term + b_term
    if denom <= 0.0:
        bk_vec = np.array([0.25, 0.25, 0.25, 0.25], dtype=np.float64)
        false_herald_fraction = 0.0
    else:
        p_i = 0.5 * (a_term + c_coh) / denom
        p_xy = 0.5 * b_term / denom
        p_z = 0.5 * (a_term - c_coh) / denom
        bk_vec = np.array([p_i, p_xy, p_xy, p_z], dtype=np.float64)
        bk_vec = np.clip(bk_vec, 0.0, 1.0)
        bk_vec /= float(bk_vec.sum())
        # Pure signal zero-dark-count double herald has probability 0.5 * eta^2 * (1 - p_d)^4 * avail.
        true_signal_ratio = ((eta * eta) * (one_minus_pd * one_minus_pd)) / denom
        false_herald_fraction = float(min(1.0, max(0.0, 1.0 - true_signal_ratio)))

    total_vec = compose_pauli(bk_vec, werner_channel(p.emitter_base_fidelity))
    total_vec = np.clip(total_vec, 0.0, 1.0)
    total_vec /= float(total_vec.sum())

    bk_tuple = (float(bk_vec[0]), float(bk_vec[1]), float(bk_vec[2]), float(bk_vec[3]))
    tot_tuple = (float(total_vec[0]), float(total_vec[1]), float(total_vec[2]), float(total_vec[3]))

    return MicroscopicHeraldResult(
        v_hom=v,
        p_dark=p_d,
        eta_arm=float(eta),
        emitter_base_fidelity=float(p.emitter_base_fidelity),
        p_gen=float(p_gen),
        p_gen_ideal_signal=float(p_gen_ideal_signal),
        false_herald_fraction=float(false_herald_fraction),
        bell_channel_bk_only=bk_tuple,
        bell_channel_total=tot_tuple,
        raw_bell_fidelity=float(tot_tuple[0]),
    )


def _swap_x_z(vec: np.ndarray) -> np.ndarray:
    """Action of bilateral Hadamard (H tensor H) on Bell-diagonal (I, X, Y, Z) vector: swaps X <-> Z."""
    return np.array([vec[0], vec[3], vec[2], vec[1]], dtype=np.float64)


def bbpssw_bell_diagonal_noisy(
    channel_a: Sequence[float],
    channel_b: Sequence[float] | None = None,
    *,
    local_cnot_error: float = 0.0,
    distillation_mode: str = "werner_twirled_bbpssw",
) -> tuple[np.ndarray, float]:
    """Exact closed-form 1-round noisy bilateral-CNOT distillation for arbitrary Bell-diagonal inputs
    `(p_I, p_X, p_Y, p_Z)` under independent 2Q depolarizing noise `local_cnot_error` after EACH
    bilateral CNOT (`CX(A0,A1)` and `CX(B0,B1)`).

    Returns `(output_bell_channel_4vec, acceptance_probability)`.
    - `werner_twirled_bbpssw`: twirls inputs to Werner(p_I) first -> matches `dequint_v2.h1_purification.bbpssw_noisy` to < 1e-12.
    - `raw_nonwerner_bbpssw`: direct Z-basis CNOT without twirl (exposes Z-bias fidelity drop!).
    - `phase_aligned_dejmps`: bilateral HxH before CNOT + HxH after on retained pair (purifies Z-biased HOM + T2 noise!).
    """
    if distillation_mode not in DISTILLATION_MODES:
        raise ValueError(
            f"Unknown distillation_mode {distillation_mode!r}; expected one of {sorted(DISTILLATION_MODES)}"
        )
    pa = _validate_bell_channel(channel_a, "channel_a")
    pb = pa.copy() if channel_b is None else _validate_bell_channel(channel_b, "channel_b")
    e_loc = _check_prob(local_cnot_error, "local_cnot_error")

    if distillation_mode == "werner_twirled_bbpssw":
        pa_eff = werner_channel(float(pa[0]))
        pb_eff = werner_channel(float(pb[0]))
    elif distillation_mode == "phase_aligned_dejmps":
        pa_eff = _swap_x_z(pa)
        pb_eff = _swap_x_z(pb)
    else:
        pa_eff = pa
        pb_eff = pb

    # Ideal bilateral CNOT (control=a, target=b) followed by Z-basis equal-parity postselection on b.
    n_i = pa_eff[0] * pb_eff[0] + pa_eff[3] * pb_eff[3]
    n_x = pa_eff[1] * pb_eff[1] + pa_eff[2] * pb_eff[2]
    n_y = pa_eff[1] * pb_eff[2] + pa_eff[2] * pb_eff[1]
    n_z = pa_eff[0] * pb_eff[3] + pa_eff[3] * pb_eff[0]
    p_acc_id = n_i + n_x + n_y + n_z

    # Exact 4-qubit Bell-diagonal contraction under independent 2Q depolarizing noise on both CNOTs.
    lam = 1.0 - (16.0 / 15.0) * e_loc
    lam2 = lam * lam
    p_acc = lam2 * p_acc_id + 0.5 * (1.0 - lam2)

    raw_num = np.array([n_i, n_x, n_y, n_z], dtype=np.float64)
    out = (lam2 * raw_num + 0.125 * (1.0 - lam2)) / p_acc
    out = np.clip(out, 0.0, 1.0)
    out /= float(out.sum())

    if distillation_mode == "phase_aligned_dejmps":
        out = _swap_x_z(out)

    return out, float(p_acc)


def verify_4q_density_matrix_distillation(
    channel_a: Sequence[float],
    channel_b: Sequence[float],
    *,
    local_cnot_error: float = 0.002,
    distillation_mode: str = "phase_aligned_dejmps",
) -> dict[str, Any]:
    """Independent 4-qubit Qiskit `Operator` / NumPy `DensityMatrix` verification of
    `bbpssw_bell_diagonal_noisy`.

    Tagged `evidence_class='EC-2'`. Asserts `max_bell_error < 1e-12` and `abs(p_acc_error) < 1e-12`.
    """
    if distillation_mode not in DISTILLATION_MODES:
        raise ValueError(
            f"Unknown distillation_mode {distillation_mode!r}; expected one of {sorted(DISTILLATION_MODES)}"
        )
    pa = _validate_bell_channel(channel_a, "channel_a")
    pb = _validate_bell_channel(channel_b, "channel_b")
    e_loc = _check_prob(local_cnot_error, "local_cnot_error")

    from qiskit import QuantumCircuit
    from qiskit.quantum_info import DensityMatrix, Pauli, Statevector, SuperOp, partial_trace

    sv_pp = (Statevector.from_label("00") + Statevector.from_label("11")) / np.sqrt(2.0)
    sv_sp = (Statevector.from_label("01") + Statevector.from_label("10")) / np.sqrt(2.0)
    sv_sm = (Statevector.from_label("01") - Statevector.from_label("10")) / np.sqrt(2.0)
    sv_pm = (Statevector.from_label("00") - Statevector.from_label("11")) / np.sqrt(2.0)
    bell_dms = [DensityMatrix(sv) for sv in (sv_pp, sv_sp, sv_sm, sv_pm)]

    def bell_diag_dm(vec: np.ndarray) -> DensityMatrix:
        mat = sum(float(vec[idx]) * bell_dms[idx].data for idx in range(4))
        return DensityMatrix(mat)

    if distillation_mode == "werner_twirled_bbpssw":
        dm_a = bell_diag_dm(werner_channel(float(pa[0])))
        dm_b = bell_diag_dm(werner_channel(float(pb[0])))
    else:
        dm_a = bell_diag_dm(pa)
        dm_b = bell_diag_dm(pb)

    # Qubit layout (Qiskit little-endian tensor order):
    # pair a (retained control): qubits 0 (A0), 1 (B0)
    # pair b (sacrificial target): qubits 2 (A1), 3 (B1)
    # dm_b.tensor(dm_a) places a on qubits (0, 1) and b on qubits (2, 3).
    rho = dm_b.tensor(dm_a)

    if distillation_mode == "phase_aligned_dejmps":
        pre_h = QuantumCircuit(4)
        for q in range(4):
            pre_h.h(q)
        rho = rho.evolve(pre_h)

    cx_qc = QuantumCircuit(4)
    cx_qc.cx(0, 2)
    cx_qc.cx(1, 3)
    rho = rho.evolve(cx_qc)

    if e_loc > 0.0:
        paulis_2q = [p1 + p2 for p1 in ("I", "X", "Y", "Z") for p2 in ("I", "X", "Y", "Z")]
        sop = (1.0 - e_loc) * SuperOp(Pauli("II"))
        for label in paulis_2q:
            if label != "II":
                sop = sop + (e_loc / 15.0) * SuperOp(Pauli(label))
        rho = rho.evolve(sop, [0, 2]).evolve(sop, [1, 3])

    # Z-basis equal-parity projection on target pair qubits (2, 3): |00><00| + |11><11|.
    p00 = np.diag([1.0, 0.0, 0.0, 0.0]).astype(complex)
    p11 = np.diag([0.0, 0.0, 0.0, 1.0]).astype(complex)
    k00 = np.kron(p00, np.eye(4))
    k11 = np.kron(p11, np.eye(4))

    r00 = k00 @ rho.data @ k00
    r11 = k11 @ rho.data @ k11
    t00 = float(np.real(np.trace(r00)))
    t11 = float(np.real(np.trace(r11)))
    p_acc_q = t00 + t11

    red = np.zeros((4, 4), dtype=complex)
    if t00 > 0.0:
        red += partial_trace(DensityMatrix(r00 / t00), [2, 3]).data * t00
    if t11 > 0.0:
        red += partial_trace(DensityMatrix(r11 / t11), [2, 3]).data * t11
    rho_out = DensityMatrix(red / p_acc_q)

    if distillation_mode == "phase_aligned_dejmps":
        post_h = QuantumCircuit(2)
        post_h.h(0)
        post_h.h(1)
        rho_out = rho_out.evolve(post_h)

    qiskit_bell = np.array(
        [float(np.real(np.trace(rho_out.data @ dm.data))) for dm in bell_dms],
        dtype=np.float64,
    )
    analytic_bell, p_acc_a = bbpssw_bell_diagonal_noisy(
        pa, pb, local_cnot_error=e_loc, distillation_mode=distillation_mode
    )

    bell_errs = np.abs(qiskit_bell - analytic_bell)
    max_bell_error = float(np.max(bell_errs))
    p_acc_error = float(abs(p_acc_q - p_acc_a))

    if max_bell_error >= 1e-12 or p_acc_error >= 1e-12:
        raise RuntimeError(
            f"4Q Qiskit DensityMatrix verification failed ({distillation_mode}, e_loc={e_loc}): "
            f"max_bell_error={max_bell_error:.3e}, p_acc_error={p_acc_error:.3e}"
        )

    return {
        "evidence_class": "EC-2",
        "distillation_mode": distillation_mode,
        "local_cnot_error": e_loc,
        "channel_a": [float(x) for x in pa],
        "channel_b": [float(x) for x in pb],
        "analytic_bell": [float(x) for x in analytic_bell],
        "qiskit_bell": [float(x) for x in qiskit_bell],
        "max_bell_error": max_bell_error,
        "analytic_p_acc": float(p_acc_a),
        "qiskit_p_acc": float(p_acc_q),
        "p_acc_error": p_acc_error,
        "passed": True,
    }


def _microscopic_hop_delta(
    ch0: np.ndarray,
    rho: float,
    *,
    alpha_par: float,
    local_cnot_error: float,
    distillation_mode: str,
) -> dict[str, float]:
    """Exact 1-hop fidelity comparison (F_hop_pur - F_hop_raw) for Bell-diagonal herald `ch0`."""
    ch1 = age_channel(ch0, 2.0 * (alpha_par - 1.0) * rho, 1.0)
    ch_pur, p_acc = bbpssw_bell_diagonal_noisy(
        ch1,
        ch0,
        local_cnot_error=local_cnot_error,
        distillation_mode=distillation_mode,
    )
    f_pur = float(ch_pur[0])
    # Standard BBPSSW includes bilateral Werner twirl on output (matching frozen H1 critical_rho_star);
    # untwirled Z-BBPSSW and phase-aligned DEJMPS retain the exact non-Werner Bell-diagonal vector.
    ch_pur_post = (
        werner_channel(f_pur) if distillation_mode == "werner_twirled_bbpssw" else ch_pur
    )
    rho_pur = (alpha_par * rho) / p_acc
    f_hop_raw = float(age_channel(ch0, rho, 1.0)[0])
    f_hop_pur = float(age_channel(ch_pur_post, rho_pur, 1.0)[0])
    return {
        "f1_aged": float(ch1[0]),
        "f_pur": f_pur,
        "p_acc": float(p_acc),
        "f_hop_raw": f_hop_raw,
        "f_hop_pur": f_hop_pur,
        "delta_f_hop": float(f_hop_pur - f_hop_raw),
    }


def microscopic_rho_star(
    params: BarrettKokOpticalParams,
    *,
    alpha_par: float = 2.0,
    local_cnot_error: float = 0.0,
    distillation_mode: str = "werner_twirled_bbpssw",
    t2_s: float = 0.01,
    reset_s: float = 50e-9,
    tol: float = 1e-9,
) -> dict[str, Any]:
    """Solve exact rho*(F0; e_loc, V_HOM, p_dark) via SciPy `brentq` using full Bell-diagonal aging
    `age_channel(bell_channel_total, ...)` and compute minimum excitation rate `f_ex_min_hz`
    (None if unreachable). Tagged `evidence_class='EC-1'`.
    """
    if distillation_mode not in DISTILLATION_MODES:
        raise ValueError(
            f"Unknown distillation_mode {distillation_mode!r}; expected one of {sorted(DISTILLATION_MODES)}"
        )
    p = params.validate()
    a_par = _check_pos(alpha_par, "alpha_par")
    if a_par < 1.0:
        raise ValueError("alpha_par must be >= 1.0")
    e_loc = _check_prob(local_cnot_error, "local_cnot_error")
    t2 = _check_pos(t2_s, "t2_s")
    t_rst = _check_nonneg(reset_s, "reset_s")
    tol_val = _check_pos(tol, "tol")

    herald = compute_barrett_kok_herald(p)
    ch0 = np.asarray(herald.bell_channel_total, dtype=np.float64)

    at_zero = _microscopic_hop_delta(
        ch0, 0.0, alpha_par=a_par, local_cnot_error=e_loc, distillation_mode=distillation_mode
    )

    if at_zero["delta_f_hop"] <= 0.0:
        rho_star = 0.0
    else:
        def fn(x: float) -> float:
            return _microscopic_hop_delta(
                ch0, x, alpha_par=a_par, local_cnot_error=e_loc, distillation_mode=distillation_mode
            )["delta_f_hop"]

        hi = 0.05
        while fn(hi) > 0.0 and hi < 1e6:
            hi *= 2.0
        if fn(hi) > 0.0:
            rho_star = float(hi)
        else:
            rho_star = float(brentq(fn, 0.0, hi, xtol=tol_val, rtol=1e-12))

    tau_raw_star_s = rho_star * t2
    denom_s = tau_raw_star_s * herald.p_gen - t_rst
    f_ex_min_hz: float | None = float(2.0 / denom_s) if (rho_star > 0.0 and denom_s > 0.0) else None

    return {
        "evidence_class": "EC-1",
        "v_hom": herald.v_hom,
        "p_dark": herald.p_dark,
        "eta_arm": herald.eta_arm,
        "emitter_base_fidelity": herald.emitter_base_fidelity,
        "p_gen": herald.p_gen,
        "false_herald_fraction": herald.false_herald_fraction,
        "raw_bell_fidelity": herald.raw_bell_fidelity,
        "bell_channel_bk_only": list(herald.bell_channel_bk_only),
        "bell_channel_total": list(herald.bell_channel_total),
        "alpha_par": a_par,
        "local_cnot_error": e_loc,
        "distillation_mode": distillation_mode,
        "t2_s": t2,
        "reset_s": t_rst,
        "f_pur_zero_rho": at_zero["f_pur"],
        "p_acc_zero_rho": at_zero["p_acc"],
        "delta_f_hop_zero_rho": at_zero["delta_f_hop"],
        "rho_star": rho_star,
        "tau_raw_star_s": tau_raw_star_s,
        "f_ex_min_hz": f_ex_min_hz,
    }


def run_r1_sensitivity_grid() -> dict[str, Any]:
    """Full EC-1 + EC-2 sweep over HOM_VISIBILITY_GRID x DARK_COUNT_PROB_GRID x eta_arm in {0.60, 0.30, 0.15}
    x e_loc in {0.0, 0.002, 0.005} x F_base in {1.00, 0.99, 0.95} x distillation_mode, plus 4Q Qiskit DM
    certification checks.
    """
    eta_targets = (
        (0.60, 0.0),
        (0.30, 10.0 * math.log10(2.0)),
        (0.15, 10.0 * math.log10(4.0)),
    )
    e_loc_grid = (0.0, 0.002, 0.005)
    f_base_grid = (1.00, 0.99, 0.95)
    modes = ("werner_twirled_bbpssw", "raw_nonwerner_bbpssw", "phase_aligned_dejmps")

    ec1_rows: list[dict[str, Any]] = []
    for f_base in f_base_grid:
        for eta_label, extra_loss_db in eta_targets:
            for v_hom in HOM_VISIBILITY_GRID:
                for p_dark in DARK_COUNT_PROB_GRID:
                    params = BarrettKokOpticalParams(
                        v_hom=v_hom,
                        p_dark=p_dark,
                        emission_efficiency=0.75,
                        detector_efficiency=0.80,
                        attenuation_db_per_m=0.0,
                        link_length_m=0.0,
                        extra_arm_loss_db=extra_loss_db,
                        emitter_base_fidelity=f_base,
                    )
                    for e_loc in e_loc_grid:
                        for mode in modes:
                            res = microscopic_rho_star(
                                params,
                                alpha_par=2.0,
                                local_cnot_error=e_loc,
                                distillation_mode=mode,
                                t2_s=0.01,
                                reset_s=50e-9,
                            )
                            res["eta_arm_target"] = eta_label
                            ec1_rows.append(res)

    # Ideal-limit parity verification against frozen dequint_v2.h1_purification.critical_rho_star
    ideal_checks: list[dict[str, Any]] = []
    max_ideal_err = 0.0
    for f_base in (0.70, 0.88, 0.92, 0.95, 0.98, 0.99):
        for e_loc in (0.0, 0.002, 0.005):
            params = BarrettKokOpticalParams(
                v_hom=1.0,
                p_dark=0.0,
                emitter_base_fidelity=f_base,
            )
            micro = microscopic_rho_star(
                params,
                alpha_par=2.0,
                local_cnot_error=e_loc,
                distillation_mode="werner_twirled_bbpssw",
            )
            frozen_r = critical_rho_star(f_base, alpha_par=2.0, local_cnot_error=e_loc)
            err = abs(micro["rho_star"] - frozen_r)
            max_ideal_err = max(max_ideal_err, err)
            if err >= 1e-12:
                raise RuntimeError(
                    f"Ideal limit rho_star mismatch at F={f_base}, e_loc={e_loc}: {err:.3e}"
                )
            ideal_checks.append({
                "evidence_class": "EC-1",
                "emitter_base_fidelity": f_base,
                "local_cnot_error": e_loc,
                "microscopic_rho_star": micro["rho_star"],
                "frozen_rho_star": frozen_r,
                "abs_err": err,
            })

    # EC-2 independent 4-qubit Qiskit DensityMatrix checks across all 3 modes & optical regimes
    ec2_checks: list[dict[str, Any]] = []
    max_ec2_err = 0.0
    test_cases = [
        (1.00, 0.0, 0.0, 0.95, 0.0),
        (0.95, 1e-4, 0.0, 0.99, 0.002),
        (0.90, 0.0, 0.0, 1.00, 0.002),
        (0.90, 5e-4, 10.0 * math.log10(2.0), 0.99, 0.005),
        (0.85, 1e-3, 10.0 * math.log10(4.0), 0.95, 0.05),
    ]
    for v_hom, p_dark, extra_db, f_base, e_loc in test_cases:
        params = BarrettKokOpticalParams(
            v_hom=v_hom,
            p_dark=p_dark,
            attenuation_db_per_m=0.0,
            link_length_m=0.0,
            extra_arm_loss_db=extra_db,
            emitter_base_fidelity=f_base,
        )
        h = compute_barrett_kok_herald(params)
        ch_a = np.asarray(h.bell_channel_total, dtype=np.float64)
        # Age pair a slightly to test asymmetric non-Werner inputs (a != b) as well.
        ch_a_aged = age_channel(ch_a, 1e-4, 0.01)
        ch_b = ch_a
        for mode in modes:
            chk = verify_4q_density_matrix_distillation(
                ch_a_aged, ch_b, local_cnot_error=e_loc, distillation_mode=mode
            )
            chk["v_hom"] = v_hom
            chk["p_dark"] = p_dark
            chk["eta_arm"] = h.eta_arm
            chk["emitter_base_fidelity"] = f_base
            max_ec2_err = max(max_ec2_err, chk["max_bell_error"], chk["p_acc_error"])
            ec2_checks.append(chk)

    # Verify werner_twirled_bbpssw [0] matches frozen bbpssw_noisy to < 1e-12
    for chk in ec2_checks:
        if chk["distillation_mode"] == "werner_twirled_bbpssw":
            fa = chk["channel_a"][0]
            fb = chk["channel_b"][0]
            f_ref, p_ref = bbpssw_noisy(fa, fb, chk["local_cnot_error"])
            if abs(chk["analytic_bell"][0] - f_ref) >= 1e-12 or abs(chk["analytic_p_acc"] - p_ref) >= 1e-12:
                raise RuntimeError("werner_twirled_bbpssw diverged from frozen bbpssw_noisy")

    return {
        "schema_version": "3.0",
        "critique_id": "R-NPJ-1",
        "evidence_classes": ["EC-1", "EC-2"],
        "ec1_row_count": len(ec1_rows),
        "ec1_ideal_limit_max_err": max_ideal_err,
        "ec1_ideal_limit_checks": ideal_checks,
        "ec1_sensitivity_rows": ec1_rows,
        "ec2_check_count": len(ec2_checks),
        "ec2_max_abs_err": max_ec2_err,
        "ec2_qiskit_dm_checks": ec2_checks,
    }


class MicroscopicPurificationNetwork(PurificationGateNetwork):
    """Composes/subclasses frozen `dequint_v2.h1_purification.PurificationGateNetwork` (zero edits to src/)
    replacing raw heralding `(p_gen, bell_channel_total)` with exact `compute_barrett_kok_herald(optical_params)`
    so `EC-3` confirm-seed runs faithfully capture both HOM fidelity shift and dark-count false-herald p_gen shift.
    """

    def __init__(
        self,
        h1_config: H1Config,
        optical_params: BarrettKokOpticalParams,
        requests: list[Request],
        seed: int,
        run_id: str = "r1",
        trace: bool = False,
        *,
        distillation_mode: str = "werner_twirled_bbpssw",
    ) -> None:
        if distillation_mode not in DISTILLATION_MODES:
            raise ValueError(
                f"Unknown distillation_mode {distillation_mode!r}; expected one of {sorted(DISTILLATION_MODES)}"
            )
        super().__init__(h1_config, requests, seed, run_id=run_id, trace=trace)
        self.optical_params = optical_params.validate()
        self.distillation_mode = distillation_mode
        self.herald = compute_barrett_kok_herald(self.optical_params)
        self.p_gen_micro = float(self.herald.p_gen)
        self.raw_bell_channel = np.asarray(self.herald.bell_channel_total, dtype=np.float64)
        self.expected_pair_s_micro = (
            self.config.attempt_s / self.p_gen_micro if self.p_gen_micro > 0.0 else float("inf")
        )
        # Recompute exact shifted coherence boundary rho*(F0; e_loc, V_HOM, p_dark) using controller T2.
        rho_info = microscopic_rho_star(
            self.optical_params,
            alpha_par=self.alpha_par,
            local_cnot_error=self.h1_config.local_cnot_error,
            distillation_mode=self.distillation_mode,
            t2_s=self.t2_controller_s,
            reset_s=self.config.reset_s,
        )
        self.rho_star = float(rho_info["rho_star"])

    def _raw_pair(self, edge, job, phase: str):
        gateway, _ = edge
        for attempt in range(self.config.max_attempts):
            job.counters["epr_attempts"] += 1
            intermediate_at = None
            for round_index in range(2):
                interval = 1.0 / self.config.excitation_rate_hz + self.config.reset_s / 2.0
                interval += self.config.link_length_m / (2.0 * 2e8)
                if not (yield from self._pause(interval, job)):
                    return None
                signals = [
                    self.kernel.spawn(
                        self._send(
                            gateway,
                            endpoint,
                            self.config.herald_bits,
                            job,
                            f"herald:{phase}:{round_index}",
                        )
                    )
                    for endpoint in edge
                ]
                acknowledged = yield self.kernel.all(signals)
                if not all(acknowledged):
                    return None
                if round_index == 0:
                    intermediate_at = self.kernel.now
            accepted = self.streams.random(job.owner, "epr", edge, phase) < self.p_gen_micro
            self.emit(
                job.owner,
                "complete_epr_attempt",
                edge=edge,
                phase=phase,
                attempt=attempt,
                accepted=accepted,
            )
            if accepted:
                job.counters["raw_pairs"] += 1
                expires_s = intermediate_at + self.config.memory_cutoff_s
                if self.kernel.now > expires_s:
                    job.reason = "pair_expired_during_generation"
                    self.emit(job.owner, "pair_expired_during_generation", edge=edge)
                    return None
                channel = age_channel(
                    self.raw_bell_channel,
                    2.0 * (self.kernel.now - intermediate_at),
                    self.config.memory_t2_s,
                )
                return self._new_pair(channel, job, expires_s)
            if self.kernel.now >= job.request.deadline_s:
                return None
        job.reason = "epr_attempt_bound"
        return None

    def _prepare_level(self, level: int, edge, job, phase: str, parallel: bool = False):
        if level == 0:
            return (yield from self._raw_pair(edge, job, phase))
        for _ in range(self.config.max_attempts):
            if parallel and level == 1:
                pair_results = yield self.kernel.all([
                    self.kernel.spawn(self._raw_pair(edge, job, f"{phase}:p0")),
                    self.kernel.spawn(self._raw_pair(edge, job, f"{phase}:p1")),
                ])
                first, second = pair_results[0], pair_results[1]
                if first is None or second is None:
                    if first is not None and first.pair_id in self.pairs.ready:
                        self._consume(first, job, "aborted_purification")
                    if second is not None and second.pair_id in self.pairs.ready:
                        self._consume(second, job, "aborted_purification")
                    return None
            else:
                first = yield from self._prepare_level(level - 1, edge, job, phase, parallel=False)
                if first is None:
                    return None
                second = yield from self._prepare_level(level - 1, edge, job, phase, parallel=False)
                if second is None:
                    self._consume(first, job, "aborted_purification")
                    return None
            if not (yield from self._pause_pair(self.config.purification_local_s, job, [first, second])):
                self._consume(first, job, "aborted_purification")
                self._consume(second, job, "aborted_purification")
                return None
            a = age_channel(
                first.channel,
                2.0 * (self.kernel.now - first.created_s),
                self.config.memory_t2_s,
            )
            b = age_channel(
                second.channel,
                2.0 * (self.kernel.now - second.created_s),
                self.config.memory_t2_s,
            )
            self.emit(
                job.owner,
                "distillation_inputs",
                first_id=first.pair_id,
                second_id=second.pair_id,
                first_fidelity=float(a[0]),
                second_fidelity=float(b[0]),
                distillation_mode=self.distillation_mode,
            )
            out_ch, probability = bbpssw_bell_diagonal_noisy(
                a,
                b,
                local_cnot_error=self.h1_config.local_cnot_error,
                distillation_mode=self.distillation_mode,
            )
            fidelity = float(out_ch[0])
            self._consume(first, job, "purification_input")
            self._consume(second, job, "purification_input")
            measured_at = self.kernel.now
            job.counters["purification_attempts"] += 1
            if not (
                yield from self._send(
                    edge[0],
                    edge[1],
                    2 + self.config.correction_header_bits,
                    job,
                    f"purification:{phase}",
                )
            ):
                return None
            accepted = (
                self.streams.random(job.owner, "purification", edge, phase, level) < probability
            )
            self.emit(
                job.owner,
                "purification",
                level=level,
                accepted=accepted,
                probability=probability,
                output_fidelity=fidelity,
            )
            if accepted:
                job.counters["purification_accepts"] += 1
                expires_s = min(first.expires_s, second.expires_s)
                if self.kernel.now > expires_s:
                    job.reason = "pair_expired_during_purification"
                    return None
                post_ch = (
                    werner_channel(fidelity)
                    if self.distillation_mode == "werner_twirled_bbpssw"
                    else out_ch
                )
                channel = age_channel(
                    post_ch,
                    2.0 * (self.kernel.now - measured_at),
                    self.config.memory_t2_s,
                )
                return self._new_pair(channel, job, expires_s)
        job.reason = "purification_attempt_bound"
        return None

    def _edge_rho_eff(self, edge) -> tuple[float, float]:
        generator = self.pool if self.pool is not None else self.generators[edge]
        q_e = (generator.used + generator.waiting_units) / generator.capacity
        tau_raw = self.expected_pair_s_micro
        if not math.isfinite(tau_raw):
            return float("inf"), q_e
        rho_eff = (tau_raw / self.t2_controller_s) * (1.0 + q_e)
        return rho_eff, q_e

    def _edge_purified_channel_params(self) -> tuple[np.ndarray, float, float]:
        tau_raw = self.expected_pair_s_micro
        if not math.isfinite(tau_raw):
            return werner_channel(0.25), 0.0, float("inf")
        raw_born = age_channel(
            self.raw_bell_channel,
            2.0 / self.config.excitation_rate_hz,
            self.t2_controller_s,
        )
        pair1_wait = (self.alpha_par - 1.0) * tau_raw + self.config.purification_local_s
        first_ch = age_channel(raw_born, 2.0 * pair1_wait, self.t2_controller_s)
        out_ch, p_acc = bbpssw_bell_diagonal_noisy(
            first_ch,
            raw_born,
            local_cnot_error=self.h1_config.local_cnot_error,
            distillation_mode=self.distillation_mode,
        )
        post_ch = (
            werner_channel(float(out_ch[0]))
            if self.distillation_mode == "werner_twirled_bbpssw"
            else out_ch
        )
        cl_pur_s = (
            self.config.wired_router_cycles
            + math.ceil((2 + self.config.correction_header_bits) / self.config.wired_width_bits)
        ) / self.config.wired_clock_hz + self.config.link_length_m / 2e8
        tau_pur = (self.alpha_par * tau_raw + self.config.purification_local_s + cl_pur_s) / p_acc
        return post_ch, float(p_acc), float(tau_pur)

    def _edge_purified_params(self) -> tuple[float, float, float]:
        post_ch, p_acc, tau_pur = self._edge_purified_channel_params()
        return float(post_ch[0]), p_acc, tau_pur

    def _expected_path_h0(self, path) -> float:
        base = self.expected_pair_s_micro
        if not math.isfinite(base):
            return float("inf")
        total = 0.0
        for a, b in zip(path, path[1:]):
            generator = self.pool if self.pool is not None else self.generators[edge_key(a, b)]
            queue = (generator.used + generator.waiting_units) / generator.capacity
            memory_queue = max(
                max(
                    0.0,
                    (
                        self.cores[n].memories.used
                        + self.cores[n].memories.waiting_units
                        + 1
                        - self.cores[n].memories.capacity
                    )
                    / self.cores[n].memories.capacity,
                )
                for n in (a, b)
            )
            total += base * (1.0 + queue + memory_queue) + self.config.teleport_s
            total += self.fabric.estimated_wait(a, b, self.config.control_bits)
        return total

    def _estimate_h0(self, job, meeting) -> tuple[float, float]:
        paths = [xy_path(operand.position, meeting) for operand in job.operands]
        travel = max(self._expected_path_h0(path) for path in paths)
        gate_queue = self.cores[meeting].gate.used + self.cores[meeting].gate.waiting_units
        before_gate = travel + gate_queue * self.config.gate_s
        elapsed = before_gate + self.config.gate_s
        if self.config.placement == "restored":
            elapsed += travel
        if not math.isfinite(elapsed):
            return elapsed, 0.0
        elementary = age_channel(
            self.raw_bell_channel,
            2.0 / self.config.excitation_rate_hz,
            self.config.memory_t2_s,
        )
        elementary = compose_pauli(elementary, self.teleport_noise)
        channels = []
        for path in paths:
            channel = identity_channel()
            for _ in path[1:]:
                channel = compose_pauli(channel, elementary)
            channels.append(age_channel(channel, before_gate, self.config.memory_t2_s))
        posts = [
            age_channel(identity_channel(), self.config.gate_s, self.config.memory_t2_s)
            for _ in range(2)
        ]
        if self.config.placement == "restored":
            for index, path in enumerate(paths):
                for _ in path[1:]:
                    posts[index] = compose_pauli(posts[index], elementary)
                posts[index] = age_channel(posts[index], travel, self.config.memory_t2_s)
        quality = gate_process_fidelity(
            *channels, self.config.gate_pauli_error, post_a=posts[0], post_b=posts[1]
        )
        return elapsed, quality

    def _estimate_adaptive(self, job, meeting, *, allow_purify: bool) -> tuple[float, float, bool]:
        tau_raw = self.expected_pair_s_micro
        if not math.isfinite(tau_raw):
            return float("inf"), 0.0, False

        pur_ch, _, tau_pur = self._edge_purified_channel_params()
        elem_raw = compose_pauli(
            age_channel(
                self.raw_bell_channel,
                2.0 / self.config.excitation_rate_hz,
                self.t2_controller_s,
            ),
            self.teleport_noise,
        )
        elem_pur = compose_pauli(pur_ch, self.teleport_noise)

        paths = [xy_path(operand.position, meeting) for operand in job.operands]
        path_times: list[float] = []
        path_channels: list[np.ndarray] = []
        any_purified = False

        for path in paths:
            t_path = 0.0
            ch = identity_channel()
            for a, b in zip(path, path[1:]):
                edge = edge_key(a, b)
                rho_eff, q_e = self._edge_rho_eff(edge)
                use_pur = bool(allow_purify and rho_eff < self.rho_star)
                if use_pur:
                    any_purified = True
                rounds_e = 1 if use_pur else 0
                mem_req = 2**rounds_e
                mem_q = max(
                    max(
                        0.0,
                        (
                            self.cores[n].memories.used
                            + self.cores[n].memories.waiting_units
                            + mem_req
                            - self.cores[n].memories.capacity
                        )
                        / self.cores[n].memories.capacity,
                    )
                    for n in (a, b)
                )
                service_s = tau_pur if use_pur else tau_raw
                t_path += service_s + tau_raw * (q_e + mem_q) + self.config.teleport_s
                t_path += self.fabric.estimated_wait(a, b, self.config.control_bits)
                ch = compose_pauli(ch, elem_pur if use_pur else elem_raw)
            path_times.append(t_path)
            path_channels.append(ch)

        travel = max(path_times) if path_times else 0.0
        gate_queue = self.cores[meeting].gate.used + self.cores[meeting].gate.waiting_units
        before_gate = travel + gate_queue * self.config.gate_s
        elapsed = before_gate + self.config.gate_s
        if self.config.placement == "restored":
            elapsed += travel

        aged_inputs = [
            age_channel(ch, before_gate, self.t2_controller_s) for ch in path_channels
        ]
        posts = [
            age_channel(identity_channel(), self.config.gate_s, self.t2_controller_s)
            for _ in range(2)
        ]
        if self.config.placement == "restored":
            for idx, ch in enumerate(path_channels):
                posts[idx] = age_channel(
                    compose_pauli(posts[idx], ch), travel, self.t2_controller_s
                )
        quality = gate_process_fidelity(
            aged_inputs[0],
            aged_inputs[1],
            self.config.gate_pauli_error,
            post_a=posts[0],
            post_b=posts[1],
        )
        return float(elapsed), float(quality), any_purified

    def _select_hop_rounds(self, edge, job, purify_planned: bool) -> int:
        mode = self.h1_config.mode
        if mode in {"always_raw", "admission_only"}:
            return 0
        if mode == "always_purify":
            return 1
        if not purify_planned:
            return 0
        rho_eff, q_e = self._edge_rho_eff(edge)
        if rho_eff >= self.rho_star:
            return 0
        _, _, tau_pur = self._edge_purified_params()
        est_hop_pur = tau_pur + self.expected_pair_s_micro * q_e + self.config.teleport_s
        rem_now = job.request.deadline_s - self.kernel.now
        if rem_now < self.h1_config.slack_multiplier_kappa * est_hop_pur:
            return 0
        return 1

    def run(self) -> dict[str, Any]:
        result = super().run()
        summary = result["summary"]
        summary["rho_base"] = (
            self.expected_pair_s_micro / self.config.memory_t2_s
            if math.isfinite(self.expected_pair_s_micro)
            else None
        )
        summary["optical_params"] = self.optical_params.to_dict()
        summary["v_hom"] = self.optical_params.v_hom
        summary["p_dark"] = self.optical_params.p_dark
        summary["eta_arm"] = self.herald.eta_arm
        summary["emitter_base_fidelity"] = self.optical_params.emitter_base_fidelity
        summary["distillation_mode"] = self.distillation_mode
        summary["p_gen_micro"] = self.p_gen_micro
        summary["false_herald_fraction"] = self.herald.false_herald_fraction
        summary["raw_bell_fidelity_micro"] = self.herald.raw_bell_fidelity
        summary["bell_channel_total"] = list(self.herald.bell_channel_total)
        return result


__all__ = [
    "HOM_VISIBILITY_GRID",
    "DARK_COUNT_PROB_GRID",
    "DISTILLATION_MODES",
    "BarrettKokOpticalParams",
    "MicroscopicHeraldResult",
    "compute_barrett_kok_herald",
    "bbpssw_bell_diagonal_noisy",
    "verify_4q_density_matrix_distillation",
    "microscopic_rho_star",
    "run_r1_sensitivity_grid",
    "MicroscopicPurificationNetwork",
]
