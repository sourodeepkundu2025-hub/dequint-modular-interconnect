"""Comprehensive tests for H4 multi-channel WiNoC crossover & EC-6 physical feasibility envelope."""

from __future__ import annotations

import math

import pytest

from dequint.config import ModelConfig
from dequint.kernel import Kernel
from dequint.network import Network as H0Network
from dequint.routing import nodes
from dequint.workload import RandomStreams, make_workload
from dequint_v2.h4_physical_envelope import (
    AL_COOPER_PAIR_GAP_GHZ,
    ELEMENTARY_CHARGE_C,
    PLANCK_H_J_S,
    STAGE_COOLING_CAPACITY_W,
    UM2_PER_MM2,
    H4EnvelopeParams,
    compute_cryo_thermal_budget,
    compute_rf_emi_margin,
    compute_siph_bsm_area_mm2,
    mesh_edge_count,
    preset_envelope_params,
    run_physical_envelope_sweep,
)
from dequint_v2.h4_winoc_crossover import (
    H4CrossoverNetwork,
    H4FabricConfig,
    HybridClassicalFabric,
    analytical_classical_hop_latency_s,
    detect_crossover_regime,
)
from dequint_v2.stats import PairedContrastResult


@pytest.mark.parametrize("mesh_side", [4, 8, 16])
@pytest.mark.parametrize("channels", [1, 4, 8, 16])
def test_fdma_per_channel_member_ring_sizing_def_w1_02(mesh_side: int, channels: int) -> None:
    """DEF-W1-02: each FDMA channel ring is strictly sized to M_ch = len(members[ch]) <= ceil(N/C)."""
    n_nodes = mesh_side * mesh_side
    base = ModelConfig(mesh_side=mesh_side)
    cfg = H4FabricConfig(base=base, fabric_mode="winoc_fdma", radio_channels=channels)
    kernel = Kernel(1e-3, 100_000)
    fabric = HybridClassicalFabric(kernel, cfg, RandomStreams(1001), lambda *a, **k: None)

    assert len(fabric.channel_members) == channels
    assert sum(fabric.channel_ring_sizes) == n_nodes
    assert max(fabric.channel_ring_sizes) == math.ceil(n_nodes / channels)
    assert min(fabric.channel_ring_sizes) == n_nodes // channels

    # Verify every node maps deterministically to (idx % C, idx // C) within its channel ring
    seen_pairs: set[tuple[int, int]] = set()
    for coord in nodes(mesh_side):
        idx = coord[0] * mesh_side + coord[1]
        ch, local_idx = fabric._node_channel_and_local_idx(coord)
        assert ch == idx % channels
        assert local_idx == idx // channels
        assert 0 <= local_idx < fabric.channel_ring_sizes[ch]
        seen_pairs.add((ch, local_idx))
    assert len(seen_pairs) == n_nodes

    # C == 1 parity check: local_idx == node_idx and ring_size == N
    if channels == 1:
        assert fabric.channel_ring_sizes == [n_nodes]


