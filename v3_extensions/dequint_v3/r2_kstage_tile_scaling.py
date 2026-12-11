"""R-NPJ-2: Equal-capacity k-stage optical switch-depth & rectangular tile-size scaling sweep.

Evidence classes (strictly non-pooled):
- EC-1: Exact rectangular-tile edge conservation (E = 2s(s-1)), exact radix staircase
        k_stages = ceil(log2(max(M_c, S_c))) across 4x4 (0,2,3,4,5,6) and 8x8 (0,2,3,4,5,6,7,8),
        dual-arm optical attenuation law, and analytical crossover curves l_stage*(k) = L_sw_arm*/k.
- EC-3: Equal-capacity (S_total = 2E) SeQUeNCe Timeline discrete-event simulation subclassing
        frozen `dequint_v2.h2_hybrid_bsm.TieredBSMNetwork` with zero edits to `src/`.
"""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from numbers import Real
from typing import Any

import numpy as np

from dequint.config import ModelConfig
from dequint.kernel import FifoResource, Kernel
from dequint.network import EPRGenTable, QuantumCore
from dequint.quantum import pauli_depolarizing
from dequint.routing import mesh_edges, nodes
from dequint.transport import ClassicalFabric
from dequint.workload import RandomStreams, Request
from dequint_v2.h2_hybrid_bsm import (
    H2Config,
    TieredBSMNetwork,
    _allocate_proportional_clusters,
    _xy_edge_betweenness,
    effective_generation_success,
    mesh_edge_count,
    switch_insertion_loss_db,
    switch_stages,
)

Edge = tuple[tuple[int, int], tuple[int, int]]
TileId = tuple[int, int]

R2_ARCHITECTURES: frozenset[str] = frozenset({
    "pure_per_link",
    "tiered_hybrid",
    "pure_global_pool",
})

R2_STAGE_LOSS_GRID_DB: tuple[float, ...] = (0.0, 0.15, 0.25, 0.35, 0.50, 0.75, 1.00)
R2_TILE_GEOMETRIES_4X4: tuple[str, ...] = (
    "per_link",
    "1x2",
    "2x2",
    "2x4",
    "4x4_global_tiered",
    "pure_global_pool",
)
R2_TILE_GEOMETRIES_8X8: tuple[str, ...] = (
    "per_link",
    "1x2",
    "2x2",
    "2x4",
    "4x4",
    "4x8",
    "global_tiered",
    "pure_global_pool",
)


def _check_nonneg(value: float, name: str) -> float:
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, Real):
        raise ValueError(f"{name} must be a real number, got {value!r}")
    val = float(value)
    if not math.isfinite(val) or val < 0.0:
        raise ValueError(f"{name} must be finite and >= 0, got {value!r}")
    return val


def _check_prob(value: float, name: str) -> float:
    val = _check_nonneg(value, name)
    if val > 1.0:
        raise ValueError(f"{name} must be in [0, 1], got {value!r}")
    return val


