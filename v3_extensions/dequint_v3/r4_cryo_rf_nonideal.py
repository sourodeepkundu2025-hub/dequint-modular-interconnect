"""R-NPJ-4: First-principles 4 K 60 GHz cryo-RF link budget (EC-6) and non-ideal FDMA sweep (EC-3).

Evidence Classes (strictly non-pooled):
- EC-6: First-principles analytical 4 K 60 GHz millimeter-wave cryogenic RF link budget
  (Callen-Welton quantum thermal noise + cryo-CMOS LNA noise temperature, on-chip antenna
  efficiency & S11 mismatch, Friis + enclosed metallic cryostat cavity fade over r in [1, 10] cm,
  adjacent-channel leakage ratio ACLR / near-far interference, multi-user interference MUI,
  and cryo-LO RMS phase-noise EVM -> uncoded BER & packet error rate).
  Readiness Bound: TRL <= 4 (analytical RF link envelope only; not hardware measurement).
- EC-3: Pinned SeQUeNCe 1.3.0 discrete-event simulation extending frozen `H4CrossoverNetwork` /
  `HybridClassicalFabric` via subclassing/composition (ZERO edits to `src/dequint_v2/`) with
  RF-only packet error rate (stop-and-wait ARQ retries) and FDMA guard-band bitrate scaling.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from numbers import Real
from typing import Any, Callable

from scipy.special import erfcinv

from dequint.kernel import Kernel, PS_PER_SECOND
from dequint.workload import RandomStreams, Request
from dequint_v2.h4_winoc_crossover import (
    H4CrossoverNetwork,
    H4FabricConfig,
    HybridClassicalFabric,
)

BOLTZMANN_K_J_K: float = 1.380649e-23
PLANCK_H_J_S: float = 6.62607015e-34
SPEED_OF_LIGHT_M_S: float = 299_792_458.0
AL_COOPER_PAIR_GAP_GHZ: float = 87.05  # 2 * Delta_Al / h for Delta_Al = 180 ueV
R4_ANTENNA_EFFICIENCIES: tuple[float, ...] = (0.15, 0.30, 0.50, 0.77)
R4_DISTANCES_CM: tuple[float, ...] = (1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0)
R4_RF_PKT_ERROR_GRID: tuple[float, ...] = (0.0, 1e-3, 1e-2, 5e-2)
R4_GUARD_BAND_GRID: tuple[float, ...] = (1.0, 0.85, 0.70)

VALID_MODULATIONS: frozenset[str] = frozenset({"bpsk", "qpsk"})
_ERFCINV_2E6: float = float(erfcinv(2.0e-6))


def _check_finite_real(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError(f"{name} must be a real number, got {type(value).__name__}")
    val = float(value)
    if not math.isfinite(val):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return val


def _check_positive_real(value: Any, name: str) -> float:
    val = _check_finite_real(value, name)
    if val <= 0.0:
        raise ValueError(f"{name} must be > 0, got {val!r}")
    return val


def _check_nonneg_real(value: Any, name: str) -> float:
    val = _check_finite_real(value, name)
    if val < 0.0:
        raise ValueError(f"{name} must be >= 0, got {val!r}")
    return val


def _check_prob(value: Any, name: str) -> float:
    val = _check_nonneg_real(value, name)
    if val > 1.0:
        raise ValueError(f"{name} must lie in [0, 1], got {val!r}")
    return val


@dataclass(frozen=True)
class CryoRFLinkParams:
    carrier_freq_ghz: float = 60.0            # strictly sub-gap (< 87.05 GHz Al gap)
    tx_power_dbm: float = -10.0
    antenna_efficiency: float = 0.30          # eta_ant in {0.15, 0.30, 0.50, 0.77}
    antenna_directivity_linear: float = 1.64  # half-wave/differential dipole (2.15 dBi)
    antenna_s11_db: float = -21.0             # Centritto et al. (2025) in-cryostat match
    distance_cm: float = 5.0                  # r in [1.0, 10.0] cm
    cavity_fade_margin_db: float = 6.0        # enclosed metallic cryostat multipath fade margin in {0, 6, 12} dB
    ambient_temp_k: float = 4.0
    lna_noise_temp_k: float = 30.0            # cryo-CMOS 4 K LNA equivalent noise temp (NF_290K = 0.43 dB)
    channel_bandwidth_ghz: float = 6.0        # 6.0 GHz (12 Gbps QPSK) or 1.5 GHz (narrowband FDMA)
    aclr_db: float = 30.0                     # adjacent-channel leakage ratio in {25, 30, 35} dB
    num_adjacent_channels: int = 2
    near_far_ratio: float = 1.0               # >= 1.0 worst-case adjacent interferer proximity
    mui_leakage_linear: float = 1e-3          # residual multi-user interference floor
    lo_phase_jitter_deg: float = 3.0          # integrated 60 GHz cryo-LO RMS phase noise
    modulation: str = "qpsk"                  # {"bpsk", "qpsk"}
    packet_bits: int = 256

    def validate(self) -> CryoRFLinkParams:
        _check_positive_real(self.carrier_freq_ghz, "carrier_freq_ghz")
        _check_finite_real(self.tx_power_dbm, "tx_power_dbm")
        eta = _check_prob(self.antenna_efficiency, "antenna_efficiency")
        if eta <= 0.0:
            raise ValueError(f"antenna_efficiency must be in (0, 1], got {eta}")
        _check_positive_real(self.antenna_directivity_linear, "antenna_directivity_linear")
        s11 = _check_finite_real(self.antenna_s11_db, "antenna_s11_db")
        if s11 >= 0.0:
            raise ValueError(f"antenna_s11_db must be strictly < 0 dB (|S11| < 1), got {s11}")
        _check_positive_real(self.distance_cm, "distance_cm")
        _check_nonneg_real(self.cavity_fade_margin_db, "cavity_fade_margin_db")
        _check_positive_real(self.ambient_temp_k, "ambient_temp_k")
        _check_nonneg_real(self.lna_noise_temp_k, "lna_noise_temp_k")
        _check_positive_real(self.channel_bandwidth_ghz, "channel_bandwidth_ghz")
        _check_nonneg_real(self.aclr_db, "aclr_db")
        if (
            isinstance(self.num_adjacent_channels, bool)
            or not isinstance(self.num_adjacent_channels, int)
            or self.num_adjacent_channels < 0
        ):
            raise ValueError(
                f"num_adjacent_channels must be a non-negative integer, got {self.num_adjacent_channels!r}"
            )
        _check_nonneg_real(self.near_far_ratio, "near_far_ratio")
        _check_nonneg_real(self.mui_leakage_linear, "mui_leakage_linear")
        _check_nonneg_real(self.lo_phase_jitter_deg, "lo_phase_jitter_deg")
        if self.modulation not in VALID_MODULATIONS:
            raise ValueError(
                f"Unknown modulation {self.modulation!r}; expected one of {sorted(VALID_MODULATIONS)}"
            )
        if isinstance(self.packet_bits, bool) or not isinstance(self.packet_bits, int) or self.packet_bits < 1:
            raise ValueError(f"packet_bits must be a positive integer, got {self.packet_bits!r}")
        return self


def callen_welton_noise_temp_k(freq_hz: float, temp_k: float) -> float:
    """Exact Callen-Welton quantum thermal noise temperature:
    T_CW(f, T) = (h * f / k_B) * (1 / (exp(h * f / (k_B * T)) - 1) + 0.5).
    """
    f = _check_positive_real(freq_hz, "freq_hz")
    t = _check_positive_real(temp_k, "temp_k")
    hf_over_kb = (PLANCK_H_J_S * f) / BOLTZMANN_K_J_K
    x = hf_over_kb / t
    if x > 700.0:
        return float(0.5 * hf_over_kb)
    return float(hf_over_kb * (1.0 / math.expm1(x) + 0.5))


def compute_cryo_rf_link_budget(params: CryoRFLinkParams) -> dict[str, Any]:
    """First-principles EC-6 4 K 60 GHz cryogenic RF link budget.

    Strictly uses IEEE cryogenic system noise temperature T_sys = T_CW(f_c, T_phys) + T_LNA
    (NEVER naive T_phys * 10^(NF_290K / 10)), explicit SI Friis path loss, realized antenna
    gain with S11 mismatch, metallic cryostat cavity multipath fade margin, ACLR/near-far
    adjacent-channel interference, residual MUI, and LO RMS phase-noise EVM.
    """
    p = params.validate()

    freq_hz = p.carrier_freq_ghz * 1e9
    wavelength_m = SPEED_OF_LIGHT_M_S / freq_hz
    wavelength_mm = wavelength_m * 1e3
    sub_al_gap = bool(p.carrier_freq_ghz < AL_COOPER_PAIR_GAP_GHZ)

    # Realized antenna gain (TX & RX): G_ant = D_ant * eta_ant * (1 - |S11|^2)
    s11_mag_sq = 10.0 ** (p.antenna_s11_db / 10.0)
    mismatch_eff = 1.0 - s11_mag_sq
    realized_gain_linear = p.antenna_directivity_linear * p.antenna_efficiency * mismatch_eff
    realized_antenna_gain_dbi = 10.0 * math.log10(realized_gain_linear)

    # Friis free-space path loss + enclosed metallic cryostat multipath fade margin
    distance_m = p.distance_cm * 1e-2
    fspl_db = 20.0 * math.log10((4.0 * math.pi * distance_m) / wavelength_m)
    rx_power_dbm = p.tx_power_dbm + 2.0 * realized_antenna_gain_dbi - fspl_db - p.cavity_fade_margin_db
    rx_power_w = 1e-3 * (10.0 ** (rx_power_dbm / 10.0))

    # Cryogenic quantum thermal noise (Callen-Welton) + cryo-CMOS LNA noise temperature
    classical_noise_temp_k = p.ambient_temp_k
    callen_welton_temp_k = callen_welton_noise_temp_k(freq_hz, p.ambient_temp_k)
    lna_noise_temp_k = p.lna_noise_temp_k
    lna_ieee_nf_290k_db = 10.0 * math.log10(1.0 + lna_noise_temp_k / 290.0)
    system_noise_temp_k = callen_welton_temp_k + lna_noise_temp_k

    bandwidth_hz = p.channel_bandwidth_ghz * 1e9
    thermal_noise_w = BOLTZMANN_K_J_K * system_noise_temp_k * bandwidth_hz
    thermal_noise_dbm = 10.0 * math.log10(thermal_noise_w / 1e-3)
    thermal_snr_linear = rx_power_w / thermal_noise_w
    thermal_snr_db = rx_power_dbm - thermal_noise_dbm

    # Interference & cryo-LO phase noise impairment terms (inverse SINR contributions)
    chi_aci = 10.0 ** (-p.aclr_db / 10.0)
    aci_inv_sir = float(p.num_adjacent_channels) * p.near_far_ratio * chi_aci
    aci_sir_db: float | None = (-10.0 * math.log10(aci_inv_sir)) if aci_inv_sir > 0.0 else None

    mui_inv_sir = p.mui_leakage_linear
    mui_sir_db: float | None = (-10.0 * math.log10(mui_inv_sir)) if mui_inv_sir > 0.0 else None

    phi_rms_rad = math.radians(p.lo_phase_jitter_deg)
    phase_noise_inv_snr = phi_rms_rad * phi_rms_rad
    phase_noise_snr_db: float | None = (
        (-10.0 * math.log10(phase_noise_inv_snr)) if phase_noise_inv_snr > 0.0 else None
    )

    inv_sinr = (1.0 / thermal_snr_linear) + aci_inv_sir + mui_inv_sir + phase_noise_inv_snr
    effective_sinr_linear = 1.0 / inv_sinr
    effective_sinr_db = 10.0 * math.log10(effective_sinr_linear)
    evm_rms_percent = 100.0 * math.sqrt(inv_sinr)

    # Uncoded BER and packet error rate (using expm1/log1p for tiny-BER numerical stability)
    if p.modulation == "qpsk":
        eb_n0_linear = 0.5 * effective_sinr_linear
        snr_req_1e6_linear = 2.0 * (_ERFCINV_2E6 ** 2)
    else:  # bpsk
        eb_n0_linear = effective_sinr_linear
        snr_req_1e6_linear = _ERFCINV_2E6 ** 2

    uncoded_ber = 0.5 * math.erfc(math.sqrt(max(0.0, eb_n0_linear)))
    if uncoded_ber >= 1.0:
        packet_error_rate = 1.0
    elif uncoded_ber <= 0.0:
        packet_error_rate = 0.0
    else:
        packet_error_rate = float(-math.expm1(p.packet_bits * math.log1p(-uncoded_ber)))
        packet_error_rate = min(1.0, max(0.0, packet_error_rate))

    snr_req_1e6_db = 10.0 * math.log10(snr_req_1e6_linear)
    snr_margin_vs_1e6_ber_db = effective_sinr_db - snr_req_1e6_db
    link_closes_per_1e3 = bool(packet_error_rate <= 1e-3)

    return {
        "evidence_class": "EC-6",
        "trl_bound": "TRL <= 4 (analytical RF link envelope only)",
        "carrier_freq_ghz": p.carrier_freq_ghz,
        "tx_power_dbm": p.tx_power_dbm,
        "antenna_efficiency": p.antenna_efficiency,
        "antenna_directivity_linear": p.antenna_directivity_linear,
        "antenna_s11_db": p.antenna_s11_db,
        "distance_cm": p.distance_cm,
        "channel_bandwidth_ghz": p.channel_bandwidth_ghz,
        "aclr_db": p.aclr_db,
        "num_adjacent_channels": p.num_adjacent_channels,
        "near_far_ratio": p.near_far_ratio,
        "mui_leakage_linear": p.mui_leakage_linear,
        "lo_phase_jitter_deg": p.lo_phase_jitter_deg,
        "modulation": p.modulation,
        "packet_bits": p.packet_bits,
        "sub_al_gap": sub_al_gap,
        "wavelength_mm": wavelength_mm,
        "realized_antenna_gain_dbi": realized_antenna_gain_dbi,
        "fspl_db": fspl_db,
        "cavity_fade_margin_db": p.cavity_fade_margin_db,
        "rx_power_dbm": rx_power_dbm,
        "classical_noise_temp_k": classical_noise_temp_k,
        "callen_welton_temp_k": callen_welton_temp_k,
        "lna_noise_temp_k": lna_noise_temp_k,
        "lna_ieee_nf_290k_db": lna_ieee_nf_290k_db,
        "system_noise_temp_k": system_noise_temp_k,
        "thermal_noise_dbm": thermal_noise_dbm,
        "thermal_snr_db": thermal_snr_db,
        "aci_sir_db": aci_sir_db,
        "mui_sir_db": mui_sir_db,
        "phase_noise_snr_db": phase_noise_snr_db,
        "effective_sinr_db": effective_sinr_db,
        "evm_rms_percent": evm_rms_percent,
        "uncoded_ber": uncoded_ber,
        "packet_error_rate": packet_error_rate,
        "snr_req_1e6_ber_db": snr_req_1e6_db,
        "snr_margin_vs_1e6_ber_db": snr_margin_vs_1e6_ber_db,
        "link_closes_per_1e3": link_closes_per_1e3,
    }


def run_cryo_rf_link_budget_sweep() -> dict[str, Any]:
    """Deterministic EC-6 sweep over R4_ANTENNA_EFFICIENCIES x R4_DISTANCES_CM x B_ch in {1.5, 6.0} GHz
    x cavity_fade_margin_db in {0, 6, 12} dB, plus sensitivity slices for T_LNA, ACLR/near-far/MUI,
    and LO phase jitter / TX power.
    """
    primary_records: list[dict[str, Any]] = []
    for eta_ant in R4_ANTENNA_EFFICIENCIES:
        for dist_cm in R4_DISTANCES_CM:
            for bw_ghz in (1.5, 6.0):
                for fade_db in (0.0, 6.0, 12.0):
                    rec = compute_cryo_rf_link_budget(
                        CryoRFLinkParams(
                            antenna_efficiency=eta_ant,
                            distance_cm=dist_cm,
                            channel_bandwidth_ghz=bw_ghz,
                            cavity_fade_margin_db=fade_db,
                        )
                    )
                    primary_records.append(rec)

    lna_sensitivity: list[dict[str, Any]] = []
    for t_lna in (15.0, 30.0, 80.0):
        for eta_ant in R4_ANTENNA_EFFICIENCIES:
            for dist_cm in (5.0, 10.0):
                for bw_ghz in (1.5, 6.0):
                    lna_sensitivity.append(
                        compute_cryo_rf_link_budget(
                            CryoRFLinkParams(
                                antenna_efficiency=eta_ant,
                                distance_cm=dist_cm,
                                channel_bandwidth_ghz=bw_ghz,
                                lna_noise_temp_k=t_lna,
                            )
                        )
                    )

    aclr_sensitivity: list[dict[str, Any]] = []
    for aclr_db in (25.0, 30.0, 35.0):
        for near_far in (1.0, 4.0):
            for mui in (0.0, 1e-3, 1e-2):
                aclr_sensitivity.append(
                    compute_cryo_rf_link_budget(
                        CryoRFLinkParams(
                            antenna_efficiency=0.30,
                            distance_cm=5.0,
                            channel_bandwidth_ghz=6.0,
                            aclr_db=aclr_db,
                            near_far_ratio=near_far,
                            mui_leakage_linear=mui,
                        )
                    )
                )

    phase_noise_sensitivity: list[dict[str, Any]] = []
    for lo_deg in (1.5, 3.0, 5.0):
        for tx_dbm in (-15.0, -10.0, -5.0):
            for dist_cm in (5.0, 10.0):
                phase_noise_sensitivity.append(
                    compute_cryo_rf_link_budget(
                        CryoRFLinkParams(
                            tx_power_dbm=tx_dbm,
                            antenna_efficiency=0.30,
                            distance_cm=dist_cm,
                            channel_bandwidth_ghz=6.0,
                            lo_phase_jitter_deg=lo_deg,
                        )
                    )
                )

    nominal_6db_6ghz = [
        r
        for r in primary_records
        if abs(r["cavity_fade_margin_db"] - 6.0) < 1e-12 and abs(r["channel_bandwidth_ghz"] - 6.0) < 1e-12
    ]
    feasible_nominal_6ghz = [r for r in nominal_6db_6ghz if r["link_closes_per_1e3"]]
    failing_nominal_6ghz = [r for r in nominal_6db_6ghz if not r["link_closes_per_1e3"]]

    max_feasible_distance_cm_by_eta: dict[str, dict[str, float | None]] = {}
    for bw_ghz in (1.5, 6.0):
        bw_key = f"B_{bw_ghz:.1f}GHz"
        max_feasible_distance_cm_by_eta[bw_key] = {}
        for fade_db in (0.0, 6.0, 12.0):
            for eta_ant in R4_ANTENNA_EFFICIENCIES:
                closed = [
                    r["distance_cm"]
                    for r in primary_records
                    if abs(r["channel_bandwidth_ghz"] - bw_ghz) < 1e-12
                    and abs(r["cavity_fade_margin_db"] - fade_db) < 1e-12
                    and abs(r["antenna_efficiency"] - eta_ant) < 1e-12
                    and r["link_closes_per_1e3"]
                ]
                label = f"eta_{eta_ant:.2f}_fade_{int(fade_db)}dB"
                max_feasible_distance_cm_by_eta[bw_key][label] = max(closed) if closed else None

    nominal_benchmark = compute_cryo_rf_link_budget(CryoRFLinkParams())
    failing_corner_015_10cm = compute_cryo_rf_link_budget(
        CryoRFLinkParams(antenna_efficiency=0.15, distance_cm=10.0, channel_bandwidth_ghz=6.0, cavity_fade_margin_db=6.0)
    )
    closing_corner_030_10cm = compute_cryo_rf_link_budget(
        CryoRFLinkParams(antenna_efficiency=0.30, distance_cm=10.0, channel_bandwidth_ghz=6.0, cavity_fade_margin_db=6.0)
    )
    centritto_corner_077_10cm = compute_cryo_rf_link_budget(
        CryoRFLinkParams(antenna_efficiency=0.77, distance_cm=10.0, channel_bandwidth_ghz=6.0, cavity_fade_margin_db=6.0)
    )

    return {
        "schema_version": "3.0",
        "evidence_class": "EC-6",
        "trl_bound": "TRL <= 4 (analytical RF link envelope only)",
        "callen_welton_60ghz_4k_k": callen_welton_noise_temp_k(60e9, 4.0),
        "al_cooper_pair_gap_ghz": AL_COOPER_PAIR_GAP_GHZ,
        "default_params": asdict(CryoRFLinkParams()),
        "headline_corners": {
            "nominal_eta030_5cm_6ghz_6dbfade": nominal_benchmark,
            "failing_eta015_10cm_6ghz_6dbfade": failing_corner_015_10cm,
            "closing_eta030_10cm_6ghz_6dbfade": closing_corner_030_10cm,
            "centritto_eta077_10cm_6ghz_6dbfade": centritto_corner_077_10cm,
        },
        "nominal_6ghz_6dbfade_summary": {
            "total_points": len(nominal_6db_6ghz),
            "feasible_count": len(feasible_nominal_6ghz),
            "failing_count": len(failing_nominal_6ghz),
            "failing_points": [
                {
                    "antenna_efficiency": r["antenna_efficiency"],
                    "distance_cm": r["distance_cm"],
                    "effective_sinr_db": r["effective_sinr_db"],
                    "packet_error_rate": r["packet_error_rate"],
                }
                for r in failing_nominal_6ghz
            ],
        },
        "max_feasible_distance_cm_by_eta": max_feasible_distance_cm_by_eta,
        "primary_grid": primary_records,
        "lna_sensitivity": lna_sensitivity,
        "aclr_sensitivity": aclr_sensitivity,
        "phase_noise_sensitivity": phase_noise_sensitivity,
    }


@dataclass(frozen=True)
class NonIdealFDMAFabricConfig:
    h4_config: H4FabricConfig
    rf_packet_error_rate: float = 0.0     # p_pkt,RF in {0.0, 1e-3, 1e-2, 5e-2} applied ONLY to radio packets
    fdma_guard_band_factor: float = 1.0   # eta_guard in {1.0, 0.85, 0.70} scaling effective radio bit rate
    rf_arq_timeout_s: float = 100e-9      # ARQ retransmission timeout on failed RF packet

    def validate(self) -> NonIdealFDMAFabricConfig:
        self.h4_config.validate()
        p_rf = _check_prob(self.rf_packet_error_rate, "rf_packet_error_rate")
        if p_rf >= 1.0:
            raise ValueError(f"rf_packet_error_rate must be strictly < 1.0, got {p_rf}")
        guard = _check_prob(self.fdma_guard_band_factor, "fdma_guard_band_factor")
        if guard <= 0.0:
            raise ValueError(f"fdma_guard_band_factor must be in (0, 1], got {guard}")
        _check_nonneg_real(self.rf_arq_timeout_s, "rf_arq_timeout_s")
        return self

    def to_dict(self) -> dict[str, Any]:
        return {
            "h4_config": self.h4_config.to_dict(),
            "rf_packet_error_rate": self.rf_packet_error_rate,
            "fdma_guard_band_factor": self.fdma_guard_band_factor,
            "rf_arq_timeout_s": self.rf_arq_timeout_s,
            "effective_radio_rate_bps": self.h4_config.base.radio_rate_bps * self.fdma_guard_band_factor,
        }


class NonIdealHybridClassicalFabric(HybridClassicalFabric):
    """Subclass of frozen `HybridClassicalFabric` injecting RF-only packet error rate (with ARQ
    retransmission timeout) and FDMA guard-band bitrate reduction strictly on wireless packets.

    Wired XY packets suffer strictly 0.0 RF packet loss and 1.0 wired bandwidth scaling.
    When `rf_packet_error_rate == 0.0` and `fdma_guard_band_factor == 1.0`, every event and
    random draw is bit-for-bit identical to frozen `HybridClassicalFabric`.
    """

    def __init__(
        self,
        kernel: Kernel,
        config: NonIdealFDMAFabricConfig,
        streams: RandomStreams,
        emit: Callable[..., Any],
    ) -> None:
        self.nonideal_config = config.validate()
        super().__init__(kernel, self.nonideal_config.h4_config, streams, emit)
        self.rf_packet_error_rate: float = self.nonideal_config.rf_packet_error_rate
        self.fdma_guard_band_factor: float = self.nonideal_config.fdma_guard_band_factor
        self.rf_arq_timeout_s: float = self.nonideal_config.rf_arq_timeout_s
        self.effective_radio_rate_bps: float = self.base.radio_rate_bps * self.fdma_guard_band_factor

        self.rf_lost_packets: int = 0
        self.rf_arq_retries: int = 0
        self.wired_lost_packets: int = 0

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
            service = self.base.radio_startup_s + packet["bits"] / self.effective_radio_rate_bps + propagation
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
                    effective_radio_rate_bps=self.effective_radio_rate_bps,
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
            eff_rate_bps = self.effective_radio_rate_bps / g_spread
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
                effective_radio_rate_bps=self.effective_radio_rate_bps,
            )
            return True
        finally:
            lease.release()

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
        if use_radio:
            drop_prob = 1.0 - (1.0 - self.base.packet_loss) * (1.0 - self.rf_packet_error_rate)
            ack_timeout_s = self.rf_arq_timeout_s if self.rf_packet_error_rate > 0.0 else self.base.classical_ack_timeout_s
        else:
            # Wired XY packets strictly ignore RF packet error rate and RF ARQ timeout.
            drop_prob = self.base.packet_loss
            ack_timeout_s = self.base.classical_ack_timeout_s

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
            dropped = self.streams.random(owner, "packet_loss", source, destination, tag) < drop_prob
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
            if use_radio:
                self.rf_lost_packets += 1
                self.rf_arq_retries += 1
            else:
                self.wired_lost_packets += 1
            self.emit(
                owner,
                "classical_packet_loss",
                source=source,
                destination=destination,
                tag=tag,
                retry=attempt,
                is_radio=use_radio,
            )
            if not (yield from self._pause(ack_timeout_s, deadline)):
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
                eff_rate = self.effective_radio_rate_bps / g_spread
                queued = pool.used + pool.waiting_units
                return (queued / g_spread) * (bits / eff_rate + self.base.radio_startup_s)
            pending = sum(sum(1 for p in q if p["active"]) for q in self.queues[channel].values())
            return pending * (bits / self.effective_radio_rate_bps + self.base.radio_token_s)
        return super().estimated_wait(source, destination, bits)


class NonIdealFDMANetwork(H4CrossoverNetwork):
    """Subclass of frozen `H4CrossoverNetwork` modeling RF-only packet loss (ARQ retries) and
    FDMA guard-band overhead without touching frozen `src/dequint_v2/h4_winoc_crossover.py`.
    """

    def __init__(
        self,
        config: NonIdealFDMAFabricConfig,
        requests: list[Request],
        seed: int,
        run_id: str = "r4",
        trace: bool = False,
    ) -> None:
        self.nonideal_config = config.validate()
        super().__init__(
            self.nonideal_config.h4_config,
            requests,
            seed,
            run_id=run_id,
            trace=trace,
        )
        self.fabric: NonIdealHybridClassicalFabric = NonIdealHybridClassicalFabric(
            self.kernel,
            self.nonideal_config,
            self.streams,
            self.emit,
        )

    def run(self) -> dict[str, Any]:
        out = super().run()
        summary = out["summary"]
        summary.update({
            "nonideal_config": self.nonideal_config.to_dict(),
            "rf_packet_error_rate": self.nonideal_config.rf_packet_error_rate,
            "fdma_guard_band_factor": self.nonideal_config.fdma_guard_band_factor,
            "rf_arq_timeout_s": self.nonideal_config.rf_arq_timeout_s,
            "effective_radio_rate_bps": self.fabric.effective_radio_rate_bps,
            "rf_lost_packets": self.fabric.rf_lost_packets,
            "rf_arq_retries": self.fabric.rf_arq_retries,
            "wired_lost_packets": self.fabric.wired_lost_packets,
        })
        return out


__all__ = [
    "BOLTZMANN_K_J_K",
    "PLANCK_H_J_S",
    "SPEED_OF_LIGHT_M_S",
    "AL_COOPER_PAIR_GAP_GHZ",
    "R4_ANTENNA_EFFICIENCIES",
    "R4_DISTANCES_CM",
    "R4_RF_PKT_ERROR_GRID",
    "R4_GUARD_BAND_GRID",
    "CryoRFLinkParams",
    "callen_welton_noise_temp_k",
    "compute_cryo_rf_link_budget",
    "run_cryo_rf_link_budget_sweep",
    "NonIdealFDMAFabricConfig",
    "NonIdealHybridClassicalFabric",
    "NonIdealFDMANetwork",
]
