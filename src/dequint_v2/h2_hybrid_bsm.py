"""H2: Equal-capacity tiered and reconfigurable hybrid BSM fabric with optical switch physics.

Evidence classes:
- EC-1: Exact grid edge count E = 2s(s-1), constant-radix 2x2 tile partition, dual-arm switch loss.
- EC-3: Resource-aware SeQUeNCe Timeline discrete-event simulation with conserved BSM server budget.
"""

from __future__ import annotations

import math
import time
from collections import defaultdict
from dataclasses import dataclass
from numbers import Real
from typing import Any

import numpy as np

from dequint.config import ModelConfig
from dequint.kernel import FifoResource, Kernel
from dequint.network import EPRGenTable, Job, Operand, QuantumCore
from dequint.quantum import (
    age_channel,
    compose_pauli,
    gate_process_fidelity,
    identity_channel,
    pauli_depolarizing,
    werner_channel,
)
from dequint.routing import (
    edge_key,
    geodesic_meetings,
    mesh_edges,
    minimax_meeting,
    nodes,
    paper_meeting,
    xy_path,
)
from dequint.transport import ClassicalFabric
from dequint.workload import RandomStreams, Request, make_workload, workload_hash

from dequint_v2.stats import verify_all_offered_denominators

H2_ARCHITECTURES: frozenset[str] = frozenset({
    "pure_per_link",
    "pure_global_pool",
    "pure_regional_pool",
    "tiered_hybrid",
})

H2_SKEW_MODES: frozenset[str] = frozenset({
    "uniform",
    "zipf_1.5",
    "hotspot_4core",
})

Edge = tuple[tuple[int, int], tuple[int, int]]
TileId = tuple[int, int]


def _check_nonneg(value: float, name: str) -> float:
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, Real):
        raise ValueError(f"{name} must be a real number")
    val = float(value)
    if not math.isfinite(val) or val < 0.0:
        raise ValueError(f"{name} must be finite and >= 0, got {value!r}")
    return val


def _check_prob(value: float, name: str) -> float:
    val = _check_nonneg(value, name)
    if val > 1.0:
        raise ValueError(f"{name} must be in [0, 1], got {value!r}")
    return val


@dataclass(frozen=True)
class H2Config:
    base: ModelConfig
    architecture: str = "tiered_hybrid"
    capacity_multiplier: int = 2
    beta_pool: float = 0.50
    tile_size: int = 2
    stage_loss_db: float = 0.5
    coupling_loss_db: float = 0.0
    reconfig_delay_s: float = 10e-9
    crosstalk_error_per_stage: float = 0.0
    spillover_queue_threshold: int = 0

    def validate(self) -> H2Config:
        self.base.validate()
        if self.architecture not in H2_ARCHITECTURES:
            raise ValueError(
                f"Unknown H2 architecture {self.architecture!r}; expected one of {sorted(H2_ARCHITECTURES)}"
            )
        if not isinstance(self.capacity_multiplier, int) or isinstance(self.capacity_multiplier, bool):
            raise ValueError("capacity_multiplier must be a positive integer")
        if self.capacity_multiplier < 1:
            raise ValueError("capacity_multiplier must be >= 1")
        _check_prob(self.beta_pool, "beta_pool")
        if not isinstance(self.tile_size, int) or isinstance(self.tile_size, bool) or self.tile_size < 1:
            raise ValueError("tile_size must be an integer >= 1")
        _check_nonneg(self.stage_loss_db, "stage_loss_db")
        _check_nonneg(self.coupling_loss_db, "coupling_loss_db")
        _check_nonneg(self.reconfig_delay_s, "reconfig_delay_s")
        _check_prob(self.crosstalk_error_per_stage, "crosstalk_error_per_stage")
        if (
            not isinstance(self.spillover_queue_threshold, int)
            or isinstance(self.spillover_queue_threshold, bool)
            or self.spillover_queue_threshold < 0
        ):
            raise ValueError("spillover_queue_threshold must be an integer >= 0")
        return self

    @property
    def total_servers(self) -> int:
        return self.capacity_multiplier * mesh_edge_count(self.base.mesh_side)

    def to_dict(self) -> dict[str, Any]:
        return {
            "base": self.base.to_dict(),
            "architecture": self.architecture,
            "capacity_multiplier": self.capacity_multiplier,
            "beta_pool": self.beta_pool,
            "tile_size": self.tile_size,
            "stage_loss_db": self.stage_loss_db,
            "coupling_loss_db": self.coupling_loss_db,
            "reconfig_delay_s": self.reconfig_delay_s,
            "crosstalk_error_per_stage": self.crosstalk_error_per_stage,
            "spillover_queue_threshold": self.spillover_queue_threshold,
            "total_servers": self.total_servers,
        }


