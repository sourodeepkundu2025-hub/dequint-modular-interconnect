"""Comprehensive cryo-RF link budget (Callen-Welton/Friis) and non-ideal FDMA tests for R-NPJ-4."""

from __future__ import annotations

import math

import pytest

from dequint.config import ModelConfig
from dequint.workload import make_workload
from dequint_v2.h4_winoc_crossover import H4CrossoverNetwork, H4FabricConfig
from dequint_v2.stats import verify_all_offered_denominators
from dequint_v3.r4_cryo_rf_nonideal import (
    BOLTZMANN_K_J_K,
    PLANCK_H_J_S,
    R4_ANTENNA_EFFICIENCIES,
    R4_DISTANCES_CM,
    R4_GUARD_BAND_GRID,
    R4_RF_PKT_ERROR_GRID,
    SPEED_OF_LIGHT_M_S,
    CryoRFLinkParams,
    NonIdealFDMAFabricConfig,
    NonIdealFDMANetwork,
    callen_welton_noise_temp_k,
    compute_cryo_rf_link_budget,
    run_cryo_rf_link_budget_sweep,
)


def test_r4_constants_and_param_validation() -> None:
    assert BOLTZMANN_K_J_K == pytest.approx(1.380649e-23, rel=1e-12)
    assert PLANCK_H_J_S == pytest.approx(6.62607015e-34, rel=1e-12)
    assert SPEED_OF_LIGHT_M_S == pytest.approx(299_792_458.0, rel=1e-12)
    assert R4_ANTENNA_EFFICIENCIES == (0.15, 0.30, 0.50, 0.77)
    assert R4_DISTANCES_CM == (1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0)
    assert R4_RF_PKT_ERROR_GRID == (0.0, 1e-3, 1e-2, 5e-2)
    assert R4_GUARD_BAND_GRID == (1.0, 0.85, 0.70)

    CryoRFLinkParams().validate()
    for bad in (
        dict(carrier_freq_ghz=0.0),
        dict(antenna_efficiency=0.0),
        dict(antenna_efficiency=1.2),
        dict(distance_cm=-1.0),
        dict(ambient_temp_k=0.0),
        dict(channel_bandwidth_ghz=0.0),
        dict(modulation="64qam"),
    ):
        with pytest.raises(ValueError):
            CryoRFLinkParams(**bad).validate()

    base = ModelConfig(mesh_side=4)
    h4 = H4FabricConfig(base=base, fabric_mode="hybrid_plane_sep", radio_channels=4)
    NonIdealFDMAFabricConfig(h4_config=h4).validate()
    for bad in (
        dict(rf_packet_error_rate=-0.01),
        dict(rf_packet_error_rate=1.0),
        dict(fdma_guard_band_factor=0.0),
        dict(fdma_guard_band_factor=1.2),
        dict(rf_arq_timeout_s=-1e-9),
    ):
        with pytest.raises(ValueError):
            NonIdealFDMAFabricConfig(h4_config=h4, **bad).validate()


def test_callen_welton_quantum_thermal_noise_exact_and_limits() -> None:
    # Exact value at 60 GHz, 4 K: (hf/kB) * (1/(exp(hf/kBT)-1) + 0.5) = 4.17096 K
    t_cw_60_4 = callen_welton_noise_temp_k(60e9, 4.0)
    hf_kb = (PLANCK_H_J_S * 60e9) / BOLTZMANN_K_J_K
    expected = hf_kb * (1.0 / math.expm1(hf_kb / 4.0) + 0.5)
    assert abs(t_cw_60_4 - expected) <= 1e-12
    assert abs(t_cw_60_4 - 4.171) <= 0.002
    assert t_cw_60_4 > 4.0

    # Classical limit at low frequency / room temperature (1 GHz, 300 K)
    t_cw_classical = callen_welton_noise_temp_k(1e9, 300.0)
    assert abs(t_cw_classical - 300.0) < 0.05

    # Deep cryogenic zero-point floor (60 GHz, 20 mK -> ~0.5 * hf/kB = 1.4398 K)
    t_cw_zpf = callen_welton_noise_temp_k(60e9, 0.02)
    assert abs(t_cw_zpf - 0.5 * hf_kb) < 1e-6
    assert t_cw_zpf > 1.4