def test_c05_1hop_parity_reproduces_h0_and_radio_slower_than_wire() -> None:
    """C05 regression check: on 4x4 h0_1hop_parity, winoc_1ch_all matches H0 radio and is slower than wired_xy."""
    reqs = make_workload(4, 24, 10_000, seed=1001, deadline_s=0.005)
    base_wired = ModelConfig(
        mesh_side=4,
        policy="midpoint",
        placement="free",
        classical="wired",
        excitation_rate_hz=200_000,
        deadline_s=0.005,
    )
    base_radio = ModelConfig(
        mesh_side=4,
        policy="midpoint",
        placement="free",
        classical="radio",
        excitation_rate_hz=200_000,
        deadline_s=0.005,
    )

    h0_w = H0Network(base_wired, reqs, seed=1001, run_id="h0_w").run()
    h0_r = H0Network(base_radio, reqs, seed=1001, run_id="h0_r").run()

    v2_w = H4CrossoverNetwork(
        H4FabricConfig(base=base_wired, fabric_mode="wired_xy", control_scope="h0_1hop_parity", radio_channels=1),
        reqs, seed=1001, run_id="v2_w",
    ).run()
    v2_r = H4CrossoverNetwork(
        H4FabricConfig(base=base_radio, fabric_mode="winoc_1ch_all", control_scope="h0_1hop_parity", radio_channels=1),
        reqs, seed=1001, run_id="v2_r",
    ).run()

    # Exact H0 parity on both wired and 1-channel radio
    assert v2_w["summary"]["completed"] == h0_w["summary"]["completed"]
    assert v2_w["summary"]["classical_packets"] == h0_w["summary"]["classical_packets"]
    assert v2_w["summary"]["mean_completed_latency_s"] == pytest.approx(
        h0_w["summary"]["mean_completed_latency_s"], abs=1e-12
    )
    assert v2_r["summary"]["completed"] == h0_r["summary"]["completed"]
    assert v2_r["summary"]["classical_packets"] == h0_r["summary"]["classical_packets"]
    assert v2_r["summary"]["mean_completed_latency_s"] == pytest.approx(
        h0_r["summary"]["mean_completed_latency_s"], abs=1e-12
    )

    # C05 sign check: 1-channel token radio is strictly slower than wired XY on 1-hop heralds
    delta_us = (v2_r["summary"]["mean_completed_latency_s"] - v2_w["summary"]["mean_completed_latency_s"]) * 1e6
    assert delta_us > 0.25, f"Expected C05 radio overhead > 0.25 us, got {delta_us:.4f} us"
    assert v2_w["summary"]["wired_packets"] > 0 and v2_w["summary"]["radio_packets"] == 0
    assert v2_r["summary"]["radio_packets"] > 0 and v2_r["summary"]["wired_packets"] == 0
    assert v2_w["summary"]["resource_leaks"] == 0 and v2_r["summary"]["resource_leaks"] == 0


def test_plane_separation_routes_heralds_on_wire_and_multihop_quantum_on_radio() -> None:
    """DEF-W1-02: hybrid_plane_sep keeps d=1 heralds wired and sends d>=d* quantum messages on FDMA radio."""
    base = ModelConfig(mesh_side=8, policy="midpoint", placement="free", excitation_rate_hz=2_000_000, deadline_s=0.002)
    cfg = H4FabricConfig(
        base=base,
        fabric_mode="hybrid_plane_sep",
        control_scope="multihop_end_to_end",
        radio_channels=8,
        hybrid_hop_threshold=2,
        herald_always_wired=True,
    )
    kernel = Kernel(1e-3, 100_000)
    fabric = HybridClassicalFabric(kernel, cfg, RandomStreams(1001), lambda *a, **k: None)

    assert fabric._route_uses_radio((0, 0), (0, 1), "herald:a:0") is False
    assert fabric._route_uses_radio((0, 0), (0, 1), "pauli_ff:a:0") is False  # d=1 < d*=2
    assert fabric._route_uses_radio((0, 0), (1, 1), "pauli_ff:a:0") is True   # d=2 >= d*=2
    assert fabric._route_uses_radio((0, 0), (5, 5), "rendezvous_coord:peer") is True
    assert fabric._route_uses_radio((0, 0), (5, 5), "herald:forced") is False  # herald_always_wired=True

    reqs = make_workload(8, 24, 100_000, seed=1001, deadline_s=0.002)
    res = H4CrossoverNetwork(cfg, reqs, seed=1001, run_id="plane_sep").run()
    s = res["summary"]
    assert s["evidence_class"] == "EC-3"
    assert s["control_scope"] == "multihop_end_to_end"
    assert s["quantum_wired_packets"] > 0
    assert s["quantum_radio_packets"] > 0
    assert s["max_ring_size"] == 8  # 64 / 8 == 8
    assert s["resource_leaks"] == 0


