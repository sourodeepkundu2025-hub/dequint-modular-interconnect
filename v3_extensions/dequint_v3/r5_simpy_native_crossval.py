"""R-NPJ-5b: Independent Pure-SimPy DES cross-validator (EC-3) & native photonic SeQUeNCe check (EC-4).

STRICT ZERO-IMPORT ISOLATION INVARIANT:
  Top-level imports of this module are strictly limited to Python stdlib, `numpy`, `scipy`, and `simpy`.
  `sequence`, `dequint`, and `dequint_v2` are NEVER imported at module level or by any Pure-SimPy
  (`simpy_*` / `compute_tost_equivalence`) function. Native SeQUeNCe cross-validators lazy-import
  `sequence` / `dequint.native_mesh` strictly inside their own function bodies.

Evidence Classes (strictly non-pooled):
- EC-3: Independent Pure-SimPy (`simpy==4.1.1`) discrete-event simulator reproducing H1, H2, and H4
  operating points on identical workloads (`workload_sha256` verified) with independent NumPy RNG streams,
  plus paired clustered-bootstrap + Two One-Sided Tests (TOST) statistical equivalence analysis.
- EC-4: Native photonic `sequence==1.3.0` (`SingleAtomBSM`, `Detector(dark_count=...)`,
  `EntanglementGenerationA`, and read-only `dequint.native_mesh.run_native_mesh`) cross-validation
  quantifying exact microscopic agreement and storage-SWAP / sideband deviation bounds.
"""

from __future__ import annotations

import hashlib
import json
import math
import time
from collections import defaultdict, deque
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from itertools import product
from numbers import Real
from typing import Any

import numpy as np
import simpy
from scipy.optimize import brentq
from scipy.stats import t as student_t
from scipy.stats import wilcoxon

NodeCoord = tuple[int, int]
EdgeCoord = tuple[NodeCoord, NodeCoord]
TileCoord = tuple[int, int]

VALID_SIMPY_H1_MODES: frozenset[str] = frozenset({
    "always_raw",
    "always_purify",
    "coherence_gate_only",
    "admission_only",
    "joint_gate_plus_admission",
})
VALID_SIMPY_H2_ARCHS: frozenset[str] = frozenset({
    "pure_per_link",
    "pure_global_pool",
    "pure_regional_pool",
    "tiered_hybrid",
})
VALID_SIMPY_H4_MODES: frozenset[str] = frozenset({
    "wired_xy",
    "winoc_1ch_all",
    "winoc_fdma",
    "hybrid_plane_sep",
})
VALID_SIMPY_H4_SCOPES: frozenset[str] = frozenset({
    "h0_1hop_parity",
    "multihop_end_to_end",
})
VALID_POLICIES: frozenset[str] = frozenset({
    "hh",
    "midpoint",
    "queue",
    "adaptive",
    "paper_midpoint",
})
VALID_SKEW_MODES: frozenset[str] = frozenset({
    "uniform",
    "zipf_1.5",
    "hotspot_4core",
})


@dataclass(frozen=True)
class SimPyMeshParams:
    mesh_side: int = 4
    excitation_rate_hz: float = 20_000.0
    reset_s: float = 50e-9
    emission_efficiency: float = 0.75
    detector_efficiency: float = 0.80
    attenuation_db_per_m: float = 0.01
    link_length_m: float = 0.001
    raw_bell_fidelity: float = 0.99
    memory_t2_s: float = 0.01
    memory_cutoff_s: float = 0.02
    communication_memories: int = 8
    link_servers: int = 1
    teleport_s: float = 100e-9
    teleport_pauli_error: float = 0.001
    gate_s: float = 50e-9
    gate_pauli_error: float = 0.001
    purification_local_s: float = 200e-9
    wired_clock_hz: float = 1e9
    wired_width_bits: int = 16
    wired_router_cycles: int = 2
    radio_rate_bps: float = 12e9
    radio_token_s: float = 2e-9
    radio_startup_s: float = 2e-9
    control_bits: int = 128
    herald_bits: int = 64
    correction_header_bits: int = 64
    minimum_process_fidelity: float = 0.90
    quality_weight_s: float = 0.002
    deadline_s: float = 0.01
    max_attempts: int = 10_000

    def validate(self) -> SimPyMeshParams:
        if self.mesh_side < 2 or self.communication_memories < 1 or self.link_servers < 1:
            raise ValueError("Invalid mesh topology or resource capacity")
        for field_name in (
            "excitation_rate_hz",
            "memory_t2_s",
            "memory_cutoff_s",
            "wired_clock_hz",
            "radio_rate_bps",
            "deadline_s",
        ):
            val = float(getattr(self, field_name))
            if not math.isfinite(val) or val <= 0.0:
                raise ValueError(f"{field_name} must be finite and > 0, got {val!r}")
        for field_name in (
            "emission_efficiency",
            "detector_efficiency",
            "raw_bell_fidelity",
            "teleport_pauli_error",
            "gate_pauli_error",
            "minimum_process_fidelity",
        ):
            val = float(getattr(self, field_name))
            if not math.isfinite(val) or not (0.0 <= val <= 1.0):
                raise ValueError(f"{field_name} must be finite and in [0, 1], got {val!r}")
        for field_name in (
            "reset_s",
            "attenuation_db_per_m",
            "link_length_m",
            "teleport_s",
            "gate_s",
            "purification_local_s",
            "radio_token_s",
            "radio_startup_s",
            "quality_weight_s",
        ):
            val = float(getattr(self, field_name))
            if not math.isfinite(val) or val < 0.0:
                raise ValueError(f"{field_name} must be finite and >= 0, got {val!r}")
        if self.wired_width_bits < 1 or self.max_attempts < 1:
            raise ValueError("wired_width_bits and max_attempts must be >= 1")
        return self

    @property
    def attempt_s(self) -> float:
        return 2.0 / self.excitation_rate_hz + self.reset_s

    @property
    def generation_success(self) -> float:
        arm_trans = 10.0 ** (-self.attenuation_db_per_m * self.link_length_m / 20.0)
        return 0.5 * ((self.emission_efficiency * self.detector_efficiency * arm_trans) ** 2)

    @property
    def expected_pair_s(self) -> float:
        p = self.generation_success
        return (self.attempt_s / p) if p > 0.0 else float("inf")


# ---------------------------------------------------------------------------
# First-Principles Routing & Pauli Quantum-Channel Math (Zero dequint imports)
# ---------------------------------------------------------------------------

def _manhattan(a: NodeCoord, b: NodeCoord) -> int:
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def _mesh_nodes(side: int) -> list[NodeCoord]:
    return [(x, y) for x, y in product(range(side), repeat=2)]


def _edge_key(a: NodeCoord, b: NodeCoord) -> EdgeCoord:
    if _manhattan(a, b) != 1:
        raise ValueError(f"Non-adjacent link endpoints: {a}, {b}")
    return (a, b) if a <= b else (b, a)


def _mesh_edges(side: int) -> list[EdgeCoord]:
    return sorted({_edge_key(a, b) for a in _mesh_nodes(side) for b in _mesh_nodes(side) if _manhattan(a, b) == 1})


def _xy_path(source: NodeCoord, destination: NodeCoord) -> list[NodeCoord]:
    path = [source]
    x, y = source
    while x != destination[0]:
        x += 1 if destination[0] > x else -1
        path.append((x, y))
    while y != destination[1]:
        y += 1 if destination[1] > y else -1
        path.append((x, y))
    return path


def _geodesic_meetings(source: NodeCoord, destination: NodeCoord, side: int) -> list[NodeCoord]:
    dist = _manhattan(source, destination)
    return [m for m in _mesh_nodes(side) if _manhattan(source, m) + _manhattan(destination, m) == dist]


def _minimax_meeting(source: NodeCoord, destination: NodeCoord, side: int) -> NodeCoord:
    return min(
        _geodesic_meetings(source, destination, side),
        key=lambda m: (
            max(_manhattan(source, m), _manhattan(destination, m)),
            abs(_manhattan(source, m) - _manhattan(destination, m)),
            m,
        ),
    )


