"""Multi-channel FDMA/CDMA WiNoC vs. contended wired XY regime crossover engine (H4a).

Evidence Classes:
- EC-1: Closed-form uncontended wired-vs-FDMA-vs-CDMA latency crossover equations.
- EC-3: Pinned SeQUeNCe 1.3.0 discrete-event simulation with explicit per-channel FDMA
  member ring indexing (M_ch = ceil(N / C)), orthogonal CDMA spreading, and
  local-wired/multi-hop-WiNoC plane separation.
"""

from __future__ import annotations

import math
import time
from collections import defaultdict, deque
from dataclasses import asdict, dataclass
from typing import Any, Callable, Sequence

import numpy as np

from dequint.config import ModelConfig
from dequint.kernel import FifoResource, Kernel, PS_PER_SECOND, Signal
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
from dequint.workload import RandomStreams, Request, workload_hash
from dequint_v2.stats import PairedContrastResult, verify_all_offered_denominators

VALID_FABRIC_MODES: frozenset[str] = frozenset({
    "wired_xy",
    "winoc_1ch_all",
    "winoc_fdma",
    "winoc_cdma",
    "hybrid_plane_sep",
})

VALID_CONTROL_SCOPES: frozenset[str] = frozenset({
    "h0_1hop_parity",
    "multihop_end_to_end",
})

VALID_DECODER_PLACEMENTS: frozenset[str] = frozenset({
    "central",
    "quadrant",
})


@dataclass(frozen=True)
class H4FabricConfig:
    base: ModelConfig
    fabric_mode: str = "hybrid_plane_sep"       # {"wired_xy", "winoc_1ch_all", "winoc_fdma", "winoc_cdma", "hybrid_plane_sep"}
    control_scope: str = "multihop_end_to_end"  # {"h0_1hop_parity", "multihop_end_to_end"}
    radio_channels: int = 8                     # C in {1, 4, 8, 16}
    cdma_spreading_factor: int = 4              # effective bit-rate divisor & concurrent code count for CDMA mode
    hybrid_hop_threshold: int = 2               # d*: manhattan(src,dst) < d* stays wired; >= d* uses FDMA WiNoC
    herald_always_wired: bool = True            # True in hybrid_plane_sep: 1-hop BK heralds stay on local edge wire
    background_syndrome_rate_hz: float = 0.0    # calibrated per-core QEC syndrome round rate (Hz)
    background_packet_bits: int = 256           # multi-flit syndrome frame (256 b = 16 wired flits)
    decoder_placement: str = "central"          # {"central", "quadrant"}
    stop_background_when_quantum_done: bool = True

    def validate(self) -> H4FabricConfig:
        self.base.validate()
        if self.fabric_mode not in VALID_FABRIC_MODES:
            raise ValueError(f"Unknown fabric_mode: {self.fabric_mode!r}")
        if self.control_scope not in VALID_CONTROL_SCOPES:
            raise ValueError(f"Unknown control_scope: {self.control_scope!r}")
        if self.decoder_placement not in VALID_DECODER_PLACEMENTS:
            raise ValueError(f"Unknown decoder_placement: {self.decoder_placement!r}")
        if self.radio_channels < 1:
            raise ValueError(f"radio_channels must be >= 1, got {self.radio_channels}")
        if self.cdma_spreading_factor < 1:
            raise ValueError(f"cdma_spreading_factor must be >= 1, got {self.cdma_spreading_factor}")
        if self.hybrid_hop_threshold < 1:
            raise ValueError(f"hybrid_hop_threshold must be >= 1, got {self.hybrid_hop_threshold}")
        if not math.isfinite(self.background_syndrome_rate_hz) or self.background_syndrome_rate_hz < 0.0:
            raise ValueError(
                f"background_syndrome_rate_hz must be finite and >= 0, got {self.background_syndrome_rate_hz}"
            )
        if self.background_packet_bits < 1:
            raise ValueError(f"background_packet_bits must be >= 1, got {self.background_packet_bits}")
        return self

    def to_dict(self) -> dict[str, Any]:
        return {
            "base": self.base.to_dict(),
            "fabric_mode": self.fabric_mode,
            "control_scope": self.control_scope,
            "radio_channels": self.radio_channels,
            "cdma_spreading_factor": self.cdma_spreading_factor,
            "hybrid_hop_threshold": self.hybrid_hop_threshold,
            "herald_always_wired": self.herald_always_wired,
            "background_syndrome_rate_hz": self.background_syndrome_rate_hz,
            "background_packet_bits": self.background_packet_bits,
            "decoder_placement": self.decoder_placement,
            "stop_background_when_quantum_done": self.stop_background_when_quantum_done,
        }


