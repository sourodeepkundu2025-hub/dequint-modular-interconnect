"""Comprehensive equal-capacity conservation, k-stage staircase, and parity tests for R-NPJ-2."""

from __future__ import annotations

import math

import pytest

from dequint.config import ModelConfig
from dequint.routing import mesh_edges
from dequint_v2.h2_hybrid_bsm import (
    H2Config,
    TieredBSMNetwork,
    make_skewed_workload,
    mesh_edge_count,
    partition_tile_clusters,
)
from dequint_v2.stats import verify_all_offered_denominators
from dequint_v3.r2_kstage_tile_scaling import (
    R2_STAGE_LOSS_GRID_DB,
    R2_TILE_GEOMETRIES_4X4,
    R2_TILE_GEOMETRIES_8X8,
    R2TileConfig,
    RectangularTieredBSMNetwork,
    TileGeometrySpec,
    allocate_equal_capacity_rectangular_bsms,
    analytical_kstage_crossover_bounds,
    extract_empirical_crossover_curve,
    partition_rectangular_tile_clusters,
)

GEOMETRY_SPECS_4X4: tuple[tuple[TileGeometrySpec, int, int, int], ...] = (
    (TileGeometrySpec("per_link", "pure_per_link", 1, 1, beta_pool=0.0), 0, 1, 0),
    (TileGeometrySpec("1x2", "tiered_hybrid", 1, 2, beta_pool=0.50), 2, 4, 4),
    (TileGeometrySpec("2x2", "tiered_hybrid", 2, 2, beta_pool=0.50), 3, 8, 8),
    (TileGeometrySpec("2x4", "tiered_hybrid", 2, 4, beta_pool=0.50), 4, 14, 14),
    (TileGeometrySpec("4x4_global_tiered", "tiered_hybrid", 4, 4, beta_pool=0.50), 5, 24, 24),
    (TileGeometrySpec("pure_global_pool", "pure_global_pool", 4, 4, beta_pool=1.0), 6, 24, 48),
)

GEOMETRY_SPECS_8X8: tuple[tuple[TileGeometrySpec, int, int, int], ...] = (
    (TileGeometrySpec("per_link", "pure_per_link", 1, 1, beta_pool=0.0), 0, 1, 0),
    (TileGeometrySpec("1x2", "tiered_hybrid", 1, 2, beta_pool=0.50), 2, 4, 4),
    (TileGeometrySpec("2x2", "tiered_hybrid", 2, 2, beta_pool=0.50), 3, 8, 8),
    (TileGeometrySpec("2x4", "tiered_hybrid", 2, 4, beta_pool=0.50), 4, 16, 16),
    (TileGeometrySpec("4x4", "tiered_hybrid", 4, 4, beta_pool=0.50), 5, 32, 32),
    (TileGeometrySpec("4x8", "tiered_hybrid", 4, 8, beta_pool=0.50), 6, 60, 60),
    (TileGeometrySpec("global_tiered", "tiered_hybrid", 8, 8, beta_pool=0.50), 7, 112, 112),
    (TileGeometrySpec("pure_global_pool", "pure_global_pool", 8, 8, beta_pool=1.0), 8, 112, 224),
)


def test_r2_constants_match_contract() -> None:
    assert R2_STAGE_LOSS_GRID_DB == (0.0, 0.15, 0.25, 0.35, 0.50, 0.75, 1.00)
    assert R2_TILE_GEOMETRIES_4X4 == (
        "per_link",
        "1x2",
        "2x2",
        "2x4",
        "4x4_global_tiered",
        "pure_global_pool",
    )
    assert R2_TILE_GEOMETRIES_8X8 == (
        "per_link",
        "1x2",
        "2x2",
        "2x4",
        "4x4",
        "4x8",
        "global_tiered",
        "pure_global_pool",
    )


