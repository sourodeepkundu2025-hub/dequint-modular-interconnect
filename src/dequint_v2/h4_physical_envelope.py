"""First-principles EC-6 physical feasibility envelope for modular photonic-WiNoC QPUs.

Evidence Class: EC-6 (First-Principles Analytical Physical-Envelope Model).
Readiness Bound: TRL <= 4 (analytical engineering envelope only; not hardware measurement).

Grounded in verified Wave 0 primary literature (corpus/manifest.json):
- krinner2019epjqt: dilution refrigerator stage cooling capacities (20 mK / 100 mK / 1 K / 4 K)
  and 60 dB microwave attenuation guidelines for 4-6 GHz superconducting qubits.
- psiquantum2025nature: silicon-photonic/SiN waveguide integration, hairpin SNSPD dimensions
  and cryo electro-optic switching scales.
- ourari2023nature: telecom-band Er3+:CaWO4 single-ion emitters and cavity scales.
- alarcon2023iscas & centritto2025cryoantenna: cryogenic 4 K wireless-in-package transceivers
  and sub-gap mm-wave antenna/cavity budgets.
"""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import asdict, dataclass
from typing import Any

from dequint.routing import mesh_edges

UM2_PER_MM2: float = 1_000_000.0
ELEMENTARY_CHARGE_C: float = 1.602176634e-19
PLANCK_H_J_S: float = 6.62607015e-34
SPEED_OF_LIGHT_M_S: float = 299_792_458.0
AL_GAP_EV: float = 180e-6
AL_COOPER_PAIR_GAP_GHZ: float = 87.05  # 2 * Delta_Al / h for Delta_Al = 180 ueV (~87.0476 GHz)
STANDARD_RETICLE_MM2: float = 858.0  # 26 mm x 33 mm DUV/SiPh full-field stepper reticle
THERMO_OPTIC_SWITCH_POWER_W: float = 5.0e-3  # 5 mW per heated MZI phase shifter
TRANSMON_FREQ_GHZ: float = 5.0

STAGE_COOLING_CAPACITY_W: dict[str, tuple[float, float, float]] = {
    # (conservative, nominal, optimistic) Watts from Krinner et al., EPJ QT 2019
    "20mK": (10e-6, 15e-6, 20e-6),
    "100mK": (200e-6, 400e-6, 1000e-6),
    "1K": (20e-3, 30e-3, 40e-3),
    "4K": (1.0, 1.5, 2.0),
}

SCENARIO_INDEX: dict[str, int] = {
    "conservative": 0,
    "nominal": 1,
    "optimistic": 2,
}

VALID_ARCHITECTURES: frozenset[str] = frozenset({
    "pure_per_link",
    "pure_global_pool",
    "pure_regional_pool",
    "tiered_hybrid",
})

VALID_STAGES: frozenset[str] = frozenset(STAGE_COOLING_CAPACITY_W.keys())
VALID_SWITCH_TECHS: frozenset[str] = frozenset({"piezo_eo", "thermo_optic"})

CORPUS_CITATIONS: tuple[str, ...] = (
    "krinner2019epjqt",
    "alarcon2023iscas",
    "centritto2025cryoantenna",
    "psiquantum2025nature",
    "ourari2023nature",
    "lecocq2021nature",
)