def test_friis_path_loss_si_units_and_ieee_cryo_system_noise_temperature() -> None:
    params = CryoRFLinkParams(
        carrier_freq_ghz=60.0,
        tx_power_dbm=-10.0,
        antenna_efficiency=0.30,
        antenna_directivity_linear=1.64,
        antenna_s11_db=-21.0,
        distance_cm=5.0,
        cavity_fade_margin_db=6.0,
        ambient_temp_k=4.0,
        lna_noise_temp_k=30.0,
        channel_bandwidth_ghz=6.0,
    )
    out = compute_cryo_rf_link_budget(params)

    assert out["evidence_class"] == "EC-6"
    assert "TRL <= 4" in str(out["trl_bound"])
    assert out["sub_al_gap"] is True

    # Super-gap carrier (> 87.05 GHz Al gap) must set sub_al_gap == False
    super_gap = compute_cryo_rf_link_budget(CryoRFLinkParams(carrier_freq_ghz=95.0))
    assert super_gap["sub_al_gap"] is False

    # Exact SI wavelength & Friis FSPL (r = 0.05 m, NOT 5.0!)
    lam_m = SPEED_OF_LIGHT_M_S / 60e9
    assert out["wavelength_mm"] == pytest.approx(lam_m * 1e3, rel=1e-9)
    exp_fspl_db = 20.0 * math.log10((4.0 * math.pi * 0.05) / lam_m)
    assert out["fspl_db"] == pytest.approx(exp_fspl_db, abs=1e-9)

    # Realized antenna gain and received power
    s11_lin_sq = 10.0 ** (-21.0 / 10.0)
    exp_g_dbi = 10.0 * math.log10(1.64 * 0.30 * (1.0 - s11_lin_sq))
    assert out["realized_antenna_gain_dbi"] == pytest.approx(exp_g_dbi, abs=1e-9)
    exp_prx_dbm = -10.0 + 2.0 * exp_g_dbi - exp_fspl_db - 6.0
    assert out["rx_power_dbm"] == pytest.approx(exp_prx_dbm, abs=1e-9)

    # IEEE cryogenic system noise temperature: T_sys = T_CW + T_LNA (~34.171 K)
    # MUST strictly reject the naive 4 K * 10^(NF_290K / 10) (~4.42 K) fallacy!
    t_cw = callen_welton_noise_temp_k(60e9, 4.0)
    exp_nf_290 = 10.0 * math.log10(1.0 + 30.0 / 290.0)
    assert out["callen_welton_temp_k"] == pytest.approx(t_cw, abs=1e-9)
    assert out["lna_ieee_nf_290k_db"] == pytest.approx(exp_nf_290, abs=1e-6)
    assert out["system_noise_temp_k"] == pytest.approx(t_cw + 30.0, abs=1e-9)
    naive_wrong_t_sys = 4.0 * (10.0 ** (exp_nf_290 / 10.0))
    assert abs(out["system_noise_temp_k"] - naive_wrong_t_sys) > 25.0

    exp_nth_dbm = 10.0 * math.log10((BOLTZMANN_K_J_K * (t_cw + 30.0) * 6e9) / 1e-3)
    assert out["thermal_noise_dbm"] == pytest.approx(exp_nth_dbm, abs=1e-9)
    assert out["thermal_snr_db"] == pytest.approx(exp_prx_dbm - exp_nth_dbm, abs=1e-9)
    assert out["effective_sinr_db"] < out["thermal_snr_db"]
    assert 0.0 <= out["uncoded_ber"] <= 0.5
    assert 0.0 <= out["packet_error_rate"] <= 1.0


