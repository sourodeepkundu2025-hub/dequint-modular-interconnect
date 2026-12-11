"""Comprehensive conservation, switch-physics, and C11 parity tests for H2 hybrid BSM fabric."""

from __future__ import annotations

import math

import pytest

from dequint.config import ModelConfig
from dequint.routing import mesh_edges
from dequint.workload import make_workload, workload_hash
from dequint_v2.h2_hybrid_bsm import (
    H2_ARCHITECTURES,
    H2_SKEW_MODES,
    H2Config,
    TieredBSMNetwork,
    allocate_equal_capacity_bsms,
    effective_generation_success,
    make_skewed_workload,
    mesh_edge_count,
    partition_tile_clusters,
    switch_insertion_loss_db,
    switch_stages,
)


def test_exact_grid_edge_count_rejects_legacy_bug() -> None:
    assert mesh_edge_count(2) == 4
    assert mesh_edge_count(4) == 24
    assert mesh_edge_count(8) == 112
    assert mesh_edge_count(16) == 480
    assert mesh_edge_count(32) == 1984

    # Explicitly assert rejection of legacy 2*sqrt(N)*(N - sqrt(N)) = 96 bug at N=16
    assert mesh_edge_count(4) != 96
    for s in (2, 4, 8, 16):
        n = s * s
        assert mesh_edge_count(s) == 2 * s * (s - 1) == 2 * (n - s)
        assert mesh_edge_count(s) == len(mesh_edges(s))

    for bad in (0, 1, -4, True):
        with pytest.raises(ValueError):
            mesh_edge_count(bad)  # type: ignore[arg-type]