@dataclass(frozen=True)
class H4EnvelopeParams:
    scenario: str = "nominal"              # {"optimistic", "nominal", "conservative"}
    mmi_coupler_um2: float = 500.0
    snspd_detector_um2: float = 600.0      # per detector (2 per BSM)
    mzi_switch_cell_um2: float = 10_000.0  # 250 x 40 um^2 EO/piezo MZI 2x2 cell
    routing_area_multiplier: float = 3.0
    switch_static_power_w: float = 50e-9   # piezo/EO static power at 20mK (vs thermo-optic 5e-3 W)
    snspd_bias_readout_w_at_4k: float = 25e-6
    winoc_energy_per_bit_j: float = 2.0e-12   # 2.0 pJ/bit cryo-CMOS at 4 K
    winoc_standby_power_w_per_ch: float = 0.5e-3
    carrier_freq_ghz: float = 60.0         # V-band 60 GHz (sub-gap) vs 140 GHz (super-gap)
    stage_shielding_db: float = 75.0       # inter-stage cryo metallic/superconducting shielding
    tx_power_dbm: float = -10.0

    def validate(self) -> H4EnvelopeParams:
        if self.scenario not in SCENARIO_INDEX:
            raise ValueError(f"Unknown scenario: {self.scenario!r}")
        for field_name in (
            "mmi_coupler_um2",
            "snspd_detector_um2",
            "mzi_switch_cell_um2",
            "routing_area_multiplier",
            "carrier_freq_ghz",
        ):
            val = getattr(self, field_name)
            if not math.isfinite(val) or val <= 0.0:
                raise ValueError(f"{field_name} must be finite and positive, got {val}")
        for field_name in (
            "switch_static_power_w",
            "snspd_bias_readout_w_at_4k",
            "winoc_energy_per_bit_j",
            "winoc_standby_power_w_per_ch",
            "stage_shielding_db",
        ):
            val = getattr(self, field_name)
            if not math.isfinite(val) or val < 0.0:
                raise ValueError(f"{field_name} must be finite and non-negative, got {val}")
        if not math.isfinite(self.tx_power_dbm):
            raise ValueError("tx_power_dbm must be finite")
        return self


def preset_envelope_params(
    scenario: str = "nominal",
    *,
    carrier_freq_ghz: float = 60.0,
    stage_shielding_db: float | None = None,
) -> H4EnvelopeParams:
    """Return literature-anchored parameter presets across optimistic/nominal/conservative bands."""
    if scenario == "optimistic":
        return H4EnvelopeParams(
            scenario="optimistic",
            mmi_coupler_um2=300.0,
            snspd_detector_um2=300.0,
            mzi_switch_cell_um2=5_000.0,
            routing_area_multiplier=2.0,
            switch_static_power_w=10e-9,
            snspd_bias_readout_w_at_4k=10e-6,
            winoc_energy_per_bit_j=0.5e-12,
            winoc_standby_power_w_per_ch=0.2e-3,
            carrier_freq_ghz=carrier_freq_ghz,
            stage_shielding_db=85.0 if stage_shielding_db is None else stage_shielding_db,
            tx_power_dbm=-15.0,
        ).validate()
    if scenario == "nominal":
        return H4EnvelopeParams(
            scenario="nominal",
            carrier_freq_ghz=carrier_freq_ghz,
            stage_shielding_db=75.0 if stage_shielding_db is None else stage_shielding_db,
        ).validate()
    if scenario == "conservative":
        return H4EnvelopeParams(
            scenario="conservative",
            mmi_coupler_um2=1_000.0,
            snspd_detector_um2=1_000.0,
            mzi_switch_cell_um2=15_000.0,
            routing_area_multiplier=4.0,
            switch_static_power_w=100e-9,
            snspd_bias_readout_w_at_4k=50e-6,
            winoc_energy_per_bit_j=5.0e-12,
            winoc_standby_power_w_per_ch=1.5e-3,
            carrier_freq_ghz=carrier_freq_ghz,
            stage_shielding_db=65.0 if stage_shielding_db is None else stage_shielding_db,
            tx_power_dbm=-5.0,
        ).validate()
    raise ValueError(f"Unknown scenario: {scenario!r}")


def mesh_edge_count(mesh_side: int) -> int:
    """Exact nearest-neighbor undirected edge count E = 2 * s * (s - 1) = 2 * (N - sqrt(N))."""
    if mesh_side < 2:
        raise ValueError(f"mesh_side must be >= 2, got {mesh_side}")
    edges = 2 * mesh_side * (mesh_side - 1)
    n_cores = mesh_side * mesh_side
    if edges != 2 * (n_cores - mesh_side):
        raise AssertionError("Grid edge count identity failed")
    return edges