def test_link_budget_snr_monotonicity_and_feasible_vs_failing_corners() -> None:
    # 1. Monotonicity vs antenna efficiency eta_ant
    sinr_eta = [
        compute_cryo_rf_link_budget(CryoRFLinkParams(antenna_efficiency=eta, distance_cm=8.0))["effective_sinr_db"]
        for eta in R4_ANTENNA_EFFICIENCIES
    ]
    assert all(sinr_eta[i] < sinr_eta[i + 1] for i in range(len(sinr_eta) - 1))

    # 2. Monotonicity vs distance r
    sinr_dist = [
        compute_cryo_rf_link_budget(CryoRFLinkParams(antenna_efficiency=0.30, distance_cm=r))["effective_sinr_db"]
        for r in R4_DISTANCES_CM
    ]
    assert all(sinr_dist[i] > sinr_dist[i + 1] for i in range(len(sinr_dist) - 1))

    # 3. Monotonicity vs channel bandwidth B (narrower B -> higher SNR)
    sinr_1p5 = compute_cryo_rf_link_budget(CryoRFLinkParams(channel_bandwidth_ghz=1.5))["effective_sinr_db"]
    sinr_6p0 = compute_cryo_rf_link_budget(CryoRFLinkParams(channel_bandwidth_ghz=6.0))["effective_sinr_db"]
    assert sinr_1p5 > sinr_6p0

    # 4. Monotonicity vs ACLR (higher ACLR -> less adjacent leakage -> higher SINR)
    sinr_aclr = [
        compute_cryo_rf_link_budget(CryoRFLinkParams(aclr_db=aclr))["effective_sinr_db"]
        for aclr in (20.0, 25.0, 30.0, 35.0)
    ]
    assert all(sinr_aclr[i] < sinr_aclr[i + 1] for i in range(len(sinr_aclr) - 1))

    # 5. Monotonicity vs LO phase noise (higher phase jitter -> lower SINR)
    sinr_lo = [
        compute_cryo_rf_link_budget(CryoRFLinkParams(lo_phase_jitter_deg=deg))["effective_sinr_db"]
        for deg in (1.5, 3.0, 5.0)
    ]
    assert all(sinr_lo[i] > sinr_lo[i + 1] for i in range(len(sinr_lo) - 1))

    # 6. Monotonicity vs cavity fade margin & LNA noise temp
    sinr_fade = [
        compute_cryo_rf_link_budget(CryoRFLinkParams(cavity_fade_margin_db=fm))["effective_sinr_db"]
        for fm in (0.0, 6.0, 12.0)
    ]
    assert all(sinr_fade[i] > sinr_fade[i + 1] for i in range(len(sinr_fade) - 1))

    sinr_lna = [
        compute_cryo_rf_link_budget(CryoRFLinkParams(lna_noise_temp_k=tlna))["effective_sinr_db"]
        for tlna in (15.0, 30.0, 80.0)
    ]
    assert all(sinr_lna[i] > sinr_lna[i + 1] for i in range(len(sinr_lna) - 1))

    # 7. Exact physical failure vs closure boundaries (Contract Section 9)
    failing = compute_cryo_rf_link_budget(
        CryoRFLinkParams(antenna_efficiency=0.15, distance_cm=10.0, channel_bandwidth_ghz=6.0, cavity_fade_margin_db=6.0)
    )
    assert failing["packet_error_rate"] > 0.1
    assert failing["link_closes_per_1e3"] is False

    for eta in (0.30, 0.50, 0.77):
        passing = compute_cryo_rf_link_budget(
            CryoRFLinkParams(
                antenna_efficiency=eta, distance_cm=10.0, channel_bandwidth_ghz=6.0, cavity_fade_margin_db=6.0
            )
        )
        assert passing["packet_error_rate"] < 1e-3
        assert passing["link_closes_per_1e3"] is True

    # Full deterministic sweep check
    sweep = run_cryo_rf_link_budget_sweep()
    assert isinstance(sweep, dict) and len(sweep) > 0
    if "evidence_class" in sweep:
        assert sweep["evidence_class"] == "EC-6"