@pytest.mark.parametrize("side", [4, 8, 16])
def test_partition_tile_clusters_exact_disjoint_cover_and_constant_radix(side: int) -> None:
    clusters = partition_tile_clusters(side, tile_size=2)
    expected_e = mesh_edge_count(side)
    expected_k = (side // 2) ** 2
    assert len(clusters) == expected_k

    all_covered = [e for elist in clusters.values() for e in elist]
    assert len(all_covered) == expected_e
    assert set(all_covered) == set(mesh_edges(side))

    sizes = [len(elist) for elist in clusters.values()]
    assert min(sizes) == 4
    # Constant spatial tile radix: max |E_k| == 8 across ALL mesh sizes (4x4, 8x8, 16x16)!
    assert max(sizes) == 8


@pytest.mark.parametrize("side", [4, 8, 16])
@pytest.mark.parametrize("cap_mult", [1, 2])
@pytest.mark.parametrize("arch", sorted(H2_ARCHITECTURES))
def test_hard_bsm_server_conservation_and_exact_k_stages(
    side: int, cap_mult: int, arch: str
) -> None:
    e_count = mesh_edge_count(side)
    s_total = cap_mult * e_count
    alloc = allocate_equal_capacity_bsms(side, arch, s_total, beta_pool=0.50, tile_size=2)

    t0_sum = sum(alloc["tier0_per_edge"].values())
    t1_sum = sum(alloc["tier1_per_cluster"].values())
    g_sum = int(alloc["global_pool"])
    assert t0_sum == alloc["tier0_total"]
    assert t1_sum == alloc["tier1_total"]
    assert t0_sum + t1_sum + g_sum == s_total

    if arch == "pure_per_link":
        assert t0_sum == s_total and t1_sum == 0 and g_sum == 0
        assert alloc["max_stages"] == 0
        assert all(v == cap_mult for v in alloc["tier0_per_edge"].values())
    elif arch == "pure_global_pool":
        assert t0_sum == 0 and t1_sum == 0 and g_sum == s_total
        assert alloc["stages_per_pool"]["global"] == math.ceil(math.log2(max(e_count, s_total)))
        assert alloc["max_stages"] == math.ceil(math.log2(s_total))
    elif arch == "pure_regional_pool":
        assert t0_sum == 0 and t1_sum == s_total and g_sum == 0
        assert all(v >= 1 for v in alloc["tier1_per_cluster"].values())
        # DEF-W1-05 exact k_stages check: 3 for S=E (max |E_k|=8), 4 for S=2E (max 2|E_k|=16)
        expected_max_stages = 3 if cap_mult == 1 else 4
        assert alloc["max_stages"] == expected_max_stages
    elif arch == "tiered_hybrid":
        assert g_sum == 0
        assert all(v >= 1 for v in alloc["tier1_per_cluster"].values())
        assert t1_sum >= len(alloc["cluster_edges"])
        if cap_mult == 2:
            assert t0_sum == e_count and t1_sum == e_count
            assert all(v == 1 for v in alloc["tier0_per_edge"].values())
            # DEF-W1-05 exact k_stages check: 3 for tiered_hybrid at S=2E (max |E_k|=8)
            assert alloc["max_stages"] == 3
        else:
            # At S=E with beta=0.50, half the edges have tier0==0 and half have tier0==1
            assert sum(1 for v in alloc["tier0_per_edge"].values() if v == 0) == e_count // 2
            assert alloc["max_stages"] == 3


def test_allocate_rejects_insufficient_tier1_cluster_budget() -> None:
    # 4x4 has K=4 tile clusters; tier1_total < 4 must raise ValueError
    with pytest.raises(ValueError, match="tier1_total"):
        allocate_equal_capacity_bsms(4, "tiered_hybrid", 24, beta_pool=0.10, tile_size=2)
    with pytest.raises(ValueError, match="clusters"):
        allocate_equal_capacity_bsms(4, "pure_regional_pool", 3, tile_size=2)
    with pytest.raises(ValueError, match="edge_count"):
        allocate_equal_capacity_bsms(4, "pure_per_link", 12)


def test_switch_stages_and_dual_arm_attenuation_exact() -> None:
    assert switch_stages(1, 1) == 0
    assert switch_stages(2, 2) == 1
    assert switch_stages(8, 8) == 3
    assert switch_stages(8, 16) == 4
    assert switch_stages(24, 24) == 5
    assert switch_stages(24, 48) == 6
    assert switch_stages(112, 224) == 8

    assert switch_insertion_loss_db(0, 0.5, 0.5) == 0.0
    assert switch_insertion_loss_db(3, 0.5, 0.0) == pytest.approx(1.5, abs=1e-15)
    assert switch_insertion_loss_db(3, 0.5, 0.5) == pytest.approx(2.0, abs=1e-15)

    base = ModelConfig(mesh_side=4)
    p0 = base.generation_success
    for arm_loss in (0.0, 0.5, 1.5, 3.0, 4.0):
        expected = p0 * (10.0 ** (-2.0 * arm_loss / 10.0))
        actual = effective_generation_success(base, arm_loss)
        assert abs(actual - expected) <= 1e-15
        if arm_loss > 0.0:
            # Strictly quadratic (dual-arm), NOT single-arm 10**(-L/10)!
            single_arm = p0 * (10.0 ** (-arm_loss / 10.0))
            assert actual < single_arm


def test_zero_tier0_edge_guard_no_fifo_capacity_zero() -> None:
    """DEF-W1-05: tiered_hybrid at S=E must store None for tier0==0 edges and dispatch directly to tier1."""
    base = ModelConfig(mesh_side=4, policy="adaptive", placement="free", deadline_s=0.01)
    reqs = make_workload(4, 24, 10_000, seed=1001, deadline_s=0.01)
    cfg = H2Config(
        base=base,
        architecture="tiered_hybrid",
        capacity_multiplier=1,  # S_total = E = 24 -> 12 edges have tier0 == 0!
        beta_pool=0.50,
        stage_loss_db=0.5,
        reconfig_delay_s=10e-9,
    )
    net = TieredBSMNetwork(cfg, reqs, seed=1001, run_id="zero_t0_guard")
    none_edges = [e for e, res in net.tier0_resources.items() if res is None]
    live_edges = [e for e, res in net.tier0_resources.items() if res is not None]
    assert len(none_edges) == 12
    assert len(live_edges) == 12
    assert all(res.capacity >= 1 for res in net.tier0_resources.values() if res is not None)
    assert all(res.capacity >= 1 for res in net.tier1_resources.values())

    # Explicitly verify _select_bsm dispatches tier0==None edges directly to tier1
    for e in none_edges:
        res, tag, p_gen, reconfig_s, _ = net._select_bsm(e)
        assert tag == "tier1"
        assert res is net.tier1_resources[net.edge_to_cluster[e]]
        assert reconfig_s == pytest.approx(10e-9, abs=1e-15)
        assert p_gen < base.generation_success

    out = net.run()
    assert out["summary"]["evidence_class"] == "EC-3"
    assert out["summary"]["total_bsm_servers"] == 24
    assert out["summary"]["tier0_servers"] + out["summary"]["tier1_servers"] == 24
    assert out["summary"]["resource_leaks"] == 0
    assert out["summary"]["tier1_attempts"] > 0
    assert out["summary"]["tier0_attempts"] > 0


def test_explicit_switch_reconfiguration_delay_charged() -> None:
    base = ModelConfig(mesh_side=4, policy="midpoint", placement="free", deadline_s=0.01)
    reqs = make_workload(4, 16, 10_000, seed=1002, deadline_s=0.01)

    res_zero_sw = TieredBSMNetwork(
        H2Config(base=base, architecture="pure_regional_pool", capacity_multiplier=2, stage_loss_db=0.0, reconfig_delay_s=0.0),
        reqs, seed=1002, trace=True,
    ).run()
    res_20us_sw = TieredBSMNetwork(
        H2Config(base=base, architecture="pure_regional_pool", capacity_multiplier=2, stage_loss_db=0.0, reconfig_delay_s=20e-6),
        reqs, seed=1002, trace=True,
    ).run()

    assert res_zero_sw["summary"]["switch_reconfig_wait_s"] == 0.0
    assert res_20us_sw["summary"]["switch_reconfig_wait_s"] > 0.0
    assert res_20us_sw["summary"]["tier1_hops"] > 0
    assert res_20us_sw["summary"]["switch_reconfig_wait_s"] == pytest.approx(
        res_20us_sw["summary"]["tier1_hops"] * 20e-6, rel=0.05
    )
    sw_events = [ev for ev in res_20us_sw["events"] if ev["action"] == "switch_reconfigure"]
    assert len(sw_events) == res_20us_sw["summary"]["tier1_hops"]

    # pure_per_link must ALWAYS incur 0 switch reconfiguration wait even if reconfig_delay_s > 0
    res_per_link = TieredBSMNetwork(
        H2Config(base=base, architecture="pure_per_link", capacity_multiplier=2, stage_loss_db=1.0, reconfig_delay_s=20e-6),
        reqs, seed=1002,
    ).run()
    assert res_per_link["summary"]["switch_reconfig_wait_s"] == 0.0
    assert res_per_link["summary"]["tier1_attempts"] == 0
    assert res_per_link["summary"]["effective_p_gen_tier0"] == pytest.approx(base.generation_success, abs=1e-15)


def test_c11_sanity_zero_loss_zero_delay_global_pool_beats_per_link() -> None:
    """C11 sanity check: at S_total = E = 24, 0.0 dB loss, 0 ns delay, pure_global_pool beats pure_per_link."""
    base = ModelConfig(
        mesh_side=4,
        policy="midpoint",
        placement="free",
        excitation_rate_hz=20_000,
        raw_bell_fidelity=0.99,
        memory_t2_s=0.01,
        deadline_s=0.01,
        minimum_process_fidelity=0.90,
    )
    per_link_lat, pool_lat = [], []
    per_link_qual, pool_qual = 0, 0
    for seed in (1001, 1002, 1003, 1004):
        reqs = make_workload(4, 48, 10_000, seed=seed, deadline_s=0.01)
        r_pl = TieredBSMNetwork(
            H2Config(base=base, architecture="pure_per_link", capacity_multiplier=1, stage_loss_db=0.0, reconfig_delay_s=0.0),
            reqs, seed=seed,
        ).run()
        r_gp = TieredBSMNetwork(
            H2Config(base=base, architecture="pure_global_pool", capacity_multiplier=1, stage_loss_db=0.0, reconfig_delay_s=0.0),
            reqs, seed=seed,
        ).run()
        assert r_pl["summary"]["total_bsm_servers"] == 24
        assert r_gp["summary"]["total_bsm_servers"] == 24
        assert r_pl["summary"]["resource_leaks"] == 0
        assert r_gp["summary"]["resource_leaks"] == 0
        assert r_gp["summary"]["effective_p_gen_tier1"] == pytest.approx(base.generation_success, abs=1e-15)
        per_link_lat.append(r_pl["summary"]["mean_completed_latency_s"])
        pool_lat.append(r_gp["summary"]["mean_completed_latency_s"])
        per_link_qual += r_pl["summary"]["quality_qualified"]
        pool_qual += r_gp["summary"]["quality_qualified"]

    assert sum(pool_lat) / len(pool_lat) < sum(per_link_lat) / len(per_link_lat)
    assert pool_qual > per_link_qual


def test_skewed_workloads_uniform_parity_and_hotspot_concentration() -> None:
    w_h0 = make_workload(4, 48, 10_000, seed=2001, deadline_s=0.01)
    w_v2 = make_skewed_workload(4, 48, 10_000, seed=2001, deadline_s=0.01, skew_mode="uniform")
    assert workload_hash(w_v2) == workload_hash(w_h0)

    for mode in sorted(H2_SKEW_MODES):
        w = make_skewed_workload(4, 60, 10_000, seed=2002, deadline_s=0.01, skew_mode=mode)
        assert len(w) == 60
        assert all(r.source != r.destination for r in w)
        assert all(r.deadline_s > r.arrival_s for r in w)

    w_hot = make_skewed_workload(4, 200, 10_000, seed=2003, deadline_s=0.01, skew_mode="hotspot_4core", hotspot_fraction=0.60)
    center_tile = {(1, 1), (1, 2), (2, 1), (2, 2)}
    touching_center = sum(1 for r in w_hot if (r.source in center_tile or r.destination in center_tile))
    assert touching_center / len(w_hot) > 0.65


@pytest.mark.parametrize("arch", sorted(H2_ARCHITECTURES))
def test_all_four_h2_architectures_run_cleanly_with_zero_leaks(arch: str) -> None:
    base = ModelConfig(mesh_side=4, policy="adaptive", placement="free", deadline_s=0.01)
    reqs = make_skewed_workload(4, 20, 10_000, seed=1005, deadline_s=0.01, skew_mode="hotspot_4core")
    res = TieredBSMNetwork(
        H2Config(base=base, architecture=arch, capacity_multiplier=2, stage_loss_db=0.5, reconfig_delay_s=10e-9),
        reqs, seed=1005,
    ).run()
    s = res["summary"]
    assert s["evidence_class"] == "EC-3"
    assert s["total_bsm_servers"] == 48
    assert s["tier0_servers"] + s["tier1_servers"] + s["global_pool_servers"] == 48
    assert s["offered"] == 20
    assert sum(s["terminal_partition"].values()) == 20
    assert s["resource_leaks"] == 0
