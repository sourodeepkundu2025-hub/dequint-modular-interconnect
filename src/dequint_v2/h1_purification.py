"""H1: Coherence-budgeted adaptive BBPSSW purification and deadline-aware admission gate.

Evidence classes:
- EC-1: Exact analytical single-hop fidelity boundary rho*(F0; e_loc).
- EC-2: Exact noisy bilateral-CNOT BBPSSW output fidelity and acceptance probability.
- EC-3: Resource-aware SeQUeNCe Timeline discrete-event simulation over frozen H0 primitives.
"""

from __future__ import annotations

import math
import time
from dataclasses import asdict, dataclass
from numbers import Real
from typing import Any

import numpy as np
from scipy.optimize import brentq

from dequint.config import ModelConfig
from dequint.kernel import FifoResource, Kernel
from dequint.network import EPRGenTable, Job, Operand, QuantumCore
from dequint.quantum import (
    age_channel,
    bbpssw,
    compose_pauli,
    gate_process_fidelity,
    identity_channel,
    pauli_depolarizing,
    werner_channel,
)
from dequint.routing import (
    edge_key,
    geodesic_meetings,
    manhattan,
    mesh_edges,
    minimax_meeting,
    nodes,
    paper_meeting,
    xy_path,
)
from dequint.transport import ClassicalFabric
from dequint.workload import RandomStreams, Request, workload_hash

from dequint_v2.stats import verify_all_offered_denominators

H1_MODES: frozenset[str] = frozenset({
    "always_raw",
    "always_purify",
    "coherence_gate_only",
    "admission_only",
    "joint_gate_plus_admission",
})


def _check_prob(value: float, name: str) -> float:
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, Real):
        raise ValueError(f"{name} must be a real number")
    val = float(value)
    if not math.isfinite(val) or not (0.0 <= val <= 1.0):
        raise ValueError(f"{name} must be finite and in [0, 1], got {value!r}")
    return val


def _check_nonneg(value: float, name: str) -> float:
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, Real):
        raise ValueError(f"{name} must be a real number")
    val = float(value)
    if not math.isfinite(val) or val < 0.0:
        raise ValueError(f"{name} must be finite and >= 0, got {value!r}")
    return val


def _check_pos(value: float, name: str) -> float:
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, Real):
        raise ValueError(f"{name} must be a real number")
    val = float(value)
    if not math.isfinite(val) or val <= 0.0:
        raise ValueError(f"{name} must be finite and > 0, got {value!r}")
    return val


@dataclass(frozen=True)
class H1Config:
    base: ModelConfig
    mode: str = "joint_gate_plus_admission"
    local_cnot_error: float = 0.0
    slack_multiplier_kappa: float = 1.3
    fidelity_shed_tol: float = 0.05
    deadline_shed_gamma: float = 1.00
    fidelity_purify_margin: float = 0.01
    t2_calibration_scale: float = 1.0
    parallel_pair_servers: bool = False

    def validate(self) -> H1Config:
        self.base.validate()
        if self.mode not in H1_MODES:
            raise ValueError(f"Unknown H1 mode {self.mode!r}; expected one of {sorted(H1_MODES)}")
        _check_prob(self.local_cnot_error, "local_cnot_error")
        _check_pos(self.slack_multiplier_kappa, "slack_multiplier_kappa")
        _check_prob(self.fidelity_shed_tol, "fidelity_shed_tol")
        _check_pos(self.deadline_shed_gamma, "deadline_shed_gamma")
        _check_prob(self.fidelity_purify_margin, "fidelity_purify_margin")
        _check_pos(self.t2_calibration_scale, "t2_calibration_scale")
        if self.mode in {"always_purify", "coherence_gate_only", "joint_gate_plus_admission"}:
            if self.base.communication_memories < 2:
                raise ValueError("Purification modes require communication_memories >= 2")
        return self

    @property
    def alpha_par(self) -> float:
        return 1.5 if (self.parallel_pair_servers or self.base.link_servers >= 2) else 2.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "base": self.base.to_dict(),
            "mode": self.mode,
            "local_cnot_error": self.local_cnot_error,
            "slack_multiplier_kappa": self.slack_multiplier_kappa,
            "fidelity_shed_tol": self.fidelity_shed_tol,
            "deadline_shed_gamma": self.deadline_shed_gamma,
            "fidelity_purify_margin": self.fidelity_purify_margin,
            "t2_calibration_scale": self.t2_calibration_scale,
            "parallel_pair_servers": self.parallel_pair_servers,
        }