def analytical_classical_hop_latency_s(
    *,
    mesh_side: int,
    hop_distance: int,
    bits: int,
    radio_channels: int,
    base: ModelConfig | None = None,
    cdma_spreading_factor: int = 4,
) -> dict[str, float]:
    """EC-1 closed-form uncontended single-message latency comparison (wired XY vs FDMA vs CDMA)."""
    cfg = base if base is not None else ModelConfig(mesh_side=mesh_side)
    n_nodes = mesh_side * mesh_side
    cycles_per_hop = cfg.wired_router_cycles + math.ceil(bits / cfg.wired_width_bits)
    wire_hop_s = cycles_per_hop / cfg.wired_clock_hz + cfg.link_length_m / 2e8
    wired_s = hop_distance * wire_hop_s

    euclid_m = max(1.0, float(hop_distance)) * cfg.link_length_m / math.sqrt(2.0)
    prop_radio_s = euclid_m / 1.5e8

    m_ch = math.ceil(n_nodes / max(1, radio_channels))
    mean_rotations_fdma = 0.5 * max(0, m_ch - 1)
    fdma_s = (
        mean_rotations_fdma * cfg.radio_token_s
        + cfg.radio_startup_s
        + bits / cfg.radio_rate_bps
        + prop_radio_s
    )

    mean_rotations_1ch = 0.5 * max(0, n_nodes - 1)
    radio_1ch_s = (
        mean_rotations_1ch * cfg.radio_token_s
        + cfg.radio_startup_s
        + bits / cfg.radio_rate_bps
        + prop_radio_s
    )

    cdma_rate_bps = cfg.radio_rate_bps / max(1, cdma_spreading_factor)
    cdma_s = cfg.radio_startup_s + bits / cdma_rate_bps + prop_radio_s

    return {
        "evidence_class": "EC-1",
        "mesh_side": float(mesh_side),
        "hop_distance": float(hop_distance),
        "bits": float(bits),
        "radio_channels": float(radio_channels),
        "ring_size_m_ch": float(m_ch),
        "wired_xy_s": wired_s,
        "winoc_1ch_s": radio_1ch_s,
        "winoc_fdma_s": fdma_s,
        "winoc_cdma_s": cdma_s,
        "fdma_minus_wired_s": fdma_s - wired_s,
        "cdma_minus_wired_s": cdma_s - wired_s,
    }


def analytical_hop_threshold(
    *,
    mesh_side: int,
    radio_channels: int,
    bits: int = 128,
    base: ModelConfig | None = None,
) -> int:
    """Closed-form EC-1 minimum Manhattan hop distance d*(N, C) where uncontended
    C-channel FDMA WiNoC becomes faster than wired XY."""
    cfg = base if base is not None else ModelConfig(mesh_side=mesh_side)
    cycles_per_hop = cfg.wired_router_cycles + math.ceil(bits / cfg.wired_width_bits)
    wire_hop_s = cycles_per_hop / cfg.wired_clock_hz + cfg.link_length_m / 2e8
    n_nodes = mesh_side * mesh_side
    m_ch = math.ceil(n_nodes / max(1, radio_channels))
    fdma_fixed_s = (
        0.5 * max(0, m_ch - 1) * cfg.radio_token_s
        + cfg.radio_startup_s
        + bits / cfg.radio_rate_bps
    )
    return max(2, math.ceil(fdma_fixed_s / wire_hop_s))