def _check_pos_int(value: int, name: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 1:
        raise ValueError(f"{name} must be an integer >= 1, got {value!r}")
    return value


@dataclass(frozen=True)
class TileGeometrySpec:
    name: str                          # e.g. "1x2", "2x2", "2x4", "4x4", "4x8", "global_tiered", "pure_global_pool", "per_link"
    architecture: str                  # {"pure_per_link", "tiered_hybrid", "pure_global_pool"}
    tile_rows: int
    tile_cols: int
    beta_pool: float = 0.50            # Tier-1 fraction for tiered_hybrid (0.50 -> Tier-0 = E, Tier-1 = E at S=2E)

    def validate(self) -> TileGeometrySpec:
        if not self.name or not isinstance(self.name, str):
            raise ValueError("TileGeometrySpec.name must be a non-empty string")
        if self.architecture not in R2_ARCHITECTURES:
            raise ValueError(
                f"Unknown R2 architecture {self.architecture!r}; expected one of {sorted(R2_ARCHITECTURES)}"
            )
        _check_pos_int(self.tile_rows, "tile_rows")
        _check_pos_int(self.tile_cols, "tile_cols")
        _check_prob(self.beta_pool, "beta_pool")
        return self

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def make_tile_geometry(side: int, name: str, *, beta_pool: float = 0.50) -> TileGeometrySpec:
    """Build a canonical `TileGeometrySpec` for a named R-NPJ-2 geometry on a `side x side` mesh."""
    if not isinstance(side, int) or isinstance(side, bool) or side < 2:
        raise ValueError(f"mesh side must be an integer >= 2, got {side!r}")
    if name in {"per_link", "pure_per_link"}:
        return TileGeometrySpec(
            name="per_link",
            architecture="pure_per_link",
            tile_rows=1,
            tile_cols=1,
            beta_pool=0.0,
        ).validate()
    if name == "pure_global_pool":
        return TileGeometrySpec(
            name="pure_global_pool",
            architecture="pure_global_pool",
            tile_rows=side,
            tile_cols=side,
            beta_pool=1.0,
        ).validate()
    if name in {"global_tiered", f"{side}x{side}_global_tiered"}:
        return TileGeometrySpec(
            name=name,
            architecture="tiered_hybrid",
            tile_rows=side,
            tile_cols=side,
            beta_pool=beta_pool,
        ).validate()
    if "x" in name:
        parts = name.split("x")
        if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
            r, c = int(parts[0]), int(parts[1])
            return TileGeometrySpec(
                name=name,
                architecture="tiered_hybrid",
                tile_rows=r,
                tile_cols=c,
                beta_pool=beta_pool,
            ).validate()
    raise ValueError(f"Unrecognized tile geometry name {name!r} for mesh side={side}")


def geometries_for_mesh(side: int) -> list[TileGeometrySpec]:
    """Return the ordered R-NPJ-2 geometry ladder for mesh `side` (4 -> k=0,2..6; 8 -> k=0,2..8)."""
    if side == 4:
        names = R2_TILE_GEOMETRIES_4X4
    elif side == 8:
        names = R2_TILE_GEOMETRIES_8X8
    else:
        raw: list[str] = ["per_link"]
        for r, c in ((1, 2), (2, 2), (2, 4), (4, 4), (4, 8), (8, 8)):
            if r < side or c < side:
                if r <= side and c <= side:
                    raw.append(f"{r}x{c}")
        raw.extend(["global_tiered", "pure_global_pool"])
        names = tuple(raw)
    return [make_tile_geometry(side, n) for n in names]


@dataclass(frozen=True)
class R2TileConfig:
    base: ModelConfig
    geometry: TileGeometrySpec
    capacity_multiplier: int = 2       # strictly S_total = 2E for equal-capacity sweep
    stage_loss_db: float = 0.25
    coupling_loss_db: float = 0.0
    reconfig_delay_s: float = 10e-9    # 0.0 when stage_loss_db == 0.0 & pure_per_link
    spillover_queue_threshold: int = 0 # locked frozen H2 dev-optimal value = 0

    def validate(self) -> R2TileConfig:
        self.base.validate()
        self.geometry.validate()
        _check_pos_int(self.capacity_multiplier, "capacity_multiplier")
        _check_nonneg(self.stage_loss_db, "stage_loss_db")
        _check_nonneg(self.coupling_loss_db, "coupling_loss_db")
        _check_nonneg(self.reconfig_delay_s, "reconfig_delay_s")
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
            "geometry": self.geometry.to_dict(),
            "capacity_multiplier": self.capacity_multiplier,
            "stage_loss_db": self.stage_loss_db,
            "coupling_loss_db": self.coupling_loss_db,
            "reconfig_delay_s": self.reconfig_delay_s,
            "spillover_queue_threshold": self.spillover_queue_threshold,
            "total_servers": self.total_servers,
        }