def bbpssw_noisy(
    fidelity_a: float,
    fidelity_b: float | None = None,
    local_cnot_error: float = 0.0,
) -> tuple[float, float]:
    """Return (accepted_phi_plus_fidelity, acceptance_probability) for two Werner inputs under exact
    independent two-qubit depolarizing noise `(1 - e_loc) * II + (e_loc / 15) * sum_{P != II} P`
    applied immediately after EACH of the two bilateral CNOTs (`CX(A0, A1)` on Alice and `CX(B0, B1)`
    on Bob).

    Matches `dequint.quantum.bbpssw` when `local_cnot_error == 0.0` and exact 4-qubit density-matrix
    evolution to < 1e-12 for all `local_cnot_error in [0, 1]`.
    """
    a = _check_prob(fidelity_a, "fidelity_a")
    b = a if fidelity_b is None else _check_prob(fidelity_b, "fidelity_b")
    e = _check_prob(local_cnot_error, "local_cnot_error")

    if e == 0.0:
        return bbpssw(a, b)

    qa = (1.0 - a) / 3.0
    qb = (1.0 - b) / 3.0
    p_acc_ideal = (a + qa) * (b + qb) + 4.0 * qa * qb
    p_good_ideal = a * b + qa * qb

    # Two independent 2Q depolarizing channels (Alice CX and Bob CX) convolve in the 4-qubit
    # Bell-diagonal basis to an exact depolarizing contraction factor lambda^2 = (1 - 16 e / 15)^2.
    lam = 1.0 - (16.0 / 15.0) * e
    lam2 = lam * lam
    p_acc = lam2 * p_acc_ideal + 0.5 * (1.0 - lam2)
    p_good = lam2 * p_good_ideal + 0.125 * (1.0 - lam2)
    return float(p_good / p_acc), float(p_acc)


def _pz(x: float) -> float:
    return -0.5 * math.expm1(-x)


def net_hop_fidelity_delta(
    raw_bell_fidelity: float,
    rho: float,
    *,
    alpha_par: float = 2.0,
    local_cnot_error: float = 0.0,
) -> dict[str, float]:
    """Exact EC-1 analytical 1-hop fidelity comparison (F_hop_pur - F_hop_raw) as a function of
    dimensionless rho = E[T_raw] / T2.
    """
    f0 = _check_prob(raw_bell_fidelity, "raw_bell_fidelity")
    r = _check_nonneg(rho, "rho")
    a_par = _check_pos(alpha_par, "alpha_par")
    if a_par < 1.0:
        raise ValueError("alpha_par must be >= 1.0")
    e_loc = _check_prob(local_cnot_error, "local_cnot_error")

    # Pair 1 ages at both endpoints while Pair 2 is generated (expected wait = (alpha_par - 1) * tau_raw).
    p_wait1 = _pz(2.0 * (a_par - 1.0) * r)
    f1_aged = f0 * (1.0 - p_wait1) + ((1.0 - f0) / 3.0) * p_wait1

    f_pur, p_acc = bbpssw_noisy(f1_aged, f0, e_loc)
    rho_pur = (a_par * r) / p_acc

    p_raw = _pz(r)
    p_pur = _pz(rho_pur)
    f_hop_raw = f0 * (1.0 - p_raw) + ((1.0 - f0) / 3.0) * p_raw
    f_hop_pur = f_pur * (1.0 - p_pur) + ((1.0 - f_pur) / 3.0) * p_pur
    delta_f_hop = f_hop_pur - f_hop_raw

    return {
        "f1_aged": float(f1_aged),
        "f_pur": float(f_pur),
        "p_acc": float(p_acc),
        "f_hop_raw": float(f_hop_raw),
        "f_hop_pur": float(f_hop_pur),
        "delta_f_hop": float(delta_f_hop),
    }


def critical_rho_star(
    raw_bell_fidelity: float,
    *,
    alpha_par: float = 2.0,
    local_cnot_error: float = 0.0,
    tol: float = 1e-9,
) -> float:
    """Exact root rho* > 0 where delta_f_hop(F0, rho*) == 0 (returns 0.0 if purification never beats raw)."""
    f0 = _check_prob(raw_bell_fidelity, "raw_bell_fidelity")
    a_par = _check_pos(alpha_par, "alpha_par")
    if a_par < 1.0:
        raise ValueError("alpha_par must be >= 1.0")
    e_loc = _check_prob(local_cnot_error, "local_cnot_error")
    tol_val = _check_pos(tol, "tol")

    d0 = net_hop_fidelity_delta(f0, 0.0, alpha_par=a_par, local_cnot_error=e_loc)["delta_f_hop"]
    if d0 <= 0.0:
        return 0.0

    def fn(x: float) -> float:
        return net_hop_fidelity_delta(f0, x, alpha_par=a_par, local_cnot_error=e_loc)["delta_f_hop"]

    hi = 0.05
    while fn(hi) > 0.0:
        hi *= 2.0
        if hi > 1e6:
            return float(hi)

    root = brentq(fn, 0.0, hi, xtol=tol_val, rtol=1e-12)
    return float(root)