class HybridClassicalFabric:
    """Extends frozen ClassicalFabric semantics with orthogonal C-channel FDMA/CDMA and
    local-wired / multi-hop-WiNoC plane separation.

    Per-Channel Member Indexing (DEF-W1-02):
      Each channel `ch in range(C)` indexes its token ring strictly over its own
      `M_ch = len(members[ch])` member nodes (`local_idx = node_idx // C`,
      `ring_size = M_ch`, with `max M_ch == ceil(N / C)`).
      When `C == 1` (`winoc_1ch_all`) or `fabric_mode == 'wired_xy'`, `local_idx == node_idx`
      and `ring_size == N`, reproducing frozen H0 `ClassicalFabric` timing verbatim.
    """

    def __init__(
        self,
        kernel: Kernel,
        config: H4FabricConfig,
        streams: RandomStreams,
        emit: Callable[..., Any],
    ) -> None:
        self.kernel = kernel
        self.h4_config = config.validate()
        self.base = self.h4_config.base
        self.streams = streams
        self.emit = emit

        self.mesh_side = self.base.mesh_side
        self.num_nodes = self.mesh_side * self.mesh_side
        self.num_channels = 1 if self.h4_config.fabric_mode == "winoc_1ch_all" else self.h4_config.radio_channels

        # Directed wired XY FIFO links per adjacent mesh edge (identical to frozen H0 transport.py).
        self.wired: dict[tuple[tuple[int, int], tuple[int, int]], FifoResource] = {}
        for a, b in mesh_edges(self.mesh_side):
            for src, dst in ((a, b), (b, a)):
                self.wired[(src, dst)] = FifoResource(kernel, f"wire:{src}:{dst}")

        # Per-channel member sets: channel = node_idx % C, local_idx = node_idx // C.
        self.channel_members: list[list[int]] = [
            [idx for idx in range(self.num_nodes) if idx % self.num_channels == ch]
            for ch in range(self.num_channels)
        ]
        self.channel_ring_sizes: list[int] = [len(members) for members in self.channel_members]

        self.queues: list[defaultdict[int, deque[dict[str, Any]]]] = [
            defaultdict(deque) for _ in range(self.num_channels)
        ]
        self.tokens: list[int] = [0] * self.num_channels
        self.running: list[bool] = [False] * self.num_channels

        # Orthogonal CDMA spreading-code pools (used when fabric_mode == 'winoc_cdma').
        self.cdma_pools: list[FifoResource] = [
            FifoResource(kernel, f"cdma_ch:{ch}", capacity=self.h4_config.cdma_spreading_factor)
            for ch in range(self.num_channels)
        ]

        # Counters & telemetry.
        self.packets: int = 0
        self.wired_packets: int = 0
        self.radio_packets: int = 0
        self.quantum_wired_packets: int = 0
        self.quantum_radio_packets: int = 0
        self.background_packets: int = 0
        self.background_completed_packets: int = 0
        self.lost_packets: int = 0
        self.transmitted_bits: int = 0
        self.total_wait_s: float = 0.0
        self.busy_radio_s: float = 0.0
        self.completed_msg_count: int = 0
        self.completed_msg_latency_sum_s: float = 0.0
        self.completed_quantum_msg_count: int = 0
        self.completed_quantum_msg_latency_sum_s: float = 0.0

    def _node_channel_and_local_idx(self, coord: tuple[int, int]) -> tuple[int, int]:
        node_idx = coord[0] * self.mesh_side + coord[1]
        channel = node_idx % self.num_channels
        local_idx = node_idx // self.num_channels
        return channel, local_idx

    def _route_uses_radio(self, source: tuple[int, int], destination: tuple[int, int], tag: str) -> bool:
        mode = self.h4_config.fabric_mode
        if mode == "wired_xy":
            return False
        if mode in ("winoc_1ch_all", "winoc_fdma", "winoc_cdma"):
            return True
        # hybrid_plane_sep: 1-hop heralds and short local hops (< d*) remain wired;
        # multi-hop control/feed-forward/syndrome traffic (>= d*) uses multi-channel WiNoC.
        if self.h4_config.herald_always_wired and tag.startswith("herald"):
            return False
        return manhattan(source, destination) >= self.h4_config.hybrid_hop_threshold

    def _pause(self, duration: float, deadline: float):
        remaining = deadline - self.kernel.now
        if remaining <= 0:
            return False
        yield self.kernel.delay(min(duration, remaining))
        return duration <= remaining + 1e-12

    def _radio_expire(self, packet: dict[str, Any]) -> None:
        if packet["active"]:
            packet["active"] = False
            packet["signal"].succeed(False)

    def _enqueue_fdma_radio(
        self,
        source: tuple[int, int],
        destination: tuple[int, int],
        bits: int,
        deadline: float,
        owner: str,
        tag: str,
    ) -> Signal:
        channel, local_idx = self._node_channel_and_local_idx(source)
        signal = Signal(self.kernel)
        packet = {
            "source": source,
            "destination": destination,
            "local_idx": local_idx,
            "bits": bits,
            "deadline": deadline,
            "owner": owner,
            "tag": tag,
            "enqueued": self.kernel.now,
            "signal": signal,
            "active": True,
        }
        self.queues[channel][local_idx].append(packet)
        # Inclusive completion deadlines: matches frozen H0 transport.py:47 verbatim.
        self.kernel.call_at(deadline + 1e-12, self._radio_expire, packet)
        if not self.running[channel]:
            self.running[channel] = True
            self.kernel.spawn(self._fdma_worker(channel))
        return signal

    def _fdma_worker(self, channel: int):
        ring_size = self.channel_ring_sizes[channel]
        if ring_size < 1:
            self.running[channel] = False
            return
        while True:
            for queue in self.queues[channel].values():
                while queue and not queue[0]["active"]:
                    queue.popleft()
            pending = [local_node for local_node, queue in self.queues[channel].items() if queue]
            if not pending:
                self.running[channel] = False
                return
            local_node = min(pending, key=lambda n: (n - self.tokens[channel]) % ring_size)
            rotations = (local_node - self.tokens[channel]) % ring_size
            earliest = min(
                p["deadline"]
                for queue in self.queues[channel].values()
                for p in queue
                if p["active"]
            )
            step_ps = round(self.base.radio_token_s * PS_PER_SECOND)
            travel_ps = rotations * step_ps
            expiry_ps = round(earliest * PS_PER_SECOND) + 1
            wait_ps = min(travel_ps, max(0, expiry_ps - self.kernel.timeline.now()))
            yield self.kernel.delay(wait_ps / PS_PER_SECOND)
            steps = wait_ps // step_ps if step_ps else rotations
            self.tokens[channel] = (self.tokens[channel] + steps) % ring_size
            if wait_ps < travel_ps:
                continue
            self.tokens[channel] = local_node
            queue = self.queues[channel][local_node]
            if not queue:
                continue
            packet = queue.popleft()
            if not packet["active"]:
                continue
            waiting = self.kernel.now - packet["enqueued"]
            self.total_wait_s += waiting
            a, b = packet["source"], packet["destination"]
            propagation = math.hypot(a[0] - b[0], a[1] - b[1]) * self.base.link_length_m / 1.5e8
            service = self.base.radio_startup_s + packet["bits"] / self.base.radio_rate_bps + propagation
            before = self.kernel.now
            completed = yield from self._pause(service, packet["deadline"])
            self.busy_radio_s += self.kernel.now - before
            self.tokens[channel] = (local_node + 1) % ring_size
            if packet["active"]:
                packet["active"] = False
                if completed:
                    self.transmitted_bits += packet["bits"]
                self.emit(
                    packet["owner"],
                    "classical_radio",
                    tag=packet["tag"],
                    bits=packet["bits"],
                    source=a,
                    destination=b,
                    wait_s=waiting,
                    completed=completed,
                    channel=channel,
                    ring_size=ring_size,
                )
                packet["signal"].succeed(completed)

    def _cdma_send(
        self,
        source: tuple[int, int],
        destination: tuple[int, int],
        bits: int,
        deadline: float,
        owner: str,
        tag: str,
    ):
        channel, _ = self._node_channel_and_local_idx(source)
        pool = self.cdma_pools[channel]
        entered = self.kernel.now
        lease = yield pool.request(owner, deadline)
        if lease is None:
            return False
        waiting = self.kernel.now - entered
        self.total_wait_s += waiting
        try:
            active_codes = max(1, pool.used)
            g_spread = self.h4_config.cdma_spreading_factor
            mai_factor = 1.0 + 0.05 * max(0, active_codes - 1)
            eff_rate_bps = self.base.radio_rate_bps / g_spread
            propagation = math.hypot(source[0] - destination[0], source[1] - destination[1]) * self.base.link_length_m / 1.5e8
            service = self.base.radio_startup_s + (bits / eff_rate_bps) * mai_factor + propagation
            before = self.kernel.now
            completed = yield from self._pause(service, deadline)
            self.busy_radio_s += self.kernel.now - before
            if not completed:
                return False
            self.transmitted_bits += bits
            self.emit(
                owner,
                "classical_radio",
                tag=tag,
                bits=bits,
                source=source,
                destination=destination,
                wait_s=waiting,
                completed=True,
                channel=channel,
                mac="cdma",
                active_codes=active_codes,
            )
            return True
        finally:
            lease.release()

    def _wired_send(
        self,
        source: tuple[int, int],
        destination: tuple[int, int],
        bits: int,
        deadline: float,
        owner: str,
        tag: str,
    ):
        path = xy_path(source, destination)
        for a, b in zip(path, path[1:]):
            resource = self.wired[(a, b)]
            entered = self.kernel.now
            lease = yield resource.request(owner, deadline)
            if lease is None:
                return False
            waiting = self.kernel.now - entered
            self.total_wait_s += waiting
            try:
                cycles = self.base.wired_router_cycles + math.ceil(bits / self.base.wired_width_bits)
                service = cycles / self.base.wired_clock_hz + self.base.link_length_m / 2e8
                completed = yield from self._pause(service, deadline)
                if not completed:
                    return False
                self.transmitted_bits += bits
                self.emit(
                    owner,
                    "classical_wired",
                    tag=tag,
                    source=a,
                    destination=b,
                    bits=bits,
                    wait_s=waiting,
                )
            finally:
                lease.release()
        return True

    def send(
        self,
        source: tuple[int, int],
        destination: tuple[int, int],
        bits: int,
        deadline: float,
        owner: str,
        tag: str,
        *,
        is_background: bool = False,
    ):
        if bits <= 0:
            raise ValueError("Classical messages need positive size")
        if source == destination:
            return (
                yield from self._pause(
                    self.base.wired_router_cycles / self.base.wired_clock_hz,
                    deadline,
                )
            )
        started_s = self.kernel.now
        use_radio = self._route_uses_radio(source, destination, tag)
        for attempt in range(self.base.max_attempts):
            if self.kernel.now >= deadline:
                return False
            self.packets += 1
            if is_background:
                self.background_packets += 1
            if use_radio:
                self.radio_packets += 1
                if not is_background:
                    self.quantum_radio_packets += 1
                if self.h4_config.fabric_mode == "winoc_cdma":
                    completed = yield from self._cdma_send(source, destination, bits, deadline, owner, tag)
                else:
                    completed = yield self._enqueue_fdma_radio(source, destination, bits, deadline, owner, tag)
            else:
                self.wired_packets += 1
                if not is_background:
                    self.quantum_wired_packets += 1
                completed = yield from self._wired_send(source, destination, bits, deadline, owner, tag)
            if not completed:
                return False
            dropped = self.streams.random(owner, "packet_loss", source, destination, tag) < self.base.packet_loss
            if not dropped:
                msg_lat = self.kernel.now - started_s
                self.completed_msg_count += 1
                self.completed_msg_latency_sum_s += msg_lat
                if is_background:
                    self.background_completed_packets += 1
                else:
                    self.completed_quantum_msg_count += 1
                    self.completed_quantum_msg_latency_sum_s += msg_lat
                return True
            self.lost_packets += 1
            self.emit(owner, "classical_packet_loss", source=source, destination=destination, tag=tag, retry=attempt)
            if not (yield from self._pause(self.base.classical_ack_timeout_s, deadline)):
                return False
        return False

    def estimated_wait(self, source: tuple[int, int], destination: tuple[int, int], bits: int) -> float:
        if source == destination:
            return 0.0
        if self._route_uses_radio(source, destination, "control"):
            channel, _ = self._node_channel_and_local_idx(source)
            if self.h4_config.fabric_mode == "winoc_cdma":
                pool = self.cdma_pools[channel]
                g_spread = self.h4_config.cdma_spreading_factor
                eff_rate = self.base.radio_rate_bps / g_spread
                queued = pool.used + pool.waiting_units
                return (queued / g_spread) * (bits / eff_rate + self.base.radio_startup_s)
            pending = sum(sum(1 for p in q if p["active"]) for q in self.queues[channel].values())
            return pending * (bits / self.base.radio_rate_bps + self.base.radio_token_s)
        path = xy_path(source, destination)
        return sum(
            (resource.used + resource.waiting_units)
            * (self.base.wired_router_cycles + math.ceil(bits / self.base.wired_width_bits))
            / self.base.wired_clock_hz
            for resource in (self.wired[(a, b)] for a, b in zip(path, path[1:]))
        )

    @property
    def radio_idle(self) -> bool:
        fdma_idle = (
            not any(self.running)
            and not any(queue for channel in self.queues for queue in channel.values())
        )
        cdma_idle = all(p.used == 0 and p.waiting_units == 0 for p in self.cdma_pools)
        return fdma_idle and cdma_idle