def _tile_cluster_edge_counts(mesh_side: int, tile_size: int = 2) -> list[int]:
    if tile_size < 1:
        raise ValueError(f"tile_size must be >= 1, got {tile_size}")
    clusters: dict[tuple[int, int], int] = defaultdict(int)
    edges = mesh_edges(mesh_side)
    for a, _b in edges:
        cid = (a[0] // tile_size, a[1] // tile_size)
        clusters[cid] += 1
    counts = [clusters[k] for k in sorted(clusters)]
    if sum(counts) != mesh_edge_count(mesh_side):
        raise AssertionError("Tile partition does not conserve mesh edges")
    return counts


def _switch_stages(num_links: int, num_servers: int) -> int:
    radix = max(num_links, num_servers)
    if radix < 2:
        return 0
    return math.ceil(math.log2(radix))


def _dual_arm_benes_mzi_cells(num_links: int, num_servers: int) -> tuple[int, int]:
    """Return (k_stages, num_2x2_mzi_cells) for a dual-arm rearrangeable Benes switch plane."""
    radix = max(num_links, num_servers)
    if radix < 2 or num_servers <= 0:
        return 0, 0
    k_stages = _switch_stages(num_links, num_servers)
    # Single-arm Benes network: (2 * k_stages - 1) stages of ceil(radix / 2) 2x2 cells.
    # Dual-arm Barrett-Kok coincidence requires switching both photon arms -> factor 2.
    cells_per_arm = math.ceil(radix / 2) * max(1, 2 * k_stages - 1)
    return k_stages, 2 * cells_per_arm


def _allocate_cluster_servers(cluster_sizes: list[int], total_tier1: int) -> list[int]:
    """Deterministic largest-remainder allocation with >= 1 server per tile cluster."""
    num_clusters = len(cluster_sizes)
    if total_tier1 < num_clusters:
        raise ValueError(f"total_tier1 ({total_tier1}) must be >= num_clusters ({num_clusters})")
    total_edges = sum(cluster_sizes)
    base = [1] * num_clusters
    remaining = total_tier1 - num_clusters
    if remaining == 0:
        return base
    raw = [remaining * (c / total_edges) for c in cluster_sizes]
    floors = [int(math.floor(x)) for x in raw]
    alloc = [b + f for b, f in zip(base, floors)]
    leftover = total_tier1 - sum(alloc)
    remainders = sorted(
        range(num_clusters),
        key=lambda i: (-(raw[i] - floors[i]), -cluster_sizes[i], i),
    )
    for idx in remainders[:leftover]:
        alloc[idx] += 1
    if sum(alloc) != total_tier1:
        raise AssertionError("Cluster server conservation failed")
    return alloc


def compute_siph_bsm_area_mm2(
    mesh_side: int,
    architecture: str,
    params: H4EnvelopeParams,
    *,
    capacity_multiplier: int = 2,
    tile_size: int = 2,
) -> dict[str, float | int | str | bool]:
    """Unit-checked SiPh/TFLN BSM + Benes/tile optical-switch footprint in mm^2.

    Explicitly divides um^2 by UM2_PER_MM2 (1,000,000.0) and enforces exact
    E = 2 * mesh_side * (mesh_side - 1) nearest-neighbor mesh edges.
    """
    params.validate()
    if architecture not in VALID_ARCHITECTURES:
        raise ValueError(f"Unknown architecture: {architecture!r}")
    if capacity_multiplier < 1:
        raise ValueError(f"capacity_multiplier must be >= 1, got {capacity_multiplier}")

    num_cores = mesh_side * mesh_side
    num_edges = mesh_edge_count(mesh_side)
    s_total = capacity_multiplier * num_edges

    # Per-BSM unit: 1 MMI 2x2 coupler + 2 waveguide-integrated SNSPD detectors.
    mmi_area_um2 = s_total * params.mmi_coupler_um2
    total_detectors = 2 * s_total
    detector_area_um2 = total_detectors * params.snspd_detector_um2
    bsm_active_um2 = mmi_area_um2 + detector_area_um2

    # Unit-checked single-detector-per-edge reference (24 * 600 um^2 == 0.0144 mm^2 on 4x4 nominal).
    single_detector_per_edge_um2 = num_edges * params.snspd_detector_um2
    single_detector_per_edge_mm2 = single_detector_per_edge_um2 / UM2_PER_MM2

    cluster_sizes = _tile_cluster_edge_counts(mesh_side, tile_size=tile_size)
    num_clusters = len(cluster_sizes)

    if architecture == "pure_per_link":
        tier0_servers = s_total
        tier1_servers = 0
        global_servers = 0
        switch_stages_max = 0
        num_mzi_cells = 0
    elif architecture == "pure_global_pool":
        tier0_servers = 0
        tier1_servers = 0
        global_servers = s_total
        switch_stages_max, num_mzi_cells = _dual_arm_benes_mzi_cells(num_edges, s_total)
    elif architecture == "pure_regional_pool":
        tier0_servers = 0
        tier1_servers = s_total
        global_servers = 0
        per_cluster = [capacity_multiplier * c for c in cluster_sizes]
        switch_stages_max = 0
        num_mzi_cells = 0
        for edge_cnt, srv_cnt in zip(cluster_sizes, per_cluster):
            k_st, cells = _dual_arm_benes_mzi_cells(edge_cnt, srv_cnt)
            switch_stages_max = max(switch_stages_max, k_st)
            num_mzi_cells += cells
    else:  # tiered_hybrid
        if capacity_multiplier == 2:
            tier0_servers = num_edges
            tier1_servers = num_edges
            per_cluster = list(cluster_sizes)
        else:
            tier0_servers = s_total // 2
            tier1_servers = s_total - tier0_servers
            per_cluster = _allocate_cluster_servers(cluster_sizes, tier1_servers)
        global_servers = 0
        switch_stages_max = 0
        num_mzi_cells = 0
        for edge_cnt, srv_cnt in zip(cluster_sizes, per_cluster):
            k_st, cells = _dual_arm_benes_mzi_cells(edge_cnt, srv_cnt)
            switch_stages_max = max(switch_stages_max, k_st)
            num_mzi_cells += cells

    if tier0_servers + tier1_servers + global_servers != s_total:
        raise AssertionError("BSM server conservation violated in physical envelope")

    switch_active_um2 = num_mzi_cells * params.mzi_switch_cell_um2
    total_active_um2 = bsm_active_um2 + switch_active_um2
    total_routed_um2 = total_active_um2 * params.routing_area_multiplier

    mmi_area_mm2 = mmi_area_um2 / UM2_PER_MM2
    detector_area_mm2 = detector_area_um2 / UM2_PER_MM2
    bsm_active_mm2 = bsm_active_um2 / UM2_PER_MM2
    switch_active_mm2 = switch_active_um2 / UM2_PER_MM2
    total_active_mm2 = total_active_um2 / UM2_PER_MM2
    total_routed_mm2 = total_routed_um2 / UM2_PER_MM2
    area_per_core_mm2 = total_routed_mm2 / num_cores
    reticle_fraction = total_routed_mm2 / STANDARD_RETICLE_MM2

    return {
        "evidence_class": "EC-6",
        "scenario": params.scenario,
        "mesh_side": mesh_side,
        "num_cores": num_cores,
        "num_edges": num_edges,
        "architecture": architecture,
        "capacity_multiplier": capacity_multiplier,
        "total_bsm_servers": s_total,
        "tier0_servers": tier0_servers,
        "tier1_servers": tier1_servers,
        "global_servers": global_servers,
        "tile_size": tile_size,
        "num_clusters": num_clusters,
        "switch_stages_max": switch_stages_max,
        "num_mzi_cells": num_mzi_cells,
        "total_detectors": total_detectors,
        "um2_per_mm2": UM2_PER_MM2,
        "single_detector_per_edge_mm2": single_detector_per_edge_mm2,
        "mmi_area_mm2": mmi_area_mm2,
        "detector_area_mm2": detector_area_mm2,
        "bsm_active_mm2": bsm_active_mm2,
        "switch_active_mm2": switch_active_mm2,
        "total_active_mm2": total_active_mm2,
        "total_routed_mm2": total_routed_mm2,
        "area_per_core_mm2": area_per_core_mm2,
        "reticle_area_mm2": STANDARD_RETICLE_MM2,
        "reticle_fraction": reticle_fraction,
        "fits_single_reticle": bool(total_routed_mm2 <= STANDARD_RETICLE_MM2),
    }


def compute_cryo_thermal_budget(
    mesh_side: int,
    radio_channels: int,
    aggregate_bitrate_bps: float,
    params: H4EnvelopeParams,
    *,
    rf_stage: str = "4K",
    switch_tech: str = "piezo_eo",
    switch_stage: str = "20mK",
    architecture: str = "tiered_hybrid",
    capacity_multiplier: int = 2,
    tile_size: int = 2,
) -> dict[str, Any]:
    """Compute multi-stage cryogenic thermal load (W), utilization vs STAGE_COOLING_CAPACITY_W,
    overall feasibility flag, and maximum feasible core ceilings at 4 K and 20 mK.
    """
    params.validate()
    if mesh_side < 2:
        raise ValueError(f"mesh_side must be >= 2, got {mesh_side}")
    if radio_channels < 1:
        raise ValueError(f"radio_channels must be >= 1, got {radio_channels}")
    if not math.isfinite(aggregate_bitrate_bps) or aggregate_bitrate_bps < 0.0:
        raise ValueError(f"aggregate_bitrate_bps must be finite and >= 0, got {aggregate_bitrate_bps}")
    if rf_stage not in VALID_STAGES:
        raise ValueError(f"Unknown rf_stage: {rf_stage!r}")
    if switch_stage not in VALID_STAGES:
        raise ValueError(f"Unknown switch_stage: {switch_stage!r}")
    if switch_tech not in VALID_SWITCH_TECHS:
        raise ValueError(f"Unknown switch_tech: {switch_tech!r}")

    scen_idx = SCENARIO_INDEX[params.scenario]
    capacities = {stage: vals[scen_idx] for stage, vals in STAGE_COOLING_CAPACITY_W.items()}

    area = compute_siph_bsm_area_mm2(
        mesh_side,
        architecture,
        params,
        capacity_multiplier=capacity_multiplier,
        tile_size=tile_size,
    )
    num_cores = int(area["num_cores"])
    num_mzi_cells = int(area["num_mzi_cells"])
    total_detectors = int(area["total_detectors"])

    # Passive optical fiber / coax thermalization loads per core (Krinner et al. 2019 scales).
    passive_per_core_w = {
        "20mK": 50e-9,    # 50 nW/core passive optical waveguide/coax thermal leak
        "100mK": 1.0e-6,  # 1 uW/core cold-plate attenuation & thermal anchoring
        "1K": 50e-6,      # 50 uW/core still-stage fiber/coax feedthroughs
        "4K": 0.5e-3,     # 0.5 mW/core 4 K pulse-tube line thermalization
    }

    loads_w: dict[str, float] = {
        stage: num_cores * p_core for stage, p_core in passive_per_core_w.items()
    }

    # Optical switch dissipation (piezo/EO capacitive vs thermo-optic heaters).
    per_cell_switch_w = (
        params.switch_static_power_w if switch_tech == "piezo_eo" else THERMO_OPTIC_SWITCH_POWER_W
    )
    switch_total_w = num_mzi_cells * per_cell_switch_w
    loads_w[switch_stage] += switch_total_w

    # SNSPD optical/bias cold-stage dissipation (~1 uW/detector at 1 K) + 4 K cryo readout amps.
    snspd_1k_w = total_detectors * 1.0e-6
    snspd_4k_readout_w = total_detectors * params.snspd_bias_readout_w_at_4k
    loads_w["1K"] += snspd_1k_w
    loads_w["4K"] += snspd_4k_readout_w

    # Cryo-CMOS WiNoC transceiver power: per-core endpoint standby + channel bank + dynamic bit energy.
    rf_standby_w = (num_cores + radio_channels) * params.winoc_standby_power_w_per_ch
    rf_dynamic_w = aggregate_bitrate_bps * params.winoc_energy_per_bit_j
    rf_total_w = rf_standby_w + rf_dynamic_w
    loads_w[rf_stage] += rf_total_w

    utilization = {stage: loads_w[stage] / capacities[stage] for stage in STAGE_COOLING_CAPACITY_W}
    stage_feasible = {stage: bool(loads_w[stage] <= capacities[stage]) for stage in STAGE_COOLING_CAPACITY_W}
    violated_stages = [stage for stage in ("20mK", "100mK", "1K", "4K") if not stage_feasible[stage]]
    feasible = len(violated_stages) == 0

    # Analytical marginal per-core power coefficients for asymptotic core-ceiling estimates.
    # For 2D mesh, E ~ 2*N => detectors = 4*capacity_multiplier*N (for S=cap*E, 2 detectors/BSM).
    detectors_per_core = 2.0 * capacity_multiplier * 2.0
    mzi_per_core = num_mzi_cells / float(num_cores)

    # 4 K ceiling (holding current aggregate dynamic RF + channel LO fixed, scaling core count N):
    fixed_4k_w = (radio_channels * params.winoc_standby_power_w_per_ch + rf_dynamic_w) if rf_stage == "4K" else 0.0
    per_core_4k_w = (
        passive_per_core_w["4K"]
        + detectors_per_core * params.snspd_bias_readout_w_at_4k
        + (params.winoc_standby_power_w_per_ch if rf_stage == "4K" else 0.0)
        + (mzi_per_core * per_cell_switch_w if switch_stage == "4K" else 0.0)
    )
    avail_4k_w = capacities["4K"] - fixed_4k_w
    n_max_cores_4k = max(0, int(math.floor(avail_4k_w / per_core_4k_w))) if avail_4k_w > 0.0 else 0

    # 20 mK ceiling:
    fixed_20mk_w = (radio_channels * params.winoc_standby_power_w_per_ch + rf_dynamic_w) if rf_stage == "20mK" else 0.0
    per_core_20mk_w = (
        passive_per_core_w["20mK"]
        + (params.winoc_standby_power_w_per_ch if rf_stage == "20mK" else 0.0)
        + (mzi_per_core * per_cell_switch_w if switch_stage == "20mK" else 0.0)
    )
    avail_20mk_w = capacities["20mK"] - fixed_20mk_w
    n_max_cores_20mk = max(0, int(math.floor(avail_20mk_w / per_core_20mk_w))) if avail_20mk_w > 0.0 else 0

    return {
        "evidence_class": "EC-6",
        "scenario": params.scenario,
        "mesh_side": mesh_side,
        "num_cores": num_cores,
        "architecture": architecture,
        "capacity_multiplier": capacity_multiplier,
        "radio_channels": radio_channels,
        "aggregate_bitrate_bps": aggregate_bitrate_bps,
        "rf_stage": rf_stage,
        "switch_tech": switch_tech,
        "switch_stage": switch_stage,
        "stage_capacities_w": capacities,
        "stage_loads_w": loads_w,
        "stage_utilization": utilization,
        "stage_feasible": stage_feasible,
        "violated_stages": violated_stages,
        "feasible": feasible,
        "breakdown_w": {
            "rf_standby_w": rf_standby_w,
            "rf_dynamic_w": rf_dynamic_w,
            "rf_total_w": rf_total_w,
            "switch_total_w": switch_total_w,
            "snspd_1k_w": snspd_1k_w,
            "snspd_4k_readout_w": snspd_4k_readout_w,
        },
        "n_max_cores_4k": n_max_cores_4k,
        "n_max_cores_20mk": n_max_cores_20mk,
        "n_max_cores": min(n_max_cores_4k, n_max_cores_20mk),
    }


def compute_rf_emi_margin(
    params: H4EnvelopeParams,
    *,
    separation_mm: float = 10.0,
) -> dict[str, Any]:
    """Evaluate carrier frequency vs Al Cooper-pair breaking threshold (2*Delta_Al/h = 87.05 GHz),
    spectral separation from 5 GHz transmons, Friis/cavity path loss, leaked power at 20 mK,
    AC Stark shift upper bound, and shielding compliance.
    """
    params.validate()
    if not math.isfinite(separation_mm) or separation_mm <= 0.0:
        raise ValueError(f"separation_mm must be finite and positive, got {separation_mm}")

    freq_hz = params.carrier_freq_ghz * 1e9
    exact_al_gap_ghz = (2.0 * AL_GAP_EV * ELEMENTARY_CHARGE_C / PLANCK_H_J_S) / 1e9
    sub_gap = bool(params.carrier_freq_ghz < AL_COOPER_PAIR_GAP_GHZ)
    gap_margin_ghz = AL_COOPER_PAIR_GAP_GHZ - params.carrier_freq_ghz
    spectral_ratio_to_transmon = params.carrier_freq_ghz / TRANSMON_FREQ_GHZ

    wavelength_m = SPEED_OF_LIGHT_M_S / freq_hz
    d_m = separation_mm * 1e-3
    fspl_db = 20.0 * math.log10(4.0 * math.pi * d_m / wavelength_m)
    # Conservative metallic-cryostat cavity reflection enhancement (reduces effective path loss by 6 dB).
    cavity_reflection_gain_db = 6.0
    effective_path_loss_db = max(0.0, fspl_db - cavity_reflection_gain_db)

    leaked_power_dbm = params.tx_power_dbm - effective_path_loss_db - params.stage_shielding_db
    leaked_power_w = 1e-3 * (10.0 ** (leaked_power_dbm / 10.0))

    # Conservative far-detuned AC Stark shift upper bound on a 5 GHz transmon:
    # V_rms = sqrt(P_leak * Z0) with Z0 = 50 ohm; parasitic pad coupling fraction eta_c = 1e-3;
    # Rabi drive amplitude Omega_d / (2*pi) = e * (eta_c * V_rms) / h;
    # AC Stark shift delta_f = (Omega_d / 2*pi)^2 / (2 * |f_c - f_q|).
    z0_ohm = 50.0
    parasitic_coupling = 1.0e-3
    v_rms_v = math.sqrt(leaked_power_w * z0_ohm)
    rabi_drive_hz = (ELEMENTARY_CHARGE_C * parasitic_coupling * v_rms_v) / PLANCK_H_J_S
    detuning_hz = abs(params.carrier_freq_ghz - TRANSMON_FREQ_GHZ) * 1e9
    ac_stark_shift_hz = (
        (rabi_drive_hz**2) / (2.0 * detuning_hz) if detuning_hz > 0.0 else float("inf")
    )

    # Compliance policy:
    # - Sub-gap (< 87.05 GHz): single photons cannot directly break Al Cooper pairs;
    #   requires >= 60 dB inter-stage shielding (Krinner 2019) and leaked power <= -95 dBm.
    # - Super-gap (>= 87.05 GHz): single photons directly break Al Cooper pairs into quasiparticles;
    #   requires >= 85 dB light-tight cryogenic shielding and leaked power <= -125 dBm (or Nb/TiN qubits).
    if sub_gap:
        required_shielding_db = 60.0
        max_leaked_dbm = -95.0
    else:
        required_shielding_db = 85.0
        max_leaked_dbm = -125.0

    shielding_compliant = bool(
        params.stage_shielding_db >= required_shielding_db and leaked_power_dbm <= max_leaked_dbm
    )

    return {
        "evidence_class": "EC-6",
        "scenario": params.scenario,
        "carrier_freq_ghz": params.carrier_freq_ghz,
        "al_cooper_pair_gap_ghz": AL_COOPER_PAIR_GAP_GHZ,
        "exact_al_gap_ghz": exact_al_gap_ghz,
        "sub_gap": sub_gap,
        "gap_margin_ghz": gap_margin_ghz,
        "transmon_freq_ghz": TRANSMON_FREQ_GHZ,
        "spectral_ratio_to_transmon": spectral_ratio_to_transmon,
        "separation_mm": separation_mm,
        "wavelength_mm": wavelength_m * 1e3,
        "fspl_db": fspl_db,
        "cavity_reflection_gain_db": cavity_reflection_gain_db,
        "effective_path_loss_db": effective_path_loss_db,
        "tx_power_dbm": params.tx_power_dbm,
        "stage_shielding_db": params.stage_shielding_db,
        "required_shielding_db": required_shielding_db,
        "max_leaked_dbm_threshold": max_leaked_dbm,
        "leaked_power_dbm": leaked_power_dbm,
        "leaked_power_w": leaked_power_w,
        "leaked_v_rms_v": v_rms_v,
        "rabi_drive_hz": rabi_drive_hz,
        "ac_stark_shift_hz": ac_stark_shift_hz,
        "shielding_compliant": shielding_compliant,
        "er_ion_optical_detuning_note": (
            "Er3+:CaWO4 telecom optical transition (~195 THz) is off-resonant from 60-140 GHz RF; "
            "Zeeman spin sublevels (~1-10 GHz) remain shielded by the 4 K / 100 mK enclosure."
        ),
    }


def run_physical_envelope_sweep() -> dict[str, Any]:
    """Deterministic EC-6 sweep across N in {16, 64, 256, 1024} x {optimistic, nominal, conservative}
    x photonic BSM architectures x thermal staging regimes x sub-gap/super-gap RF bands.
    """
    mesh_sides = (4, 8, 16, 32)
    scenarios = ("optimistic", "nominal", "conservative")
    architectures = ("pure_per_link", "pure_global_pool", "pure_regional_pool", "tiered_hybrid")

    area_records: list[dict[str, Any]] = []
    for scenario in scenarios:
        params = preset_envelope_params(scenario)
        for side in mesh_sides:
            for cap_mult in (1, 2):
                for arch in architectures:
                    area_records.append(
                        compute_siph_bsm_area_mm2(
                            side,
                            arch,
                            params,
                            capacity_multiplier=cap_mult,
                            tile_size=2,
                        )
                    )

    thermal_configs = (
        ("4K_piezo", "4K", "piezo_eo", "20mK"),
        ("4K_piezo_1K_photonic_plane", "4K", "piezo_eo", "1K"),
        ("20mK_rf_rejected", "20mK", "piezo_eo", "20mK"),
        ("20mK_thermo_optic_rejected", "4K", "thermo_optic", "20mK"),
    )
    thermal_records: list[dict[str, Any]] = []
    for scenario in scenarios:
        params = preset_envelope_params(scenario)
        for side in mesh_sides:
            num_cores = side * side
            # Scaled aggregate classical WiNoC traffic: 0.5 Gbps/core active peak across C=8 channels
            agg_bps = num_cores * 0.5e9
            for label, rf_stage, switch_tech, switch_stage in thermal_configs:
                rec = compute_cryo_thermal_budget(
                    side,
                    radio_channels=8,
                    aggregate_bitrate_bps=agg_bps,
                    params=params,
                    rf_stage=rf_stage,
                    switch_tech=switch_tech,
                    switch_stage=switch_stage,
                    architecture="tiered_hybrid",
                    capacity_multiplier=2,
                    tile_size=2,
                )
                rec["config_label"] = label
                thermal_records.append(rec)

    rf_records: list[dict[str, Any]] = []
    for scenario in scenarios:
        for band_label, freq_ghz in (("60GHz_subgap", 60.0), ("140GHz_supergap", 140.0)):
            params = preset_envelope_params(scenario, carrier_freq_ghz=freq_ghz)
            rec = compute_rf_emi_margin(params, separation_mm=10.0)
            rec["band_label"] = band_label
            rf_records.append(rec)

    return {
        "schema_version": "2.0",
        "evidence_class": "EC-6",
        "trl_bound": "TRL <= 4 (analytical engineering envelope only)",
        "um2_per_mm2": UM2_PER_MM2,
        "al_cooper_pair_gap_ghz": AL_COOPER_PAIR_GAP_GHZ,
        "standard_reticle_mm2": STANDARD_RETICLE_MM2,
        "stage_cooling_capacity_w": {k: list(v) for k, v in STAGE_COOLING_CAPACITY_W.items()},
        "corpus_citations": list(CORPUS_CITATIONS),
        "default_params": asdict(H4EnvelopeParams()),
        "area_sweep": area_records,
        "thermal_sweep": thermal_records,
        "rf_emi_sweep": rf_records,
    }