class PurificationGateNetwork:
    """SeQUeNCe Timeline discrete-event simulator implementing all 5 H1 ablation modes over frozen H0 primitives."""

    def __init__(
        self,
        config: H1Config,
        requests: list[Request],
        seed: int,
        run_id: str = "h1",
        trace: bool = False,
    ) -> None:
        self.h1_config = config.validate()
        self.config = self.h1_config.base
        if not requests:
            raise ValueError("Empty experiment workload")
        valid = set(nodes(self.config.mesh_side))
        if any(
            r.source not in valid or r.destination not in valid or r.deadline_s <= r.arrival_s
            for r in requests
        ):
            raise ValueError("Workload violates the topology or deadline contract")
        if len({r.request_id for r in requests}) != len(requests):
            raise ValueError("Duplicate request identifier")

        self.requests = requests
        self.seed = int(seed)
        self.run_id = str(run_id)
        self.horizon_s = max(r.deadline_s for r in requests) + 1e-6
        self.kernel = Kernel(self.horizon_s, self.config.max_events)
        self.streams = RandomStreams(self.seed)
        self.cores = {
            n: QuantumCore(self.kernel, n, self.config.communication_memories) for n in valid
        }
        self.generators = {
            edge: FifoResource(self.kernel, f"bsm:{edge}", self.config.link_servers)
            for edge in mesh_edges(self.config.mesh_side)
        }
        self.pool = (
            FifoResource(self.kernel, "pooled_bsm", self.config.pooled_servers)
            if self.config.pooled_servers
            else None
        )
        self.pairs = EPRGenTable()
        self.trace_enabled = bool(trace)
        self.events: list[dict[str, Any]] = []
        self.rows: list[dict[str, Any]] = []
        self.fabric = ClassicalFabric(self.kernel, self.config, self.streams, self.emit)
        self.teleport_noise = pauli_depolarizing(self.config.teleport_pauli_error)

        # Controller uses calibrated T2 estimate; plant physics ALWAYS uses self.config.memory_t2_s.
        self.t2_controller_s = self.config.memory_t2_s * self.h1_config.t2_calibration_scale
        self.alpha_par = self.h1_config.alpha_par
        self.rho_star = critical_rho_star(
            self.config.raw_bell_fidelity,
            alpha_par=self.alpha_par,
            local_cnot_error=self.h1_config.local_cnot_error,
        )

    def emit(self, owner: str, action: str, **fields: Any) -> None:
        if self.trace_enabled:
            self.events.append({
                "run_id": self.run_id,
                "seed": self.seed,
                "request_id": owner,
                "time_s": self.kernel.now,
                "action": action,
                **fields,
            })

    def _pause(self, duration: float, job: Job):
        remaining = job.request.deadline_s - self.kernel.now
        if remaining <= 0:
            job.reason = "deadline"
            return False
        yield self.kernel.delay(min(duration, remaining))
        if duration > remaining + 1e-12:
            job.reason = "deadline"
            return False
        return True

    def _acquire(self, resource: FifoResource, job: Job, amount: int = 1):
        before = self.kernel.now
        lease = yield resource.request(job.owner, job.request.deadline_s, amount)
        waited = self.kernel.now - before
        job.counters["quantum_queue_wait_s"] += waited
        self.emit(
            job.owner,
            "resource_admission",
            resource=resource.name,
            amount=amount,
            wait_s=waited,
            admitted=lease is not None,
        )
        if lease is None:
            job.reason = "resource_deadline"
        return lease

    def _send(self, source, destination, bits: int, job: Job, tag: str):
        result = yield from self.fabric.send(
            source, destination, bits, job.request.deadline_s, job.owner, tag
        )
        if not result:
            job.reason = f"classical_unconfirmed:{tag}"
        return result

    def _new_pair(self, channel: np.ndarray, job: Job, expires_s: float):
        pair = self.pairs.allocate(channel, self.kernel.now, job.owner, expires_s)
        self.emit(job.owner, "pair_ready", pair_id=pair.pair_id, bell_fidelity=float(channel[0]))
        return pair

    def _pause_pair(self, duration: float, job: Job, pairs):
        remaining = min(pair.expires_s for pair in pairs) - self.kernel.now
        if remaining < 0:
            job.reason = "pair_expired"
            return False
        if not (yield from self._pause(min(duration, remaining), job)):
            return False
        if duration > remaining + 1e-12:
            job.reason = "pair_expired"
            return False
        return True

    def _consume(self, pair, job: Job, reason: str) -> None:
        self.pairs.consume(pair, job.owner)
        self.emit(job.owner, "pair_consumed", pair_id=pair.pair_id, reason=reason)

    def _raw_pair(self, edge, job: Job, phase: str):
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
            accepted = self.streams.random(job.owner, "epr", edge, phase) < self.config.generation_success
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
                    werner_channel(self.config.raw_bell_fidelity),
                    2.0 * (self.kernel.now - intermediate_at),
                    self.config.memory_t2_s,
                )
                return self._new_pair(channel, job, expires_s)
            if self.kernel.now >= job.request.deadline_s:
                return None
        job.reason = "epr_attempt_bound"
        return None

    def _prepare_level(self, level: int, edge, job: Job, phase: str, parallel: bool = False):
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
                "ideal_werner_input_twirl",
                first_id=first.pair_id,
                second_id=second.pair_id,
                first_fidelity=float(a[0]),
                second_fidelity=float(b[0]),
            )
            fidelity, probability = bbpssw_noisy(
                float(a[0]), float(b[0]), self.h1_config.local_cnot_error
            )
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
                channel = age_channel(
                    werner_channel(fidelity),
                    2.0 * (self.kernel.now - measured_at),
                    self.config.memory_t2_s,
                )
                return self._new_pair(channel, job, expires_s)
        job.reason = "purification_attempt_bound"
        return None

    def _edge_rho_eff(self, edge) -> tuple[float, float]:
        """Return (rho_eff, queue_factor) on edge using observable resource state and calibrated T2."""
        generator = self.pool if self.pool is not None else self.generators[edge]
        q_e = (generator.used + generator.waiting_units) / generator.capacity
        tau_raw = self.config.expected_pair_s
        if not math.isfinite(tau_raw):
            return float("inf"), q_e
        rho_eff = (tau_raw / self.t2_controller_s) * (1.0 + q_e)
        return rho_eff, q_e

    def _edge_purified_params(self) -> tuple[float, float, float]:
        """Observable controller estimate of (f_pur_born, p_acc, tau_pur_service_s) using calibrated T2."""
        tau_raw = self.config.expected_pair_s
        if not math.isfinite(tau_raw):
            return 0.25, 0.0, float("inf")
        raw_born = age_channel(
            werner_channel(self.config.raw_bell_fidelity),
            2.0 / self.config.excitation_rate_hz,
            self.t2_controller_s,
        )
        f_second = float(raw_born[0])
        pair1_wait = (self.alpha_par - 1.0) * tau_raw + self.config.purification_local_s
        f_first = float(age_channel(raw_born, 2.0 * pair1_wait, self.t2_controller_s)[0])
        f_pur, p_acc = bbpssw_noisy(f_first, f_second, self.h1_config.local_cnot_error)
        cl_pur_s = (
            self.config.wired_router_cycles
            + math.ceil((2 + self.config.correction_header_bits) / self.config.wired_width_bits)
        ) / self.config.wired_clock_hz + self.config.link_length_m / 2e8
        tau_pur = (self.alpha_par * tau_raw + self.config.purification_local_s + cl_pur_s) / p_acc
        return float(f_pur), float(p_acc), float(tau_pur)

    def _expected_path_h0(self, path) -> float:
        """Exact frozen H0 `_expected_path` for bit-for-bit parity on always_raw / always_purify."""
        base = self.config.expected_pair_s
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

    def _estimate_h0(self, job: Job, meeting) -> tuple[float, float]:
        """Exact frozen H0 `_estimate` used in always_raw and always_purify modes."""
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
            werner_channel(self.config.raw_bell_fidelity),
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

    def _estimate_adaptive(self, job: Job, meeting, *, allow_purify: bool) -> tuple[float, float, bool]:
        """Observable-state critical-path latency and CNOT process fidelity estimate using calibrated T2.

        When `allow_purify=True`, edges with `rho_eff(e) < rho_star` are priced with 1-round noisy
        BBPSSW channel and expected preparation time; edges with `rho_eff(e) >= rho_star` stay raw.
        Returns `(elapsed_s, process_fidelity, any_purified_edge)`.
        """
        tau_raw = self.config.expected_pair_s
        if not math.isfinite(tau_raw):
            return float("inf"), 0.0, False

        f_pur, _, tau_pur = self._edge_purified_params()
        elem_raw = compose_pauli(
            age_channel(
                werner_channel(self.config.raw_bell_fidelity),
                2.0 / self.config.excitation_rate_hz,
                self.t2_controller_s,
            ),
            self.teleport_noise,
        )
        elem_pur = compose_pauli(werner_channel(f_pur), self.teleport_noise)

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

    def _candidate_meetings(self, job: Job) -> list[tuple[int, int]]:
        a, b = job.request.source, job.request.destination
        if self.config.policy == "hh":
            return [b]
        if self.config.policy == "paper_midpoint":
            return [paper_meeting(a, b)]
        if self.config.policy == "midpoint":
            return [minimax_meeting(a, b, self.config.mesh_side)]
        return geodesic_meetings(a, b, self.config.mesh_side)

    def _plan_job(
        self, job: Job
    ) -> tuple[bool, tuple[int, int], float | None, float | None, bool]:
        """Plan meeting, admission decision, and purification permission using observable state only.

        Returns `(admitted, meeting, predicted_latency_s, predicted_fidelity, purify_planned)`.
        """
        mode = self.h1_config.mode
        a, b = job.request.source, job.request.destination

        # Exact H0 meeting selection for baseline arms (bit-for-bit parity on always_raw & C10).
        if mode in {"always_raw", "always_purify"}:
            if self.config.policy == "hh":
                return True, b, None, None, (mode == "always_purify")
            if self.config.policy == "paper_midpoint":
                return True, paper_meeting(a, b), None, None, (mode == "always_purify")
            if self.config.policy == "midpoint":
                return (
                    True,
                    minimax_meeting(a, b, self.config.mesh_side),
                    None,
                    None,
                    (mode == "always_purify"),
                )
            weight = self.config.quality_weight_s if self.config.policy == "adaptive" else 0.0
            cands = []
            for m in geodesic_meetings(a, b, self.config.mesh_side):
                elapsed, quality = self._estimate_h0(job, m)
                cands.append((elapsed + weight * (1.0 - quality), elapsed, -quality, m))
            _, elapsed, neg_q, meeting = min(cands)
            return (
                True,
                meeting,
                elapsed if math.isfinite(elapsed) else None,
                -neg_q,
                (mode == "always_purify"),
            )

        t_rem = job.request.deadline_s - self.kernel.now
        f_min = self.config.minimum_process_fidelity
        kappa = self.h1_config.slack_multiplier_kappa
        shed_tol = self.h1_config.fidelity_shed_tol
        dl_gamma = self.h1_config.deadline_shed_gamma
        pur_margin = self.h1_config.fidelity_purify_margin
        weight = self.config.quality_weight_s if self.config.policy == "adaptive" else 0.0
        use_pur_gate = mode in {"coherence_gate_only", "joint_gate_plus_admission"}
        use_admission = mode in {"admission_only", "joint_gate_plus_admission"}

        candidates = self._candidate_meetings(job)
        evals: list[dict[str, Any]] = []
        for m in candidates:
            t0, f0_est, _ = self._estimate_adaptive(job, m, allow_purify=False)
            if use_pur_gate:
                t1, f1_est, any_pur = self._estimate_adaptive(job, m, allow_purify=True)
            else:
                t1, f1_est, any_pur = t0, f0_est, False

            # Rule 2: Coherence-budgeted purification selection.
            select_pur = bool(
                use_pur_gate
                and any_pur
                and (f0_est < f_min + pur_margin)
                and (f1_est > f0_est)
                and (t_rem >= kappa * t1)
            )
            t_sel = t1 if select_pur else t0
            f_sel = f1_est if select_pur else f0_est

            # Best achievable fidelity for Rule 1 admission check (within deadline tolerance).
            if use_pur_gate and any_pur and t1 <= dl_gamma * t_rem:
                f_best = max(f0_est, f1_est)
            else:
                f_best = f0_est

            evals.append({
                "meeting": m,
                "t0": t0,
                "f0": f0_est,
                "t1": t1,
                "f1": f1_est,
                "any_pur": any_pur,
                "select_pur": select_pur,
                "t_sel": t_sel,
                "f_sel": f_sel,
                "f_best": f_best,
            })

        # Rule 1: Early deadline/fidelity admission shedding (0 EPRs locked, stays in offered denominator).
        if use_admission:
            max_f = max(ev["f_best"] for ev in evals)
            min_t0 = min(ev["t0"] for ev in evals)
            if (max_f < f_min - shed_tol) or (min_t0 > dl_gamma * t_rem):
                best_ref = min(evals, key=lambda ev: (ev["t_sel"], -ev["f_sel"], ev["meeting"]))
                return (
                    False,
                    best_ref["meeting"],
                    best_ref["t_sel"] if math.isfinite(best_ref["t_sel"]) else None,
                    best_ref["f_sel"],
                    False,
                )

        # Select best meeting prioritizing quality-qualified & deadline-feasible plans.
        def rank_key(ev: dict[str, Any]):
            feasible = 0 if (ev["f_sel"] >= f_min and ev["t_sel"] <= t_rem) else 1
            score = ev["t_sel"] + weight * (1.0 - ev["f_sel"])
            return (feasible, score, ev["t_sel"], -ev["f_sel"], ev["meeting"])

        chosen = min(evals, key=rank_key)
        return (
            True,
            chosen["meeting"],
            chosen["t_sel"] if math.isfinite(chosen["t_sel"]) else None,
            chosen["f_sel"],
            bool(chosen["select_pur"]),
        )

    def _select_hop_rounds(self, edge, job: Job, purify_planned: bool) -> int:
        mode = self.h1_config.mode
        if mode in {"always_raw", "admission_only"}:
            return 0
        if mode == "always_purify":
            # Explicit DEF-W1-04 override: ignore base.purification_threshold (0.80) unconditionally.
            return 1
        # Adaptive modes ("coherence_gate_only", "joint_gate_plus_admission"): never blocked by 0.80.
        if not purify_planned:
            return 0
        rho_eff, q_e = self._edge_rho_eff(edge)
        if rho_eff >= self.rho_star:
            return 0
        _, _, tau_pur = self._edge_purified_params()
        est_hop_pur = tau_pur + self.config.expected_pair_s * q_e + self.config.teleport_s
        rem_now = job.request.deadline_s - self.kernel.now
        if rem_now < self.h1_config.slack_multiplier_kappa * est_hop_pur:
            return 0
        return 1

    def _hop(self, operand: Operand, destination, job: Job, phase: str, purify_planned: bool):
        source = operand.position
        edge = edge_key(source, destination)
        rounds = self._select_hop_rounds(edge, job, purify_planned)
        if rounds > 0:
            job.counters["purified_hops"] += 1
        else:
            job.counters["raw_hops"] += 1

        leases: list[Any] = []
        pair = None
        try:
            for endpoint in edge:
                lease = yield from self._acquire(self.cores[endpoint].memories, job, 2**rounds)
                if lease is None:
                    return False
                leases.append(lease)

            generator = self.pool if self.pool is not None else self.generators[edge]
            use_parallel = bool(
                rounds == 1
                and self.h1_config.parallel_pair_servers
                and self.pool is None
                and generator.capacity >= 2
            )
            bsm_amount = 2 if use_parallel else 1
            lease = yield from self._acquire(generator, job, bsm_amount)
            if lease is None:
                return False
            leases.append(lease)

            if not (yield from self._send(source, edge[0], self.config.control_bits, job, f"control:{phase}")):
                return False
            pair = yield from self._prepare_level(rounds, edge, job, phase, parallel=use_parallel)
            if pair is None:
                return False
            lease.release()

            if self.kernel.now > pair.expires_s:
                job.reason = "pair_expired"
                return False
            if not (yield from self._pause_pair(self.config.teleport_s, job, [pair])):
                return False

            operand.age(self.kernel.now, self.config.memory_t2_s)
            pair_channel = age_channel(
                pair.channel,
                2.0 * (self.kernel.now - pair.created_s),
                self.config.memory_t2_s,
            )
            operand.channel = compose_pauli(
                compose_pauli(operand.channel, pair_channel), self.teleport_noise
            )
            self._consume(pair, job, "payload_bell_measurement")
            job.counters["consumed_pairs"] += 1
            job.counters["quantum_hops"] += 1
            operand.position = destination
            bits = int(self.streams.random(job.owner, "measurement", edge, phase) * 4)
            self.emit(
                job.owner,
                "payload_measured",
                pair_id=pair.pair_id,
                source=source,
                destination=destination,
                measurement_bits=bits,
                operand=operand.name,
            )
            if not (
                yield from self._send(
                    source,
                    destination,
                    2 + self.config.correction_header_bits,
                    job,
                    f"correction:{phase}:{bits}",
                )
            ):
                return False
            operand.age(self.kernel.now, self.config.memory_t2_s)
            self.emit(job.owner, "pauli_frame_confirmed", operand=operand.name, pair_id=pair.pair_id)
            return True
        finally:
            if pair is not None and pair.pair_id in self.pairs.ready:
                self._consume(pair, job, "aborted_unused_pair")
            for lease in reversed(leases):
                if not lease.released:
                    lease.release()

    def _move(self, operand: Operand, path, job: Job, phase: str, purify_planned: bool):
        if operand.position != path[0]:
            raise RuntimeError("Path starts at a different quantum-state location")
        for destination in path[1:]:
            if not (yield from self._hop(operand, destination, job, f"{operand.name}:{phase}", purify_planned)):
                return False
        return True

    def _execute(self, request: Request):
        yield self.kernel.delay(max(0.0, request.arrival_s - self.kernel.now))
        job = Job(
            request,
            [
                Operand("a", request.source, identity_channel(), self.kernel.now),
                Operand("b", request.destination, identity_channel(), self.kernel.now),
            ],
        )
        job.counters["purified_hops"] = 0
        job.counters["raw_hops"] = 0

        self.emit(
            job.owner,
            "request_arrived",
            source=request.source,
            destination=request.destination,
            deadline_s=request.deadline_s,
        )
        planning_start = time.perf_counter()
        admitted, meeting, predicted_s, predicted_quality, purify_planned = self._plan_job(job)
        controller_wall_s = time.perf_counter() - planning_start

        if not admitted:
            job.reason = "admission_shed_infeasible"
            self.emit(
                job.owner,
                "admission_shed",
                meeting=meeting,
                predicted_latency_s=predicted_s,
                predicted_process_fidelity=predicted_quality,
                observable_state_only=True,
            )
            self.rows.append({
                "run_id": self.run_id,
                "seed": self.seed,
                "request_id": request.request_id,
                "source": request.source,
                "destination": request.destination,
                "meeting": meeting,
                "policy": self.config.policy,
                "h1_mode": self.h1_config.mode,
                "placement": self.config.placement,
                "classical": self.config.classical,
                "arrival_s": request.arrival_s,
                "deadline_s": request.deadline_s,
                "finished_s": self.kernel.now,
                "latency_s": self.kernel.now - request.arrival_s,
                "completed": False,
                "quality_qualified": False,
                "process_fidelity": None,
                "average_gate_fidelity": None,
                "terminal_reason": "admission_shed_infeasible",
                "purify_planned": False,
                "controller_wall_s": controller_wall_s,
                "predicted_latency_s": predicted_s,
                "predicted_process_fidelity": predicted_quality,
                **job.counters,
            })
            self.emit(
                job.owner,
                "request_terminal",
                completed=False,
                quality_qualified=False,
                process_fidelity=None,
                reason=job.reason,
            )
            return

        paths = [xy_path(operand.position, meeting) for operand in job.operands]
        self.emit(
            job.owner,
            "route_decision",
            meeting=meeting,
            predicted_latency_s=predicted_s,
            predicted_process_fidelity=predicted_quality,
            purify_planned=purify_planned,
            observable_state_only=True,
        )
        moved = yield self.kernel.all([
            self.kernel.spawn(self._move(op, path, job, "out", purify_planned))
            for op, path in zip(job.operands, paths)
        ])
        success = all(value is True for value in moved)
        input_channels = None
        if success:
            gate_lease = yield from self._acquire(self.cores[meeting].gate, job)
            if gate_lease is None:
                success = False
            else:
                try:
                    for operand in job.operands:
                        operand.age(self.kernel.now, self.config.memory_t2_s)
                    input_channels = [operand.channel.copy() for operand in job.operands]
                    for operand in job.operands:
                        operand.channel = identity_channel()
                        operand.last_update_s = self.kernel.now
                    success = yield from self._pause(self.config.gate_s, job)
                    self.emit(job.owner, "two_qubit_gate", meeting=meeting, completed=success)
                finally:
                    gate_lease.release()

        if success and self.config.placement == "restored":
            restored = yield self.kernel.all([
                self.kernel.spawn(self._move(op, list(reversed(path)), job, "return", purify_planned))
                for op, path in zip(job.operands, paths)
            ])
            success = all(value is True for value in restored)

        fidelity = None
        average = None
        if success:
            for operand in job.operands:
                operand.age(self.kernel.now, self.config.memory_t2_s)
            fidelity = gate_process_fidelity(
                *input_channels,
                self.config.gate_pauli_error,
                post_a=job.operands[0].channel,
                post_b=job.operands[1].channel,
            )
            average = (4.0 * fidelity + 1.0) / 5.0
            if self.config.placement == "restored" and [o.position for o in job.operands] != [
                request.source,
                request.destination,
            ]:
                raise RuntimeError("Restored-placement task ended at incorrect cores")

        good = bool(success and fidelity is not None and fidelity >= self.config.minimum_process_fidelity)
        self.rows.append({
            "run_id": self.run_id,
            "seed": self.seed,
            "request_id": request.request_id,
            "source": request.source,
            "destination": request.destination,
            "meeting": meeting,
            "policy": self.config.policy,
            "h1_mode": self.h1_config.mode,
            "placement": self.config.placement,
            "classical": self.config.classical,
            "arrival_s": request.arrival_s,
            "deadline_s": request.deadline_s,
            "finished_s": self.kernel.now,
            "latency_s": self.kernel.now - request.arrival_s,
            "completed": success,
            "quality_qualified": good,
            "process_fidelity": fidelity,
            "average_gate_fidelity": average,
            "terminal_reason": "completed" if success else job.reason,
            "purify_planned": purify_planned,
            "controller_wall_s": controller_wall_s,
            "predicted_latency_s": predicted_s,
            "predicted_process_fidelity": predicted_quality,
            **job.counters,
        })
        self.emit(
            job.owner,
            "request_terminal",
            completed=success,
            quality_qualified=good,
            process_fidelity=fidelity,
            reason=job.reason,
        )

    def run(self) -> dict[str, Any]:
        started = time.perf_counter()
        for request in self.requests:
            self.kernel.spawn(self._execute(request))
        self.kernel.run()

        if len(self.rows) != len(self.requests):
            raise RuntimeError("A request did not terminate within the declared simulation horizon")

        resources = [
            *self.generators.values(),
            *(r for c in self.cores.values() for r in (c.memories, c.gate)),
            *self.fabric.wired.values(),
        ]
        if self.pool is not None:
            resources.append(self.pool)
        if any(r.used or r.waiting_units for r in resources) or self.pairs.ready or not self.fabric.radio_idle:
            raise RuntimeError("Experiment terminated with leaked resources")

        self.rows.sort(key=lambda row: row["request_id"])
        offered = len(self.rows)
        partition = verify_all_offered_denominators(self.rows, expected_offered=offered)
        completed = [r for r in self.rows if r["completed"]]
        qualified = sum(1 for r in self.rows if r["quality_qualified"])
        observation_s = max(r.deadline_s for r in self.requests)

        summary = {
            "run_id": self.run_id,
            "seed": self.seed,
            "evidence_class": "EC-3",
            "backend": "SeQUeNCe 1.3.0 native Timeline",
            "h1_config": self.h1_config.to_dict(),
            "config": self.config.to_dict(),
            "mode": self.h1_config.mode,
            "workload_sha256": workload_hash(self.requests),
            "offered": offered,
            "requests": offered,
            "completed": len(completed),
            "quality_qualified": qualified,
            "completion_rate": len(completed) / offered,
            "quality_qualified_rate": qualified / offered,
            "admission_shed": partition["admission_shed"],
            "terminal_partition": partition,
            "rho_base": self.config.expected_pair_s / self.config.memory_t2_s
            if math.isfinite(self.config.expected_pair_s)
            else None,
            "rho_star": self.rho_star,
            "observation_s": observation_s,
            "raw_pair_rate_s": sum(r["raw_pairs"] for r in self.rows) / observation_s,
            "completed_gate_rate_s": len(completed) / observation_s,
            "quality_gate_rate_s": qualified / observation_s,
            "mean_completed_latency_s": float(np.mean([r["latency_s"] for r in completed]))
            if completed
            else None,
            "p95_completed_latency_s": float(np.percentile([r["latency_s"] for r in completed], 95))
            if completed
            else None,
            "mean_completed_process_fidelity": float(
                np.mean([r["process_fidelity"] for r in completed])
            )
            if completed
            else None,
            "attempts": sum(r["epr_attempts"] for r in self.rows),
            "epr_attempts_completed": sum(r["epr_attempts"] for r in self.rows if r["completed"]),
            "epr_attempts_failed": sum(r["epr_attempts"] for r in self.rows if not r["completed"]),
            "raw_pairs": sum(r["raw_pairs"] for r in self.rows),
            "consumed_pairs": sum(r["consumed_pairs"] for r in self.rows),
            "purification_attempts": sum(r["purification_attempts"] for r in self.rows),
            "purification_accepts": sum(r["purification_accepts"] for r in self.rows),
            "purified_hops": sum(r["purified_hops"] for r in self.rows),
            "raw_hops": sum(r["raw_hops"] for r in self.rows),
            "quantum_queue_wait_s": sum(r["quantum_queue_wait_s"] for r in self.rows),
            "classical_wait_s": self.fabric.total_wait_s,
            "classical_packets": self.fabric.packets,
            "classical_lost_packets": self.fabric.lost_packets,
            "classical_bit_hops": self.fabric.transmitted_bits,
            "radio_busy_s": self.fabric.busy_radio_s,
            "native_events": self.kernel.timeline.run_counter,
            "wall_time_s": time.perf_counter() - started,
            "generator_capacity": self.config.pooled_servers
            or len(self.generators) * self.config.link_servers,
            "resource_leaks": 0,
        }
        return {"summary": summary, "requests": self.rows, "events": self.events}


__all__ = [
    "H1_MODES",
    "H1Config",
    "bbpssw_noisy",
    "net_hop_fidelity_delta",
    "critical_rho_star",
    "PurificationGateNetwork",
]