class H4CrossoverNetwork:
    """SeQUeNCe Timeline quantum+classical simulator supporting two declared quantum-control scopes:
      1. `h0_1hop_parity`: Exact frozen H0 1-hop hop-by-hop protocol for C05 sanity parity.
      2. `multihop_end_to_end`: 1-hop Barrett-Kok heralds on local edges (d=1) paired with
         multi-hop rendezvous coordination (a -> m, a -> b), end-to-end entanglement-swapping
         Pauli-frame feed-forward (p_i -> m), telegate completion feed-forward (m -> a, m -> b),
         and calibrated synchronous QEC syndrome-round background traffic halted immediately
         when all quantum requests terminate (`stop_background_when_quantum_done=True`).
    """

    def __init__(
        self,
        config: H4FabricConfig,
        requests: list[Request],
        seed: int,
        run_id: str = "h4",
        trace: bool = False,
    ) -> None:
        self.h4_config = config.validate()
        self.config = self.h4_config.base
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
        self.seed = seed
        self.run_id = run_id
        self.last_quantum_deadline_s = max(r.deadline_s for r in requests)
        self.horizon_s = self.last_quantum_deadline_s + 5e-5
        self.kernel = Kernel(self.horizon_s, self.config.max_events)
        self.streams = RandomStreams(seed)
        self.cores = {n: QuantumCore(self.kernel, n, self.config.communication_memories) for n in valid}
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
        self.trace_enabled = trace
        self.events: list[dict[str, Any]] = []
        self.rows: list[dict[str, Any]] = []
        self.fabric = HybridClassicalFabric(self.kernel, self.h4_config, self.streams, self.emit)
        self.teleport_noise = pauli_depolarizing(self.config.teleport_pauli_error)
        self._remaining_quantum_requests: int = len(requests)
        self._bg_rounds_emitted: int = 0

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

    def _send(
        self,
        source: tuple[int, int],
        destination: tuple[int, int],
        bits: int,
        job: Job,
        tag: str,
    ):
        result = yield from self.fabric.send(
            source,
            destination,
            bits,
            job.request.deadline_s,
            job.owner,
            tag,
            is_background=False,
        )
        if not result:
            job.reason = f"classical_unconfirmed:{tag}"
        return result

    def _new_pair(self, channel: np.ndarray, job: Job, expires_s: float):
        pair = self.pairs.allocate(channel, self.kernel.now, job.owner, expires_s)
        self.emit(job.owner, "pair_ready", pair_id=pair.pair_id, bell_fidelity=float(channel[0]))
        return pair

    def _pause_pair(self, duration: float, job: Job, pairs: list[Any]):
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

    def _consume(self, pair: Any, job: Job, reason: str) -> None:
        self.pairs.consume(pair, job.owner)
        self.emit(job.owner, "pair_consumed", pair_id=pair.pair_id, reason=reason)

    def _raw_pair(self, edge: tuple[tuple[int, int], tuple[int, int]], job: Job, phase: str):
        gateway, _other = edge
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
                assert intermediate_at is not None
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

    def _prepare_level(self, level: int, edge: tuple[tuple[int, int], tuple[int, int]], job: Job, phase: str):
        if level == 0:
            return (yield from self._raw_pair(edge, job, phase))
        for _ in range(self.config.max_attempts):
            first = yield from self._prepare_level(level - 1, edge, job, phase)
            if first is None:
                return None
            second = yield from self._prepare_level(level - 1, edge, job, phase)
            if second is None:
                self._consume(first, job, "aborted_purification")
                return None
            if not (yield from self._pause_pair(self.config.purification_local_s, job, [first, second])):
                self._consume(first, job, "aborted_purification")
                self._consume(second, job, "aborted_purification")
                return None
            a = age_channel(first.channel, 2.0 * (self.kernel.now - first.created_s), self.config.memory_t2_s)
            b = age_channel(second.channel, 2.0 * (self.kernel.now - second.created_s), self.config.memory_t2_s)
            fidelity, probability = bbpssw(float(a[0]), float(b[0]))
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
            accepted = self.streams.random(job.owner, "purification", edge, phase, level) < probability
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

    def _hop_1hop_parity(self, operand: Operand, destination: tuple[int, int], job: Job, phase: str):
        """Exact frozen H0 1-hop hop-by-hop teleportation step."""
        source = operand.position
        edge = edge_key(source, destination)
        rounds = (
            self.config.purification_rounds
            if self.config.raw_bell_fidelity < self.config.purification_threshold
            else 0
        )
        leases: list[Any] = []
        pair = None
        try:
            for endpoint in edge:
                lease = yield from self._acquire(self.cores[endpoint].memories, job, 2**rounds)
                if lease is None:
                    return False
                leases.append(lease)
            generator = self.pool if self.pool is not None else self.generators[edge]
            lease = yield from self._acquire(generator, job)
            if lease is None:
                return False
            leases.append(lease)
            if not (yield from self._send(source, edge[0], self.config.control_bits, job, f"control:{phase}")):
                return False
            pair = yield from self._prepare_level(rounds, edge, job, phase)
            if pair is None:
                return False
            lease.release()
            if self.kernel.now > pair.expires_s:
                job.reason = "pair_expired"
                return False
            if not (yield from self._pause_pair(self.config.teleport_s, job, [pair])):
                return False
            operand.age(self.kernel.now, self.config.memory_t2_s)
            pair_channel = age_channel(pair.channel, 2.0 * (self.kernel.now - pair.created_s), self.config.memory_t2_s)
            operand.channel = compose_pauli(compose_pauli(operand.channel, pair_channel), self.teleport_noise)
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

    def _move_1hop_parity(self, operand: Operand, path: list[tuple[int, int]], job: Job, phase: str):
        if operand.position != path[0]:
            raise RuntimeError("Path starts at a different quantum-state location")
        for destination in path[1:]:
            if not (yield from self._hop_1hop_parity(operand, destination, job, f"{operand.name}:{phase}")):
                return False
        return True

    def _move_multihop_end_to_end(
        self,
        operand: Operand,
        path: list[tuple[int, int]],
        final_target: tuple[int, int],
        job: Job,
        phase: str,
    ):
        """Multi-hop entanglement-swapping / end-to-end Pauli-frame feed-forward along `path`.

        Each elementary link edge generates a heralded 1-hop EPR pair (d=1 heralds stay local
        under hybrid_plane_sep), performs local Bell measurement, and dispatches its 2-bit
        Pauli-frame feed-forward packet directly end-to-end (`hop_src -> final_target`,
        distance manhattan(hop_src, final_target) >= 1) while waiting for all end-to-end
        feed-forward confirmations at `final_target`.
        """
        if operand.position != path[0]:
            raise RuntimeError("Path starts at a different quantum-state location")
        if len(path) <= 1:
            return True

        ff_signals: list[Signal] = []
        rounds = (
            self.config.purification_rounds
            if self.config.raw_bell_fidelity < self.config.purification_threshold
            else 0
        )

        for hop_idx, destination in enumerate(path[1:]):
            source = operand.position
            edge = edge_key(source, destination)
            hop_phase = f"{operand.name}:{phase}:h{hop_idx}"
            leases: list[Any] = []
            pair = None
            try:
                for endpoint in edge:
                    lease = yield from self._acquire(self.cores[endpoint].memories, job, 2**rounds)
                    if lease is None:
                        return False
                    leases.append(lease)
                generator = self.pool if self.pool is not None else self.generators[edge]
                lease = yield from self._acquire(generator, job)
                if lease is None:
                    return False
                leases.append(lease)
                pair = yield from self._prepare_level(rounds, edge, job, hop_phase)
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
                operand.channel = compose_pauli(compose_pauli(operand.channel, pair_channel), self.teleport_noise)
                self._consume(pair, job, "payload_bell_measurement")
                job.counters["consumed_pairs"] += 1
                job.counters["quantum_hops"] += 1
                operand.position = destination
                bits = int(self.streams.random(job.owner, "measurement", edge, hop_phase) * 4)
                self.emit(
                    job.owner,
                    "payload_measured",
                    pair_id=pair.pair_id,
                    source=source,
                    destination=final_target,
                    measurement_bits=bits,
                    operand=operand.name,
                )
                # Multi-hop end-to-end Pauli-frame feed-forward directly to `final_target`!
                ff_signals.append(
                    self.kernel.spawn(
                        self._send(
                            source,
                            final_target,
                            2 + self.config.correction_header_bits,
                            job,
                            f"pauli_ff:{hop_phase}:{bits}",
                        )
                    )
                )
            finally:
                if pair is not None and pair.pair_id in self.pairs.ready:
                    self._consume(pair, job, "aborted_unused_pair")
                for lease in reversed(leases):
                    if not lease.released:
                        lease.release()

        if ff_signals:
            confirmed = yield self.kernel.all(ff_signals)
            if not all(confirmed):
                return False
        operand.age(self.kernel.now, self.config.memory_t2_s)
        self.emit(job.owner, "pauli_frame_confirmed", operand=operand.name, target=final_target)
        return True

    def _expected_path(self, path: list[tuple[int, int]]) -> float:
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

    def _estimate(self, job: Job, meeting: tuple[int, int]) -> tuple[float, float]:
        paths = [xy_path(operand.position, meeting) for operand in job.operands]
        travel = max(self._expected_path(path) for path in paths)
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
        posts = [age_channel(identity_channel(), self.config.gate_s, self.config.memory_t2_s) for _ in range(2)]
        if self.config.placement == "restored":
            for index, path in enumerate(paths):
                for _ in path[1:]:
                    posts[index] = compose_pauli(posts[index], elementary)
                posts[index] = age_channel(posts[index], travel, self.config.memory_t2_s)
        quality = gate_process_fidelity(*channels, self.config.gate_pauli_error, post_a=posts[0], post_b=posts[1])
        return elapsed, quality

    def _meeting(self, job: Job) -> tuple[tuple[int, int], float | None, float | None]:
        a, b = job.request.source, job.request.destination
        if self.config.policy == "hh":
            return b, None, None
        if self.config.policy == "paper_midpoint":
            return paper_meeting(a, b), None, None
        if self.config.policy == "midpoint":
            return minimax_meeting(a, b, self.config.mesh_side), None, None
        candidates = []
        weight = self.config.quality_weight_s if self.config.policy == "adaptive" else 0.0
        for meeting in geodesic_meetings(a, b, self.config.mesh_side):
            elapsed, quality = self._estimate(job, meeting)
            candidates.append((elapsed + weight * (1.0 - quality), elapsed, -quality, meeting))
        _, elapsed, negative_quality, meeting = min(candidates)
        return meeting, elapsed if math.isfinite(elapsed) else None, -negative_quality

    def _decoder_target(self, core: tuple[int, int]) -> tuple[int, int]:
        s = self.config.mesh_side
        if self.h4_config.decoder_placement == "central":
            return (s // 2, s // 2)
        # Quadrant decoder placement: 4 local decoders positioned at quadrant centers.
        qx = s // 4 if core[0] < s // 2 else min(s - 1, (3 * s) // 4)
        qy = s // 4 if core[1] < s // 2 else min(s - 1, (3 * s) // 4)
        return (qx, qy)

    def _background_packet_task(
        self,
        source: tuple[int, int],
        target: tuple[int, int],
        deadline_s: float,
        round_idx: int,
    ):
        yield from self.fabric.send(
            source,
            target,
            self.h4_config.background_packet_bits,
            deadline_s,
            owner=f"qec_r{round_idx}_{source[0]}_{source[1]}",
            tag=f"syndrome:r{round_idx}",
            is_background=True,
        )

    def _background_syndrome_loop(self):
        """Synchronous surface-code QEC syndrome burst generator.

        Emits one `background_packet_bits` syndrome frame per non-decoder core every
        `1 / background_syndrome_rate_hz` seconds while quantum requests remain active
        (`stop_background_when_quantum_done=True`).
        """
        rate_hz = self.h4_config.background_syndrome_rate_hz
        if rate_hz <= 0.0:
            return
        period_s = 1.0 / rate_hz
        all_cores = nodes(self.config.mesh_side)
        # Start the first QEC syndrome wave right after the first quantum request arrives
        # so the active window overlaps quantum execution cleanly.
        first_arrival = min(r.arrival_s for r in self.requests)
        start_s = max(0.0, first_arrival)
        if start_s > self.kernel.now:
            yield self.kernel.delay(start_s - self.kernel.now)

        round_idx = 0
        while True:
            if self.h4_config.stop_background_when_quantum_done and self._remaining_quantum_requests <= 0:
                return
            if self.kernel.now >= self.last_quantum_deadline_s:
                return
            pkt_deadline = min(self.horizon_s - 1e-6, self.kernel.now + period_s)
            if pkt_deadline <= self.kernel.now + 1e-11:
                return
            self._bg_rounds_emitted += 1
            for core in all_cores:
                target = self._decoder_target(core)
                if core == target:
                    continue
                self.kernel.spawn(self._background_packet_task(core, target, pkt_deadline, round_idx))
            round_idx += 1
            next_t = self.kernel.now + period_s
            if next_t >= self.last_quantum_deadline_s:
                return
            yield self.kernel.delay(period_s)

    def _execute(self, request: Request):
        yield self.kernel.delay(max(0.0, request.arrival_s - self.kernel.now))
        job = Job(
            request,
            [
                Operand("a", request.source, identity_channel(), self.kernel.now),
                Operand("b", request.destination, identity_channel(), self.kernel.now),
            ],
        )
        self.emit(
            job.owner,
            "request_arrived",
            source=request.source,
            destination=request.destination,
            deadline_s=request.deadline_s,
        )
        planning_start = time.perf_counter()
        meeting, predicted_s, predicted_quality = self._meeting(job)
        controller_wall_s = time.perf_counter() - planning_start
        paths = [xy_path(operand.position, meeting) for operand in job.operands]
        self.emit(
            job.owner,
            "route_decision",
            meeting=meeting,
            predicted_latency_s=predicted_s,
            predicted_process_fidelity=predicted_quality,
            observable_state_only=True,
        )

        success = True
        if self.h4_config.control_scope == "h0_1hop_parity":
            moved = yield self.kernel.all([
                self.kernel.spawn(self._move_1hop_parity(op, path, job, "out"))
                for op, path in zip(job.operands, paths)
            ])
            success = all(value is True for value in moved)
        else:
            # Multi-hop rendezvous coordination dispatch from initiator core `request.source`.
            coord_signals: list[Signal] = []
            if meeting != request.source:
                coord_signals.append(
                    self.kernel.spawn(
                        self._send(
                            request.source,
                            meeting,
                            self.config.control_bits,
                            job,
                            "rendezvous_coord:meeting",
                        )
                    )
                )
            if request.destination != request.source:
                coord_signals.append(
                    self.kernel.spawn(
                        self._send(
                            request.source,
                            request.destination,
                            self.config.control_bits,
                            job,
                            "rendezvous_coord:peer",
                        )
                    )
                )
            if coord_signals:
                coord_ok = yield self.kernel.all(coord_signals)
                success = all(value is True for value in coord_ok)

            if success:
                moved = yield self.kernel.all([
                    self.kernel.spawn(self._move_multihop_end_to_end(op, path, meeting, job, "out"))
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

        if success and self.h4_config.control_scope == "multihop_end_to_end":
            # End-to-end telegate / gate-completion classical feed-forward back to home cores.
            ack_signals: list[Signal] = []
            for label, home in (("a", request.source), ("b", request.destination)):
                if meeting != home:
                    ack_signals.append(
                        self.kernel.spawn(
                            self._send(
                                meeting,
                                home,
                                2 + self.config.correction_header_bits,
                                job,
                                f"telegate_ff:{label}",
                            )
                        )
                    )
            if ack_signals:
                ack_ok = yield self.kernel.all(ack_signals)
                success = all(value is True for value in ack_ok)

        if success and self.config.placement == "restored":
            if self.h4_config.control_scope == "h0_1hop_parity":
                restored = yield self.kernel.all([
                    self.kernel.spawn(self._move_1hop_parity(op, list(reversed(path)), job, "return"))
                    for op, path in zip(job.operands, paths)
                ])
            else:
                targets = (request.source, request.destination)
                restored = yield self.kernel.all([
                    self.kernel.spawn(
                        self._move_multihop_end_to_end(op, list(reversed(path)), tgt, job, "return")
                    )
                    for op, path, tgt in zip(job.operands, paths, targets)
                ])
            success = all(value is True for value in restored)

        fidelity = None
        average = None
        if success:
            assert input_channels is not None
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
            "placement": self.config.placement,
            "fabric_mode": self.h4_config.fabric_mode,
            "control_scope": self.h4_config.control_scope,
            "arrival_s": request.arrival_s,
            "deadline_s": request.deadline_s,
            "finished_s": self.kernel.now,
            "latency_s": self.kernel.now - request.arrival_s,
            "completed": success,
            "quality_qualified": good,
            "process_fidelity": fidelity,
            "average_gate_fidelity": average,
            "terminal_reason": "completed" if success else (job.reason or "deadline"),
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
        self._remaining_quantum_requests -= 1

    def run(self) -> dict[str, Any]:
        started = time.perf_counter()
        for request in self.requests:
            self.kernel.spawn(self._execute(request))
        if self.h4_config.background_syndrome_rate_hz > 0.0:
            self.kernel.spawn(self._background_syndrome_loop())
        self.kernel.run()

        if len(self.rows) != len(self.requests):
            raise RuntimeError("A request did not terminate within the declared simulation horizon")

        resources: list[FifoResource] = [
            *self.generators.values(),
            *(r for c in self.cores.values() for r in (c.memories, c.gate)),
            *self.fabric.wired.values(),
            *self.fabric.cdma_pools,
        ]
        if self.pool is not None:
            resources.append(self.pool)
        leaked = sum(1 for r in resources if r.used or r.waiting_units)
        if leaked > 0 or self.pairs.ready or not self.fabric.radio_idle:
            raise RuntimeError(
                f"Experiment terminated with leaked resources (leaked_fifos={leaked}, "
                f"ready_pairs={len(self.pairs.ready)}, radio_idle={self.fabric.radio_idle})"
            )

        self.rows.sort(key=lambda row: row["request_id"])
        terminal_partition = verify_all_offered_denominators(
            self.rows,
            expected_offered=len(self.requests),
        )
        completed = [r for r in self.rows if r["completed"]]
        observation_s = max(r.deadline_s for r in self.requests)
        mean_msg_lat = (
            self.fabric.completed_msg_latency_sum_s / self.fabric.completed_msg_count
            if self.fabric.completed_msg_count > 0
            else None
        )
        mean_q_msg_lat = (
            self.fabric.completed_quantum_msg_latency_sum_s / self.fabric.completed_quantum_msg_count
            if self.fabric.completed_quantum_msg_count > 0
            else None
        )

        summary = {
            "run_id": self.run_id,
            "seed": self.seed,
            "evidence_class": "EC-3",
            "backend": "SeQUeNCe 1.3.0 native Timeline",
            "config": self.h4_config.to_dict(),
            "fabric_mode": self.h4_config.fabric_mode,
            "control_scope": self.h4_config.control_scope,
            "radio_channels": self.fabric.num_channels,
            "max_ring_size": max(self.fabric.channel_ring_sizes) if self.fabric.channel_ring_sizes else 0,
            "workload_sha256": workload_hash(self.requests),
            "offered": len(self.rows),
            "requests": len(self.rows),
            "completed": len(completed),
            "quality_qualified": sum(1 for r in self.rows if r["quality_qualified"]),
            "terminal_partition": terminal_partition,
            "observation_s": observation_s,
            "mean_completed_latency_s": (
                float(np.mean([r["latency_s"] for r in completed])) if completed else None
            ),
            "p95_completed_latency_s": (
                float(np.percentile([r["latency_s"] for r in completed], 95)) if completed else None
            ),
            "mean_completed_process_fidelity": (
                float(np.mean([r["process_fidelity"] for r in completed])) if completed else None
            ),
            "attempts": sum(r["epr_attempts"] for r in self.rows),
            "consumed_pairs": sum(r["consumed_pairs"] for r in self.rows),
            "quantum_queue_wait_s": sum(r["quantum_queue_wait_s"] for r in self.rows),
            "classical_wait_s": self.fabric.total_wait_s,
            "classical_packets": self.fabric.packets,
            "wired_packets": self.fabric.wired_packets,
            "radio_packets": self.fabric.radio_packets,
            "quantum_wired_packets": self.fabric.quantum_wired_packets,
            "quantum_radio_packets": self.fabric.quantum_radio_packets,
            "background_packets": self.fabric.background_packets,
            "background_completed_packets": self.fabric.background_completed_packets,
            "background_rounds_emitted": self._bg_rounds_emitted,
            "classical_lost_packets": self.fabric.lost_packets,
            "classical_bit_hops": self.fabric.transmitted_bits,
            "radio_busy_s": self.fabric.busy_radio_s,
            "mean_classical_msg_latency_s": mean_msg_lat,
            "mean_quantum_classical_msg_latency_s": mean_q_msg_lat,
            "native_events": self.kernel.timeline.run_counter,
            "wall_time_s": time.perf_counter() - started,
            "resource_leaks": 0,
        }
        return {"summary": summary, "requests": self.rows, "events": self.events}


def detect_crossover_regime(
    contrasts: Sequence[PairedContrastResult],
) -> dict[str, Any]:
    """Classify each latency contrast strictly as 'wired_dominant' (delta > 0, CI_lo > 0),
    'winoc_dominant' (delta < 0, CI_hi < 0), or 'inconclusive' (CI spans 0), and check formal
    sign reversal across the sweep.
    """
    cells: list[dict[str, Any]] = []
    counts = {"wired_dominant": 0, "winoc_dominant": 0, "inconclusive": 0}
    holm_wired = 0
    holm_winoc = 0

    for c in contrasts:
        if (
            c.delta_mean is not None
            and c.delta_ci95_lo is not None
            and c.delta_ci95_hi is not None
        ):
            if c.delta_mean > 0.0 and c.delta_ci95_lo > 0.0:
                regime = "wired_dominant"
                if c.holm_p_adj is not None and c.holm_p_adj < 0.05:
                    holm_wired += 1
            elif c.delta_mean < 0.0 and c.delta_ci95_hi < 0.0:
                regime = "winoc_dominant"
                if c.holm_p_adj is not None and c.holm_p_adj < 0.05:
                    holm_winoc += 1
            else:
                regime = "inconclusive"
        else:
            regime = "inconclusive"

        counts[regime] += 1
        cells.append({
            "contrast_id": c.contrast_id,
            "family": c.family,
            "metric": c.metric,
            "arm_a": c.arm_a,
            "arm_b": c.arm_b,
            "evidence_class": c.evidence_class,
            "n_clusters": c.n_clusters,
            "n_common_requests": c.n_common_requests,
            "delta_mean": c.delta_mean,
            "delta_ci95_lo": c.delta_ci95_lo,
            "delta_ci95_hi": c.delta_ci95_hi,
            "wilcoxon_p": c.wilcoxon_p,
            "holm_p_adj": c.holm_p_adj,
            "regime": regime,
        })

    return {
        "cells": cells,
        "counts": counts,
        "has_wired_dominant": counts["wired_dominant"] > 0,
        "has_winoc_dominant": counts["winoc_dominant"] > 0,
        "formal_sign_reversal": bool(counts["wired_dominant"] > 0 and counts["winoc_dominant"] > 0),
        "holm_confirmed_wired_dominant": holm_wired,
        "holm_confirmed_winoc_dominant": holm_winoc,
        "holm_confirmed_sign_reversal": bool(holm_wired > 0 and holm_winoc > 0),
    }