def test_multihop_crossover_monotonicity_with_channels_and_hop_distance() -> None:
    # Monotonicity with channel count C on 16x16 (N=256)
    fdma_lats = [
        analytical_classical_hop_latency_s(mesh_side=16, hop_distance=8, bits=128, radio_channels=c)["winoc_fdma_s"]
        for c in (1, 4, 8, 16)
    ]
    assert all(fdma_lats[i] > fdma_lats[i + 1] for i in range(len(fdma_lats) - 1))

    # Monotonicity with hop distance d at fixed C=8 on 16x16: wired grows linearly, delta flips from >0 to <0
    deltas = []
    wired_lats = []
    for d in (1, 2, 4, 8, 16):
        row = analytical_classical_hop_latency_s(mesh_side=16, hop_distance=d, bits=128, radio_channels=8)
        wired_lats.append(row["wired_xy_s"])
        deltas.append(row["fdma_minus_wired_s"])
    assert all(wired_lats[i] < wired_lats[i + 1] for i in range(len(wired_lats) - 1))
    assert all(deltas[i] > deltas[i + 1] for i in range(len(deltas) - 1))
    assert deltas[0] > 0.0   # At d=1, wired wins
    assert deltas[-1] < 0.0  # At d=16, FDMA WiNoC wins

    # Discrete-event comparison on 8x8: C=8 plane-separated FDMA beats C=1 global token radio on msg latency
    base = ModelConfig(mesh_side=8, policy="midpoint", placement="free", excitation_rate_hz=2_000_000, deadline_s=0.002)
    reqs = make_workload(8, 24, 100_000, seed=1002, deadline_s=0.002)
    r_c1 = H4CrossoverNetwork(
        H4FabricConfig(base=base, fabric_mode="winoc_1ch_all", control_scope="multihop_end_to_end", radio_channels=1),
        reqs, seed=1002,
    ).run()
    r_c8 = H4CrossoverNetwork(
        H4FabricConfig(base=base, fabric_mode="hybrid_plane_sep", control_scope="multihop_end_to_end", radio_channels=8),
        reqs, seed=1002,
    ).run()
    assert r_c8["summary"]["mean_quantum_classical_msg_latency_s"] < r_c1["summary"]["mean_quantum_classical_msg_latency_s"]
    assert r_c1["summary"]["resource_leaks"] == 0 and r_c8["summary"]["resource_leaks"] == 0


def test_detect_crossover_regime_classification_and_sign_reversal() -> None:
    def _mk(cid: str, delta: float, lo: float, hi: float, holm_p: float) -> PairedContrastResult:
        return PairedContrastResult(
            contrast_id=cid, family="H4", metric="latency", arm_a="winoc", arm_b="wired",
            evidence_class="EC-3", n_clusters=20, n_common_requests=400,
            mean_a=1.0, mean_b=1.0 - delta, delta_mean=delta, delta_ci95_lo=lo, delta_ci95_hi=hi,
            rom=delta, rom_ci95_lo=lo, rom_ci95_hi=hi,
            wilcoxon_stat=1.0, wilcoxon_p=holm_p, holm_p_adj=holm_p,
            wins_a=20, ties=0, losses_a=0, n_resamples=20_000, bootstrap_seed=20261202,
        )

    out = detect_crossover_regime([
        _mk("4x4_1ch", +0.75e-6, +0.50e-6, +1.00e-6, 0.001),
        _mk("8x8_mid", -0.05e-6, -0.20e-6, +0.10e-6, 0.400),
        _mk("16x16_fdma8", -5.0e-6, -7.0e-6, -3.0e-6, 0.002),
    ])
    regimes = {c["contrast_id"]: c["regime"] for c in out["cells"]}
    assert regimes == {
        "4x4_1ch": "wired_dominant",
        "8x8_mid": "inconclusive",
        "16x16_fdma8": "winoc_dominant",
    }
    assert out["formal_sign_reversal"] is True
    assert out["holm_confirmed_sign_reversal"] is True