def _paper_meeting(source: NodeCoord, destination: NodeCoord) -> NodeCoord:
    return ((source[0] + destination[0]) // 2, (source[1] + destination[1]) // 2)


def _identity_channel() -> np.ndarray:
    return np.array([1.0, 0.0, 0.0, 0.0], dtype=np.float64)


def _werner_channel(fidelity: float) -> np.ndarray:
    q = (1.0 - fidelity) / 3.0
    return np.array([fidelity, q, q, q], dtype=np.float64)


def _pauli_depolarizing(error_prob: float) -> np.ndarray:
    return _werner_channel(1.0 - error_prob)


def _compose_pauli(first: np.ndarray, second: np.ndarray) -> np.ndarray:
    out = np.zeros(4, dtype=np.float64)
    for i in range(4):
        fi = first[i]
        for j in range(4):
            out[i ^ j] += fi * second[j]
    return out


def _dephasing_channel(duration_s: float, t2_s: float) -> np.ndarray:
    if duration_s <= 0.0 or not math.isfinite(t2_s):
        return _identity_channel()
    pz = -0.5 * math.expm1(-duration_s / t2_s)
    return np.array([1.0 - pz, 0.0, 0.0, pz], dtype=np.float64)


def _age_channel(channel: np.ndarray, duration_s: float, t2_s: float) -> np.ndarray:
    if duration_s <= 0.0 or not math.isfinite(t2_s):
        return channel.copy()
    return _compose_pauli(channel, _dephasing_channel(duration_s, t2_s))


def _gate_process_fidelity(
    channel_a: np.ndarray,
    channel_b: np.ndarray,
    gate_error: float = 0.0,
    *,
    post_a: np.ndarray | None = None,
    post_b: np.ndarray | None = None,
) -> float:
    after_a = _identity_channel() if post_a is None else post_a
    after_b = _identity_channel() if post_b is None else post_b
    xz = ((0, 0), (1, 0), (1, 1), (0, 1))
    idx_map = {bits: i for i, bits in enumerate(xz)}
    id_mass = 0.0
    for i, (xa, za) in enumerate(xz):
        ai = channel_a[i]
        for j, (xb, zb) in enumerate(xz):
            cnot_a = idx_map[(xa, za ^ zb)]
            cnot_b = idx_map[(xb ^ xa, zb)]
            id_mass += ai * channel_b[j] * after_a[cnot_a] * after_b[cnot_b]
    return float((1.0 - gate_error) * id_mass + gate_error * (1.0 - id_mass) / 15.0)


def _bbpssw_noisy(fa: float, fb: float, local_cnot_error: float = 0.0) -> tuple[float, float]:
    qa = (1.0 - fa) / 3.0
    qb = (1.0 - fb) / 3.0
    p_acc_id = (fa + qa) * (fb + qb) + 4.0 * qa * qb
    p_good_id = fa * fb + qa * qb
    if local_cnot_error == 0.0:
        return float(p_good_id / p_acc_id), float(p_acc_id)
    lam = 1.0 - (16.0 / 15.0) * local_cnot_error
    lam2 = lam * lam
    p_acc = lam2 * p_acc_id + 0.5 * (1.0 - lam2)
    p_good = lam2 * p_good_id + 0.125 * (1.0 - lam2)
    return float(p_good / p_acc), float(p_acc)


def _critical_rho_star(
    raw_bell_fidelity: float,
    *,
    alpha_par: float = 2.0,
    local_cnot_error: float = 0.0,
    tol: float = 1e-9,
) -> float:
    def _delta(r: float) -> float:
        p_w1 = -0.5 * math.expm1(-2.0 * (alpha_par - 1.0) * r)
        f1_aged = raw_bell_fidelity * (1.0 - p_w1) + ((1.0 - raw_bell_fidelity) / 3.0) * p_w1
        f_pur, p_acc = _bbpssw_noisy(f1_aged, raw_bell_fidelity, local_cnot_error)
        rho_pur = (alpha_par * r) / p_acc
        p_raw = -0.5 * math.expm1(-r)
        p_pur = -0.5 * math.expm1(-rho_pur)
        f_hop_raw = raw_bell_fidelity * (1.0 - p_raw) + ((1.0 - raw_bell_fidelity) / 3.0) * p_raw
        f_hop_pur = f_pur * (1.0 - p_pur) + ((1.0 - f_pur) / 3.0) * p_pur
        return f_hop_pur - f_hop_raw

    if _delta(0.0) <= 0.0:
        return 0.0
    hi = 0.05
    while _delta(hi) > 0.0:
        hi *= 2.0
        if hi > 1e6:
            return float(hi)
    return float(brentq(_delta, 0.0, hi, xtol=tol, rtol=1e-12))


def _workload_sha256(workload: Sequence[Mapping[str, Any]]) -> str:
    canonical = [
        {
            "arrival_s": float(r["arrival_s"]),
            "deadline_s": float(r["deadline_s"]),
            "destination": [int(r["destination"][0]), int(r["destination"][1])],
            "request_id": int(r["request_id"]),
            "source": [int(r["source"][0]), int(r["source"][1])],
        }
        for r in workload
    ]
    data = json.dumps(canonical, sort_keys=True).encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def _verify_terminal_partition(rows: Sequence[Mapping[str, Any]], expected_offered: int) -> dict[str, int]:
    if len(rows) != expected_offered:
        raise RuntimeError(f"Offered denominator mismatch: {len(rows)} != {expected_offered}")
    part: dict[str, int] = {
        "completed_qualified": 0,
        "completed_unqualified": 0,
        "admission_shed": 0,
    }
    for row in rows:
        comp = bool(row["completed"])
        qual = bool(row["quality_qualified"])
        reason = str(row.get("terminal_reason", "") or "").strip()
        if comp:
            if qual:
                part["completed_qualified"] += 1
            else:
                part["completed_unqualified"] += 1
        else:
            if qual:
                raise RuntimeError("quality_qualified=True while completed=False")
            if reason == "admission_shed" or reason.startswith("admission_shed_"):
                part["admission_shed"] += 1
            else:
                key = f"failed:{reason if reason else 'unknown'}"
                part[key] = part.get(key, 0) + 1
    if sum(part.values()) != expected_offered:
        raise RuntimeError("Terminal partition sum mismatch")
    return part


# ---------------------------------------------------------------------------
# Pure-NumPy Workload Generator (Exact Hash Match, Zero dequint Imports)
# ---------------------------------------------------------------------------

def simpy_generate_workload(
    side: int,
    requests: int,
    arrival_rate: float,
    seed: int,
    deadline_s: float,
    *,
    skew_mode: str = "uniform",
    zipf_alpha: float = 1.5,
) -> tuple[list[dict[str, Any]], str]:
    """Independent pure-NumPy workload generator using identical SeedSequence([seed, 161803]) arrivals
    and deterministic endpoint streams so `workload_sha256` matches frozen `dequint.workload.make_workload`
    and `dequint_v2.h2_hybrid_bsm.make_skewed_workload` with ZERO imports from dequint/dequint_v2.
    """
    if skew_mode not in VALID_SKEW_MODES:
        raise ValueError(f"Unknown skew_mode {skew_mode!r}; expected one of {sorted(VALID_SKEW_MODES)}")
    if side < 2 or requests < 1 or arrival_rate <= 0.0 or deadline_s <= 0.0:
        raise ValueError("Invalid workload parameters")

    arr_rng = np.random.default_rng(np.random.SeedSequence([int(seed), 161803]))
    arrivals = np.cumsum(arr_rng.exponential(1.0 / float(arrival_rate), int(requests)))

    output: list[dict[str, Any]] = []
    if skew_mode == "uniform":
        for idx, arrival in enumerate(arrivals):
            first = int(arr_rng.integers(side**2))
            second = int(arr_rng.integers(side**2 - 1))
            second += second >= first
            output.append({
                "request_id": idx,
                "source": divmod(first, side),
                "destination": divmod(second, side),
                "arrival_s": float(arrival),
                "deadline_s": float(arrival + deadline_s),
            })
        return output, _workload_sha256(output)

    ep_rng = np.random.default_rng(np.random.SeedSequence([int(seed), 161803, 271828]))
    all_nodes = _mesh_nodes(side)
    n_nodes = len(all_nodes)
    center = (side - 1) / 2.0

    if skew_mode == "zipf_1.5":
        if zipf_alpha <= 0.0:
            raise ValueError("zipf_alpha must be positive")
        ranked_nodes = sorted(
            all_nodes,
            key=lambda c: (abs(c[0] - center) + abs(c[1] - center), math.hypot(c[0] - center, c[1] - center), c),
        )
        ranks = np.arange(1, n_nodes + 1, dtype=np.float64)
        weights = ranks ** (-float(zipf_alpha))
        probs = weights / weights.sum()
        for idx, arrival in enumerate(arrivals):
            i1 = int(ep_rng.choice(n_nodes, p=probs))
            rem_w = weights.copy()
            rem_w[i1] = 0.0
            rem_p = rem_w / rem_w.sum()
            i2 = int(ep_rng.choice(n_nodes, p=rem_p))
            output.append({
                "request_id": idx,
                "source": ranked_nodes[i1],
                "destination": ranked_nodes[i2],
                "arrival_s": float(arrival),
                "deadline_s": float(arrival + deadline_s),
            })
        return output, _workload_sha256(output)

    # hotspot_4core
    hotspot_fraction = 0.60
    c0 = max(0, (side // 2) - 1)
    hotspot_nodes = [
        (c0 + dx, c0 + dy)
        for dx in (0, 1)
        for dy in (0, 1)
        if 0 <= c0 + dx < side and 0 <= c0 + dy < side
    ]
    hotspot_set = set(hotspot_nodes)
    cold_nodes = [n for n in all_nodes if n not in hotspot_set]
    for idx, arrival in enumerate(arrivals):
        if ep_rng.random() < hotspot_fraction and len(hotspot_nodes) >= 2:
            src = hotspot_nodes[int(ep_rng.integers(len(hotspot_nodes)))]
            others = [n for n in hotspot_nodes if n != src] if (not cold_nodes or ep_rng.random() < 0.5) else cold_nodes
            dst = others[int(ep_rng.integers(len(others)))]
            if ep_rng.random() < 0.5:
                src, dst = dst, src
        else:
            i1 = int(ep_rng.integers(n_nodes))
            i2 = int(ep_rng.integers(n_nodes - 1))
            i2 += i2 >= i1
            src, dst = all_nodes[i1], all_nodes[i2]
        output.append({
            "request_id": idx,
            "source": src,
            "destination": dst,
            "arrival_s": float(arrival),
            "deadline_s": float(arrival + deadline_s),
        })
    return output, _workload_sha256(output)


# ---------------------------------------------------------------------------
# Pure-SimPy Resource & Transport Primitives (simpy==4.1.1)
# ---------------------------------------------------------------------------

@dataclass
class _SimPyLease:
    resource: Any
    amount: int
    handle: Any = None
    released: bool = False

    def release(self) -> None:
        if self.released:
            raise RuntimeError("Duplicate lease release in SimPy engine")
        self.released = True
        self.resource._release_lease(self)


class _SimPySingleResource:
    """Thin deadline-cancellable wrapper around native `simpy.Resource` for 1-unit resources."""

    def __init__(self, env: simpy.Environment, name: str, capacity: int = 1) -> None:
        if capacity < 1:
            raise ValueError(f"Resource {name} capacity must be >= 1")
        self.env = env
        self.name = name
        self.capacity = int(capacity)
        self._res = simpy.Resource(env, capacity=self.capacity)

    @property
    def used(self) -> int:
        return int(self._res.count)

    @property
    def waiting_units(self) -> int:
        return len(self._res.queue)

    def acquire(self, deadline_s: float, amount: int = 1):
        if amount != 1:
            raise ValueError("_SimPySingleResource only supports amount == 1")
        rem = deadline_s - self.env.now
        if rem <= 0.0:
            return None
        req = self._res.request()
        outcome = yield req | self.env.timeout(rem)
        if req in outcome:
            return _SimPyLease(self, 1, handle=req)
        req.cancel()
        if req.triggered:
            self._res.release(req)
        return None

    def _release_lease(self, lease: _SimPyLease) -> None:
        self._res.release(lease.handle)


class _SimPyMultiResource:
    """Strict head-of-line FIFO multi-unit resource built on `simpy.Environment.event()`."""

    def __init__(self, env: simpy.Environment, name: str, capacity: int) -> None:
        if capacity < 1:
            raise ValueError(f"Resource {name} capacity must be >= 1")
        self.env = env
        self.name = name
        self.capacity = int(capacity)
        self.used = 0
        self.queue: deque[dict[str, Any]] = deque()

    @property
    def waiting_units(self) -> int:
        return sum(item["amount"] for item in self.queue if item["active"])

    def _admit(self) -> None:
        while self.queue:
            head = self.queue[0]
            if not head["active"]:
                self.queue.popleft()
                continue
            if self.used + head["amount"] > self.capacity:
                break
            self.queue.popleft()
            head["active"] = False
            self.used += head["amount"]
            lease = _SimPyLease(self, head["amount"])
            head["event"].succeed(lease)

    def acquire(self, deadline_s: float, amount: int = 1):
        if not 1 <= amount <= self.capacity:
            raise ValueError(f"Invalid request amount {amount} for capacity {self.capacity}")
        rem = deadline_s - self.env.now
        if rem <= 0.0:
            return None
        ev = self.env.event()
        item = {"amount": int(amount), "event": ev, "active": True}
        self.queue.append(item)
        self._admit()
        if ev.triggered:
            return ev.value
        outcome = yield ev | self.env.timeout(rem)
        if ev in outcome:
            return ev.value
        if item["active"]:
            item["active"] = False
            self._admit()
        elif ev.triggered:
            ev.value.release()
        return None

    def _release_lease(self, lease: _SimPyLease) -> None:
        self.used -= lease.amount
        if self.used < 0:
            raise RuntimeError(f"Resource {self.name} underflow")
        self._admit()


@dataclass
class _SimPyOperand:
    name: str
    position: NodeCoord
    channel: np.ndarray
    last_update_s: float

    def age(self, now: float, t2_s: float) -> None:
        elapsed = max(0.0, now - self.last_update_s)
        self.channel = _age_channel(self.channel, elapsed, t2_s)
        self.last_update_s = now


@dataclass
class _SimPyPair:
    pair_id: int
    channel: np.ndarray
    created_s: float
    expires_s: float


class _SimPyPairTable:
    def __init__(self) -> None:
        self._next_id = 0
        self.ready: dict[int, int] = {}

    def allocate(self, channel: np.ndarray, now: float, owner: int, expires_s: float) -> _SimPyPair:
        pid = self._next_id
        self._next_id += 1
        self.ready[pid] = owner
        return _SimPyPair(pid, channel, now, expires_s)

    def consume(self, pair: _SimPyPair, owner: int) -> None:
        if self.ready.pop(pair.pair_id, None) != owner:
            raise RuntimeError("SimPy Bell pair reused or mismatched owner")


class _SimPyClassicalFabric:
    """Independent SimPy classical transport supporting wired XY, 1-channel radio, FDMA, and hybrid plane sep."""

    def __init__(
        self,
        env: simpy.Environment,
        params: SimPyMeshParams,
        *,
        fabric_mode: str = "wired_xy",
        radio_channels: int = 1,
        hybrid_hop_threshold: int = 2,
        herald_always_wired: bool = True,
    ) -> None:
        self.env = env
        self.params = params
        self.fabric_mode = fabric_mode
        self.mesh_side = params.mesh_side
        self.num_nodes = self.mesh_side * self.mesh_side
        self.num_channels = 1 if fabric_mode in {"wired_xy", "winoc_1ch_all"} else int(radio_channels)
        self.hybrid_hop_threshold = int(hybrid_hop_threshold)
        self.herald_always_wired = bool(herald_always_wired)

        self.wired: dict[tuple[NodeCoord, NodeCoord], _SimPySingleResource] = {}
        for a, b in _mesh_edges(self.mesh_side):
            self.wired[(a, b)] = _SimPySingleResource(env, f"wire:{a}:{b}", 1)
            self.wired[(b, a)] = _SimPySingleResource(env, f"wire:{b}:{a}", 1)

        self.channel_members: list[list[int]] = [
            [idx for idx in range(self.num_nodes) if idx % self.num_channels == ch]
            for ch in range(self.num_channels)
        ]
        self.channel_ring_sizes: list[int] = [len(m) for m in self.channel_members]
        self.queues: list[defaultdict[int, deque[dict[str, Any]]]] = [
            defaultdict(deque) for _ in range(self.num_channels)
        ]
        self.tokens: list[int] = [0] * self.num_channels
        self.running: list[bool] = [False] * self.num_channels

        self.packets = 0
        self.wired_packets = 0
        self.radio_packets = 0
        self.quantum_wired_packets = 0
        self.quantum_radio_packets = 0
        self.background_packets = 0
        self.background_completed_packets = 0
        self.total_wait_s = 0.0
        self.busy_radio_s = 0.0
        self.completed_msg_count = 0
        self.completed_msg_latency_sum_s = 0.0
        self.completed_quantum_msg_count = 0
        self.completed_quantum_msg_latency_sum_s = 0.0

    def _node_channel_and_local_idx(self, coord: NodeCoord) -> tuple[int, int]:
        node_idx = coord[0] * self.mesh_side + coord[1]
        return node_idx % self.num_channels, node_idx // self.num_channels

    def _route_uses_radio(self, source: NodeCoord, destination: NodeCoord, tag: str) -> bool:
        if self.fabric_mode == "wired_xy":
            return False
        if self.fabric_mode in {"winoc_1ch_all", "winoc_fdma"}:
            return True
        if self.herald_always_wired and tag.startswith("herald"):
            return False
        return _manhattan(source, destination) >= self.hybrid_hop_threshold

    def _pause(self, duration: float, deadline: float):
        rem = deadline - self.env.now
        if rem <= 0.0:
            return False
        step = min(duration, rem)
        if step > 0.0:
            yield self.env.timeout(step)
        return duration <= rem + 1e-12

    def _wired_send(self, source: NodeCoord, destination: NodeCoord, bits: int, deadline: float):
        path = _xy_path(source, destination)
        cycles = self.params.wired_router_cycles + math.ceil(bits / self.params.wired_width_bits)
        service = cycles / self.params.wired_clock_hz + self.params.link_length_m / 2e8
        for a, b in zip(path, path[1:]):
            res = self.wired[(a, b)]
            entered = self.env.now
            lease = yield from res.acquire(deadline, 1)
            if lease is None:
                return False
            self.total_wait_s += self.env.now - entered
            try:
                ok = yield from self._pause(service, deadline)
                if not ok:
                    return False
            finally:
                lease.release()
        return True

    def _fdma_worker(self, channel: int):
        ring_size = self.channel_ring_sizes[channel]
        if ring_size < 1:
            self.running[channel] = False
            return
        step_s = self.params.radio_token_s
        while True:
            for q in self.queues[channel].values():
                while q and (not q[0]["active"] or self.env.now > q[0]["deadline"] + 1e-12):
                    pkt = q.popleft()
                    if pkt["active"]:
                        pkt["active"] = False
                        if not pkt["done"].triggered:
                            pkt["done"].succeed(False)
            pending = [loc for loc, q in self.queues[channel].items() if q]
            if not pending:
                self.running[channel] = False
                return
            local_node = min(pending, key=lambda n: (n - self.tokens[channel]) % ring_size)
            rotations = (local_node - self.tokens[channel]) % ring_size
            earliest = min(
                p["deadline"]
                for q in self.queues[channel].values()
                for p in q
                if p["active"]
            )
            travel_s = rotations * step_s
            expiry_wait_s = max(0.0, (earliest + 1e-12) - self.env.now)
            wait_s = min(travel_s, expiry_wait_s)
            if wait_s > 0.0:
                yield self.env.timeout(wait_s)
            if wait_s < travel_s - 1e-15:
                steps = int(wait_s // step_s) if step_s > 0.0 else rotations
                self.tokens[channel] = (self.tokens[channel] + steps) % ring_size
                continue
            self.tokens[channel] = local_node
            q = self.queues[channel][local_node]
            if not q:
                continue
            pkt = q.popleft()
            if not pkt["active"]:
                continue
            if self.env.now > pkt["deadline"] + 1e-12:
                pkt["active"] = False
                if not pkt["done"].triggered:
                    pkt["done"].succeed(False)
                continue
            self.total_wait_s += self.env.now - pkt["enqueued"]
            a, b = pkt["source"], pkt["destination"]
            prop = math.hypot(a[0] - b[0], a[1] - b[1]) * self.params.link_length_m / 1.5e8
            service = self.params.radio_startup_s + pkt["bits"] / self.params.radio_rate_bps + prop
            before = self.env.now
            completed = yield from self._pause(service, pkt["deadline"])
            self.busy_radio_s += self.env.now - before
            self.tokens[channel] = (local_node + 1) % ring_size
            if pkt["active"]:
                pkt["active"] = False
                if not pkt["done"].triggered:
                    pkt["done"].succeed(completed)

    def _fdma_send(self, source: NodeCoord, destination: NodeCoord, bits: int, deadline: float):
        rem = (deadline + 1e-12) - self.env.now
        if rem <= 0.0:
            return False
        channel, local_idx = self._node_channel_and_local_idx(source)
        done = self.env.event()
        pkt = {
            "source": source,
            "destination": destination,
            "bits": bits,
            "deadline": deadline,
            "enqueued": self.env.now,
            "done": done,
            "active": True,
        }
        self.queues[channel][local_idx].append(pkt)
        if not self.running[channel]:
            self.running[channel] = True
            self.env.process(self._fdma_worker(channel))
        outcome = yield done | self.env.timeout(rem)
        if done in outcome:
            return bool(done.value)
        pkt["active"] = False
        return False

    def send(
        self,
        source: NodeCoord,
        destination: NodeCoord,
        bits: int,
        deadline: float,
        tag: str,
        *,
        is_background: bool = False,
    ):
        if source == destination:
            return (
                yield from self._pause(
                    self.params.wired_router_cycles / self.params.wired_clock_hz,
                    deadline,
                )
            )
        if self.env.now >= deadline:
            return False
        started_s = self.env.now
        use_radio = self._route_uses_radio(source, destination, tag)
        self.packets += 1
        if is_background:
            self.background_packets += 1
        if use_radio:
            self.radio_packets += 1
            if not is_background:
                self.quantum_radio_packets += 1
            completed = yield from self._fdma_send(source, destination, bits, deadline)
        else:
            self.wired_packets += 1
            if not is_background:
                self.quantum_wired_packets += 1
            completed = yield from self._wired_send(source, destination, bits, deadline)
        if completed:
            msg_lat = self.env.now - started_s
            self.completed_msg_count += 1
            self.completed_msg_latency_sum_s += msg_lat
            if is_background:
                self.background_completed_packets += 1
            else:
                self.completed_quantum_msg_count += 1
                self.completed_quantum_msg_latency_sum_s += msg_lat
            return True
        return False

    def estimated_wait(self, source: NodeCoord, destination: NodeCoord, bits: int) -> float:
        if source == destination:
            return 0.0
        if self._route_uses_radio(source, destination, "control"):
            channel, _ = self._node_channel_and_local_idx(source)
            pending = sum(sum(1 for p in q if p["active"]) for q in self.queues[channel].values())
            return pending * (bits / self.params.radio_rate_bps + self.params.radio_token_s)
        path = _xy_path(source, destination)
        cycles = self.params.wired_router_cycles + math.ceil(bits / self.params.wired_width_bits)
        return sum(
            (self.wired[(a, b)].used + self.wired[(a, b)].waiting_units) * cycles / self.params.wired_clock_hz
            for a, b in zip(path, path[1:])
        )

    @property
    def radio_idle(self) -> bool:
        return not any(self.running) and not any(
            q for ch_queues in self.queues for q in ch_queues.values()
        )


def _normalize_workload(workload: Sequence[Mapping[str, Any]], side: int) -> list[dict[str, Any]]:
    if not workload:
        raise ValueError("Empty workload")
    valid_nodes = set(_mesh_nodes(side))
    norm: list[dict[str, Any]] = []
    seen_ids: set[int] = set()
    for r in workload:
        rid = int(r["request_id"])
        if rid in seen_ids:
            raise ValueError(f"Duplicate request_id {rid}")
        seen_ids.add(rid)
        src = (int(r["source"][0]), int(r["source"][1]))
        dst = (int(r["destination"][0]), int(r["destination"][1]))
        arr = float(r["arrival_s"])
        dl = float(r["deadline_s"])
        if src not in valid_nodes or dst not in valid_nodes or dl <= arr:
            raise ValueError("Workload violates mesh topology or deadline contract")
        norm.append({
            "request_id": rid,
            "source": src,
            "destination": dst,
            "arrival_s": arr,
            "deadline_s": dl,
        })
    return norm


# ---------------------------------------------------------------------------
# Pure-SimPy H1 Engine (Zero sequence / dequint / dequint_v2 imports)
# ---------------------------------------------------------------------------

def simpy_run_h1(
    params: SimPyMeshParams,
    workload: Sequence[Mapping[str, Any]],
    *,
    mode: str,
    seed: int,
    policy: str = "adaptive",
    kappa: float = 1.1,
    fidelity_shed_tol: float = 0.02,
    deadline_shed_gamma: float = 0.95,
    local_cnot_error: float = 0.0,
) -> dict[str, Any]:
    """Pure-SimPy (simpy==4.1.1) independent H1 DES engine. Zero sequence/dequint/dequint_v2 imports!"""
    started = time.perf_counter()
    p = params.validate()
    if mode not in VALID_SIMPY_H1_MODES:
        raise ValueError(f"Unknown H1 mode {mode!r}; expected one of {sorted(VALID_SIMPY_H1_MODES)}")
    if policy not in VALID_POLICIES:
        raise ValueError(f"Unknown policy {policy!r}")
    reqs = _normalize_workload(workload, p.mesh_side)
    w_sha = _workload_sha256(reqs)

    env = simpy.Environment()
    rng = np.random.default_rng(np.random.SeedSequence([int(seed), 987654321, 1]))
    all_nodes = _mesh_nodes(p.mesh_side)
    memories = {n: _SimPyMultiResource(env, f"mem:{n}", p.communication_memories) for n in all_nodes}
    gates = {n: _SimPySingleResource(env, f"gate:{n}", 1) for n in all_nodes}
    generators = {e: _SimPySingleResource(env, f"bsm:{e}", p.link_servers) for e in _mesh_edges(p.mesh_side)}
    fabric = _SimPyClassicalFabric(env, p, fabric_mode="wired_xy")
    pairs = _SimPyPairTable()
    teleport_noise = _pauli_depolarizing(p.teleport_pauli_error)
    alpha_par = 1.5 if p.link_servers >= 2 else 2.0
    rho_star = _critical_rho_star(p.raw_bell_fidelity, alpha_par=alpha_par, local_cnot_error=local_cnot_error)
    fidelity_purify_margin = 0.01
    rows: list[dict[str, Any]] = []

    def pause(duration: float, job: dict[str, Any]):
        rem = job["deadline_s"] - env.now
        if rem <= 0.0:
            job["reason"] = "deadline"
            return False
        step = min(duration, rem)
        if step > 0.0:
            yield env.timeout(step)
        if duration > rem + 1e-12:
            job["reason"] = "deadline"
            return False
        return True

    def pause_pair(duration: float, job: dict[str, Any], active_pairs: list[_SimPyPair]):
        rem = min(pr.expires_s for pr in active_pairs) - env.now
        if rem < 0.0:
            job["reason"] = "pair_expired"
            return False
        if not (yield from pause(min(duration, rem), job)):
            return False
        if duration > rem + 1e-12:
            job["reason"] = "pair_expired"
            return False
        return True

    def send_msg(src: NodeCoord, dst: NodeCoord, bits: int, job: dict[str, Any], tag: str):
        ok = yield from fabric.send(src, dst, bits, job["deadline_s"], tag, is_background=False)
        if not ok:
            job["reason"] = f"classical_unconfirmed:{tag}"
        return ok

    def edge_rho_eff(edge: EdgeCoord) -> tuple[float, float]:
        gen = generators[edge]
        q_e = (gen.used + gen.waiting_units) / gen.capacity
        tau_raw = p.expected_pair_s
        if not math.isfinite(tau_raw):
            return float("inf"), q_e
        return (tau_raw / p.memory_t2_s) * (1.0 + q_e), q_e

    def edge_purified_params() -> tuple[float, float, float]:
        tau_raw = p.expected_pair_s
        if not math.isfinite(tau_raw):
            return 0.25, 0.0, float("inf")
        raw_born = _age_channel(_werner_channel(p.raw_bell_fidelity), 2.0 / p.excitation_rate_hz, p.memory_t2_s)
        f_second = float(raw_born[0])
        pair1_wait = (alpha_par - 1.0) * tau_raw + p.purification_local_s
        f_first = float(_age_channel(raw_born, 2.0 * pair1_wait, p.memory_t2_s)[0])
        f_pur, p_acc = _bbpssw_noisy(f_first, f_second, local_cnot_error)
        cl_pur_s = (
            p.wired_router_cycles + math.ceil((2 + p.correction_header_bits) / p.wired_width_bits)
        ) / p.wired_clock_hz + p.link_length_m / 2e8
        tau_pur = (alpha_par * tau_raw + p.purification_local_s + cl_pur_s) / p_acc
        return float(f_pur), float(p_acc), float(tau_pur)

    def expected_path_h0(path: list[NodeCoord]) -> float:
        base_s = p.expected_pair_s
        if not math.isfinite(base_s):
            return float("inf")
        total = 0.0
        for a, b in zip(path, path[1:]):
            gen = generators[_edge_key(a, b)]
            q_e = (gen.used + gen.waiting_units) / gen.capacity
            mem_q = max(
                max(0.0, (memories[n].used + memories[n].waiting_units + 1 - memories[n].capacity) / memories[n].capacity)
                for n in (a, b)
            )
            total += base_s * (1.0 + q_e + mem_q) + p.teleport_s + fabric.estimated_wait(a, b, p.control_bits)
        return total

    def estimate_h0(operands: list[_SimPyOperand], meeting: NodeCoord) -> tuple[float, float]:
        paths = [_xy_path(op.position, meeting) for op in operands]
        travel = max(expected_path_h0(path) for path in paths)
        gate_q = gates[meeting].used + gates[meeting].waiting_units
        before_gate = travel + gate_q * p.gate_s
        elapsed = before_gate + p.gate_s
        if not math.isfinite(elapsed):
            return elapsed, 0.0
        elem = _compose_pauli(
            _age_channel(_werner_channel(p.raw_bell_fidelity), 2.0 / p.excitation_rate_hz, p.memory_t2_s),
            teleport_noise,
        )
        channels = []
        for path in paths:
            ch = _identity_channel()
            for _ in path[1:]:
                ch = _compose_pauli(ch, elem)
            channels.append(_age_channel(ch, before_gate, p.memory_t2_s))
        posts = [_age_channel(_identity_channel(), p.gate_s, p.memory_t2_s) for _ in range(2)]
        q = _gate_process_fidelity(channels[0], channels[1], p.gate_pauli_error, post_a=posts[0], post_b=posts[1])
        return elapsed, q

    def estimate_adaptive(
        operands: list[_SimPyOperand], meeting: NodeCoord, *, allow_purify: bool
    ) -> tuple[float, float, bool]:
        tau_raw = p.expected_pair_s
        if not math.isfinite(tau_raw):
            return float("inf"), 0.0, False
        f_pur, _, tau_pur = edge_purified_params()
        elem_raw = _compose_pauli(
            _age_channel(_werner_channel(p.raw_bell_fidelity), 2.0 / p.excitation_rate_hz, p.memory_t2_s),
            teleport_noise,
        )
        elem_pur = _compose_pauli(_werner_channel(f_pur), teleport_noise)
        paths = [_xy_path(op.position, meeting) for op in operands]
        path_times: list[float] = []
        path_chs: list[np.ndarray] = []
        any_pur = False
        for path in paths:
            t_path = 0.0
            ch = _identity_channel()
            for a, b in zip(path, path[1:]):
                edge = _edge_key(a, b)
                rho_eff, q_e = edge_rho_eff(edge)
                use_pur = bool(allow_purify and rho_eff < rho_star)
                if use_pur:
                    any_pur = True
                mem_req = 2 if use_pur else 1
                mem_q = max(
                    max(
                        0.0,
                        (memories[n].used + memories[n].waiting_units + mem_req - memories[n].capacity)
                        / memories[n].capacity,
                    )
                    for n in (a, b)
                )
                service_s = tau_pur if use_pur else tau_raw
                t_path += service_s + tau_raw * (q_e + mem_q) + p.teleport_s + fabric.estimated_wait(a, b, p.control_bits)
                ch = _compose_pauli(ch, elem_pur if use_pur else elem_raw)
            path_times.append(t_path)
            path_chs.append(ch)
        travel = max(path_times) if path_times else 0.0
        gate_q = gates[meeting].used + gates[meeting].waiting_units
        before_gate = travel + gate_q * p.gate_s
        elapsed = before_gate + p.gate_s
        aged_inputs = [_age_channel(ch, before_gate, p.memory_t2_s) for ch in path_chs]
        posts = [_age_channel(_identity_channel(), p.gate_s, p.memory_t2_s) for _ in range(2)]
        q = _gate_process_fidelity(aged_inputs[0], aged_inputs[1], p.gate_pauli_error, post_a=posts[0], post_b=posts[1])
        return float(elapsed), float(q), any_pur

    def plan_job(req: dict[str, Any], operands: list[_SimPyOperand]) -> tuple[bool, NodeCoord, bool]:
        a, b = req["source"], req["destination"]
        if mode in {"always_raw", "always_purify"}:
            if policy == "hh":
                return True, b, (mode == "always_purify")
            if policy == "paper_midpoint":
                return True, _paper_meeting(a, b), (mode == "always_purify")
            if policy == "midpoint":
                return True, _minimax_meeting(a, b, p.mesh_side), (mode == "always_purify")
            weight = p.quality_weight_s if policy == "adaptive" else 0.0
            cands = []
            for m in _geodesic_meetings(a, b, p.mesh_side):
                el, q = estimate_h0(operands, m)
                cands.append((el + weight * (1.0 - q), el, -q, m))
            return True, min(cands)[3], (mode == "always_purify")

        t_rem = req["deadline_s"] - env.now
        f_min = p.minimum_process_fidelity
        weight = p.quality_weight_s if policy == "adaptive" else 0.0
        use_pur_gate = mode in {"coherence_gate_only", "joint_gate_plus_admission"}
        use_adm = mode in {"admission_only", "joint_gate_plus_admission"}
        if policy == "hh":
            candidates = [b]
        elif policy == "paper_midpoint":
            candidates = [_paper_meeting(a, b)]
        elif policy == "midpoint":
            candidates = [_minimax_meeting(a, b, p.mesh_side)]
        else:
            candidates = _geodesic_meetings(a, b, p.mesh_side)

        evals: list[dict[str, Any]] = []
        for m in candidates:
            t0, f0_est, _ = estimate_adaptive(operands, m, allow_purify=False)
            if use_pur_gate:
                t1, f1_est, any_pur = estimate_adaptive(operands, m, allow_purify=True)
            else:
                t1, f1_est, any_pur = t0, f0_est, False
            select_pur = bool(
                use_pur_gate
                and any_pur
                and (f0_est < f_min + fidelity_purify_margin)
                and (f1_est > f0_est)
                and (t_rem >= kappa * t1)
            )
            t_sel = t1 if select_pur else t0
            f_sel = f1_est if select_pur else f0_est
            f_best = max(f0_est, f1_est) if (use_pur_gate and any_pur and t1 <= deadline_shed_gamma * t_rem) else f0_est
            evals.append({
                "meeting": m,
                "t0": t0,
                "t_sel": t_sel,
                "f_sel": f_sel,
                "f_best": f_best,
                "select_pur": select_pur,
            })

        if use_adm:
            if (max(e["f_best"] for e in evals) < f_min - fidelity_shed_tol) or (
                min(e["t0"] for e in evals) > deadline_shed_gamma * t_rem
            ):
                best_ref = min(evals, key=lambda e: (e["t_sel"], -e["f_sel"], e["meeting"]))
                return False, best_ref["meeting"], False

        chosen = min(
            evals,
            key=lambda e: (
                0 if (e["f_sel"] >= f_min and e["t_sel"] <= t_rem) else 1,
                e["t_sel"] + weight * (1.0 - e["f_sel"]),
                e["t_sel"],
                -e["f_sel"],
                e["meeting"],
            ),
        )
        return True, chosen["meeting"], bool(chosen["select_pur"])

    def select_hop_rounds(edge: EdgeCoord, job: dict[str, Any], purify_planned: bool) -> int:
        if mode in {"always_raw", "admission_only"}:
            return 0
        if mode == "always_purify":
            return 1
        if not purify_planned:
            return 0
        rho_eff, q_e = edge_rho_eff(edge)
        if rho_eff >= rho_star:
            return 0
        _, _, tau_pur = edge_purified_params()
        est_hop_pur = tau_pur + p.expected_pair_s * q_e + p.teleport_s
        if (job["deadline_s"] - env.now) < kappa * est_hop_pur:
            return 0
        return 1

    def raw_pair(edge: EdgeCoord, job: dict[str, Any], phase: str):
        gateway = edge[0]
        interval = 1.0 / p.excitation_rate_hz + p.reset_s / 2.0 + p.link_length_m / (2.0 * 2e8)
        p_gen = p.generation_success
        for _ in range(p.max_attempts):
            job["epr_attempts"] += 1
            intermediate_at = None
            for r_idx in range(2):
                if not (yield from pause(interval, job)):
                    return None
                procs = [
                    env.process(send_msg(gateway, ep, p.herald_bits, job, f"herald:{phase}:{r_idx}"))
                    for ep in edge
                ]
                res_map = yield simpy.AllOf(env, procs)
                if not all(res_map[pr] is True for pr in procs):
                    return None
                if r_idx == 0:
                    intermediate_at = env.now
            if rng.random() < p_gen:
                job["raw_pairs"] += 1
                assert intermediate_at is not None
                expires_s = intermediate_at + p.memory_cutoff_s
                if env.now > expires_s:
                    job["reason"] = "pair_expired_during_generation"
                    return None
                ch = _age_channel(_werner_channel(p.raw_bell_fidelity), 2.0 * (env.now - intermediate_at), p.memory_t2_s)
                return pairs.allocate(ch, env.now, job["request_id"], expires_s)
            if env.now >= job["deadline_s"]:
                job["reason"] = "deadline"
                return None
        job["reason"] = "epr_attempt_bound"
        return None

    def prepare_level(level: int, edge: EdgeCoord, job: dict[str, Any], phase: str):
        if level == 0:
            return (yield from raw_pair(edge, job, phase))
        for _ in range(p.max_attempts):
            first = yield from prepare_level(level - 1, edge, job, phase)
            if first is None:
                return None
            second = yield from prepare_level(level - 1, edge, job, phase)
            if second is None:
                pairs.consume(first, job["request_id"])
                return None
            if not (yield from pause_pair(p.purification_local_s, job, [first, second])):
                pairs.consume(first, job["request_id"])
                pairs.consume(second, job["request_id"])
                return None
            a_ch = _age_channel(first.channel, 2.0 * (env.now - first.created_s), p.memory_t2_s)
            b_ch = _age_channel(second.channel, 2.0 * (env.now - second.created_s), p.memory_t2_s)
            fid, prob = _bbpssw_noisy(float(a_ch[0]), float(b_ch[0]), local_cnot_error)
            pairs.consume(first, job["request_id"])
            pairs.consume(second, job["request_id"])
            measured_at = env.now
            job["purification_attempts"] += 1
            if not (yield from send_msg(edge[0], edge[1], 2 + p.correction_header_bits, job, f"purification:{phase}")):
                return None
            if rng.random() < prob:
                job["purification_accepts"] += 1
                expires_s = min(first.expires_s, second.expires_s)
                if env.now > expires_s:
                    job["reason"] = "pair_expired_during_purification"
                    return None
                ch = _age_channel(_werner_channel(fid), 2.0 * (env.now - measured_at), p.memory_t2_s)
                return pairs.allocate(ch, env.now, job["request_id"], expires_s)
        job["reason"] = "purification_attempt_bound"
        return None

    def do_hop(op: _SimPyOperand, destination: NodeCoord, job: dict[str, Any], phase: str, purify_planned: bool):
        source = op.position
        edge = _edge_key(source, destination)
        rounds = select_hop_rounds(edge, job, purify_planned)
        if rounds > 0:
            job["purified_hops"] += 1
        else:
            job["raw_hops"] += 1
        leases: list[_SimPyLease] = []
        pair: _SimPyPair | None = None
        try:
            for ep in edge:
                before = env.now
                lease = yield from memories[ep].acquire(job["deadline_s"], 2**rounds)
                job["quantum_queue_wait_s"] += env.now - before
                if lease is None:
                    job["reason"] = "resource_deadline"
                    return False
                leases.append(lease)
            before = env.now
            bsm_lease = yield from generators[edge].acquire(job["deadline_s"], 1)
            job["quantum_queue_wait_s"] += env.now - before
            if bsm_lease is None:
                job["reason"] = "resource_deadline"
                return False
            leases.append(bsm_lease)
            if not (yield from send_msg(source, edge[0], p.control_bits, job, f"control:{phase}")):
                return False
            pair = yield from prepare_level(rounds, edge, job, phase)
            if pair is None:
                return False
            bsm_lease.release()
            if env.now > pair.expires_s:
                job["reason"] = "pair_expired"
                return False
            if not (yield from pause_pair(p.teleport_s, job, [pair])):
                return False
            op.age(env.now, p.memory_t2_s)
            pair_ch = _age_channel(pair.channel, 2.0 * (env.now - pair.created_s), p.memory_t2_s)
            op.channel = _compose_pauli(_compose_pauli(op.channel, pair_ch), teleport_noise)
            pairs.consume(pair, job["request_id"])
            job["consumed_pairs"] += 1
            job["quantum_hops"] += 1
            op.position = destination
            bits = int(rng.integers(0, 4))
            if not (yield from send_msg(source, destination, 2 + p.correction_header_bits, job, f"correction:{phase}:{bits}")):
                return False
            op.age(env.now, p.memory_t2_s)
            return True
        finally:
            if pair is not None and pair.pair_id in pairs.ready:
                pairs.consume(pair, job["request_id"])
            for l in reversed(leases):
                if not l.released:
                    l.release()

    def move_op(op: _SimPyOperand, path: list[NodeCoord], job: dict[str, Any], phase: str, purify_planned: bool):
        for dst in path[1:]:
            if not (yield from do_hop(op, dst, job, f"{op.name}:{phase}", purify_planned)):
                return False
        return True

    def execute_request(req: dict[str, Any]):
        delay = max(0.0, req["arrival_s"] - env.now)
        if delay > 0.0:
            yield env.timeout(delay)
        operands = [
            _SimPyOperand("a", req["source"], _identity_channel(), env.now),
            _SimPyOperand("b", req["destination"], _identity_channel(), env.now),
        ]
        job: dict[str, Any] = {
            "request_id": req["request_id"],
            "deadline_s": req["deadline_s"],
            "reason": "",
            "epr_attempts": 0,
            "raw_pairs": 0,
            "purification_attempts": 0,
            "purification_accepts": 0,
            "consumed_pairs": 0,
            "quantum_hops": 0,
            "purified_hops": 0,
            "raw_hops": 0,
            "quantum_queue_wait_s": 0.0,
        }
        admitted, meeting, purify_planned = plan_job(req, operands)
        if not admitted:
            rows.append({
                "request_id": req["request_id"],
                "completed": False,
                "quality_qualified": False,
                "latency_s": env.now - req["arrival_s"],
                "process_fidelity": None,
                "terminal_reason": "admission_shed_infeasible",
                **{k: job[k] for k in ("epr_attempts", "raw_pairs", "purification_attempts", "purification_accepts", "consumed_pairs", "quantum_hops", "purified_hops", "raw_hops", "quantum_queue_wait_s")},
            })
            return

        paths = [_xy_path(op.position, meeting) for op in operands]
        move_procs = [env.process(move_op(op, path, job, "out", purify_planned)) for op, path in zip(operands, paths)]
        res_map = yield simpy.AllOf(env, move_procs)
        success = all(res_map[pr] is True for pr in move_procs)
        input_channels: list[np.ndarray] | None = None
        if success:
            before = env.now
            gate_lease = yield from gates[meeting].acquire(job["deadline_s"], 1)
            job["quantum_queue_wait_s"] += env.now - before
            if gate_lease is None:
                job["reason"] = "resource_deadline"
                success = False
            else:
                try:
                    for op in operands:
                        op.age(env.now, p.memory_t2_s)
                    input_channels = [op.channel.copy() for op in operands]
                    for op in operands:
                        op.channel = _identity_channel()
                        op.last_update_s = env.now
                    success = yield from pause(p.gate_s, job)
                finally:
                    gate_lease.release()
        fidelity: float | None = None
        if success:
            assert input_channels is not None
            for op in operands:
                op.age(env.now, p.memory_t2_s)
            fidelity = _gate_process_fidelity(
                input_channels[0],
                input_channels[1],
                p.gate_pauli_error,
                post_a=operands[0].channel,
                post_b=operands[1].channel,
            )
        good = bool(success and fidelity is not None and fidelity >= p.minimum_process_fidelity)
        rows.append({
            "request_id": req["request_id"],
            "completed": success,
            "quality_qualified": good,
            "latency_s": env.now - req["arrival_s"],
            "process_fidelity": fidelity,
            "terminal_reason": "completed" if success else (job["reason"] or "deadline"),
            **{k: job[k] for k in ("epr_attempts", "raw_pairs", "purification_attempts", "purification_accepts", "consumed_pairs", "quantum_hops", "purified_hops", "raw_hops", "quantum_queue_wait_s")},
        })

    for r in reqs:
        env.process(execute_request(r))
    env.run()

    all_res = [*memories.values(), *gates.values(), *generators.values(), *fabric.wired.values()]
    leaked = sum(1 for res in all_res if res.used or res.waiting_units)
    if leaked > 0 or pairs.ready or not fabric.radio_idle or len(rows) != len(reqs):
        raise RuntimeError(f"Pure-SimPy H1 leaked resources: leaked={leaked}, ready_pairs={len(pairs.ready)}")

    rows.sort(key=lambda r: r["request_id"])
    offered = len(rows)
    part = _verify_terminal_partition(rows, offered)
    comp = [r for r in rows if r["completed"]]
    qual = sum(1 for r in rows if r["quality_qualified"])
    summary = {
        "evidence_class": "EC-3",
        "backend": "Pure-SimPy 4.1.1 (zero sequence/dequint imports)",
        "mode": mode,
        "seed": int(seed),
        "workload_sha256": w_sha,
        "offered": offered,
        "completed": len(comp),
        "quality_qualified": qual,
        "completion_rate": len(comp) / offered,
        "quality_qualified_rate": qual / offered,
        "admission_shed": part["admission_shed"],
        "terminal_partition": part,
        "mean_completed_latency_s": float(np.mean([r["latency_s"] for r in comp])) if comp else None,
        "p95_completed_latency_s": float(np.percentile([r["latency_s"] for r in comp], 95)) if comp else None,
        "mean_completed_process_fidelity": float(np.mean([r["process_fidelity"] for r in comp])) if comp else None,
        "attempts": sum(r["epr_attempts"] for r in rows),
        "raw_pairs": sum(r["raw_pairs"] for r in rows),
        "consumed_pairs": sum(r["consumed_pairs"] for r in rows),
        "purification_attempts": sum(r["purification_attempts"] for r in rows),
        "purification_accepts": sum(r["purification_accepts"] for r in rows),
        "purified_hops": sum(r["purified_hops"] for r in rows),
        "raw_hops": sum(r["raw_hops"] for r in rows),
        "rho_star": rho_star,
        "wall_time_s": time.perf_counter() - started,
        "resource_leaks": 0,
    }
    return {"summary": summary, "requests": rows}


# ---------------------------------------------------------------------------
# Pure-SimPy H2 Engine (Zero sequence / dequint / dequint_v2 imports)
# ---------------------------------------------------------------------------

def _simpy_switch_stages(num_links: int, num_servers: int) -> int:
    ports = max(num_links, num_servers)
    if ports < 2:
        return 0
    return (ports - 1).bit_length()


def _simpy_allocate_h2_bsms(
    side: int,
    architecture: str,
    capacity_multiplier: int,
    beta_pool: float = 0.50,
    tile_size: int = 2,
) -> dict[str, Any]:
    edges = _mesh_edges(side)
    edge_count = len(edges)
    total_servers = capacity_multiplier * edge_count
    grouped: dict[TileCoord, list[EdgeCoord]] = defaultdict(list)
    for e in edges:
        a, _ = e
        grouped[(a[0] // tile_size, a[1] // tile_size)].append(e)
    clusters = {cid: sorted(grouped[cid]) for cid in sorted(grouped)}
    edge_to_cluster = {e: cid for cid, elist in clusters.items() for e in elist}

    def allocate_prop(budget: int) -> dict[TileCoord, int]:
        cids = sorted(clusters.keys())
        k = len(cids)
        if budget % edge_count == 0:
            mult = budget // edge_count
            return {cid: mult * len(clusters[cid]) for cid in cids}
        alloc = {cid: 1 for cid in cids}
        rem = budget - k
        shares = {cid: rem * len(clusters[cid]) / edge_count for cid in cids}
        floors = {cid: int(math.floor(shares[cid])) for cid in cids}
        for cid in cids:
            alloc[cid] += floors[cid]
        leftover = rem - sum(floors.values())
        for cid in sorted(cids, key=lambda c: (-(shares[c] - floors[c]), c))[:leftover]:
            alloc[cid] += 1
        return alloc

    tier0: dict[EdgeCoord, int] = {e: 0 for e in edges}
    tier1: dict[TileCoord, int] = {cid: 0 for cid in clusters}
    global_pool = 0
    stages_per_pool: dict[Any, int] = {}

    if architecture == "pure_per_link":
        for e in edges:
            tier0[e] = capacity_multiplier
    elif architecture == "pure_global_pool":
        global_pool = total_servers
        stages_per_pool = {"global": _simpy_switch_stages(edge_count, global_pool)}
    elif architecture == "pure_regional_pool":
        tier1 = allocate_prop(total_servers)
        stages_per_pool = {cid: _simpy_switch_stages(len(clusters[cid]), tier1[cid]) for cid in clusters}
    elif architecture == "tiered_hybrid":
        tier1_tot = int(round(total_servers * beta_pool))
        tier0_tot = total_servers - tier1_tot
        base_cap, rem = divmod(tier0_tot, edge_count)
        for e in edges:
            tier0[e] = base_cap
        if rem > 0:
            btw: dict[EdgeCoord, int] = {e: 0 for e in edges}
            all_n = _mesh_nodes(side)
            for s_n in all_n:
                for d_n in all_n:
                    if s_n != d_n:
                        pth = _xy_path(s_n, d_n)
                        for a_n, b_n in zip(pth, pth[1:]):
                            btw[_edge_key(a_n, b_n)] += 1
            for e in sorted(edges, key=lambda ed: (-btw[ed], ed))[:rem]:
                tier0[e] += 1
        tier1 = allocate_prop(tier1_tot)
        stages_per_pool = {cid: _simpy_switch_stages(len(clusters[cid]), tier1[cid]) for cid in clusters}
    else:
        raise ValueError(f"Unknown H2 architecture {architecture!r}")

    assert sum(tier0.values()) + sum(tier1.values()) + global_pool == total_servers
    return {
        "total_servers": total_servers,
        "tier0_per_edge": tier0,
        "tier1_per_cluster": tier1,
        "global_pool": global_pool,
        "edge_to_cluster": edge_to_cluster,
        "stages_per_pool": stages_per_pool,
        "max_stages": max(stages_per_pool.values()) if stages_per_pool else 0,
    }


def simpy_run_h2(
    params: SimPyMeshParams,
    workload: Sequence[Mapping[str, Any]],
    *,
    architecture: str,
    stage_loss_db: float,
    reconfig_delay_s: float,
    seed: int,
    capacity_multiplier: int = 2,
    spillover_queue_threshold: int = 0,
    policy: str = "adaptive",
) -> dict[str, Any]:
    """Pure-SimPy (simpy==4.1.1) independent H2 equal-capacity BSM DES engine. Zero sequence/dequint/dequint_v2 imports!"""
    started = time.perf_counter()
    p = params.validate()
    if architecture not in VALID_SIMPY_H2_ARCHS:
        raise ValueError(f"Unknown architecture {architecture!r}; expected one of {sorted(VALID_SIMPY_H2_ARCHS)}")
    if policy not in VALID_POLICIES:
        raise ValueError(f"Unknown policy {policy!r}")
    reqs = _normalize_workload(workload, p.mesh_side)
    w_sha = _workload_sha256(reqs)

    env = simpy.Environment()
    rng = np.random.default_rng(np.random.SeedSequence([int(seed), 987654321, 2]))
    all_nodes = _mesh_nodes(p.mesh_side)
    memories = {n: _SimPySingleResource(env, f"mem:{n}", p.communication_memories) for n in all_nodes}
    gates = {n: _SimPySingleResource(env, f"gate:{n}", 1) for n in all_nodes}
    fabric = _SimPyClassicalFabric(env, p, fabric_mode="wired_xy")
    pairs = _SimPyPairTable()
    teleport_noise = _pauli_depolarizing(p.teleport_pauli_error)

    alloc = _simpy_allocate_h2_bsms(p.mesh_side, architecture, capacity_multiplier)
    edge_to_cluster: dict[EdgeCoord, TileCoord] = alloc["edge_to_cluster"]
    stages_per_pool: dict[Any, int] = alloc["stages_per_pool"]
    tier0_res: dict[EdgeCoord, _SimPySingleResource | None] = {
        e: (_SimPySingleResource(env, f"t0:{e}", cap) if cap >= 1 else None)
        for e, cap in alloc["tier0_per_edge"].items()
    }
    tier1_res: dict[TileCoord, _SimPySingleResource] = {
        cid: _SimPySingleResource(env, f"t1:{cid}", cap)
        for cid, cap in alloc["tier1_per_cluster"].items()
        if cap >= 1
    }
    global_res: _SimPySingleResource | None = (
        _SimPySingleResource(env, "global_bsm", alloc["global_pool"]) if alloc["global_pool"] >= 1 else None
    )

    p_gen_t0 = p.generation_success
    pool_p_gen: dict[Any, float] = {
        pid: p_gen_t0 * (10.0 ** (-2.0 * (st * stage_loss_db) / 10.0))
        for pid, st in stages_per_pool.items()
    }
    pool_reconfig: dict[Any, float] = {
        pid: (reconfig_delay_s if st > 0 else 0.0)
        for pid, st in stages_per_pool.items()
    }
    rows: list[dict[str, Any]] = []

    def select_bsm(edge: EdgeCoord) -> tuple[_SimPySingleResource, str, float, float]:
        if architecture == "pure_per_link":
            res = tier0_res[edge]
            assert res is not None
            return res, "tier0", p_gen_t0, 0.0
        if architecture == "pure_global_pool":
            assert global_res is not None
            return global_res, "global", pool_p_gen["global"], pool_reconfig["global"]
        cid = edge_to_cluster[edge]
        t1 = tier1_res[cid]
        if architecture == "pure_regional_pool":
            return t1, "tier1", pool_p_gen[cid], pool_reconfig[cid]
        t0 = tier0_res[edge]
        if t0 is None:
            return t1, "tier1", pool_p_gen[cid], pool_reconfig[cid]
        if t0.used < t0.capacity:
            return t0, "tier0", p_gen_t0, 0.0
        if (t0.used + t0.waiting_units) > spillover_queue_threshold:
            return t1, "tier1", pool_p_gen[cid], pool_reconfig[cid]
        return t0, "tier0", p_gen_t0, 0.0

    def pause(duration: float, job: dict[str, Any]):
        rem = job["deadline_s"] - env.now
        if rem <= 0.0:
            job["reason"] = "deadline"
            return False
        step = min(duration, rem)
        if step > 0.0:
            yield env.timeout(step)
        if duration > rem + 1e-12:
            job["reason"] = "deadline"
            return False
        return True

    def pause_pair(duration: float, job: dict[str, Any], active_pairs: list[_SimPyPair]):
        rem = min(pr.expires_s for pr in active_pairs) - env.now
        if rem < 0.0:
            job["reason"] = "pair_expired"
            return False
        if not (yield from pause(min(duration, rem), job)):
            return False
        if duration > rem + 1e-12:
            job["reason"] = "pair_expired"
            return False
        return True

    def send_msg(src: NodeCoord, dst: NodeCoord, bits: int, job: dict[str, Any], tag: str):
        ok = yield from fabric.send(src, dst, bits, job["deadline_s"], tag, is_background=False)
        if not ok:
            job["reason"] = f"classical_unconfirmed:{tag}"
        return ok

    def expected_path(path: list[NodeCoord]) -> float:
        total = 0.0
        for a, b in zip(path, path[1:]):
            edge = _edge_key(a, b)
            gen, _, p_gen, rec_s = select_bsm(edge)
            if p_gen <= 0.0:
                return float("inf")
            base_s = p.attempt_s / p_gen
            q_e = (gen.used + gen.waiting_units) / gen.capacity
            mem_q = max(
                max(0.0, (memories[n].used + memories[n].waiting_units + 1 - memories[n].capacity) / memories[n].capacity)
                for n in (a, b)
            )
            total += base_s * (1.0 + q_e + mem_q) + rec_s + p.teleport_s + fabric.estimated_wait(a, b, p.control_bits)
        return total

    def choose_meeting(operands: list[_SimPyOperand], req: dict[str, Any]) -> NodeCoord:
        a, b = req["source"], req["destination"]
        if policy == "hh":
            return b
        if policy == "paper_midpoint":
            return _paper_meeting(a, b)
        if policy == "midpoint":
            return _minimax_meeting(a, b, p.mesh_side)
        weight = p.quality_weight_s if policy == "adaptive" else 0.0
        elem = _compose_pauli(
            _age_channel(_werner_channel(p.raw_bell_fidelity), 2.0 / p.excitation_rate_hz, p.memory_t2_s),
            teleport_noise,
        )
        cands = []
        for m in _geodesic_meetings(a, b, p.mesh_side):
            paths = [_xy_path(op.position, m) for op in operands]
            travel = max(expected_path(pth) for pth in paths)
            gate_q = gates[m].used + gates[m].waiting_units
            before_gate = travel + gate_q * p.gate_s
            elapsed = before_gate + p.gate_s
            if not math.isfinite(elapsed):
                q = 0.0
            else:
                chs = []
                for pth in paths:
                    ch = _identity_channel()
                    for _ in pth[1:]:
                        ch = _compose_pauli(ch, elem)
                    chs.append(_age_channel(ch, before_gate, p.memory_t2_s))
                posts = [_age_channel(_identity_channel(), p.gate_s, p.memory_t2_s) for _ in range(2)]
                q = _gate_process_fidelity(chs[0], chs[1], p.gate_pauli_error, post_a=posts[0], post_b=posts[1])
            cands.append((elapsed + weight * (1.0 - q), elapsed, -q, m))
        return min(cands)[3]

    def raw_pair(edge: EdgeCoord, job: dict[str, Any], phase: str, tier_tag: str, p_gen: float):
        gateway = edge[0]
        interval = 1.0 / p.excitation_rate_hz + p.reset_s / 2.0 + p.link_length_m / (2.0 * 2e8)
        for _ in range(p.max_attempts):
            job["epr_attempts"] += 1
            if tier_tag == "tier0":
                job["tier0_attempts"] += 1
            else:
                job["tier1_attempts"] += 1
            intermediate_at = None
            for r_idx in range(2):
                if not (yield from pause(interval, job)):
                    return None
                procs = [
                    env.process(send_msg(gateway, ep, p.herald_bits, job, f"herald:{phase}:{r_idx}"))
                    for ep in edge
                ]
                res_map = yield simpy.AllOf(env, procs)
                if not all(res_map[pr] is True for pr in procs):
                    return None
                if r_idx == 0:
                    intermediate_at = env.now
            if rng.random() < p_gen:
                job["raw_pairs"] += 1
                assert intermediate_at is not None
                expires_s = intermediate_at + p.memory_cutoff_s
                if env.now > expires_s:
                    job["reason"] = "pair_expired_during_generation"
                    return None
                ch = _age_channel(_werner_channel(p.raw_bell_fidelity), 2.0 * (env.now - intermediate_at), p.memory_t2_s)
                return pairs.allocate(ch, env.now, job["request_id"], expires_s)
            if env.now >= job["deadline_s"]:
                job["reason"] = "deadline"
                return None
        job["reason"] = "epr_attempt_bound"
        return None

    def do_hop(op: _SimPyOperand, destination: NodeCoord, job: dict[str, Any], phase: str):
        source = op.position
        edge = _edge_key(source, destination)
        leases: list[_SimPyLease] = []
        pair: _SimPyPair | None = None
        try:
            for ep in edge:
                before = env.now
                lease = yield from memories[ep].acquire(job["deadline_s"], 1)
                job["quantum_queue_wait_s"] += env.now - before
                if lease is None:
                    job["reason"] = "resource_deadline"
                    return False
                leases.append(lease)
            gen, tier_tag, p_gen, rec_s = select_bsm(edge)
            if tier_tag == "tier0":
                job["tier0_hops"] += 1
            else:
                job["tier1_hops"] += 1
            before = env.now
            bsm_lease = yield from gen.acquire(job["deadline_s"], 1)
            job["quantum_queue_wait_s"] += env.now - before
            if bsm_lease is None:
                job["reason"] = "resource_deadline"
                return False
            leases.append(bsm_lease)
            if rec_s > 0.0:
                if not (yield from pause(rec_s, job)):
                    return False
            if not (yield from send_msg(source, edge[0], p.control_bits, job, f"control:{phase}")):
                return False
            pair = yield from raw_pair(edge, job, phase, tier_tag, p_gen)
            if pair is None:
                return False
            bsm_lease.release()
            if env.now > pair.expires_s:
                job["reason"] = "pair_expired"
                return False
            if not (yield from pause_pair(p.teleport_s, job, [pair])):
                return False
            op.age(env.now, p.memory_t2_s)
            pair_ch = _age_channel(pair.channel, 2.0 * (env.now - pair.created_s), p.memory_t2_s)
            op.channel = _compose_pauli(_compose_pauli(op.channel, pair_ch), teleport_noise)
            pairs.consume(pair, job["request_id"])
            job["consumed_pairs"] += 1
            job["quantum_hops"] += 1
            op.position = destination
            bits = int(rng.integers(0, 4))
            if not (yield from send_msg(source, destination, 2 + p.correction_header_bits, job, f"correction:{phase}:{bits}")):
                return False
            op.age(env.now, p.memory_t2_s)
            return True
        finally:
            if pair is not None and pair.pair_id in pairs.ready:
                pairs.consume(pair, job["request_id"])
            for l in reversed(leases):
                if not l.released:
                    l.release()

    def move_op(op: _SimPyOperand, path: list[NodeCoord], job: dict[str, Any], phase: str):
        for dst in path[1:]:
            if not (yield from do_hop(op, dst, job, f"{op.name}:{phase}")):
                return False
        return True

    def execute_request(req: dict[str, Any]):
        delay = max(0.0, req["arrival_s"] - env.now)
        if delay > 0.0:
            yield env.timeout(delay)
        operands = [
            _SimPyOperand("a", req["source"], _identity_channel(), env.now),
            _SimPyOperand("b", req["destination"], _identity_channel(), env.now),
        ]
        job: dict[str, Any] = {
            "request_id": req["request_id"],
            "deadline_s": req["deadline_s"],
            "reason": "",
            "epr_attempts": 0,
            "raw_pairs": 0,
            "consumed_pairs": 0,
            "quantum_hops": 0,
            "tier0_attempts": 0,
            "tier1_attempts": 0,
            "tier0_hops": 0,
            "tier1_hops": 0,
            "quantum_queue_wait_s": 0.0,
        }
        meeting = choose_meeting(operands, req)
        paths = [_xy_path(op.position, meeting) for op in operands]
        move_procs = [env.process(move_op(op, pth, job, "out")) for op, pth in zip(operands, paths)]
        res_map = yield simpy.AllOf(env, move_procs)
        success = all(res_map[pr] is True for pr in move_procs)
        input_channels: list[np.ndarray] | None = None
        if success:
            gate_lease = yield from gates[meeting].acquire(job["deadline_s"], 1)
            if gate_lease is None:
                job["reason"] = "resource_deadline"
                success = False
            else:
                try:
                    for op in operands:
                        op.age(env.now, p.memory_t2_s)
                    input_channels = [op.channel.copy() for op in operands]
                    for op in operands:
                        op.channel = _identity_channel()
                        op.last_update_s = env.now
                    success = yield from pause(p.gate_s, job)
                finally:
                    gate_lease.release()
        fidelity: float | None = None
        if success:
            assert input_channels is not None
            for op in operands:
                op.age(env.now, p.memory_t2_s)
            fidelity = _gate_process_fidelity(
                input_channels[0],
                input_channels[1],
                p.gate_pauli_error,
                post_a=operands[0].channel,
                post_b=operands[1].channel,
            )
        good = bool(success and fidelity is not None and fidelity >= p.minimum_process_fidelity)
        rows.append({
            "request_id": req["request_id"],
            "completed": success,
            "quality_qualified": good,
            "latency_s": env.now - req["arrival_s"],
            "process_fidelity": fidelity,
            "terminal_reason": "completed" if success else (job["reason"] or "deadline"),
            **{k: job[k] for k in ("epr_attempts", "raw_pairs", "consumed_pairs", "quantum_hops", "tier0_attempts", "tier1_attempts", "tier0_hops", "tier1_hops", "quantum_queue_wait_s")},
        })

    for r in reqs:
        env.process(execute_request(r))
    env.run()

    all_res = [
        *(r for r in tier0_res.values() if r is not None),
        *tier1_res.values(),
        *memories.values(),
        *gates.values(),
        *fabric.wired.values(),
    ]
    if global_res is not None:
        all_res.append(global_res)
    leaked = sum(1 for res in all_res if res.used or res.waiting_units)
    if leaked > 0 or pairs.ready or not fabric.radio_idle or len(rows) != len(reqs):
        raise RuntimeError(f"Pure-SimPy H2 leaked resources: leaked={leaked}, ready_pairs={len(pairs.ready)}")

    rows.sort(key=lambda r: r["request_id"])
    offered = len(rows)
    part = _verify_terminal_partition(rows, offered)
    comp = [r for r in rows if r["completed"]]
    qual = sum(1 for r in rows if r["quality_qualified"])
    max_stages = int(alloc["max_stages"])
    eff_p_gen_t1 = p_gen_t0 * (10.0 ** (-2.0 * (max_stages * stage_loss_db) / 10.0))
    summary = {
        "evidence_class": "EC-3",
        "backend": "Pure-SimPy 4.1.1 (zero sequence/dequint imports)",
        "architecture": architecture,
        "seed": int(seed),
        "workload_sha256": w_sha,
        "offered": offered,
        "completed": len(comp),
        "quality_qualified": qual,
        "completion_rate": len(comp) / offered,
        "quality_qualified_rate": qual / offered,
        "terminal_partition": part,
        "total_bsm_servers": int(alloc["total_servers"]),
        "max_switch_stages": max_stages,
        "effective_p_gen_tier1": eff_p_gen_t1,
        "mean_completed_latency_s": float(np.mean([r["latency_s"] for r in comp])) if comp else None,
        "p95_completed_latency_s": float(np.percentile([r["latency_s"] for r in comp], 95)) if comp else None,
        "mean_completed_process_fidelity": float(np.mean([r["process_fidelity"] for r in comp])) if comp else None,
        "attempts": sum(r["epr_attempts"] for r in rows),
        "raw_pairs": sum(r["raw_pairs"] for r in rows),
        "consumed_pairs": sum(r["consumed_pairs"] for r in rows),
        "tier0_hops": sum(r["tier0_hops"] for r in rows),
        "tier1_hops": sum(r["tier1_hops"] for r in rows),
        "wall_time_s": time.perf_counter() - started,
        "resource_leaks": 0,
    }
    return {"summary": summary, "requests": rows}


# ---------------------------------------------------------------------------
# Pure-SimPy H4 Engine (Zero sequence / dequint / dequint_v2 imports)
# ---------------------------------------------------------------------------

def simpy_run_h4(
    params: SimPyMeshParams,
    workload: Sequence[Mapping[str, Any]],
    *,
    fabric_mode: str,
    control_scope: str,
    radio_channels: int,
    hybrid_hop_threshold: int,
    background_syndrome_rate_hz: float,
    seed: int,
    background_packet_bits: int = 256,
    policy: str = "midpoint",
) -> dict[str, Any]:
    """Pure-SimPy (simpy==4.1.1) independent H4 classical+quantum DES engine with exact per-channel FDMA
    token ring M_ch = ceil(N/C). Zero sequence/dequint/dequint_v2 imports!
    """
    started = time.perf_counter()
    p = params.validate()
    if fabric_mode not in VALID_SIMPY_H4_MODES:
        raise ValueError(f"Unknown fabric_mode {fabric_mode!r}; expected one of {sorted(VALID_SIMPY_H4_MODES)}")
    if control_scope not in VALID_SIMPY_H4_SCOPES:
        raise ValueError(f"Unknown control_scope {control_scope!r}; expected one of {sorted(VALID_SIMPY_H4_SCOPES)}")
    if policy not in VALID_POLICIES:
        raise ValueError(f"Unknown policy {policy!r}")
    reqs = _normalize_workload(workload, p.mesh_side)
    w_sha = _workload_sha256(reqs)

    env = simpy.Environment()
    rng = np.random.default_rng(np.random.SeedSequence([int(seed), 987654321, 4]))
    all_nodes = _mesh_nodes(p.mesh_side)
    memories = {n: _SimPySingleResource(env, f"mem:{n}", p.communication_memories) for n in all_nodes}
    gates = {n: _SimPySingleResource(env, f"gate:{n}", 1) for n in all_nodes}
    generators = {e: _SimPySingleResource(env, f"bsm:{e}", p.link_servers) for e in _mesh_edges(p.mesh_side)}
    herald_always_wired = fabric_mode == "hybrid_plane_sep"
    fabric = _SimPyClassicalFabric(
        env,
        p,
        fabric_mode=fabric_mode,
        radio_channels=radio_channels,
        hybrid_hop_threshold=hybrid_hop_threshold,
        herald_always_wired=herald_always_wired,
    )
    pairs = _SimPyPairTable()
    teleport_noise = _pauli_depolarizing(p.teleport_pauli_error)
    last_quantum_deadline_s = max(r["deadline_s"] for r in reqs)
    horizon_s = last_quantum_deadline_s + 5e-5
    remaining_quantum = [len(reqs)]
    bg_rounds = [0]
    rows: list[dict[str, Any]] = []

    def pause(duration: float, job: dict[str, Any]):
        rem = job["deadline_s"] - env.now
        if rem <= 0.0:
            job["reason"] = "deadline"
            return False
        step = min(duration, rem)
        if step > 0.0:
            yield env.timeout(step)
        if duration > rem + 1e-12:
            job["reason"] = "deadline"
            return False
        return True

    def pause_pair(duration: float, job: dict[str, Any], active_pairs: list[_SimPyPair]):
        rem = min(pr.expires_s for pr in active_pairs) - env.now
        if rem < 0.0:
            job["reason"] = "pair_expired"
            return False
        if not (yield from pause(min(duration, rem), job)):
            return False
        if duration > rem + 1e-12:
            job["reason"] = "pair_expired"
            return False
        return True

    def send_msg(src: NodeCoord, dst: NodeCoord, bits: int, job: dict[str, Any], tag: str):
        ok = yield from fabric.send(src, dst, bits, job["deadline_s"], tag, is_background=False)
        if not ok:
            job["reason"] = f"classical_unconfirmed:{tag}"
        return ok

    def raw_pair(edge: EdgeCoord, job: dict[str, Any], phase: str):
        gateway = edge[0]
        interval = 1.0 / p.excitation_rate_hz + p.reset_s / 2.0 + p.link_length_m / (2.0 * 2e8)
        p_gen = p.generation_success
        for _ in range(p.max_attempts):
            job["epr_attempts"] += 1
            intermediate_at = None
            for r_idx in range(2):
                if not (yield from pause(interval, job)):
                    return None
                procs = [
                    env.process(send_msg(gateway, ep, p.herald_bits, job, f"herald:{phase}:{r_idx}"))
                    for ep in edge
                ]
                res_map = yield simpy.AllOf(env, procs)
                if not all(res_map[pr] is True for pr in procs):
                    return None
                if r_idx == 0:
                    intermediate_at = env.now
            if rng.random() < p_gen:
                job["raw_pairs"] += 1
                assert intermediate_at is not None
                expires_s = intermediate_at + p.memory_cutoff_s
                if env.now > expires_s:
                    job["reason"] = "pair_expired_during_generation"
                    return None
                ch = _age_channel(_werner_channel(p.raw_bell_fidelity), 2.0 * (env.now - intermediate_at), p.memory_t2_s)
                return pairs.allocate(ch, env.now, job["request_id"], expires_s)
            if env.now >= job["deadline_s"]:
                job["reason"] = "deadline"
                return None
        job["reason"] = "epr_attempt_bound"
        return None

    def move_1hop(op: _SimPyOperand, path: list[NodeCoord], job: dict[str, Any], phase: str):
        for dst in path[1:]:
            src = op.position
            edge = _edge_key(src, dst)
            leases: list[_SimPyLease] = []
            pair: _SimPyPair | None = None
            try:
                for ep in edge:
                    lease = yield from memories[ep].acquire(job["deadline_s"], 1)
                    if lease is None:
                        job["reason"] = "resource_deadline"
                        return False
                    leases.append(lease)
                bsm_lease = yield from generators[edge].acquire(job["deadline_s"], 1)
                if bsm_lease is None:
                    job["reason"] = "resource_deadline"
                    return False
                leases.append(bsm_lease)
                if not (yield from send_msg(src, edge[0], p.control_bits, job, f"control:{op.name}:{phase}")):
                    return False
                pair = yield from raw_pair(edge, job, f"{op.name}:{phase}")
                if pair is None:
                    return False
                bsm_lease.release()
                if env.now > pair.expires_s:
                    job["reason"] = "pair_expired"
                    return False
                if not (yield from pause_pair(p.teleport_s, job, [pair])):
                    return False
                op.age(env.now, p.memory_t2_s)
                pair_ch = _age_channel(pair.channel, 2.0 * (env.now - pair.created_s), p.memory_t2_s)
                op.channel = _compose_pauli(_compose_pauli(op.channel, pair_ch), teleport_noise)
                pairs.consume(pair, job["request_id"])
                job["consumed_pairs"] += 1
                job["quantum_hops"] += 1
                op.position = dst
                bits = int(rng.integers(0, 4))
                if not (yield from send_msg(src, dst, 2 + p.correction_header_bits, job, f"correction:{op.name}:{phase}:{bits}")):
                    return False
                op.age(env.now, p.memory_t2_s)
            finally:
                if pair is not None and pair.pair_id in pairs.ready:
                    pairs.consume(pair, job["request_id"])
                for l in reversed(leases):
                    if not l.released:
                        l.release()
        return True

    def move_multihop(op: _SimPyOperand, path: list[NodeCoord], final_target: NodeCoord, job: dict[str, Any], phase: str):
        if len(path) <= 1:
            return True
        ff_procs: list[simpy.Process] = []
        for hop_idx, dst in enumerate(path[1:]):
            src = op.position
            edge = _edge_key(src, dst)
            hop_phase = f"{op.name}:{phase}:h{hop_idx}"
            leases: list[_SimPyLease] = []
            pair: _SimPyPair | None = None
            try:
                for ep in edge:
                    lease = yield from memories[ep].acquire(job["deadline_s"], 1)
                    if lease is None:
                        job["reason"] = "resource_deadline"
                        return False
                    leases.append(lease)
                bsm_lease = yield from generators[edge].acquire(job["deadline_s"], 1)
                if bsm_lease is None:
                    job["reason"] = "resource_deadline"
                    return False
                leases.append(bsm_lease)
                pair = yield from raw_pair(edge, job, hop_phase)
                if pair is None:
                    return False
                bsm_lease.release()
                if env.now > pair.expires_s:
                    job["reason"] = "pair_expired"
                    return False
                if not (yield from pause_pair(p.teleport_s, job, [pair])):
                    return False
                op.age(env.now, p.memory_t2_s)
                pair_ch = _age_channel(pair.channel, 2.0 * (env.now - pair.created_s), p.memory_t2_s)
                op.channel = _compose_pauli(_compose_pauli(op.channel, pair_ch), teleport_noise)
                pairs.consume(pair, job["request_id"])
                job["consumed_pairs"] += 1
                job["quantum_hops"] += 1
                op.position = dst
                bits = int(rng.integers(0, 4))
                ff_procs.append(
                    env.process(send_msg(src, final_target, 2 + p.correction_header_bits, job, f"pauli_ff:{hop_phase}:{bits}"))
                )
            finally:
                if pair is not None and pair.pair_id in pairs.ready:
                    pairs.consume(pair, job["request_id"])
                for l in reversed(leases):
                    if not l.released:
                        l.release()
        if ff_procs:
            res_map = yield simpy.AllOf(env, ff_procs)
            if not all(res_map[pr] is True for pr in ff_procs):
                return False
        op.age(env.now, p.memory_t2_s)
        return True

    def bg_packet(src: NodeCoord, target: NodeCoord, pkt_deadline: float, r_idx: int):
        yield from fabric.send(src, target, background_packet_bits, pkt_deadline, f"syndrome:r{r_idx}", is_background=True)

    def bg_syndrome_loop():
        if background_syndrome_rate_hz <= 0.0:
            return
        period_s = 1.0 / background_syndrome_rate_hz
        first_arr = min(r["arrival_s"] for r in reqs)
        if first_arr > env.now:
            yield env.timeout(first_arr - env.now)
        decoder = (p.mesh_side // 2, p.mesh_side // 2)
        r_idx = 0
        while True:
            if remaining_quantum[0] <= 0 or env.now >= last_quantum_deadline_s:
                return
            pkt_deadline = min(horizon_s - 1e-6, env.now + period_s)
            if pkt_deadline <= env.now + 1e-11:
                return
            bg_rounds[0] += 1
            for core in all_nodes:
                if core != decoder:
                    env.process(bg_packet(core, decoder, pkt_deadline, r_idx))
            r_idx += 1
            if env.now + period_s >= last_quantum_deadline_s:
                return
            yield env.timeout(period_s)

    def choose_meeting(req: dict[str, Any]) -> NodeCoord:
        a, b = req["source"], req["destination"]
        if policy == "hh":
            return b
        if policy == "paper_midpoint":
            return _paper_meeting(a, b)
        return _minimax_meeting(a, b, p.mesh_side)

    def execute_request(req: dict[str, Any]):
        delay = max(0.0, req["arrival_s"] - env.now)
        if delay > 0.0:
            yield env.timeout(delay)
        operands = [
            _SimPyOperand("a", req["source"], _identity_channel(), env.now),
            _SimPyOperand("b", req["destination"], _identity_channel(), env.now),
        ]
        job: dict[str, Any] = {
            "request_id": req["request_id"],
            "deadline_s": req["deadline_s"],
            "reason": "",
            "epr_attempts": 0,
            "raw_pairs": 0,
            "consumed_pairs": 0,
            "quantum_hops": 0,
        }
        meeting = choose_meeting(req)
        paths = [_xy_path(op.position, meeting) for op in operands]
        success = True
        if control_scope == "h0_1hop_parity":
            mv = [env.process(move_1hop(op, pth, job, "out")) for op, pth in zip(operands, paths)]
            rm = yield simpy.AllOf(env, mv)
            success = all(rm[pr] is True for pr in mv)
        else:
            coord_procs: list[simpy.Process] = []
            if meeting != req["source"]:
                coord_procs.append(env.process(send_msg(req["source"], meeting, p.control_bits, job, "rendezvous_coord:meeting")))
            if req["destination"] != req["source"]:
                coord_procs.append(env.process(send_msg(req["source"], req["destination"], p.control_bits, job, "rendezvous_coord:peer")))
            if coord_procs:
                crm = yield simpy.AllOf(env, coord_procs)
                success = all(crm[pr] is True for pr in coord_procs)
            if success:
                mv = [env.process(move_multihop(op, pth, meeting, job, "out")) for op, pth in zip(operands, paths)]
                rm = yield simpy.AllOf(env, mv)
                success = all(rm[pr] is True for pr in mv)

        input_channels: list[np.ndarray] | None = None
        if success:
            gate_lease = yield from gates[meeting].acquire(job["deadline_s"], 1)
            if gate_lease is None:
                job["reason"] = "resource_deadline"
                success = False
            else:
                try:
                    for op in operands:
                        op.age(env.now, p.memory_t2_s)
                    input_channels = [op.channel.copy() for op in operands]
                    for op in operands:
                        op.channel = _identity_channel()
                        op.last_update_s = env.now
                    success = yield from pause(p.gate_s, job)
                finally:
                    gate_lease.release()

        if success and control_scope == "multihop_end_to_end":
            ack_procs: list[simpy.Process] = []
            for label, home in (("a", req["source"]), ("b", req["destination"])):
                if meeting != home:
                    ack_procs.append(
                        env.process(send_msg(meeting, home, 2 + p.correction_header_bits, job, f"telegate_ff:{label}"))
                    )
            if ack_procs:
                arm = yield simpy.AllOf(env, ack_procs)
                success = all(arm[pr] is True for pr in ack_procs)

        fidelity: float | None = None
        if success:
            assert input_channels is not None
            for op in operands:
                op.age(env.now, p.memory_t2_s)
            fidelity = _gate_process_fidelity(
                input_channels[0],
                input_channels[1],
                p.gate_pauli_error,
                post_a=operands[0].channel,
                post_b=operands[1].channel,
            )
        good = bool(success and fidelity is not None and fidelity >= p.minimum_process_fidelity)
        rows.append({
            "request_id": req["request_id"],
            "completed": success,
            "quality_qualified": good,
            "latency_s": env.now - req["arrival_s"],
            "process_fidelity": fidelity,
            "terminal_reason": "completed" if success else (job["reason"] or "deadline"),
            **{k: job[k] for k in ("epr_attempts", "raw_pairs", "consumed_pairs", "quantum_hops")},
        })
        remaining_quantum[0] -= 1

    for r in reqs:
        env.process(execute_request(r))
    if background_syndrome_rate_hz > 0.0:
        env.process(bg_syndrome_loop())
    env.run()

    all_res = [*memories.values(), *gates.values(), *generators.values(), *fabric.wired.values()]
    leaked = sum(1 for res in all_res if res.used or res.waiting_units)
    if leaked > 0 or pairs.ready or not fabric.radio_idle or len(rows) != len(reqs):
        raise RuntimeError(
            f"Pure-SimPy H4 leaked resources: leaked={leaked}, ready_pairs={len(pairs.ready)}, radio_idle={fabric.radio_idle}"
        )

    rows.sort(key=lambda r: r["request_id"])
    offered = len(rows)
    part = _verify_terminal_partition(rows, offered)
    comp = [r for r in rows if r["completed"]]
    qual = sum(1 for r in rows if r["quality_qualified"])
    mean_msg_lat = (
        fabric.completed_msg_latency_sum_s / fabric.completed_msg_count
        if fabric.completed_msg_count > 0
        else None
    )
    mean_q_msg_lat = (
        fabric.completed_quantum_msg_latency_sum_s / fabric.completed_quantum_msg_count
        if fabric.completed_quantum_msg_count > 0
        else None
    )
    summary = {
        "evidence_class": "EC-3",
        "backend": "Pure-SimPy 4.1.1 (zero sequence/dequint imports)",
        "fabric_mode": fabric_mode,
        "control_scope": control_scope,
        "radio_channels": fabric.num_channels,
        "max_ring_size": max(fabric.channel_ring_sizes) if fabric.channel_ring_sizes else 0,
        "seed": int(seed),
        "workload_sha256": w_sha,
        "offered": offered,
        "completed": len(comp),
        "quality_qualified": qual,
        "completion_rate": len(comp) / offered,
        "completed_fraction": len(comp) / offered,
        "quality_qualified_rate": qual / offered,
        "qualified_fraction": qual / offered,
        "terminal_partition": part,
        "mean_completed_latency_s": float(np.mean([r["latency_s"] for r in comp])) if comp else None,
        "p95_completed_latency_s": float(np.percentile([r["latency_s"] for r in comp], 95)) if comp else None,
        "mean_completed_process_fidelity": float(np.mean([r["process_fidelity"] for r in comp])) if comp else None,
        "mean_classical_msg_latency_s": mean_msg_lat,
        "mean_quantum_classical_msg_latency_s": mean_q_msg_lat,
        "attempts": sum(r["epr_attempts"] for r in rows),
        "consumed_pairs": sum(r["consumed_pairs"] for r in rows),
        "wired_packets": fabric.wired_packets,
        "radio_packets": fabric.radio_packets,
        "quantum_wired_packets": fabric.quantum_wired_packets,
        "quantum_radio_packets": fabric.quantum_radio_packets,
        "background_packets": fabric.background_packets,
        "background_completed_packets": fabric.background_completed_packets,
        "background_rounds_emitted": bg_rounds[0],
        "wall_time_s": time.perf_counter() - started,
        "resource_leaks": 0,
    }
    return {"summary": summary, "requests": rows}


# ---------------------------------------------------------------------------
# Statistical Equivalence (Paired Clustered Bootstrap + Exact Wilcoxon + TOST)
# ---------------------------------------------------------------------------

def _finite_real(val: Any, name: str) -> float:
    if isinstance(val, (bool, np.bool_)) or not isinstance(val, Real):
        raise ValueError(f"{name} must be a real number")
    out = float(val)
    if not math.isfinite(out):
        raise ValueError(f"{name} must be finite, got {val!r}")
    return out


def compute_tost_equivalence(
    simpy_values: Mapping[int, float | None],
    sequence_values: Mapping[int, float | None],
    *,
    margin: float,
    is_relative_margin: bool = False,
    n_resamples: int = 20_000,
    seed: int = 20261205,
) -> dict[str, Any]:
    """Paired clustered-bootstrap (95% & 90% CIs), exact two-sided Wilcoxon p, and Two One-Sided Tests
    (TOST, alpha=0.05 -> 90% CI strictly inside [-margin, +margin]) evaluating statistical equivalence
    between Pure-SimPy and SeQUeNCe across matched seeds.
    """
    m_val = _finite_real(margin, "margin")
    if m_val <= 0.0:
        raise ValueError(f"margin must be > 0, got {m_val}")
    if n_resamples < 1:
        raise ValueError("n_resamples must be >= 1")

    common_keys = sorted(set(simpy_values.keys()) & set(sequence_values.keys()))
    xs: list[float] = []
    xq: list[float] = []
    for k in common_keys:
        vs = simpy_values[k]
        vq = sequence_values[k]
        if vs is None or vq is None:
            continue
        xs.append(_finite_real(vs, f"simpy_values[{k}]"))
        xq.append(_finite_real(vq, f"sequence_values[{k}]"))

    n = len(xs)
    if n < 2:
        return {
            "n_clusters": n,
            "mean_simpy": float(xs[0]) if n == 1 else None,
            "mean_sequence": float(xq[0]) if n == 1 else None,
            "delta_mean": (float(xs[0] - xq[0]) if n == 1 else None),
            "relative_diff": None,
            "ci95_lo": None,
            "ci95_hi": None,
            "ci90_lo": None,
            "ci90_hi": None,
            "margin": m_val,
            "is_relative_margin": bool(is_relative_margin),
            "effective_abs_margin": None,
            "tost_equivalent": False,
            "tost_boot_p": None,
            "tost_t_p": None,
            "wilcoxon_stat": None,
            "wilcoxon_p": None,
            "n_resamples": int(n_resamples),
            "seed": int(seed),
        }

    arr_s = np.asarray(xs, dtype=np.float64)
    arr_q = np.asarray(xq, dtype=np.float64)
    deltas = arr_s - arr_q

    mean_s = float(arr_s.mean())
    mean_q = float(arr_q.mean())
    delta_mean = float(deltas.mean())
    rel_diff = float(delta_mean / mean_q) if abs(mean_q) >= 1e-12 else None

    if is_relative_margin:
        abs_margin = m_val * abs(mean_q)
    else:
        abs_margin = m_val

    rng = np.random.default_rng(int(seed))
    idx_mat = rng.integers(0, n, size=(int(n_resamples), n))
    boot_delta = deltas[idx_mat].mean(axis=1)
    ci95_lo, ci95_hi = (float(q) for q in np.quantile(boot_delta, [0.025, 0.975]))
    ci90_lo, ci90_hi = (float(q) for q in np.quantile(boot_delta, [0.05, 0.95]))

    if abs_margin == 0.0:
        tost_equivalent = bool(abs(ci90_lo) <= 1e-15 and abs(ci90_hi) <= 1e-15)
        tost_boot_p = 0.0 if tost_equivalent else 1.0
    else:
        tost_equivalent = bool(ci90_lo > -abs_margin and ci90_hi < abs_margin)
        p_boot_lo = float(np.mean(boot_delta <= -abs_margin))
        p_boot_hi = float(np.mean(boot_delta >= abs_margin))
        tost_boot_p = max(p_boot_lo, p_boot_hi)

    sd = float(np.std(deltas, ddof=1))
    se = sd / math.sqrt(n)
    if se <= 1e-15:
        tost_t_p = 0.0 if abs(delta_mean) <= abs_margin else 1.0
    else:
        t_lo = (delta_mean - (-abs_margin)) / se
        t_hi = (abs_margin - delta_mean) / se
        p_t_lo = float(student_t.sf(t_lo, df=n - 1))
        p_t_hi = float(student_t.sf(t_hi, df=n - 1))
        tost_t_p = max(p_t_lo, p_t_hi)

    clean_deltas = np.where(np.abs(deltas) <= 1e-15, 0.0, deltas)
    if int(np.count_nonzero(clean_deltas)) == 0:
        wilcoxon_stat = 0.0
        wilcoxon_p = 1.0
    else:
        wres = wilcoxon(clean_deltas, zero_method="wilcox", alternative="two-sided", method="exact")
        wilcoxon_stat = float(wres.statistic)
        wilcoxon_p = float(wres.pvalue)

    return {
        "n_clusters": n,
        "mean_simpy": mean_s,
        "mean_sequence": mean_q,
        "delta_mean": delta_mean,
        "relative_diff": rel_diff,
        "ci95_lo": ci95_lo,
        "ci95_hi": ci95_hi,
        "ci90_lo": ci90_lo,
        "ci90_hi": ci90_hi,
        "margin": m_val,
        "is_relative_margin": bool(is_relative_margin),
        "effective_abs_margin": abs_margin,
        "tost_equivalent": tost_equivalent,
        "tost_boot_p": tost_boot_p,
        "tost_t_p": tost_t_p,
        "wilcoxon_stat": wilcoxon_stat,
        "wilcoxon_p": wilcoxon_p,
        "n_resamples": int(n_resamples),
        "seed": int(seed),
    }


# ---------------------------------------------------------------------------
# Cross-Validator B: Native Photonic SeQUeNCe 1.3.0 Checks (LAZY IMPORTS ONLY!)
# ---------------------------------------------------------------------------

def _wilson_ci(successes: int, trials: int, z: float = 1.959963984540054) -> tuple[float, float, float]:
    if trials <= 0:
        return 0.0, 0.0, 1.0
    p_hat = successes / trials
    denom = 1.0 + (z * z) / trials
    center = (p_hat + (z * z) / (2.0 * trials)) / denom
    half = z * math.sqrt((p_hat * (1.0 - p_hat)) / trials + (z * z) / (4.0 * trials * trials)) / denom
    return float(p_hat), float(max(0.0, center - half)), float(min(1.0, center + half))


def run_native_sequence_bk_darkcount_check(
    *,
    dark_count_rates_hz: Sequence[float] = (0.0, 1e3, 1e4, 1e5),
    base_fidelities: Sequence[float] = (0.99, 0.95, 0.90),
    trials_per_point: int = 250,
    seed: int = 2001,
) -> dict[str, Any]:
    """EC-4 native photonic SeQUeNCe 1.3.0 (`Timeline`, `MemoryArray`, `QuantumChannel`, `BSMNode`/
    `SingleAtomBSM`, `Detector(dark_count=R_dark)`, `EntanglementGenerationA`) single-link check
    comparing native photon/detector Barrett-Kok heralding against R-NPJ-1 analytical expectations.

    Lazy-imports `sequence` strictly inside this function body! Run serially.
    """
    from sequence.components.memory import MemoryArray
    from sequence.components.optical_channel import ClassicalChannel, QuantumChannel
    from sequence.constants import BARRET_KOK, DENSITY_MATRIX_FORMALISM
    from sequence.entanglement_management.generation import EntanglementGenerationA, EntanglementGenerationB
    from sequence.kernel.event import Event
    from sequence.kernel.process import Process
    from sequence.kernel.quantum_manager import QuantumManager
    from sequence.kernel.timeline import Timeline
    from sequence.topology.node import BSMNode, Node

    if trials_per_point < 1:
        raise ValueError("trials_per_point must be >= 1")

    started = time.perf_counter()
    emission_eff = 0.75
    detector_eff = 0.80
    attenuation_db_m = 0.01
    arm_len_m = 0.0005  # 1 mm total link -> 0.5 mm per arm
    freq_hz = 200_000.0
    time_res_ps = 10_000  # 10 ns coincidence gate window
    gate_window_s = time_res_ps * 1e-12
    cc_delay_ps = 2_000
    stop_time_ps = 20_000_000  # 20 us: sufficient for complete 2-round BK at 200 kHz

    eta_arm = emission_eff * detector_eff * (10.0 ** (-(attenuation_db_m * arm_len_m) / 10.0))
    p_gen_ideal = 0.5 * (eta_arm ** 2)
    phi_plus = np.array([1.0, 0.0, 0.0, 1.0], dtype=complex) / math.sqrt(2.0)

    prev_formalism = QuantumManager.get_active_formalism()
    prev_eg_a = EntanglementGenerationA.get_global_type()
    prev_eg_b = EntanglementGenerationB.get_global_type()

    class _RM:
        def __init__(self, cb):
            self.cb = cb

        def update(self, protocol, memory, state):
            if protocol in protocol.owner.protocols:
                protocol.owner.protocols.remove(protocol)
            self.cb(protocol.owner.name, state)
            if state == "RAW":
                memory.reset()

    class _EndNode(Node):
        def __init__(self, name, tl, nd_seed, cb, photon_counter):
            super().__init__(name, tl, seed=nd_seed)
            self.resource_manager = _RM(cb)
            self.ma = None
            self._photon_counter = photon_counter

        def init(self):
            self.ma.add_receiver(self)

        def get(self, photon, **kwargs):
            self._photon_counter[0] += 1
            self.send_qubit(kwargs["dst"], photon)

    records: list[dict[str, Any]] = []
    seed_rng = np.random.default_rng(int(seed))
    total_protocol_leaks = 0
    total_asymmetric_darkcount_aborts = 0

    try:
        QuantumManager.set_global_manager_formalism(DENSITY_MATRIX_FORMALISM)
        EntanglementGenerationA.set_global_type(BARRET_KOK)
        EntanglementGenerationB.set_global_type(BARRET_KOK)

        for f_base in base_fidelities:
            f_val = float(f_base)
            for r_dark in dark_count_rates_hz:
                r_val = float(r_dark)
                successes = 0
                false_heralds = 0
                asymmetric_aborts = 0
                fidelities: list[float] = []
                max_trace_err = 0.0
                max_herm_err = 0.0
                photon_counter = [0]
                detector_clicks = [0]

                class _ClickObs:
                    def trigger(self, detector, info):
                        detector_clicks[0] += 1

                obs = _ClickObs()

                for _ in range(int(trials_per_point)):
                    s_a, s_b, s_m = (int(x) for x in seed_rng.integers(1, 2**31 - 1, size=3))
                    tl = Timeline(stop_time_ps)
                    states: dict[str, str] = {}

                    def cb(nm: str, st: str, _states=states) -> None:
                        _states[nm] = st

                    alice = _EndNode("alice", tl, s_a, cb, photon_counter)
                    bob = _EndNode("bob", tl, s_b, cb, photon_counter)
                    middle = BSMNode(
                        "middle",
                        tl,
                        ["alice", "bob"],
                        seed=s_m,
                        component_templates={
                            "SingleAtomBSM": {
                                "detectors": [
                                    {
                                        "efficiency": detector_eff,
                                        "dark_count": r_val,
                                        "count_rate": 1e11,
                                        "time_resolution": time_res_ps,
                                    }
                                    for _ in range(2)
                                ]
                            }
                        },
                    )
                    for src_n in (alice, bob, middle):
                        for dst_n in (alice, bob, middle):
                            if src_n is not dst_n:
                                cc = ClassicalChannel(
                                    f"cc.{src_n.name}.{dst_n.name}", tl, 0, delay=cc_delay_ps
                                )
                                cc.set_ends(src_n, dst_n.name)
                    for nd in (alice, bob):
                        nd.ma = MemoryArray(
                            f"{nd.name}.ma",
                            tl,
                            num_memories=1,
                            fidelity=f_val,
                            frequency=freq_hz,
                            efficiency=emission_eff,
                            coherence_time=-1,
                            cutoff_flag=False,
                        )
                        nd.ma.owner = nd
                        nd.add_component(nd.ma)
                        qc = QuantumChannel(
                            f"qc.{nd.name}", tl, attenuation_db_m, arm_len_m, frequency=freq_hz
                        )
                        qc.set_ends(nd, "middle")

                    for det in middle.get_components_by_type("SingleAtomBSM")[0].detectors:
                        det.attach(obs)

                    tl.init()
                    pa = EntanglementGenerationA.create(alice, "eg.alice", "middle", "bob", alice.ma[0])
                    pb = EntanglementGenerationA.create(bob, "eg.bob", "middle", "alice", bob.ma[0])
                    alice.protocols.append(pa)
                    bob.protocols.append(pb)
                    pa.set_others("eg.bob", "bob", [bob.ma[0].name])
                    pb.set_others("eg.alice", "alice", [alice.ma[0].name])
                    tl.schedule(Event(0, Process(pa, "start", [])))
                    tl.schedule(Event(0, Process(pb, "start", [])))
                    tl.run()

                    # Upstream SeQUeNCe 1.3.0 BarretKokA edge case: when a dark-count MEAS_RES arrives
                    # at the exact future_start_time boundary, one endpoint may enter round 2 while
                    # the peer aborts to RAW; explicitly clean up the orphaned peer protocol (matching
                    # native_mesh.py lifecycle teardown) and count the event transparently.
                    if alice.protocols or bob.protocols:
                        if "RAW" in states.values():
                            asymmetric_aborts += 1
                            total_asymmetric_darkcount_aborts += 1
                            for nd in (alice, bob):
                                for prot in list(nd.protocols):
                                    nd.protocols.remove(prot)
                                    for ev in prot.scheduled_events:
                                        tl.remove_event(ev)
                                nd.ma[0].reset()
                        else:
                            total_protocol_leaks += len(alice.protocols) + len(bob.protocols)

                    if len(states) == 2 and all(v == "ENTANGLED" for v in states.values()):
                        successes += 1
                        key_a = alice.ma[0].qstate_key
                        key_b = bob.ma[0].qstate_key
                        st_a = tl.quantum_manager.get(key_a)
                        if set(st_a.keys) == {key_a, key_b}:
                            rho = np.asarray(st_a.state, dtype=complex)
                        else:
                            false_heralds += 1
                            rho_a = np.asarray(st_a.state, dtype=complex)
                            rho_b = np.asarray(tl.quantum_manager.get(key_b).state, dtype=complex)
                            rho = np.kron(rho_a, rho_b)
                        tr_err = float(abs(np.trace(rho) - 1.0))
                        hm_err = float(np.max(np.abs(rho - rho.conj().T)))
                        max_trace_err = max(max_trace_err, tr_err)
                        max_herm_err = max(max_herm_err, hm_err)
                        if tr_err > 1e-9 or hm_err > 1e-9:
                            raise RuntimeError(f"Non-Hermitian or unnormalized native state: tr_err={tr_err}, hm_err={hm_err}")
                        f_obs = float(np.clip(np.vdot(phi_plus, rho @ phi_plus).real, 0.0, 1.0))
                        fidelities.append(f_obs)

                p_hat, p_lo, p_hi = _wilson_ci(successes, int(trials_per_point))
                # Expected R-NPJ-1 p_gen & F0 for V_HOM=1.0 and p_d = 1 - exp(-R_dark * gate_window_s)
                p_d = -math.expm1(-r_val * gate_window_s) if r_val > 0.0 else 0.0
                q0 = 2.0 * p_d * (1.0 - p_d)
                q1 = (1.0 - p_d) * (eta_arm + 2.0 * p_d * (1.0 - eta_arm))
                q2 = (1.0 - p_d) * ((eta_arm ** 2) + 2.0 * eta_arm * (1.0 - eta_arm) + 2.0 * p_d * ((1.0 - eta_arm) ** 2))
                p_gen_r1 = 0.5 * (q1 * q1 + q0 * q2)
                a_term = (eta_arm + 2.0 * p_d * (1.0 - eta_arm)) ** 2
                b_term = 2.0 * p_d * ((eta_arm ** 2) + 2.0 * eta_arm * (1.0 - eta_arm) + 2.0 * p_d * ((1.0 - eta_arm) ** 2))
                c_coh = (eta_arm ** 2) * ((1.0 - p_d) ** 2)
                bk_i = (a_term + c_coh) / (2.0 * (a_term + b_term))
                bk_xy = b_term / (2.0 * (a_term + b_term))
                bk_z = (a_term - c_coh) / (2.0 * (a_term + b_term))
                f0_r1 = float(
                    _compose_pauli(
                        np.array([bk_i, bk_xy, bk_xy, bk_z], dtype=np.float64),
                        _werner_channel(f_val),
                    )[0]
                )
                mean_f = float(np.mean(fidelities)) if fidelities else None
                records.append({
                    "evidence_class": "EC-4",
                    "base_fidelity": f_val,
                    "dark_count_rate_hz": r_val,
                    "p_dark_per_window": p_d,
                    "trials": int(trials_per_point),
                    "successes": successes,
                    "false_heralds": false_heralds,
                    "asymmetric_darkcount_aborts": asymmetric_aborts,
                    "empirical_p_gen": p_hat,
                    "empirical_p_gen_ci95_lo": p_lo,
                    "empirical_p_gen_ci95_hi": p_hi,
                    "ideal_p_gen": p_gen_ideal,
                    "r1_predicted_p_gen": p_gen_r1,
                    "p_gen_in_wilson_ci": bool(p_lo <= p_gen_r1 <= p_hi),
                    "mean_native_fidelity": mean_f,
                    "r1_predicted_fidelity": f0_r1,
                    "abs_fidelity_diff_vs_r1": abs(mean_f - f0_r1) if mean_f is not None else None,
                    "native_photon_emissions": photon_counter[0],
                    "native_detector_clicks": detector_clicks[0],
                    "max_density_trace_err": max_trace_err,
                    "max_density_hermitian_err": max_herm_err,
                })
    finally:
        QuantumManager.set_global_manager_formalism(prev_formalism)
        EntanglementGenerationA.set_global_type(prev_eg_a)
        EntanglementGenerationB.set_global_type(prev_eg_b)

    return {
        "schema_version": "3.0",
        "evidence_class": "EC-4",
        "backend": "SeQUeNCe 1.3.0 native SingleAtomBSM + Detector + EntanglementGenerationA",
        "eta_arm": eta_arm,
        "gate_window_ps": time_res_ps,
        "trials_per_point": int(trials_per_point),
        "protocol_leaks": total_protocol_leaks,
        "asymmetric_darkcount_aborts": total_asymmetric_darkcount_aborts,
        "upstream_model_audit": (
            "Pinned SeQUeNCe 1.3.0 SingleAtomBSM.get() models photon loss, threshold detection, "
            "Poisson detector dark counts via Detector.add_dark_count(), and scalar Werner raw_fidelity, "
            "but does not model partial two-photon Hong-Ou-Mandel distinguishability V_HOM < 1 "
            "(which Wave 8 R-NPJ-1 supplies analytically and via 4-qubit Qiskit density matrices)."
        ),
        "wall_time_s": time.perf_counter() - started,
        "records": records,
    }


def run_native_sequence_mesh_crossval(
    *,
    mesh_side: int = 2,
    num_requests: int = 16,
    seeds: Sequence[int] = tuple(range(2001, 2011)),
    raw_bell_fidelity: float = 0.99,
    excitation_rate_hz: float = 200_000.0,
) -> dict[str, Any]:
    """EC-4 vs EC-3 cross-validation invoking frozen `dequint.native_mesh.run_native_mesh` (read-only,
    serially!) and matched `EC-3` `Network` on identical workloads, returning per-seed paired metrics,
    native photon/detector counts, Hermitian Choi trace checks, and exact microscopic deviation budget
    (3 storage-SWAP CNOTs per hop + 2 ns sidebands + post-herald-only dephasing).

    Lazy-imports `dequint` strictly inside this function body!
    """
    from dequint.config import ModelConfig
    from dequint.native_mesh import run_native_mesh
    from dequint.network import Network
    from dequint.workload import make_workload, workload_hash

    started = time.perf_counter()
    arrival_rate_hz = 10_000.0
    deadline_s = 0.01
    cfg = ModelConfig(
        mesh_side=int(mesh_side),
        policy="adaptive",
        placement="free",
        classical="wired",
        excitation_rate_hz=float(excitation_rate_hz),
        raw_bell_fidelity=float(raw_bell_fidelity),
        memory_t2_s=0.01,
        memory_cutoff_s=0.02,
        deadline_s=deadline_s,
    )

    per_seed: list[dict[str, Any]] = []
    max_choi_trace_err = 0.0
    max_choi_herm_err = 0.0
    total_leaks = 0

    for s in seeds:
        seed_int = int(s)
        requests = make_workload(int(mesh_side), int(num_requests), arrival_rate_hz, seed_int, deadline_s)
        w_sha = workload_hash(requests)

        ec4_out = run_native_mesh(
            cfg,
            requests,
            seed_int,
            run_id=f"r5_ec4_m{mesh_side}_f{int(round(raw_bell_fidelity*100))}_s{seed_int}",
            trace=False,
            data_slots_per_core=8,
            control_delay_ps=2000,
        )
        ec3_out = Network(
            cfg,
            requests,
            seed_int,
            run_id=f"r5_ec3_m{mesh_side}_f{int(round(raw_bell_fidelity*100))}_s{seed_int}",
            trace=False,
        ).run()

        s4 = ec4_out["summary"]
        s3 = ec3_out["summary"]
        total_leaks += int(s4.get("resource_leaks", 0)) + int(s3.get("resource_leaks", 0))

        # Verify normalized Hermitian Choi matrices on every completed native request.
        seed_trace_err = 0.0
        seed_herm_err = 0.0
        verified_choi_count = 0
        for row in ec4_out["requests"]:
            if row["completed"] and row.get("choi_density_real") is not None:
                rho = np.asarray(row["choi_density_real"], dtype=np.float64) + 1j * np.asarray(
                    row["choi_density_imag"], dtype=np.float64
                )
                tr_err = float(abs(np.trace(rho) - 1.0))
                hm_err = float(np.max(np.abs(rho - rho.conj().T)))
                seed_trace_err = max(seed_trace_err, tr_err)
                seed_herm_err = max(seed_herm_err, hm_err)
                if tr_err > 1e-9 or hm_err > 1e-9:
                    raise RuntimeError(f"Native Choi matrix check failed on seed {seed_int}: tr={tr_err}, hm={hm_err}")
                verified_choi_count += 1
        max_choi_trace_err = max(max_choi_trace_err, seed_trace_err)
        max_choi_herm_err = max(max_choi_herm_err, seed_herm_err)

        ec4_comp_rate = float(s4["completed"]) / float(s4["requests"])
        ec3_comp_rate = float(s3["completed"]) / float(s3["requests"])
        ec4_hops = sum(int(r["quantum_hops"]) for r in ec4_out["requests"])
        ec3_hops = sum(int(r["quantum_hops"]) for r in ec3_out["requests"])
        mean_hops_per_comp_ec4 = (ec4_hops / float(s4["completed"])) if s4["completed"] > 0 else 0.0

        # Analytical microscopic deviation budget:
        # (1) native_mesh executes 3 noisy storage-SWAP CNOTs per hop (3 * gate_pauli_error = 0.003/hop, 150 ns/hop),
        # (2) native BarretKokA attempt cadence + drain_s yields longer qubit memory residency (delta_lat_s),
        #     inducing extra 2-operand T2 dephasing ~ -2 * 0.5 * (1 - exp(-delta_lat / T2)) approx -delta_lat / T2.
        predicted_swap_fid_delta = -3.0 * mean_hops_per_comp_ec4 * cfg.gate_pauli_error
        l4 = s4["mean_completed_latency_s"]
        l3 = s3["mean_completed_latency_s"]
        delta_lat_s = (float(l4) - float(l3)) if (l4 is not None and l3 is not None) else 0.0
        predicted_dephasing_fid_delta = (
            -(1.0 - math.exp(-max(0.0, delta_lat_s) / cfg.memory_t2_s))
            if math.isfinite(cfg.memory_t2_s) and cfg.memory_t2_s > 0.0
            else 0.0
        )
        predicted_total_fid_delta = predicted_swap_fid_delta + predicted_dephasing_fid_delta
        f4 = s4["mean_completed_process_fidelity"]
        f3 = s3["mean_completed_process_fidelity"]
        obs_fid_delta = (float(f4) - float(f3)) if (f4 is not None and f3 is not None) else None
        residual_fid_diff = (obs_fid_delta - predicted_total_fid_delta) if obs_fid_delta is not None else None

        per_seed.append({
            "seed": seed_int,
            "workload_sha256": w_sha,
            "offered": int(num_requests),
            "ec4_completed": int(s4["completed"]),
            "ec3_completed": int(s3["completed"]),
            "ec4_completion_rate": ec4_comp_rate,
            "ec3_completion_rate": ec3_comp_rate,
            "ec4_mean_latency_s": l4,
            "ec3_mean_latency_s": l3,
            "ec4_minus_ec3_latency_s": delta_lat_s,
            "ec4_mean_fidelity": f4,
            "ec3_mean_fidelity": f3,
            "ec4_minus_ec3_fidelity_diff": obs_fid_delta,
            "predicted_swap_fidelity_diff": predicted_swap_fid_delta,
            "predicted_dephasing_fidelity_diff": predicted_dephasing_fid_delta,
            "predicted_total_fidelity_diff": predicted_total_fid_delta,
            "residual_fidelity_diff_after_budget": residual_fid_diff,
            "ec4_quantum_hops": ec4_hops,
            "ec3_quantum_hops": ec3_hops,
            "ec4_storage_swap_cnots": int(s4["storage_swap_cnot_completed"]),
            "ec4_native_photon_emissions": int(s4["native_photon_emissions"]),
            "ec4_native_detector_notifications": int(s4["native_detector_notifications"]),
            "ec4_verified_choi_matrices": verified_choi_count,
            "ec4_choi_trace_max_err": seed_trace_err,
            "ec4_choi_hermitian_max_err": seed_herm_err,
            "ec4_resource_leaks": int(s4["resource_leaks"]),
            "ec3_resource_leaks": int(s3["resource_leaks"]),
        })

    f_diffs = [r["ec4_minus_ec3_fidelity_diff"] for r in per_seed if r["ec4_minus_ec3_fidelity_diff"] is not None]
    pred_swap_diffs = [r["predicted_swap_fidelity_diff"] for r in per_seed]
    pred_deph_diffs = [r["predicted_dephasing_fidelity_diff"] for r in per_seed]
    pred_tot_diffs = [r["predicted_total_fidelity_diff"] for r in per_seed]
    resid_diffs = [
        r["residual_fidelity_diff_after_budget"]
        for r in per_seed
        if r["residual_fidelity_diff_after_budget"] is not None
    ]
    lat4 = [r["ec4_mean_latency_s"] for r in per_seed if r["ec4_mean_latency_s"] is not None]
    lat3 = [r["ec3_mean_latency_s"] for r in per_seed if r["ec3_mean_latency_s"] is not None]
    f4_vals = [r["ec4_mean_fidelity"] for r in per_seed if r["ec4_mean_fidelity"] is not None]
    f3_vals = [r["ec3_mean_fidelity"] for r in per_seed if r["ec3_mean_fidelity"] is not None]

    return {
        "schema_version": "3.0",
        "evidence_class": "EC-4",
        "reference_evidence_class": "EC-3",
        "mesh_side": int(mesh_side),
        "num_requests": int(num_requests),
        "n_seeds": len(per_seed),
        "seeds": [int(s) for s in seeds],
        "raw_bell_fidelity": float(raw_bell_fidelity),
        "excitation_rate_hz": float(excitation_rate_hz),
        "resource_leaks": total_leaks,
        "max_choi_trace_err": max_choi_trace_err,
        "max_choi_hermitian_err": max_choi_herm_err,
        "summary": {
            "ec4_completion_rate_mean": float(np.mean([r["ec4_completion_rate"] for r in per_seed])),
            "ec3_completion_rate_mean": float(np.mean([r["ec3_completion_rate"] for r in per_seed])),
            "ec4_mean_fidelity": float(np.mean(f4_vals)) if f4_vals else None,
            "ec3_mean_fidelity": float(np.mean(f3_vals)) if f3_vals else None,
            "ec4_minus_ec3_fidelity_diff_mean": float(np.mean(f_diffs)) if f_diffs else None,
            "predicted_swap_fidelity_diff_mean": float(np.mean(pred_swap_diffs)) if pred_swap_diffs else None,
            "predicted_dephasing_fidelity_diff_mean": float(np.mean(pred_deph_diffs)) if pred_deph_diffs else None,
            "predicted_total_fidelity_diff_mean": float(np.mean(pred_tot_diffs)) if pred_tot_diffs else None,
            "residual_fidelity_diff_mean": float(np.mean(resid_diffs)) if resid_diffs else None,
            "ec4_mean_latency_s": float(np.mean(lat4)) if lat4 else None,
            "ec3_mean_latency_s": float(np.mean(lat3)) if lat3 else None,
            "total_native_photons": sum(r["ec4_native_photon_emissions"] for r in per_seed),
            "total_native_detector_notifications": sum(r["ec4_native_detector_notifications"] for r in per_seed),
            "total_storage_swap_cnots": sum(r["ec4_storage_swap_cnots"] for r in per_seed),
        },
        "microscopic_deviation_explanation": (
            "EC-4 native_mesh executes 3 explicit noisy storage-SWAP CNOTs per hop (3 * gate_pauli_error = 0.003/hop, "
            "150 ns/hop) plus 2 ns fixed optical sidebands and post-herald-only memory dephasing, whereas EC-3 models "
            "in-place logical storage with in-generation 2nd-round dephasing."
        ),
        "wall_time_s": time.perf_counter() - started,
        "per_seed": per_seed,
    }


__all__ = [
    "SimPyMeshParams",
    "simpy_generate_workload",
    "simpy_run_h1",
    "simpy_run_h2",
    "simpy_run_h4",
    "compute_tost_equivalence",
    "run_native_sequence_bk_darkcount_check",
    "run_native_sequence_mesh_crossval",
]