def test_nonideal_fdma_ideal_parity_with_frozen_h4_crossover_network() -> None:
    base = ModelConfig(
        mesh_side=8,
        policy="midpoint",
        placement="free",
        excitation_rate_hz=2_000_000,
        deadline_s=0.002,
    )
    reqs = make_workload(8, 24, 100_000, seed=2001, deadline_s=0.002)

    for mode in ("wired_xy", "hybrid_plane_sep"):
        h4_cfg = H4FabricConfig(
            base=base,
            fabric_mode=mode,
            control_scope="multihop_end_to_end",
            radio_channels=8,
            hybrid_hop_threshold=3,
            background_syndrome_rate_hz=20_000.0,
            background_packet_bits=256,
            decoder_placement="central",
            stop_background_when_quantum_done=True,
        )
        ref = H4CrossoverNetwork(h4_cfg, reqs, seed=2001, run_id=f"ref_{mode}").run()
        v3 = NonIdealFDMANetwork(
            NonIdealFDMAFabricConfig(
                h4_config=h4_cfg,
                rf_packet_error_rate=0.0,
                fdma_guard_band_factor=1.0,
                rf_arq_timeout_s=100e-9,
            ),
            reqs,
            seed=2001,
            run_id=f"v3_{mode}",
        ).run()

        s_ref, s_v3 = ref["summary"], v3["summary"]
        assert s_v3["evidence_class"] == "EC-3"
        assert s_v3["resource_leaks"] == 0
        verify_all_offered_denominators(v3["requests"], expected_offered=len(reqs))
        assert s_v3["completed"] == s_ref["completed"]
        assert s_v3["mean_completed_latency_s"] == pytest.approx(s_ref["mean_completed_latency_s"], abs=1e-12)
        assert s_v3["mean_classical_msg_latency_s"] == pytest.approx(
            s_ref["mean_classical_msg_latency_s"], abs=1e-12
        )