def test_event_count_safety_bound_16x16_with_background_qec_syndrome() -> None:
    """DEF-W1-03: stop_background_when_quantum_done=True keeps 16x16 runs strictly < 300,000 events."""
    base = ModelConfig(mesh_side=16, policy="midpoint", placement="free", excitation_rate_hz=2_000_000, deadline_s=0.002)
    reqs = make_workload(16, 32, 100_000, seed=2001, deadline_s=0.002)

    for mode in ("wired_xy", "hybrid_plane_sep"):
        cfg = H4FabricConfig(
            base=base,
            fabric_mode=mode,
            control_scope="multihop_end_to_end",
            radio_channels=8,
            hybrid_hop_threshold=2,
            background_syndrome_rate_hz=20_000.0,
            background_packet_bits=256,
            decoder_placement="central",
            stop_background_when_quantum_done=True,
        )
        res = H4CrossoverNetwork(cfg, reqs, seed=2001, run_id=f"16x16_{mode}").run()
        s = res["summary"]
        assert s["native_events"] < 300_000, f"Event budget blown on 16x16 {mode}: {s['native_events']}"
        assert s["background_packets"] > 0
        assert s["completed"] > 0
        assert s["resource_leaks"] == 0


def test_physical_envelope_si_units_um2_to_mm2_and_exact_edge_formula() -> None:
    """EC-6: catch 1000x area unit conversion bug (14.4 vs 0.0144 mm^2) and 2*sqrt(N)*(N-sqrt(N))=96 bug."""
    assert UM2_PER_MM2 == 1_000_000.0
    assert mesh_edge_count(4) == 24 and mesh_edge_count(4) != 96
    assert mesh_edge_count(8) == 112
    assert mesh_edge_count(16) == 480
    assert mesh_edge_count(32) == 1984

    params = H4EnvelopeParams()  # nominal: mmi=500 um^2, snspd=600 um^2, mzi=10_000 um^2, mult=3.0
    a4 = compute_siph_bsm_area_mm2(4, "pure_per_link", params, capacity_multiplier=1)
    assert a4["evidence_class"] == "EC-6"
    assert a4["num_edges"] == 24
    assert a4["total_bsm_servers"] == 24
    assert a4["um2_per_mm2"] == 1_000_000.0
    # 24 * 600 um^2 == 14,400 um^2 == 0.0144 mm^2 (NEVER 14.4 mm^2!)
    assert a4["single_detector_per_edge_mm2"] == pytest.approx(0.0144, abs=1e-15)
    assert a4["single_detector_per_edge_mm2"] < 0.1
    # 24 BSMs * (500 + 2*600) um^2 = 24 * 1700 = 40,800 um^2 = 0.0408 mm^2 active
    assert a4["bsm_active_mm2"] == pytest.approx(0.0408, abs=1e-15)
    assert a4["switch_active_mm2"] == 0.0
    assert a4["total_routed_mm2"] == pytest.approx(0.0408 * 3.0, abs=1e-15)

    # Constant radix on tiered_hybrid vs growing global Benes switch plane at 32x32
    t32 = compute_siph_bsm_area_mm2(32, "tiered_hybrid", params, capacity_multiplier=2)
    g32 = compute_siph_bsm_area_mm2(32, "pure_global_pool", params, capacity_multiplier=2)
    assert t32["switch_stages_max"] == 3
    assert g32["switch_stages_max"] == 12
    assert t32["total_routed_mm2"] < g32["total_routed_mm2"]