def mesh_edge_count(side: int) -> int:
    """Exact 2D grid undirected edge count E = 2 * side * (side - 1) = 2 * (N - sqrt(N))."""
    if not isinstance(side, int) or isinstance(side, bool) or side < 2:
        raise ValueError(f"mesh side must be an integer >= 2, got {side!r}")
    return 2 * side * (side - 1)


def partition_tile_clusters(side: int, tile_size: int = 2) -> dict[TileId, list[Edge]]:
    """Deterministic spatial partition of all mesh_edges(side) into disjoint tile_size x tile_size
    clusters via canonical first endpoint `(a[0] // tile_size, a[1] // tile_size)`.
    Asserts exact edge partition sum == E.
    """
    expected_e = mesh_edge_count(side)
    if not isinstance(tile_size, int) or isinstance(tile_size, bool) or tile_size < 1:
        raise ValueError(f"tile_size must be an integer >= 1, got {tile_size!r}")

    edges = mesh_edges(side)
    grouped: dict[TileId, list[Edge]] = defaultdict(list)
    for edge in edges:
        a, _ = edge
        cid = (a[0] // tile_size, a[1] // tile_size)
        grouped[cid].append(edge)

    clusters = {cid: sorted(grouped[cid]) for cid in sorted(grouped)}
    covered = [e for elist in clusters.values() for e in elist]
    if len(covered) != expected_e or len(set(covered)) != expected_e:
        raise RuntimeError(
            f"Tile cluster edge partition violated conservation: {len(covered)} vs {expected_e}"
        )
    return clusters


def switch_stages(num_links: int, num_servers: int) -> int:
    """Conservative lower bound k_stages = ceil(log2(max(num_links, num_servers))) for >= 2 ports, else 0."""
    if (
        not isinstance(num_links, int)
        or isinstance(num_links, bool)
        or not isinstance(num_servers, int)
        or isinstance(num_servers, bool)
    ):
        raise ValueError("num_links and num_servers must be integers")
    if num_links < 0 or num_servers < 0:
        raise ValueError("num_links and num_servers must be non-negative")
    ports = max(num_links, num_servers)
    if ports < 2:
        return 0
    return (ports - 1).bit_length()


def switch_insertion_loss_db(
    stages: int,
    stage_loss_db: float,
    coupling_loss_db: float = 0.0,
) -> float:
    """Per-arm switch insertion loss L_sw,arm = stages * stage_loss_db + (coupling_loss_db if stages > 0 else 0)."""
    if not isinstance(stages, int) or isinstance(stages, bool) or stages < 0:
        raise ValueError("stages must be a non-negative integer")
    s_loss = _check_nonneg(stage_loss_db, "stage_loss_db")
    c_loss = _check_nonneg(coupling_loss_db, "coupling_loss_db")
    if stages == 0:
        return 0.0
    return float(stages * s_loss + c_loss)


def effective_generation_success(base: ModelConfig, arm_switch_loss_db: float) -> float:
    """Exact dual-arm Barrett-Kok heralding probability: base.generation_success * 10**(-2 * arm_switch_loss_db / 10)."""
    loss_db = _check_nonneg(arm_switch_loss_db, "arm_switch_loss_db")
    return float(base.generation_success * (10.0 ** (-2.0 * loss_db / 10.0)))


def _xy_edge_betweenness(side: int) -> dict[Edge, int]:
    """Deterministic XY shortest-path edge betweenness across all ordered distinct node pairs."""
    counts: dict[Edge, int] = {e: 0 for e in mesh_edges(side)}
    all_nodes = nodes(side)
    for src in all_nodes:
        for dst in all_nodes:
            if src == dst:
                continue
            path = xy_path(src, dst)
            for a, b in zip(path, path[1:]):
                counts[edge_key(a, b)] += 1
    return counts


def _allocate_proportional_clusters(
    clusters: dict[TileId, list[Edge]],
    budget: int,
) -> dict[TileId, int]:
    """Allocate `budget >= len(clusters)` servers across clusters proportional to |E_k| with >= 1 per cluster."""
    cids = sorted(clusters.keys())
    k = len(cids)
    if budget < k:
        raise ValueError(
            f"Regional/Tier-1 server budget ({budget}) must be >= number of tile clusters ({k})"
        )
    total_edges = sum(len(clusters[cid]) for cid in cids)
    if budget % total_edges == 0:
        mult = budget // total_edges
        return {cid: mult * len(clusters[cid]) for cid in cids}

    # Guarantee >= 1 server per cluster, then allocate remainder via Hamilton largest-remainder method.
    alloc = {cid: 1 for cid in cids}
    rem_budget = budget - k
    if rem_budget == 0:
        return alloc
    exact_shares = {cid: rem_budget * len(clusters[cid]) / total_edges for cid in cids}
    floors = {cid: int(math.floor(exact_shares[cid])) for cid in cids}
    for cid in cids:
        alloc[cid] += floors[cid]
    leftover = rem_budget - sum(floors.values())
    ranked = sorted(cids, key=lambda cid: (-(exact_shares[cid] - floors[cid]), cid))
    for cid in ranked[:leftover]:
        alloc[cid] += 1
    return alloc


def allocate_equal_capacity_bsms(
    side: int,
    architecture: str,
    total_servers: int,
    *,
    beta_pool: float = 0.50,
    tile_size: int = 2,
) -> dict[str, Any]:
    """Return exact server allocation dict with `tier0_per_edge`, `tier1_per_cluster`, `global_pool`,
    `cluster_edges`, `stages_per_pool`, asserting `sum(tier0) + sum(tier1) + global_pool == total_servers`
    and (for regional/tiered architectures) validating `tier1_total >= K` so every cluster has >= 1 Tier-1 server.
    """
    if architecture not in H2_ARCHITECTURES:
        raise ValueError(
            f"Unknown H2 architecture {architecture!r}; expected one of {sorted(H2_ARCHITECTURES)}"
        )
    if not isinstance(total_servers, int) or isinstance(total_servers, bool) or total_servers < 1:
        raise ValueError(f"total_servers must be an integer >= 1, got {total_servers!r}")
    beta = _check_prob(beta_pool, "beta_pool")

    edges = mesh_edges(side)
    edge_count = mesh_edge_count(side)
    clusters = partition_tile_clusters(side, tile_size=tile_size)
    k_clusters = len(clusters)
    edge_to_cluster = {e: cid for cid, elist in clusters.items() for e in elist}

    tier0_per_edge: dict[Edge, int] = {e: 0 for e in edges}
    tier1_per_cluster: dict[TileId, int] = {cid: 0 for cid in clusters}
    global_pool: int = 0
    stages_per_pool: dict[Any, int] = {}

    if architecture == "pure_per_link":
        base_cap, rem = divmod(total_servers, edge_count)
        if base_cap < 1:
            raise ValueError(
                f"pure_per_link requires total_servers ({total_servers}) >= edge_count ({edge_count})"
            )
        for e in edges:
            tier0_per_edge[e] = base_cap
        if rem > 0:
            btw = _xy_edge_betweenness(side)
            ranked_edges = sorted(edges, key=lambda e: (-btw[e], e))
            for e in ranked_edges[:rem]:
                tier0_per_edge[e] += 1
        stages_per_pool = {}

    elif architecture == "pure_global_pool":
        global_pool = total_servers
        stages_per_pool = {"global": switch_stages(edge_count, global_pool)}

    elif architecture == "pure_regional_pool":
        if total_servers < k_clusters:
            raise ValueError(
                f"pure_regional_pool requires total_servers ({total_servers}) >= clusters ({k_clusters})"
            )
        tier1_per_cluster = _allocate_proportional_clusters(clusters, total_servers)
        stages_per_pool = {
            cid: switch_stages(len(clusters[cid]), tier1_per_cluster[cid]) for cid in clusters
        }

    elif architecture == "tiered_hybrid":
        tier1_total = int(round(total_servers * beta))
        tier0_total = total_servers - tier1_total
        if tier1_total < k_clusters:
            raise ValueError(
                f"tiered_hybrid requires tier1_total ({tier1_total}) >= clusters ({k_clusters}); "
                f"adjust total_servers ({total_servers}) or beta_pool ({beta})"
            )
        if tier0_total < 0:
            raise ValueError("tier0_total cannot be negative")

        # Allocate Tier-0 servers to edges (uniform base + top XY-betweenness edges for remainder).
        base_cap, rem = divmod(tier0_total, edge_count)
        for e in edges:
            tier0_per_edge[e] = base_cap
        if rem > 0:
            btw = _xy_edge_betweenness(side)
            ranked_edges = sorted(edges, key=lambda e: (-btw[e], e))
            for e in ranked_edges[:rem]:
                tier0_per_edge[e] += 1

        # Allocate Tier-1 servers proportionally across 2x2 tile clusters (>= 1 per cluster).
        tier1_per_cluster = _allocate_proportional_clusters(clusters, tier1_total)
        stages_per_pool = {
            cid: switch_stages(len(clusters[cid]), tier1_per_cluster[cid]) for cid in clusters
        }

    t0_sum = sum(tier0_per_edge.values())
    t1_sum = sum(tier1_per_cluster.values())
    total_check = t0_sum + t1_sum + global_pool
    if total_check != total_servers:
        raise RuntimeError(
            f"BSM conservation violation: {t0_sum} + {t1_sum} + {global_pool} = {total_check} != {total_servers}"
        )
    if architecture in {"pure_regional_pool", "tiered_hybrid"}:
        if any(cap < 1 for cap in tier1_per_cluster.values()):
            raise RuntimeError("Every tile cluster must have >= 1 Tier-1 server")

    max_stages = max(stages_per_pool.values()) if stages_per_pool else 0
    return {
        "architecture": architecture,
        "side": side,
        "edge_count": edge_count,
        "total_servers": total_servers,
        "tier0_total": t0_sum,
        "tier1_total": t1_sum,
        "tier0_per_edge": tier0_per_edge,
        "tier1_per_cluster": tier1_per_cluster,
        "global_pool": global_pool,
        "cluster_edges": clusters,
        "edge_to_cluster": edge_to_cluster,
        "stages_per_pool": stages_per_pool,
        "max_stages": max_stages,
    }


def make_skewed_workload(
    side: int,
    requests: int,
    arrival_rate: float,
    seed: int,
    deadline_s: float,
    *,
    skew_mode: str = "uniform",
    zipf_alpha: float = 1.5,
    hotspot_fraction: float = 0.60,
) -> list[Request]:
    """Policy-independent workload generator. For `skew_mode == 'uniform'`, matches frozen `make_workload`."""
    if skew_mode not in H2_SKEW_MODES:
        raise ValueError(f"Unknown skew_mode {skew_mode!r}; expected one of {sorted(H2_SKEW_MODES)}")
    if side < 2 or requests < 1 or arrival_rate <= 0 or deadline_s <= 0:
        raise ValueError("Invalid workload parameters")

    if skew_mode == "uniform":
        return make_workload(side, requests, arrival_rate, seed, deadline_s)

    # Identical Poisson arrival timestamps as frozen make_workload, separate deterministic endpoint stream.
    arr_rng = np.random.default_rng(np.random.SeedSequence([seed, 161803]))
    arrivals = np.cumsum(arr_rng.exponential(1.0 / arrival_rate, requests))
    ep_rng = np.random.default_rng(np.random.SeedSequence([seed, 161803, 271828]))

    all_nodes = nodes(side)
    n_nodes = len(all_nodes)
    center = (side - 1) / 2.0

    output: list[Request] = []
    if skew_mode == "zipf_1.5":
        if zipf_alpha <= 0.0:
            raise ValueError("zipf_alpha must be positive")
        # Order nodes by centrality so high-rank cores form a spatially realistic traffic core.
        ranked_nodes = sorted(
            all_nodes,
            key=lambda c: (abs(c[0] - center) + abs(c[1] - center), math.hypot(c[0] - center, c[1] - center), c),
        )
        ranks = np.arange(1, n_nodes + 1, dtype=np.float64)
        weights = ranks ** (-zipf_alpha)
        probs = weights / weights.sum()
        for idx, arrival in enumerate(arrivals):
            i1 = int(ep_rng.choice(n_nodes, p=probs))
            rem_weights = weights.copy()
            rem_weights[i1] = 0.0
            rem_probs = rem_weights / rem_weights.sum()
            i2 = int(ep_rng.choice(n_nodes, p=rem_probs))
            output.append(
                Request(idx, ranked_nodes[i1], ranked_nodes[i2], float(arrival), float(arrival + deadline_s))
            )
        return output

    # skew_mode == "hotspot_4core": central 2x2 tile hotspot receiving hotspot_fraction of requests.
    _check_prob(hotspot_fraction, "hotspot_fraction")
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
            if not cold_nodes or ep_rng.random() < 0.5:
                others = [n for n in hotspot_nodes if n != src]
            else:
                others = cold_nodes
            dst = others[int(ep_rng.integers(len(others)))]
            if ep_rng.random() < 0.5:
                src, dst = dst, src
        else:
            i1 = int(ep_rng.integers(n_nodes))
            i2 = int(ep_rng.integers(n_nodes - 1))
            i2 += i2 >= i1
            src, dst = all_nodes[i1], all_nodes[i2]
        output.append(Request(idx, src, dst, float(arrival), float(arrival + deadline_s)))
    return output


class TieredBSMNetwork:
    """SeQUeNCe Timeline simulator with explicit Tier-0 direct & Tier-1/global switched BSM dispatch.

    Zero-Tier-0 Guard (`DEF-W1-05`): for `tiered_hybrid` at `S_total = E` where cold edges have
    `tier0_per_edge[e] == 0`, NEVER instantiate `FifoResource(capacity=0)` — store `None` for that
    edge's Tier-0 resource and dispatch attempts directly to `tier1_resources[cluster(e)]`.
    """

    def __init__(
        self,
        config: H2Config,
        requests: list[Request],
        seed: int,
        run_id: str = "h2",
        trace: bool = False,
    ) -> None:
        self.h2_config = config.validate()
        self.config = self.h2_config.base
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

        self.total_bsm_servers = self.h2_config.total_servers
        self.allocation = allocate_equal_capacity_bsms(
            self.config.mesh_side,
            self.h2_config.architecture,
            self.total_bsm_servers,
            beta_pool=self.h2_config.beta_pool,
            tile_size=self.h2_config.tile_size,
        )
        self.edge_to_cluster: dict[Edge, TileId] = self.allocation["edge_to_cluster"]
        self.stages_per_pool: dict[Any, int] = self.allocation["stages_per_pool"]

        # Instantiate BSM FifoResources with strict Zero-Tier-0 Guard (never capacity=0).
        self.tier0_resources: dict[Edge, FifoResource | None] = {}
        for edge, cap in self.allocation["tier0_per_edge"].items():
            self.tier0_resources[edge] = (
                FifoResource(self.kernel, f"tier0_bsm:{edge}", cap) if cap >= 1 else None
            )
        self.tier1_resources: dict[TileId, FifoResource] = {
            cid: FifoResource(self.kernel, f"tier1_bsm:{cid}", cap)
            for cid, cap in self.allocation["tier1_per_cluster"].items()
            if cap >= 1
        }
        self.global_pool: FifoResource | None = (
            FifoResource(self.kernel, "global_bsm", self.allocation["global_pool"])
            if self.allocation["global_pool"] >= 1
            else None
        )

        # Precompute per-pool physical switch attenuation & heralding probabilities.
        self.p_gen_tier0 = float(self.config.generation_success)
        self.pool_loss_db: dict[Any, float] = {
            pool_id: switch_insertion_loss_db(
                stages, self.h2_config.stage_loss_db, self.h2_config.coupling_loss_db
            )
            for pool_id, stages in self.stages_per_pool.items()
        }
        self.pool_p_gen: dict[Any, float] = {
            pool_id: effective_generation_success(self.config, loss_db)
            for pool_id, loss_db in self.pool_loss_db.items()
        }
        self.pool_reconfig_s: dict[Any, float] = {
            pool_id: (self.h2_config.reconfig_delay_s if stages > 0 else 0.0)
            for pool_id, stages in self.stages_per_pool.items()
        }
        self.pool_crosstalk: dict[Any, float] = {
            pool_id: min(1.0, stages * self.h2_config.crosstalk_error_per_stage)
            for pool_id, stages in self.stages_per_pool.items()
        }

        self.pairs = EPRGenTable()
        self.trace_enabled = bool(trace)
        self.events: list[dict[str, Any]] = []
        self.rows: list[dict[str, Any]] = []
        self.fabric = ClassicalFabric(self.kernel, self.config, self.streams, self.emit)
        self.teleport_noise = pauli_depolarizing(self.config.teleport_pauli_error)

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

    def _select_bsm(self, edge: Edge) -> tuple[FifoResource, str, float, float, float]:
        """Select (resource, tier_tag, p_gen, reconfig_s, crosstalk_err) for edge using observable state."""
        arch = self.h2_config.architecture
        if arch == "pure_per_link":
            res = self.tier0_resources[edge]
            if res is None:
                raise RuntimeError(f"pure_per_link missing Tier-0 resource on {edge}")
            return res, "tier0", self.p_gen_tier0, 0.0, 0.0

        if arch == "pure_global_pool":
            if self.global_pool is None:
                raise RuntimeError("pure_global_pool missing global resource")
            return (
                self.global_pool,
                "global",
                self.pool_p_gen["global"],
                self.pool_reconfig_s["global"],
                self.pool_crosstalk["global"],
            )

        cid = self.edge_to_cluster[edge]
        t1 = self.tier1_resources[cid]
        if arch == "pure_regional_pool":
            return (
                t1,
                "tier1",
                self.pool_p_gen[cid],
                self.pool_reconfig_s[cid],
                self.pool_crosstalk[cid],
            )

        # tiered_hybrid: zero-loss Tier-0 fast path unless absent or backlogged beyond spillover threshold.
        t0 = self.tier0_resources[edge]
        if t0 is None:
            return (
                t1,
                "tier1",
                self.pool_p_gen[cid],
                self.pool_reconfig_s[cid],
                self.pool_crosstalk[cid],
            )
        if t0.used < t0.capacity:
            return t0, "tier0", self.p_gen_tier0, 0.0, 0.0
        if (t0.used + t0.waiting_units) > self.h2_config.spillover_queue_threshold:
            return (
                t1,
                "tier1",
                self.pool_p_gen[cid],
                self.pool_reconfig_s[cid],
                self.pool_crosstalk[cid],
            )
        return t0, "tier0", self.p_gen_tier0, 0.0, 0.0

    def _raw_pair(
        self,
        edge: Edge,
        job: Job,
        phase: str,
        *,
        tier_tag: str,
        p_gen: float,
        crosstalk_err: float,
    ):
        gateway, _ = edge
        for attempt in range(self.config.max_attempts):
            job.counters["epr_attempts"] += 1
            if tier_tag == "tier0":
                job.counters["tier0_attempts"] += 1
            else:
                job.counters["tier1_attempts"] += 1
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
            accepted = self.streams.random(job.owner, "epr", edge, phase) < p_gen
            self.emit(
                job.owner,
                "complete_epr_attempt",
                edge=edge,
                phase=phase,
                tier=tier_tag,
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
                base_ch = werner_channel(self.config.raw_bell_fidelity)
                if crosstalk_err > 0.0:
                    base_ch = compose_pauli(base_ch, pauli_depolarizing(crosstalk_err))
                channel = age_channel(
                    base_ch,
                    2.0 * (self.kernel.now - intermediate_at),
                    self.config.memory_t2_s,
                )
                return self._new_pair(channel, job, expires_s)
            if self.kernel.now >= job.request.deadline_s:
                return None
        job.reason = "epr_attempt_bound"
        return None

    def _hop(self, operand: Operand, destination, job: Job, phase: str):
        source = operand.position
        edge = edge_key(source, destination)
        leases: list[Any] = []
        pair = None
        try:
            for endpoint in edge:
                lease = yield from self._acquire(self.cores[endpoint].memories, job, 1)
                if lease is None:
                    return False
                leases.append(lease)

            generator, tier_tag, p_gen, reconfig_s, crosstalk_err = self._select_bsm(edge)
            if tier_tag == "tier0":
                job.counters["tier0_hops"] += 1
            else:
                job.counters["tier1_hops"] += 1

            lease = yield from self._acquire(generator, job, 1)
            if lease is None:
                return False
            leases.append(lease)

            # Charge optical switch reconfiguration delay upon acquiring a switched BSM server.
            if reconfig_s > 0.0:
                before_sw = self.kernel.now
                ok_sw = yield from self._pause(reconfig_s, job)
                job.counters["switch_reconfig_wait_s"] += self.kernel.now - before_sw
                self.emit(
                    job.owner,
                    "switch_reconfigure",
                    edge=edge,
                    tier=tier_tag,
                    reconfig_s=reconfig_s,
                    completed=ok_sw,
                )
                if not ok_sw:
                    return False

            if not (yield from self._send(source, edge[0], self.config.control_bits, job, f"control:{phase}")):
                return False

            pair = yield from self._raw_pair(
                edge,
                job,
                phase,
                tier_tag=tier_tag,
                p_gen=p_gen,
                crosstalk_err=crosstalk_err,
            )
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

    def _move(self, operand: Operand, path, job: Job, phase: str):
        if operand.position != path[0]:
            raise RuntimeError("Path starts at a different quantum-state location")
        for destination in path[1:]:
            if not (yield from self._hop(operand, destination, job, f"{operand.name}:{phase}")):
                return False
        return True

    def _expected_path(self, path) -> float:
        total = 0.0
        for a, b in zip(path, path[1:]):
            edge = edge_key(a, b)
            generator, _, p_gen, reconfig_s, _ = self._select_bsm(edge)
            if p_gen <= 0.0:
                return float("inf")
            base_pair_s = self.config.attempt_s / p_gen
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
            total += base_pair_s * (1.0 + queue + memory_queue) + reconfig_s + self.config.teleport_s
            total += self.fabric.estimated_wait(a, b, self.config.control_bits)
        return total

    def _estimate(self, job: Job, meeting) -> tuple[float, float]:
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

    def _meeting(self, job: Job):
        a, b = job.request.source, job.request.destination
        if self.config.policy == "hh":
            return b, None, None
        if self.config.policy == "paper_midpoint":
            return paper_meeting(a, b), None, None
        if self.config.policy == "midpoint":
            return minimax_meeting(a, b, self.config.mesh_side), None, None
        weight = self.config.quality_weight_s if self.config.policy == "adaptive" else 0.0
        candidates = []
        for meeting in geodesic_meetings(a, b, self.config.mesh_side):
            elapsed, quality = self._estimate(job, meeting)
            candidates.append((elapsed + weight * (1.0 - quality), elapsed, -quality, meeting))
        _, elapsed, negative_quality, meeting = min(candidates)
        return meeting, elapsed if math.isfinite(elapsed) else None, -negative_quality

    def _execute(self, request: Request):
        yield self.kernel.delay(max(0.0, request.arrival_s - self.kernel.now))
        job = Job(
            request,
            [
                Operand("a", request.source, identity_channel(), self.kernel.now),
                Operand("b", request.destination, identity_channel(), self.kernel.now),
            ],
        )
        job.counters["tier0_attempts"] = 0
        job.counters["tier1_attempts"] = 0
        job.counters["tier0_hops"] = 0
        job.counters["tier1_hops"] = 0
        job.counters["switch_reconfig_wait_s"] = 0.0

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

        moved = yield self.kernel.all([
            self.kernel.spawn(self._move(op, path, job, "out"))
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
                self.kernel.spawn(self._move(op, list(reversed(path)), job, "return"))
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
            "architecture": self.h2_config.architecture,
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

        resources: list[FifoResource] = [
            *(r for r in self.tier0_resources.values() if r is not None),
            *self.tier1_resources.values(),
            *(r for c in self.cores.values() for r in (c.memories, c.gate)),
            *self.fabric.wired.values(),
        ]
        if self.global_pool is not None:
            resources.append(self.global_pool)
        if any(r.used or r.waiting_units for r in resources) or self.pairs.ready or not self.fabric.radio_idle:
            raise RuntimeError("Experiment terminated with leaked resources")

        self.rows.sort(key=lambda row: row["request_id"])
        offered = len(self.rows)
        partition = verify_all_offered_denominators(self.rows, expected_offered=offered)
        completed = [r for r in self.rows if r["completed"]]
        qualified = sum(1 for r in self.rows if r["quality_qualified"])
        observation_s = max(r.deadline_s for r in self.requests)

        max_stages = self.allocation["max_stages"]
        max_switch_loss_db = switch_insertion_loss_db(
            max_stages, self.h2_config.stage_loss_db, self.h2_config.coupling_loss_db
        )
        effective_p_gen_t1 = effective_generation_success(self.config, max_switch_loss_db)

        summary = {
            "run_id": self.run_id,
            "seed": self.seed,
            "evidence_class": "EC-3",
            "backend": "SeQUeNCe 1.3.0 native Timeline",
            "h2_config": self.h2_config.to_dict(),
            "config": self.config.to_dict(),
            "architecture": self.h2_config.architecture,
            "workload_sha256": workload_hash(self.requests),
            "offered": offered,
            "requests": offered,
            "completed": len(completed),
            "quality_qualified": qualified,
            "completion_rate": len(completed) / offered,
            "quality_qualified_rate": qualified / offered,
            "terminal_partition": partition,
            "total_bsm_servers": self.total_bsm_servers,
            "tier0_servers": self.allocation["tier0_total"],
            "tier1_servers": self.allocation["tier1_total"],
            "global_pool_servers": self.allocation["global_pool"],
            "max_switch_stages": max_stages,
            "max_switch_arm_loss_db": max_switch_loss_db,
            "effective_p_gen_tier0": self.p_gen_tier0,
            "effective_p_gen_tier1": effective_p_gen_t1,
            "tier0_attempts": sum(r["tier0_attempts"] for r in self.rows),
            "tier1_attempts": sum(r["tier1_attempts"] for r in self.rows),
            "tier0_hops": sum(r["tier0_hops"] for r in self.rows),
            "tier1_hops": sum(r["tier1_hops"] for r in self.rows),
            "switch_reconfig_wait_s": sum(r["switch_reconfig_wait_s"] for r in self.rows),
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
            "raw_pairs": sum(r["raw_pairs"] for r in self.rows),
            "consumed_pairs": sum(r["consumed_pairs"] for r in self.rows),
            "quantum_queue_wait_s": sum(r["quantum_queue_wait_s"] for r in self.rows),
            "classical_wait_s": self.fabric.total_wait_s,
            "classical_packets": self.fabric.packets,
            "classical_lost_packets": self.fabric.lost_packets,
            "classical_bit_hops": self.fabric.transmitted_bits,
            "radio_busy_s": self.fabric.busy_radio_s,
            "native_events": self.kernel.timeline.run_counter,
            "wall_time_s": time.perf_counter() - started,
            "generator_capacity": self.total_bsm_servers,
            "resource_leaks": 0,
        }
        return {"summary": summary, "requests": self.rows, "events": self.events}


__all__ = [
    "H2_ARCHITECTURES",
    "H2_SKEW_MODES",
    "H2Config",
    "mesh_edge_count",
    "partition_tile_clusters",
    "switch_stages",
    "switch_insertion_loss_db",
    "effective_generation_success",
    "allocate_equal_capacity_bsms",
    "make_skewed_workload",
    "TieredBSMNetwork",
]