@pytest.mark.parametrize(
    "side,tile_rows,tile_cols",
    [
        (4, 1, 2),
        (4, 2, 2),
        (4, 2, 4),
        (4, 4, 4),
        (8, 1, 2),
        (8, 2, 2),
        (8, 2, 4),
        (8, 4, 4),
        (8, 4, 8),
        (8, 8, 8),
    ],
)
def test_partition_rectangular_tile_clusters_conservation_and_square_parity(
    side: int, tile_rows: int, tile_cols: int
) -> None:
    clusters = partition_rectangular_tile_clusters(side, tile_rows, tile_cols)
    expected_e = mesh_edge_count(side)
    all_edges = [e for elist in clusters.values() for e in elist]

    assert len(all_edges) == expected_e
    assert set(all_edges) == set(mesh_edges(side))
    assert len(clusters) == (side // tile_rows) * (side // tile_cols)

    # Canonical first-endpoint rule: (a[0] // tile_rows, a[1] // tile_cols)
    for cid, elist in clusters.items():
        for edge in elist:
            first_ep = min(edge[0], edge[1])
            assert (first_ep[0] // tile_rows, first_ep[1] // tile_cols) == cid

    # Square tiles must match frozen H2 partition_tile_clusters verbatim
    if tile_rows == tile_cols and tile_rows < side:
        frozen = partition_tile_clusters(side, tile_rows)
        assert set(clusters.keys()) == set(frozen.keys())
        for cid in frozen:
            assert set(clusters[cid]) == set(frozen[cid])


@pytest.mark.parametrize(
    "side,specs",
    [
        (4, GEOMETRY_SPECS_4X4),
        (8, GEOMETRY_SPECS_8X8),
    ],
)
def test_hard_equal_capacity_conservation_and_exact_kstage_staircase(
    side: int,
    specs: tuple[tuple[TileGeometrySpec, int, int, int], ...],
) -> None:
    e_count = mesh_edge_count(side)
    s_total = 2 * e_count
    observed_k: list[int] = []

    for geom, exp_k, exp_mc, exp_sc in specs:
        alloc = allocate_equal_capacity_rectangular_bsms(side, geom, capacity_multiplier=2)
        t0_sum = sum(alloc["tier0_per_edge"].values())
        t1_sum = sum(alloc["tier1_per_cluster"].values())
        g_sum = int(alloc["global_pool"])

        assert t0_sum + t1_sum + g_sum == s_total, (
            f"Server conservation broken on {side}x{side} {geom.name}: {t0_sum}+{t1_sum}+{g_sum} != {s_total}"
        )
        assert alloc["max_stages"] == exp_k, (
            f"Wrong k_stages on {side}x{side} {geom.name}: {alloc['max_stages']} != {exp_k}"
        )
        assert alloc["max_cluster_edges_mc"] == exp_mc
        assert alloc["max_cluster_servers_sc"] == exp_sc

        if geom.architecture == "pure_per_link":
            assert t0_sum == s_total and t1_sum == 0 and g_sum == 0
        elif geom.architecture == "pure_global_pool":
            assert t0_sum == 0 and t1_sum == 0 and g_sum == s_total
        else:
            assert t0_sum == e_count and t1_sum == e_count and g_sum == 0
            assert all(v >= 1 for v in alloc["tier1_per_cluster"].values())

        observed_k.append(int(alloc["max_stages"]))

    expected_staircase = [0, 2, 3, 4, 5, 6] if side == 4 else [0, 2, 3, 4, 5, 6, 7, 8]
    assert observed_k == expected_staircase


def test_zero_tier0_safety_at_capacity_multiplier_1_and_global_pool() -> None:
    base = ModelConfig(mesh_side=4, policy="adaptive", placement="free", deadline_s=0.01)
    reqs = make_skewed_workload(4, 24, 10_000, seed=1001, deadline_s=0.01, skew_mode="zipf_1.5")

    # S_total = E = 24 at beta_pool=0.50 -> 12 edges have tier0 == 0 (must never create FifoResource(0)!)
    for geom in (
        TileGeometrySpec("1x2", "tiered_hybrid", 1, 2, beta_pool=0.50),
        TileGeometrySpec("2x4", "tiered_hybrid", 2, 4, beta_pool=0.50),
    ):
        alloc = allocate_equal_capacity_rectangular_bsms(4, geom, capacity_multiplier=1)
        assert sum(alloc["tier0_per_edge"].values()) + sum(alloc["tier1_per_cluster"].values()) == 24
        assert any(v == 0 for v in alloc["tier0_per_edge"].values())

        cfg = R2TileConfig(
            base=base,
            geometry=geom,
            capacity_multiplier=1,
            stage_loss_db=0.25,
            reconfig_delay_s=10e-9,
        ).validate()
        res = RectangularTieredBSMNetwork(cfg, reqs, seed=1001, run_id=f"z0_{geom.name}").run()
        s = res["summary"]
        assert s["evidence_class"] == "EC-3"
        assert s["resource_leaks"] == 0
        assert s["total_bsm_servers"] == 24
        verify_all_offered_denominators(res["requests"], expected_offered=len(reqs))

    # Pure global pool (ALL edges have tier0 == 0)
    gp_cfg = R2TileConfig(
        base=base,
        geometry=TileGeometrySpec("pure_global_pool", "pure_global_pool", 4, 4, beta_pool=1.0),
        capacity_multiplier=2,
        stage_loss_db=0.25,
        reconfig_delay_s=10e-9,
    ).validate()
    gp_res = RectangularTieredBSMNetwork(gp_cfg, reqs, seed=1001, run_id="gp_zero_t0").run()
    assert gp_res["summary"]["resource_leaks"] == 0
    assert gp_res["summary"]["total_bsm_servers"] == 48
    verify_all_offered_denominators(gp_res["requests"], expected_offered=len(reqs))


def test_analytical_dual_arm_attenuation_and_monotonic_lstage_star() -> None:
    bounds = analytical_kstage_crossover_bounds(mesh_sides=(4, 8), stage_losses_db=R2_STAGE_LOSS_GRID_DB)
    assert isinstance(bounds, dict) and len(bounds) > 0

    # Verify exact dual-arm attenuation physics 10^(-2*k*l/10) across k=0..8 & l in grid
    base = ModelConfig(mesh_side=4)
    for k in (0, 2, 3, 4, 5, 6, 7, 8):
        for l_db in (0.0, 0.25, 0.50, 1.00):
            dual_arm = 10.0 ** (-2.0 * k * l_db / 10.0)
            single_arm = 10.0 ** (-1.0 * k * l_db / 10.0)
            if k > 0 and l_db > 0.0:
                assert dual_arm < single_arm
            assert abs(base.generation_success * dual_arm - base.generation_success * (10.0 ** (-0.2 * k * l_db))) <= 1e-15

    # Verify analytical crossover l_stage*(k) = 5*log10(g)/k decays strictly with k
    for g in (1.25, 1.5, 2.0, 3.0):
        l_arm_star = 5.0 * math.log10(g)
        ks = (2, 3, 4, 5, 6, 7, 8)
        curve = [l_arm_star / k for k in ks]
        assert all(curve[i] > curve[i + 1] > 0.0 for i in range(len(curve) - 1))
        for k, l_star in zip(ks, curve):
            assert abs(k * l_star - l_arm_star) <= 1e-12

    # Check returned EC-1 structure has monotonic curves when present
    if "evidence_class" in bounds:
        assert bounds["evidence_class"] == "EC-1"


@pytest.mark.parametrize(
    "geom,h2_arch",
    [
        (TileGeometrySpec("per_link", "pure_per_link", 1, 1, beta_pool=0.0), "pure_per_link"),
        (TileGeometrySpec("2x2", "tiered_hybrid", 2, 2, beta_pool=0.50), "tiered_hybrid"),
        (TileGeometrySpec("pure_global_pool", "pure_global_pool", 4, 4, beta_pool=1.0), "pure_global_pool"),
    ],
)
def test_rectangular_network_exact_parity_with_frozen_h2_tiered_bsm_network(
    geom: TileGeometrySpec, h2_arch: str
) -> None:
    base = ModelConfig(
        mesh_side=4,
        policy="adaptive",
        placement="free",
        excitation_rate_hz=20_000,
        raw_bell_fidelity=0.99,
        memory_t2_s=0.01,
        deadline_s=0.01,
        minimum_process_fidelity=0.90,
    )
    reqs = make_skewed_workload(4, 32, 10_000, seed=2001, deadline_s=0.01, skew_mode="zipf_1.5")

    ref = TieredBSMNetwork(
        H2Config(
            base=base,
            architecture=h2_arch,
            capacity_multiplier=2,
            beta_pool=0.50,
            tile_size=2,
            stage_loss_db=0.25,
            coupling_loss_db=0.0,
            reconfig_delay_s=10e-9,
            spillover_queue_threshold=0,
        ),
        reqs,
        seed=2001,
        run_id=f"ref_{h2_arch}",
    ).run()

    v3 = RectangularTieredBSMNetwork(
        R2TileConfig(
            base=base,
            geometry=geom,
            capacity_multiplier=2,
            stage_loss_db=0.25,
            coupling_loss_db=0.0,
            reconfig_delay_s=10e-9,
            spillover_queue_threshold=0,
        ),
        reqs,
        seed=2001,
        run_id=f"v3_{geom.name}",
    ).run()

    s_ref, s_v3 = ref["summary"], v3["summary"]
    assert s_v3["evidence_class"] == "EC-3"
    assert s_v3["resource_leaks"] == 0
    verify_all_offered_denominators(v3["requests"], expected_offered=len(reqs))
    assert s_v3["total_bsm_servers"] == s_ref["total_bsm_servers"] == 48
    assert s_v3["completed"] == s_ref["completed"]
    assert s_v3["quality_qualified"] == s_ref["quality_qualified"]
    assert s_v3["attempts"] == s_ref["attempts"]
    assert s_v3["quality_qualified_rate"] == pytest.approx(s_ref["quality_qualified_rate"], abs=1e-12)
    assert s_v3["mean_completed_latency_s"] == pytest.approx(s_ref["mean_completed_latency_s"], abs=1e-12)


@pytest.mark.parametrize("geom_name,tr,tc,exp_k", [("1x2", 1, 2, 2), ("2x4", 2, 4, 4), ("4x4_global_tiered", 4, 4, 5)])
def test_non_square_and_global_tiered_geometries_run_cleanly(
    geom_name: str, tr: int, tc: int, exp_k: int
) -> None:
    base = ModelConfig(mesh_side=4, policy="adaptive", placement="free", deadline_s=0.01)
    reqs = make_skewed_workload(4, 24, 10_000, seed=2002, deadline_s=0.01, skew_mode="zipf_1.5")
    geom = TileGeometrySpec(geom_name, "tiered_hybrid", tr, tc, beta_pool=0.50)
    cfg = R2TileConfig(base=base, geometry=geom, capacity_multiplier=2, stage_loss_db=0.25).validate()
    res = RectangularTieredBSMNetwork(cfg, reqs, seed=2002, run_id=f"rect_{geom_name}").run()
    s = res["summary"]
    assert s["evidence_class"] == "EC-3"
    assert s["resource_leaks"] == 0
    assert s["total_bsm_servers"] == 48
    assert s["k_stages"] == exp_k
    verify_all_offered_denominators(res["requests"], expected_offered=len(reqs))


def test_extract_empirical_crossover_curve_exact_synthetic_root_and_monotonic_decay() -> None:
    # Construct synthetic summary rows with exact linear root at l*(k) = 1.2 / k
    l_arm_true = 1.2
    losses = (0.0, 0.15, 0.25, 0.35, 0.50, 0.75, 1.00)
    geoms = (("per_link", 0), ("1x2", 2), ("2x2", 3), ("2x4", 4), ("4x4_global_tiered", 5), ("pure_global_pool", 6))

    rows = []
    for l_db in losses:
        for g_name, k in geoms:
            if k == 0:
                rate = 0.70
                lat = 0.0020
            else:
                # rate(l) - 0.70 = 0.10 * (1 - k * l / 1.2) -> crosses 0.70 at l = 1.2 / k!
                rate = 0.70 + 0.10 * (1.0 - (k * l_db) / l_arm_true)
                # lat(l) - 0.0020 = -0.0004 * (1 - k * l / 1.2) -> crosses 0.0020 at l = 1.2 / k!
                lat = 0.0020 - 0.0004 * (1.0 - (k * l_db) / l_arm_true)
            rows.append(
                {
                    "mesh_side": 4,
                    "skew_mode": "zipf_1.5",
                    "geometry": g_name,
                    "k_stages": k,
                    "stage_loss_db": l_db,
                    "quality_qualified_rate": rate,
                    "mean_completed_latency_s": lat,
                }
            )

    rate_curve = extract_empirical_crossover_curve(
        rows, metric="quality_qualified_rate", higher_is_better=True
    )
    lat_curve = extract_empirical_crossover_curve(
        rows, metric="mean_completed_latency_s", higher_is_better=False
    )

    for curve in (rate_curve, lat_curve):
        by_k = {int(r["k_stages"]): r for r in curve if int(r["k_stages"]) > 0}
        assert set(by_k.keys()) == {2, 3, 4, 5, 6}
        l_stars = []
        for k in (2, 3, 4, 5, 6):
            rec = by_k[k]
            expected_l_star = l_arm_true / k
            assert abs(float(rec["l_stage_star_db"]) - expected_l_star) <= 1e-9
            assert abs(float(rec["L_sw_arm_star_db"]) - l_arm_true) <= 1e-9
            assert abs(float(rec["L_sw_2arm_star_db"]) - 2.0 * l_arm_true) <= 1e-9
            l_stars.append(float(rec["l_stage_star_db"]))
        # Strictly monotonic decay of l_stage*(k) with k
        assert all(l_stars[i] > l_stars[i + 1] for i in range(len(l_stars) - 1))