def test_al_superconducting_gap_and_rf_emi_subgap_vs_supergap() -> None:
    exact_gap_ghz = (2.0 * 180e-6 * ELEMENTARY_CHARGE_C / PLANCK_H_J_S) / 1e9
    assert abs(AL_COOPER_PAIR_GAP_GHZ - exact_gap_ghz) < 0.01
    assert 87.0 < AL_COOPER_PAIR_GAP_GHZ < 87.1

    p60 = preset_envelope_params("nominal", carrier_freq_ghz=60.0)
    p140 = preset_envelope_params("nominal", carrier_freq_ghz=140.0)
    r60 = compute_rf_emi_margin(p60, separation_mm=10.0)
    r140 = compute_rf_emi_margin(p140, separation_mm=10.0)

    assert r60["sub_gap"] is True
    assert r60["gap_margin_ghz"] > 20.0
    assert r60["spectral_ratio_to_transmon"] == pytest.approx(12.0, abs=1e-12)
    assert r60["shielding_compliant"] is True  # nominal 75 dB >= 60 dB sub-gap threshold

    assert r140["sub_gap"] is False
    assert r140["gap_margin_ghz"] < 0.0
    assert r140["shielding_compliant"] is False  # nominal 75 dB < 85 dB super-gap threshold!

    # Super-gap becomes compliant only with >= 85 dB light-tight cryo shielding
    p140_shielded = preset_envelope_params("nominal", carrier_freq_ghz=140.0, stage_shielding_db=90.0)
    r140_sh = compute_rf_emi_margin(p140_shielded, separation_mm=10.0)
    assert r140_sh["sub_gap"] is False
    assert r140_sh["shielding_compliant"] is True


def test_cryo_thermal_budget_20mk_vs_4k_realism_and_sweep() -> None:
    assert STAGE_COOLING_CAPACITY_W["20mK"] == (10e-6, 15e-6, 20e-6)
    assert STAGE_COOLING_CAPACITY_W["4K"] == (1.0, 1.5, 2.0)

    nom = preset_envelope_params("nominal")
    # Feasible baseline: RF transceivers at 4 K, piezo/EO switches at 20 mK
    ok_4k = compute_cryo_thermal_budget(
        4, radio_channels=8, aggregate_bitrate_bps=8e9, params=nom, rf_stage="4K", switch_tech="piezo_eo"
    )
    assert ok_4k["feasible"] is True
    assert ok_4k["violated_stages"] == []
    assert ok_4k["n_max_cores"] >= 16

    # Visibly rejected: active RF placed at 20 mK blows the 15 uW budget by >> 50x!
    bad_rf_20mk = compute_cryo_thermal_budget(
        4, radio_channels=8, aggregate_bitrate_bps=8e9, params=nom, rf_stage="20mK", switch_tech="piezo_eo"
    )
    assert bad_rf_20mk["feasible"] is False
    assert "20mK" in bad_rf_20mk["violated_stages"]
    assert bad_rf_20mk["stage_utilization"]["20mK"] > 50.0

    # Visibly rejected: thermo-optic heaters at 20 mK blow the 15 uW budget by >> 50x!
    bad_to_20mk = compute_cryo_thermal_budget(
        4, radio_channels=8, aggregate_bitrate_bps=8e9, params=nom, rf_stage="4K", switch_tech="thermo_optic"
    )
    assert bad_to_20mk["feasible"] is False
    assert "20mK" in bad_to_20mk["violated_stages"]
    assert bad_to_20mk["stage_utilization"]["20mK"] > 50.0

    # Full deterministic sweep sanity
    sweep = run_physical_envelope_sweep()
    assert sweep["evidence_class"] == "EC-6"
    assert "TRL <= 4" in sweep["trl_bound"]
    assert len(sweep["area_sweep"]) == 3 * 4 * 2 * 4
    assert len(sweep["thermal_sweep"]) == 3 * 4 * 4
    assert len(sweep["rf_emi_sweep"]) == 3 * 2
    # Every 20mK_rf_rejected and 20mK_thermo_optic_rejected row must be infeasible
    for rec in sweep["thermal_sweep"]:
        if rec["config_label"] in {"20mK_rf_rejected", "20mK_thermo_optic_rejected"}:
            assert rec["feasible"] is False