def test_nonideal_fdma_wired_isolation_and_latency_monotonicity() -> None:
    base = ModelConfig(
        mesh_side=8,
        policy="midpoint",
        placement="free",
        excitation_rate_hz=2_000_000,
        deadline_s=0.002,
    )
    reqs = make_workload(8, 24, 100_000, seed=2002, deadline_s=0.002)

    # 1. Wired XY isolation: RF packet errors and guard-band loss MUST NOT affect wired packets at all!
    h4_wired = H4FabricConfig(
        base=base,
        fabric_mode="wired_xy",
        control_scope="multihop_end_to_end",
        radio_channels=8,
        hybrid_hop_threshold=3,
        background_syndrome_rate_hz=20_000.0,
        background_packet_bits=256,
        stop_background_when_quantum_done=True,
    )
    w_ideal = NonIdealFDMANetwork(
        NonIdealFDMAFabricConfig(h4_config=h4_wired, rf_packet_error_rate=0.0, fdma_guard_band_factor=1.0),
        reqs,
        seed=2002,
    ).run()["summary"]
    w_degraded = NonIdealFDMANetwork(
        NonIdealFDMAFabricConfig(h4_config=h4_wired, rf_packet_error_rate=0.25, fdma_guard_band_factor=0.50),
        reqs,
        seed=2002,
    ).run()["summary"]
    assert w_degraded["resource_leaks"] == 0
    assert w_degraded["completed"] == w_ideal["completed"]
    assert w_degraded["mean_classical_msg_latency_s"] == pytest.approx(
        w_ideal["mean_classical_msg_latency_s"], abs=1e-12
    )
    assert w_degraded["mean_completed_latency_s"] == pytest.approx(
        w_ideal["mean_completed_latency_s"], abs=1e-12
    )
    for k, v in w_degraded.items():
        if "retry" in k.lower() or "retries" in k.lower() or "rf_drop" in k.lower():
            assert v == 0, f"Wired XY must never incur RF retries/drops, got {k}={v}"

    # 2. Hybrid plane-separated FDMA monotonicity vs p_pkt_rf
    h4_hyb = H4FabricConfig(
        base=base,
        fabric_mode="hybrid_plane_sep",
        control_scope="multihop_end_to_end",
        radio_channels=8,
        hybrid_hop_threshold=3,
        background_syndrome_rate_hz=20_000.0,
        background_packet_bits=256,
        stop_background_when_quantum_done=True,
    )
    msg_lats_per = []
    retry_counts = []
    for p_err in (0.0, 0.01, 0.05, 0.15):
        res_run = NonIdealFDMANetwork(
            NonIdealFDMAFabricConfig(
                h4_config=h4_hyb,
                rf_packet_error_rate=p_err,
                fdma_guard_band_factor=1.0,
                rf_arq_timeout_s=100e-9,
            ),
            reqs,
            seed=2002,
        ).run()
        s = res_run["summary"]
        assert s["resource_leaks"] == 0
        verify_all_offered_denominators(res_run["requests"], expected_offered=len(reqs))
        msg_lats_per.append(float(s["mean_classical_msg_latency_s"]))
        retries = next(
            (int(s[k]) for k in s if "retri" in k.lower() or "retrans" in k.lower()),
            None,
        )
        if retries is not None:
            retry_counts.append(retries)

    assert msg_lats_per[0] < msg_lats_per[1] < msg_lats_per[2] < msg_lats_per[3]
    if retry_counts:
        assert retry_counts[0] == 0
        assert all(retry_counts[i] < retry_counts[i + 1] for i in range(len(retry_counts) - 1))

    # 3. Monotonicity vs FDMA guard-band factor eta_guard (lower eta_guard -> slower radio -> higher latency)
    msg_lats_guard = []
    for eta_g in (1.0, 0.85, 0.70):
        s = NonIdealFDMANetwork(
            NonIdealFDMAFabricConfig(
                h4_config=h4_hyb,
                rf_packet_error_rate=0.0,
                fdma_guard_band_factor=eta_g,
            ),
            reqs,
            seed=2002,
        ).run()["summary"]
        assert s["resource_leaks"] == 0
        msg_lats_guard.append(float(s["mean_classical_msg_latency_s"]))
    assert msg_lats_guard[0] < msg_lats_guard[1] < msg_lats_guard[2]


def test_nonideal_fdma_16x16_event_budget_bound() -> None:
    base = ModelConfig(
        mesh_side=16,
        policy="midpoint",
        placement="free",
        excitation_rate_hz=2_000_000,
        deadline_s=0.002,
    )
    reqs = make_workload(16, 32, 100_000, seed=2001, deadline_s=0.002)
    h4_cfg = H4FabricConfig(
        base=base,
        fabric_mode="hybrid_plane_sep",
        control_scope="multihop_end_to_end",
        radio_channels=16,
        hybrid_hop_threshold=3,
        background_syndrome_rate_hz=20_000.0,
        background_packet_bits=256,
        decoder_placement="central",
        stop_background_when_quantum_done=True,
    )
    res = NonIdealFDMANetwork(
        NonIdealFDMAFabricConfig(
            h4_config=h4_cfg,
            rf_packet_error_rate=0.01,
            fdma_guard_band_factor=0.85,
            rf_arq_timeout_s=100e-9,
        ),
        reqs,
        seed=2001,
        run_id="r4_16x16_bound",
    ).run()
    s = res["summary"]
    assert s["native_events"] < 300_000
    assert s["resource_leaks"] == 0
    assert s["completed"] > 0
    verify_all_offered_denominators(res["requests"], expected_offered=len(reqs))