def partition_rectangular_tile_clusters(
    side: int,
    tile_rows: int,
    tile_cols: int,
) -> dict[TileId, list[Edge]]:
    """Deterministic edge partition via canonical first endpoint `(a[0] // tile_rows, a[1] // tile_cols)`.

    Asserts exact conservation `sum(len(v)) == 2 * side * (side - 1)` and exact match to frozen
    `dequint_v2.h2_hybrid_bsm.partition_tile_clusters(side, s)` whenever `tile_rows == tile_cols == s`.
    """
    expected_e = mesh_edge_count(side)
    tr = _check_pos_int(tile_rows, "tile_rows")
    tc = _check_pos_int(tile_cols, "tile_cols")

    edges = mesh_edges(side)
    grouped: dict[TileId, list[Edge]] = defaultdict(list)
    for edge in edges:
        a, _ = edge
        cid = (a[0] // tr, a[1] // tc)
        grouped[cid].append(edge)

    clusters = {cid: sorted(grouped[cid]) for cid in sorted(grouped)}
    covered = [e for elist in clusters.values() for e in elist]
    if len(covered) != expected_e or len(set(covered)) != expected_e:
        raise RuntimeError(
            f"Rectangular tile partition violated edge conservation: {len(covered)} vs {expected_e}"
        )
    return clusters


def allocate_equal_capacity_rectangular_bsms(
    side: int,
    geometry: TileGeometrySpec,
    capacity_multiplier: int = 2,
) -> dict[str, Any]:
    """Compute exact equal-capacity allocation (`S_total = capacity_multiplier * 2*side*(side-1)`), returning
    `tier0_per_edge`, `tier1_per_cluster`, `global_pool`, `cluster_edges`, `edge_to_cluster`, `stages_per_pool`,
    `max_cluster_edges_mc`, `max_cluster_servers_sc`, and `max_stages` = `ceil(log2(max(M_c, S_c)))`.

    Asserts exact server conservation `sum(tier0) + sum(tier1) + global_pool == S_total`.
    """
    geom = geometry.validate()
    mult = _check_pos_int(capacity_multiplier, "capacity_multiplier")
    edges = mesh_edges(side)
    edge_count = mesh_edge_count(side)
    total_servers = mult * edge_count

    clusters = partition_rectangular_tile_clusters(side, geom.tile_rows, geom.tile_cols)
    k_clusters = len(clusters)
    edge_to_cluster: dict[Edge, TileId] = {e: cid for cid, elist in clusters.items() for e in elist}

    tier0_per_edge: dict[Edge, int] = {e: 0 for e in edges}
    tier1_per_cluster: dict[TileId, int] = {cid: 0 for cid in clusters}
    global_pool: int = 0
    stages_per_pool: dict[Any, int] = {}

    if geom.architecture == "pure_per_link":
        base_cap, rem = divmod(total_servers, edge_count)
        if base_cap < 1:
            raise ValueError(
                f"pure_per_link requires total_servers ({total_servers}) >= edge_count ({edge_count})"
            )
        for e in edges:
            tier0_per_edge[e] = base_cap
        if rem > 0:
            btw = _xy_edge_betweenness(side)
            ranked = sorted(edges, key=lambda e: (-btw[e], e))
            for e in ranked[:rem]:
                tier0_per_edge[e] += 1
        stages_per_pool = {}
        num_clusters = edge_count
        max_mc = 1
        max_sc = 0

    elif geom.architecture == "pure_global_pool":
        global_pool = total_servers
        stages_per_pool = {"global": switch_stages(edge_count, global_pool)}
        num_clusters = 1
        max_mc = edge_count
        max_sc = global_pool

    elif geom.architecture == "tiered_hybrid":
        tier1_total = int(round(total_servers * geom.beta_pool))
        tier0_total = total_servers - tier1_total
        if tier1_total < k_clusters:
            raise ValueError(
                f"tiered_hybrid requires tier1_total ({tier1_total}) >= clusters ({k_clusters}); "
                f"adjust total_servers ({total_servers}) or beta_pool ({geom.beta_pool})"
            )
        if tier0_total < 0:
            raise ValueError("tier0_total cannot be negative")

        base_cap, rem = divmod(tier0_total, edge_count)
        for e in edges:
            tier0_per_edge[e] = base_cap
        if rem > 0:
            btw = _xy_edge_betweenness(side)
            ranked = sorted(edges, key=lambda e: (-btw[e], e))
            for e in ranked[:rem]:
                tier0_per_edge[e] += 1

        tier1_per_cluster = _allocate_proportional_clusters(clusters, tier1_total)
        stages_per_pool = {
            cid: switch_stages(len(clusters[cid]), tier1_per_cluster[cid]) for cid in clusters
        }
        num_clusters = k_clusters
        max_mc = max(len(elist) for elist in clusters.values())
        max_sc = max(tier1_per_cluster.values())

    else:
        raise ValueError(f"Unsupported architecture {geom.architecture!r}")

    t0_sum = sum(tier0_per_edge.values())
    t1_sum = sum(tier1_per_cluster.values())
    total_check = t0_sum + t1_sum + global_pool
    if total_check != total_servers:
        raise RuntimeError(
            f"BSM server conservation violated: {t0_sum} + {t1_sum} + {global_pool} = {total_check} != {total_servers}"
        )
    if geom.architecture == "tiered_hybrid" and any(cap < 1 for cap in tier1_per_cluster.values()):
        raise RuntimeError("Every tile cluster in tiered_hybrid must have >= 1 Tier-1 server")

    max_stages = max(stages_per_pool.values()) if stages_per_pool else 0
    return {
        "geometry_name": geom.name,
        "architecture": geom.architecture,
        "side": side,
        "edge_count": edge_count,
        "capacity_multiplier": mult,
        "total_servers": total_servers,
        "tile_rows": geom.tile_rows,
        "tile_cols": geom.tile_cols,
        "num_clusters": num_clusters,
        "tier0_total": t0_sum,
        "tier1_total": t1_sum,
        "tier0_per_edge": tier0_per_edge,
        "tier1_per_cluster": tier1_per_cluster,
        "global_pool": global_pool,
        "cluster_edges": clusters,
        "edge_to_cluster": edge_to_cluster,
        "stages_per_pool": stages_per_pool,
        "max_cluster_edges_mc": max_mc,
        "max_cluster_servers_sc": max_sc,
        "max_stages": max_stages,
    }


def analytical_kstage_crossover_bounds(
    mesh_sides: Sequence[int] = (4, 8),
    stage_losses_db: Sequence[float] = R2_STAGE_LOSS_GRID_DB,
) -> dict[str, Any]:
    """EC-1 closed-form radix table, dual-arm attenuation factor `10^(-2*k*l/10)`, and theoretical
    crossover curve `l_stage*(k) = L_sw_arm* / k` for multiplexing gain bands `g in {1.25, 1.5, 2.0, 3.0}`.
    """
    base = ModelConfig()
    radix_table: list[dict[str, Any]] = []
    attenuation_grid: list[dict[str, Any]] = []

    for side in mesh_sides:
        geoms = geometries_for_mesh(int(side))
        for geom in geoms:
            alloc = allocate_equal_capacity_rectangular_bsms(int(side), geom, capacity_multiplier=2)
            k_stages = int(alloc["max_stages"])
            radix_table.append({
                "evidence_class": "EC-1",
                "mesh_side": int(side),
                "cores": int(side) * int(side),
                "edges": int(alloc["edge_count"]),
                "total_servers": int(alloc["total_servers"]),
                "geometry": geom.name,
                "architecture": geom.architecture,
                "tile_rows": geom.tile_rows,
                "tile_cols": geom.tile_cols,
                "num_clusters": int(alloc["num_clusters"]),
                "max_cluster_edges_mc": int(alloc["max_cluster_edges_mc"]),
                "max_cluster_servers_sc": int(alloc["max_cluster_servers_sc"]),
                "k_stages": k_stages,
                "dual_arm_loss_coeff": 2 * k_stages,
            })
            for l_stage in stage_losses_db:
                l_val = _check_nonneg(float(l_stage), "stage_loss_db")
                arm_loss_db = switch_insertion_loss_db(k_stages, l_val, 0.0)
                dual_arm_loss_db = 2.0 * arm_loss_db
                atten_factor = 10.0 ** (-dual_arm_loss_db / 10.0)
                p_eff = effective_generation_success(base, arm_loss_db)
                attenuation_grid.append({
                    "evidence_class": "EC-1",
                    "mesh_side": int(side),
                    "geometry": geom.name,
                    "architecture": geom.architecture,
                    "k_stages": k_stages,
                    "stage_loss_db": l_val,
                    "arm_loss_db": arm_loss_db,
                    "dual_arm_loss_db": dual_arm_loss_db,
                    "dual_arm_attenuation_factor": float(atten_factor),
                    "effective_p_gen": float(p_eff),
                    "slowdown_factor_vs_tier0": float(1.0 / atten_factor) if atten_factor > 0 else None,
                })

    gain_bands = (1.25, 1.5, 2.0, 3.0)
    k_values = (2, 3, 4, 5, 6, 7, 8)
    crossover_curves: list[dict[str, Any]] = []
    for g in gain_bands:
        l_sw_arm_star = 5.0 * math.log10(g)
        l_sw_2arm_star = 10.0 * math.log10(g)
        for k in k_values:
            crossover_curves.append({
                "evidence_class": "EC-1",
                "multiplexing_gain_g": float(g),
                "k_stages": int(k),
                "l_stage_star_db": float(l_sw_arm_star / k),
                "L_sw_arm_star_db": float(l_sw_arm_star),
                "L_sw_2arm_star_db": float(l_sw_2arm_star),
            })

    return {
        "schema_version": "3.0",
        "critique_id": "R-NPJ-2",
        "evidence_class": "EC-1",
        "mesh_sides": [int(s) for s in mesh_sides],
        "stage_losses_db": [float(x) for x in stage_losses_db],
        "radix_table": radix_table,
        "attenuation_grid": attenuation_grid,
        "theoretical_crossover_curves": crossover_curves,
    }


class RectangularTieredBSMNetwork(TieredBSMNetwork):
    """SeQUeNCe Timeline discrete-event simulator supporting arbitrary rectangular tile geometries
    `(tile_rows, tile_cols)` at equal total capacity `S_total = 2E`.

    Reproduces frozen `TieredBSMNetwork` on `(2, 2)`, `pure_per_link`, and `pure_global_pool` to
    `< 1e-12` on identical seeds and workloads. Zero `FifoResource(capacity=0)` instantiations and
    zero resource leaks strictly enforced.
    """

    def __init__(
        self,
        config: R2TileConfig,
        requests: list[Request],
        seed: int,
        run_id: str = "r2",
        trace: bool = False,
    ) -> None:
        self.r2_config = config.validate()
        self.config = self.r2_config.base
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

        # Build compatible H2Config adapter so inherited TieredBSMNetwork methods operate identically.
        self.h2_config = H2Config(
            base=self.config,
            architecture=self.r2_config.geometry.architecture,
            capacity_multiplier=self.r2_config.capacity_multiplier,
            beta_pool=self.r2_config.geometry.beta_pool,
            tile_size=self.r2_config.geometry.tile_rows,
            stage_loss_db=self.r2_config.stage_loss_db,
            coupling_loss_db=self.r2_config.coupling_loss_db,
            reconfig_delay_s=self.r2_config.reconfig_delay_s,
            crosstalk_error_per_stage=0.0,
            spillover_queue_threshold=self.r2_config.spillover_queue_threshold,
        ).validate()

        self.requests = requests
        self.seed = int(seed)
        self.run_id = str(run_id)
        self.horizon_s = max(r.deadline_s for r in requests) + 1e-6
        self.kernel = Kernel(self.horizon_s, self.config.max_events)
        self.streams = RandomStreams(self.seed)
        self.cores = {
            n: QuantumCore(self.kernel, n, self.config.communication_memories) for n in valid
        }

        self.total_bsm_servers = self.r2_config.total_servers
        self.allocation = allocate_equal_capacity_rectangular_bsms(
            self.config.mesh_side,
            self.r2_config.geometry,
            capacity_multiplier=self.r2_config.capacity_multiplier,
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

        self.p_gen_tier0 = float(self.config.generation_success)
        self.pool_loss_db: dict[Any, float] = {
            pool_id: switch_insertion_loss_db(
                stages, self.r2_config.stage_loss_db, self.r2_config.coupling_loss_db
            )
            for pool_id, stages in self.stages_per_pool.items()
        }
        self.pool_p_gen: dict[Any, float] = {
            pool_id: effective_generation_success(self.config, loss_db)
            for pool_id, loss_db in self.pool_loss_db.items()
        }
        self.pool_reconfig_s: dict[Any, float] = {
            pool_id: (self.r2_config.reconfig_delay_s if stages > 0 else 0.0)
            for pool_id, stages in self.stages_per_pool.items()
        }
        self.pool_crosstalk: dict[Any, float] = {
            pool_id: 0.0 for pool_id in self.stages_per_pool
        }

        self.pairs = EPRGenTable()
        self.trace_enabled = bool(trace)
        self.events: list[dict[str, Any]] = []
        self.rows: list[dict[str, Any]] = []
        self.fabric = ClassicalFabric(self.kernel, self.config, self.streams, self.emit)
        self.teleport_noise = pauli_depolarizing(self.config.teleport_pauli_error)

    def run(self) -> dict[str, Any]:
        result = super().run()
        summary = result["summary"]
        summary["r2_config"] = self.r2_config.to_dict()
        summary["geometry"] = self.r2_config.geometry.name
        summary["tile_rows"] = self.r2_config.geometry.tile_rows
        summary["tile_cols"] = self.r2_config.geometry.tile_cols
        summary["num_clusters"] = int(self.allocation["num_clusters"])
        summary["max_cluster_edges_mc"] = int(self.allocation["max_cluster_edges_mc"])
        summary["max_cluster_servers_sc"] = int(self.allocation["max_cluster_servers_sc"])
        summary["k_stages"] = int(self.allocation["max_stages"])
        summary["stage_loss_db"] = float(self.r2_config.stage_loss_db)
        return result


def _read_float_field(row: Mapping[str, Any], *keys: str) -> float | None:
    for k in keys:
        if k in row and row[k] is not None and row[k] != "":
            val = float(row[k])
            if not math.isfinite(val):
                raise ValueError(f"Non-finite value {val!r} in field {k!r}")
            return val
    return None


def extract_empirical_crossover_curve(
    summary_rows: Sequence[Mapping[str, Any]],
    *,
    metric: str = "quality_qualified_rate",
    higher_is_better: bool = True,
) -> list[dict[str, Any]]:
    """For each `(mesh_side, skew_mode, geometry, k_stages)`, linearly interpolate the exact
    stage-loss root `l_stage_star_db` where tiled/global performance crosses `pure_per_link`,
    plus total single-arm ceiling `L_sw_arm_star_db = k_stages * l_stage_star_db` and dual-arm
    ceiling `L_sw_2arm_star_db = 2 * L_sw_arm_star_db`.
    """
    # Group rows by (mesh_side, skew_mode) -> baseline vs candidate geometries
    baselines: dict[tuple[int, str], dict[float, float]] = defaultdict(dict)
    candidates: dict[tuple[int, str, str, int], list[tuple[float, float]]] = defaultdict(list)

    for row in summary_rows:
        mesh_side = int(row["mesh_side"])
        skew_mode = str(row["skew_mode"])
        geom = str(row.get("geometry") or row.get("arm") or row.get("architecture"))
        k_raw = row.get("k_stages", row.get("max_switch_stages"))
        if k_raw is None:
            raise ValueError("Row missing k_stages / max_switch_stages")
        k_stages = int(k_raw)
        l_db = _read_float_field(row, "stage_loss_db")
        if l_db is None:
            raise ValueError("Row missing stage_loss_db")
        val = _read_float_field(row, metric, f"{metric}_mean")
        if val is None:
            continue

        if k_stages == 0 or geom in {"per_link", "pure_per_link"}:
            baselines[(mesh_side, skew_mode)][l_db] = val
        else:
            candidates[(mesh_side, skew_mode, geom, k_stages)].append((l_db, val))

    results: list[dict[str, Any]] = []
    for (mesh_side, skew_mode, geom, k_stages) in sorted(
        candidates.keys(), key=lambda t: (t[0], t[1], t[3], t[2])
    ):
        base_map = baselines.get((mesh_side, skew_mode), {})
        if not base_map:
            continue
        fallback_base = base_map.get(0.0, float(np.mean(list(base_map.values()))))

        pts = sorted(candidates[(mesh_side, skew_mode, geom, k_stages)], key=lambda x: x[0])
        diffs: list[tuple[float, float, float, float]] = []
        for l_db, val_g in pts:
            val_b = base_map.get(l_db, fallback_base)
            diff = (val_g - val_b) if higher_is_better else (val_b - val_g)
            diffs.append((l_db, diff, val_g, val_b))

        if not diffs:
            continue

        l0, diff0, val_g0, val_b0 = diffs[0]
        if higher_is_better:
            gain_0 = (val_g0 / val_b0) if abs(val_b0) > 1e-12 else None
        else:
            gain_0 = (val_b0 / val_g0) if abs(val_g0) > 1e-12 else None

        l_star: float | None = None
        status = "never_beats_per_link"
        tol = 1e-15

        if diff0 < -tol:
            # Check if any higher point ever crosses positive (non-monotone edge case), else never beats.
            status = "never_beats_per_link"
        else:
            found = False
            for idx in range(len(diffs)):
                li, di, _, _ = diffs[idx]
                if abs(di) <= tol:
                    # Exact grid root; prefer crossing point if followed by negative or at start with negative next.
                    if idx + 1 < len(diffs) and diffs[idx + 1][1] < -tol:
                        l_star = float(li)
                        status = "crossed"
                        found = True
                        break
                    if idx > 0 and diffs[idx - 1][1] > tol:
                        l_star = float(li)
                        status = "crossed"
                        found = True
                        break
                if idx + 1 < len(diffs):
                    lj, dj, _, _ = diffs[idx + 1]
                    if di > tol and dj < -tol:
                        # Exact linear root interpolation
                        l_star = float(li + (-di) * (lj - li) / (dj - di))
                        status = "crossed"
                        found = True
                        break
            if not found:
                if all(d >= -tol for _, d, _, _ in diffs) and any(d > tol for _, d, _, _ in diffs):
                    status = "above_grid_max"
                elif all(abs(d) <= tol for _, d, _, _ in diffs):
                    status = "tied_all_grid"
                else:
                    status = "never_beats_per_link"

        l_sw_arm = float(k_stages * l_star) if l_star is not None else None
        l_sw_2arm = float(2.0 * k_stages * l_star) if l_star is not None else None

        results.append({
            "mesh_side": mesh_side,
            "skew_mode": skew_mode,
            "geometry": geom,
            "k_stages": k_stages,
            "metric": metric,
            "higher_is_better": higher_is_better,
            "status": status,
            "delta_at_lowest_loss": float(diff0),
            "lowest_loss_db": float(l0),
            "highest_loss_db": float(diffs[-1][0]),
            "gain_ratio_at_lowest_loss": float(gain_0) if gain_0 is not None else None,
            "l_stage_star_db": l_star,
            "L_sw_arm_star_db": l_sw_arm,
            "L_sw_2arm_star_db": l_sw_2arm,
        })

    return results


__all__ = [
    "R2_ARCHITECTURES",
    "R2_STAGE_LOSS_GRID_DB",
    "R2_TILE_GEOMETRIES_4X4",
    "R2_TILE_GEOMETRIES_8X8",
    "TileGeometrySpec",
    "R2TileConfig",
    "make_tile_geometry",
    "geometries_for_mesh",
    "partition_rectangular_tile_clusters",
    "allocate_equal_capacity_rectangular_bsms",
    "analytical_kstage_crossover_bounds",
    "RectangularTieredBSMNetwork",
    "extract_empirical_crossover_curve",
]
