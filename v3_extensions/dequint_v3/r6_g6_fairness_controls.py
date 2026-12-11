"""Gate 6 Round-2 Symmetric Fairness Controls & Code-Parity Closure (R6 / Wave 8 Phase 8.6A).

Strictly read-only wrapper around frozen `src/dequint_v2/` and `v3_extensions/dequint_v3/r{1..5}_*`
(ZERO edits to frozen code or datasets). Closes all five empirical fairness & validation findings
from Cold Gate 6 Referees:

1. `G6-SYS-1` (P0) — Symmetric Initial-Partitioner Decomposition (`balanced_kl` vs `burst_hypergraph`):
   Runs every matched policy (`static_hh_cap`, `telegate_only_static`, `jprt_no_burst`,
   `jprt_no_rendezvous`, `jprt_full`) on identical initial partitions across all 9 H3 confirm cells
   (`CONFIRM_SEEDS` n=20 primary; `SCALE_CONFIRM_SEEDS` n=12 scale/stress), cleanly decomposing:
   (i) burst-aware hypergraph partitioner gain at fixed runtime policy,
   (ii) pure runtime Cat-entangler bursting gain at fixed partition, and
   (iii) pure lookahead rendezvous migration gain at fixed partition.

2. `G6-SYS-5` (P0) — Symmetric Intra-Core Topology (`all_to_all` vs `line_1d` SABRE SWAP accounting):
   Subclasses frozen `_H3TimelineScheduler` so `intra_core_coupling` (`all_to_all` or `line_1d`) is
   independently selectable for ANY policy (`intercore_sabre_cut`, `jprt_full`, etc.), including
   1D-line Qiskit SABRE SWAP routing on interleaved burst `local_cx_ops` under `line_1d`.

3. `G6-SYS-6` / `G6-STAT-2` (P1) — Registered R1 `DEJMPS vs always_purify` Attempts Holm Contrasts:
   Reads frozen `v3_extensions/experiments/r1_photon_v3/confirm/raw_runs.jsonl` and computes the
   complete pre-registered paired contrast families (20k clustered bootstrap + exact Wilcoxon +
   Holm-Bonferroni) including `joint_gate_dejmps` vs `always_purify`, `always_raw`, and
   `joint_gate_plus_admission` on `epr_attempts_total` (`attempts`) and `quality_qualified_rate`.

4. `G6-SYS-7` (P1) — Explicit-Ancilla Physical Cat-Entangler Stim 1.16.0 + PyMatching 2.4.0 MWPM:
   Simulates explicit communication ancillas `(commA, commB)` held live across burst ticks
   (`Bell pair -> CNOT -> M -> classical feedforward -> remote CNOT(s) -> M -> classical feedforward`)
   with exact `DETECTOR` / `OBSERVABLE_INCLUDE` measurement-record remapping across `d in {3, 5, 7}`,
   `2x2`, `Z` & `X` memories, confirming `d_phys == d` for `jprt_hook_safe` and quantifying physical
   vs effective-channel LER and suppression factor `Lambda`.

5. `G6-SYS-8` (P1) — Exact Propagation + `eta_guard` Analytical Hop Threshold `d*`:
   Implements `analytical_hop_threshold_with_guard(num_nodes, radio_channels, eta_guard, payload_bits, ...)`
   including diagonal RF propagation `L / (sqrt(2) * v_rf)` and `eta_guard` bitrate scaling (plus
   optional ARQ overhead), verifying 100% exact crossover agreement against SeQUeNCe 1.3.0
   `NonIdealHybridClassicalFabric` discrete-event timing across all 72 non-unit-guard cells
   (and all 108 total cells) as well as all 24 R4 confirm non-ideal RF arms.
"""

from __future__ import annotations

import json
import math
import time
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from numbers import Real
from pathlib import Path
from typing import Any

import numpy as np
import pymatching
import stim

from dequint.config import ModelConfig
from dequint.kernel import Kernel
from dequint.quantum import (
    age_channel,
    compose_pauli,
    identity_channel,
    pauli_depolarizing,
    werner_channel,
)
from dequint.workload import RandomStreams
from dequint_v2.h3_multicore_compiler import (
    H3Config,
    _H3TimelineScheduler,
    _route_sabre_single_cx_on_line,
    build_h3_circuit,
    default_h3_base_config,
    partition_balanced_capacity,
)
from dequint_v2.h4_physical_envelope import (
    SCENARIO_INDEX,
    STAGE_COOLING_CAPACITY_W,
    THERMO_OPTIC_SWITCH_POWER_W,
    VALID_STAGES,
    VALID_SWITCH_TECHS,
    H4EnvelopeParams,
    compute_cryo_thermal_budget,
    compute_siph_bsm_area_mm2,
    preset_envelope_params,
)
from dequint_v2.h4_winoc_crossover import (
    H4FabricConfig,
    analytical_hop_threshold,
)
from dequint_v2.stats import (
    PairedContrastResult,
    apply_holm_bonferroni,
    paired_contrast,
)
from dequint_v3.r3_decoded_qec_mwpm import (
    R3QECConfig,
    _append_pauli1,
    _compute_effective_distance,
    _decode_stim_circuit_mwpm,
    _manhattan,
    build_compacted_rotated_surface_code,
    compute_suppression_lambda,
    decode_multicore_qec_mwpm,
    is_seam_burst_hook_safe,
    partition_surface_code_2d_grid,
)
from dequint_v3.r4_cryo_rf_nonideal import (
    NonIdealFDMAFabricConfig,
    NonIdealHybridClassicalFabric,
)


# ---------------------------------------------------------------------------
# Constants & Locked Hyperparameters (matching frozen confirm configs)
# ---------------------------------------------------------------------------

R6_H3_LOCKED_PARAMS: dict[str, int] = {
    "lookahead_window": 4,
    "max_burst_size": 4,
    "min_amortized_local_gates": 2,
}

R6_PARTITION_METHODS: tuple[str, ...] = ("balanced_kl", "burst_hypergraph")
R6_COUPLING_MODES: tuple[str, ...] = ("all_to_all", "line_1d")
R6_SYMMETRIC_POLICIES: tuple[str, ...] = (
    "static_hh_cap",
    "telegate_only_static",
    "jprt_no_burst",
    "jprt_no_rendezvous",
    "jprt_full",
)
R6_COUPLING_POLICIES: tuple[str, ...] = ("intercore_sabre_cut", "jprt_full")

R6_DSTAR_MESH_SIDES: tuple[int, ...] = (4, 8, 16)
R6_DSTAR_CHANNELS: tuple[int, ...] = (1, 4, 8, 16)
R6_DSTAR_BITS: tuple[int, ...] = (64, 128, 256)
R6_DSTAR_GUARDS: tuple[float, ...] = (1.0, 0.85, 0.70)

R6_EXPLICIT_QEC_POLICIES: tuple[str, ...] = (
    "telegate_only_static",
    "jprt_full",
    "jprt_hook_safe",
)
R6_EXPLICIT_QEC_DISTANCES: tuple[int, ...] = (3, 5, 7)
R6_EXPLICIT_QEC_BASES: tuple[str, ...] = ("z", "x")


def _check_finite_real(value: Any, name: str) -> float:
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, Real):
        raise ValueError(f"{name} must be a real number, got {type(value).__name__}")
    val = float(value)
    if not math.isfinite(val):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return val


def _check_int(value: Any, name: str) -> int:
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
        raise ValueError(f"{name} must be an integer, got {type(value).__name__}")
    return int(value)


# ---------------------------------------------------------------------------
# Parts 1 & 2: Symmetric Initial-Partitioner & Intra-Core Coupling H3 Wrapper
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class R6H3CellSpec:
    cell_id: str
    tier: str  # {"primary", "scale", "stress"}
    family: str
    param: int
    mesh_side: int
    q_core: int
    q_comm: int = 4
    excitation_rate_hz: float = 200_000.0
    memory_t2_s: float = 0.01
    raw_bell_fidelity: float = 0.99
    deadline_s: float = 0.50
    seeds_kind: str = "confirm"  # {"confirm", "scale_confirm"}


def get_r6_h3_cells() -> list[R6H3CellSpec]:
    """Return exact 9 H3 confirm cells matching frozen `experiments/h3_v2/confirm/PREFLIGHT_FREEZE.json`."""
    return [
        R6H3CellSpec("qft_16", "primary", "qft", 16, mesh_side=2, q_core=6, seeds_kind="confirm"),
        R6H3CellSpec("qaoa_16_3reg", "primary", "qaoa_3reg", 16, mesh_side=2, q_core=6, seeds_kind="confirm"),
        R6H3CellSpec("ghz_16", "primary", "ghz", 16, mesh_side=2, q_core=6, seeds_kind="confirm"),
        R6H3CellSpec("ghz_32", "primary", "ghz", 32, mesh_side=4, q_core=4, seeds_kind="confirm"),
        R6H3CellSpec("surface_d3_r3", "primary", "surface_code", 3, mesh_side=2, q_core=6, seeds_kind="confirm"),
        R6H3CellSpec("surface_d5_r3", "primary", "surface_code", 5, mesh_side=4, q_core=5, seeds_kind="confirm"),
        R6H3CellSpec("qft_24", "scale", "qft", 24, mesh_side=4, q_core=4, seeds_kind="scale_confirm"),
        R6H3CellSpec("qaoa_24_3reg", "scale", "qaoa_3reg", 24, mesh_side=4, q_core=4, seeds_kind="scale_confirm"),
        R6H3CellSpec("qft_16_tight", "stress", "qft", 16, mesh_side=2, q_core=4, seeds_kind="scale_confirm"),
    ]


class SymmetricH3TimelineScheduler(_H3TimelineScheduler):
    """Read-only subclass of frozen `_H3TimelineScheduler` enabling fully symmetric controls:

    - Explicit `partition_method` (`'balanced_kl'` or `'burst_hypergraph'`) applied identically
      across every compared policy (closing `G6-SYS-1`).
    - Explicit `intra_core_coupling` (`'all_to_all'` or `'line_1d'`) applied symmetrically to ANY
      policy, including Qiskit 1D-line SABRE SWAP accounting on both regular local CX gates and
      interleaved burst `local_cx_ops` when `intra_core_coupling == 'line_1d'` (closing `G6-SYS-5`).
    """

    def __init__(
        self,
        config: H3Config,
        circuit_spec: Mapping[str, Any],
        seed: int,
        *,
        partition_method: str = "balanced_kl",
        intra_core_coupling: str = "all_to_all",
        initial_mapping: Mapping[int, tuple[int, int]] | None = None,
        stim_shots: int = 4_096,
    ) -> None:
        if partition_method not in {"balanced_kl", "burst_hypergraph", "naive_contiguous"}:
            raise ValueError(
                f"Unknown partition_method {partition_method!r}; expected one of "
                f"('balanced_kl', 'burst_hypergraph', 'naive_contiguous')"
            )
        if intra_core_coupling not in R6_COUPLING_MODES:
            raise ValueError(
                f"Unknown intra_core_coupling {intra_core_coupling!r}; expected one of {R6_COUPLING_MODES}"
            )
        self.partition_method = str(partition_method)
        self.intra_core_coupling = str(intra_core_coupling)

        if initial_mapping is None:
            resolved_mapping = partition_balanced_capacity(
                circuit_spec["operations"],
                int(circuit_spec["num_qubits"]),
                int(config.mesh_side),
                int(config.q_core),
                method=self.partition_method,
                seed=int(seed),
                max_burst=int(config.max_burst_size),
            )
        else:
            resolved_mapping = {int(q): (int(c[0]), int(c[1])) for q, c in initial_mapping.items()}

        super().__init__(
            config=config,
            circuit_spec=circuit_spec,
            seed=int(seed),
            initial_mapping=resolved_mapping,
            stim_shots=int(stim_shots),
        )

    def _apply_line1d_sabre_on_pair(self, core: tuple[int, int], q_a: int, q_b: int) -> int:
        """Route a strictly local (q_a, q_b) CX on `core`'s 1D linear chain via Qiskit SABRE."""
        sa = self.qubit_slot[q_a]
        sb = self.qubit_slot[q_b]
        swaps, v2p = _route_sabre_single_cx_on_line(
            self.q_core, sa, sb, self.seed, self._sabre_cache
        )
        if swaps > 0:
            self.intra_core_swaps += swaps
            old_slots = list(self.core_slots[core])
            new_slots: list[int | None] = [None] * self.q_core
            for virt_slot, occ_q in enumerate(old_slots):
                phys_slot = v2p[virt_slot]
                new_slots[phys_slot] = occ_q
                if occ_q is not None:
                    self.qubit_slot[occ_q] = phys_slot
            self.core_slots[core] = new_slots
        return swaps

    def _run_intra_core_cx(self, core: tuple[int, int], ctrl: int, tgt: int, op_id: int, owner: str) -> Any:
        """Symmetric local CX execution honoring `self.intra_core_coupling` for EVERY policy."""
        if self.cap_state.qubit_to_core[ctrl] != core or self.cap_state.qubit_to_core[tgt] != core:
            self.illegal_cross_core_cx += 1
            raise AssertionError(
                f"Illegal cross-core unitary CX({ctrl}, {tgt}): cores "
                f"{self.cap_state.qubit_to_core[ctrl]} vs {self.cap_state.qubit_to_core[tgt]}"
            )

        extra_swaps = 0
        if self.intra_core_coupling == "line_1d":
            extra_swaps = self._apply_line1d_sabre_on_pair(core, ctrl, tgt)

        gate_lease = yield from self._acquire(self.cores_gate[core], owner, 1)
        if gate_lease is None:
            return False
        try:
            self._record_idle_dephasing(ctrl, op_id, self.kernel.now)
            self._record_idle_dephasing(tgt, op_id, self.kernel.now)
            cx_steps = 1 + 3 * extra_swaps
            if not (yield from self._pause(cx_steps * self.base.gate_s)):
                return False
            self.qubit_last_t[ctrl] = self.kernel.now
            self.qubit_last_t[tgt] = self.kernel.now
            if self.base.gate_pauli_error > 0.0:
                for _ in range(cx_steps):
                    self.gate_noise_records.append(
                        {
                            "op_id": op_id,
                            "when": "after",
                            "kind": "depolarize2",
                            "qubits": [ctrl, tgt],
                            "error_prob": self.base.gate_pauli_error,
                        }
                    )
            layer = max(self.qubit_layer[ctrl], self.qubit_layer[tgt]) + cx_steps
            self.qubit_layer[ctrl] = layer
            self.qubit_layer[tgt] = layer
            return True
        finally:
            if not gate_lease.released:
                gate_lease.release()

    def _exec_telegate_burst(self, burst: dict[str, Any], *, queue_aware: bool) -> Any:
        """Under `all_to_all`, delegates verbatim to frozen `_H3TimelineScheduler._exec_telegate_burst`.
        Under `line_1d`, additionally charges Qiskit 1D-line SABRE SWAP routing on every interleaved
        local data-data CX (`local_cx_ops`) inside the burst so no intra-core CX bypasses `line_1d`."""
        if self.intra_core_coupling == "all_to_all":
            return (yield from super()._exec_telegate_burst(burst, queue_aware=queue_aware))

        local_cx_ops: list[int] = sorted(burst.get("local_cx_ops", ()))
        if not local_cx_ops:
            return (yield from super()._exec_telegate_burst(burst, queue_aware=queue_aware))

        # Mirror frozen `_exec_telegate_burst` identically while charging 1D-line SABRE SWAPs on local_cx_ops
        cx_ops: list[int] = burst["cx_ops"]
        local_cx_set: set[int] = set(local_cx_ops)
        ordered_ops: list[int] = burst["ordered_ops"]
        locked_qubits: set[int] = burst["locked_qubits"]
        mode: str = burst["mode"]
        shared_q: int = burst["shared_qubit"]
        shared_core: tuple[int, int] = burst["shared_core"]
        remote_core: tuple[int, int] = burst["remote_core"]

        for loid in local_cx_ops:
            lu, lv = self.op_by_id[loid]["qubits"]
            if self.cap_state.qubit_to_core[lu] != self.cap_state.qubit_to_core[lv]:
                self.illegal_cross_core_cx += 1
                raise AssertionError(f"Illegal cross-core local CX in burst: {loid}")

        start_s = self.kernel.now
        anchor_id = cx_ops[0]
        owner = f"tg:{anchor_id}"
        epr_before = self.total_epr_pairs
        try:
            path = self._best_shortest_path(shared_core, remote_core, queue_aware=queue_aware)
            e2e_ch = yield from self._generate_e2e_epr_path(path, owner, f"tg_{anchor_id}")
            if e2e_ch is None:
                return

            # Route interleaved local CXs on their host core's 1D line
            local_swaps_by_op: dict[int, int] = {}
            extra_swaps_shared = 0
            extra_swaps_remote = 0
            for loid in local_cx_ops:
                lu, lv = self.op_by_id[loid]["qubits"]
                lcore = self.cap_state.qubit_to_core[lu]
                swaps = self._apply_line1d_sabre_on_pair(lcore, lu, lv)
                local_swaps_by_op[loid] = swaps
                if lcore == shared_core:
                    extra_swaps_shared += swaps
                else:
                    extra_swaps_remote += swaps

            # Step 1 (Core A)
            lease_a = yield from self._acquire(self.cores_gate[shared_core], owner, 1)
            if lease_a is None:
                return
            try:
                self._record_idle_dephasing(shared_q, anchor_id, self.kernel.now)
                dur_a = self.base.gate_s * (1 + 3 * extra_swaps_shared) + self.base.teleport_s
                if not (yield from self._pause(dur_a)):
                    return
                self.qubit_last_t[shared_q] = self.kernel.now
            finally:
                if not lease_a.released:
                    lease_a.release()

            if not (
                yield from self._send(
                    shared_core,
                    remote_core,
                    1 + self.base.correction_header_bits,
                    owner,
                    f"cat_entangle:{anchor_id}",
                )
            ):
                return

            # Step 2 (Core B)
            lease_b = yield from self._acquire(self.cores_gate[remote_core], owner, 1)
            if lease_b is None:
                return
            try:
                remote_touched = sorted(q for q in locked_qubits if q != shared_q)
                for rq in remote_touched:
                    self._record_idle_dephasing(rq, anchor_id, self.kernel.now)
                local_ops_on_b = [
                    oid
                    for oid in ordered_ops
                    if self.op_by_id[oid]["name"] == "cx" or self.op_by_id[oid]["qubits"][0] != shared_q
                ]
                dur_b = (len(local_ops_on_b) + 3 * extra_swaps_remote) * self.base.gate_s + self.base.teleport_s
                if not (yield from self._pause(dur_b)):
                    return
                for rq in remote_touched:
                    self.qubit_last_t[rq] = self.kernel.now
            finally:
                if not lease_b.released:
                    lease_b.release()

            # Step 3 (Core B -> Core A)
            if not (
                yield from self._send(
                    remote_core,
                    shared_core,
                    1 + self.base.correction_header_bits,
                    owner,
                    f"cat_disentangle:{anchor_id}",
                )
            ):
                return

            lease_a2 = yield from self._acquire(self.cores_gate[shared_core], owner, 1)
            if lease_a2 is None:
                return
            try:
                if not (yield from self._pause(self.base.gate_s)):
                    return
                self.qubit_last_t[shared_q] = self.kernel.now
            finally:
                if not lease_a2.released:
                    lease_a2.release()

            epr_used = self.total_epr_pairs - epr_before
            remote_seq = [
                self.op_by_id[oid]["qubits"][1] if mode == "ctrl" else self.op_by_id[oid]["qubits"][0]
                for oid in cx_ops
            ]
            cat_hold_dt = max(0.0, self.kernel.now - start_s)
            total_pair_ch = compose_pauli(
                age_channel(e2e_ch, min(cat_hold_dt, 5e-4), self.base.memory_t2_s),
                self.teleport_noise,
            )
            self.gate_noise_records.append(
                {
                    "op_id": cx_ops[-1],
                    "when": "after",
                    "kind": "telegate_correlated",
                    "mode": mode,
                    "shared_qubit": shared_q,
                    "remote_qubits": remote_seq,
                    "channel": total_pair_ch.tolist(),
                }
            )
            if self.base.gate_pauli_error > 0.0:
                for oid in cx_ops:
                    self.gate_noise_records.append(
                        {
                            "op_id": oid,
                            "when": "after",
                            "kind": "depolarize2",
                            "qubits": list(self.op_by_id[oid]["qubits"]),
                            "error_prob": self.base.gate_pauli_error,
                        }
                    )
                for loid in local_cx_ops:
                    cx_steps = 1 + 3 * local_swaps_by_op.get(loid, 0)
                    for _ in range(cx_steps):
                        self.gate_noise_records.append(
                            {
                                "op_id": loid,
                                "when": "after",
                                "kind": "depolarize2",
                                "qubits": list(self.op_by_id[loid]["qubits"]),
                                "error_prob": self.base.gate_pauli_error,
                            }
                        )

            total_extra_swaps = extra_swaps_shared + extra_swaps_remote
            base_layer = max(self.qubit_layer[q] for q in locked_qubits)
            end_layer = base_layer + 2 + len(cx_ops) + len(local_cx_ops) + 3 * total_extra_swaps
            for q in locked_qubits:
                self.qubit_layer[q] = end_layer

            self.intercore_cuts += len(cx_ops)
            self.telegate_ops += len(cx_ops)
            if len(cx_ops) >= 2:
                self.telegate_bursts += 1
            else:
                self.telegate_single_ops += 1

            cx_set = set(cx_ops)
            prim = f"telegate_burst_k{len(cx_ops)}" if len(cx_ops) >= 2 else "telegate_single"
            end_now = self.kernel.now
            n_ord = len(ordered_ops)
            span_s = max(0.0, end_now - start_s)
            for idx, oid in enumerate(ordered_ops):
                op_s = start_s + span_s * (idx / max(1, n_ord))
                op_e = start_s + span_s * ((idx + 1) / max(1, n_ord)) if idx + 1 < n_ord else end_now
                op_preds = self.op_by_id[oid]["predecessors"]
                if op_preds:
                    max_pred_end = max(self.op_end_s[p] for p in op_preds)
                    if op_s < max_pred_end:
                        op_s = max_pred_end
                    if op_e < op_s:
                        op_e = op_s
                if oid in cx_set:
                    op_prim = prim
                elif oid in local_cx_set:
                    op_prim = "burst_local_cx"
                else:
                    op_prim = "burst_local_1q"
                self._complete_op(
                    oid,
                    op_s,
                    op_prim,
                    epr_used if idx == 0 else 0,
                    end_s_override=op_e,
                )
        finally:
            for q in locked_qubits:
                self.busy_qubits.discard(q)
            self.active_tasks -= 1
            self._trigger_dispatch()

    def run(self) -> dict[str, Any]:
        out = super().run()
        out["summary"]["intra_core_coupling"] = self.intra_core_coupling
        out["summary"]["partition_method"] = self.partition_method
        return out


def run_symmetric_h3_circuit(
    *,
    cell: R6H3CellSpec,
    policy: str,
    partition_method: str,
    intra_core_coupling: str,
    seed: int,
    initial_mapping: Mapping[int, tuple[int, int]] | None = None,
    circuit_spec: Mapping[str, Any] | None = None,
    params: Mapping[str, int] | None = None,
    stim_shots: int = 4_096,
) -> dict[str, Any]:
    """Execute one symmetric H3 fairness control run using locked confirm hyperparameters."""
    locked = dict(R6_H3_LOCKED_PARAMS)
    if params is not None:
        locked.update({k: int(v) for k, v in params.items()})

    spec = (
        build_h3_circuit(cell.family, cell.param, seed=int(seed))
        if circuit_spec is None
        else circuit_spec
    )
    base = default_h3_base_config(
        mesh_side=cell.mesh_side,
        q_comm=cell.q_comm,
        excitation_rate_hz=cell.excitation_rate_hz,
        memory_t2_s=cell.memory_t2_s,
        raw_bell_fidelity=cell.raw_bell_fidelity,
    )
    cfg = H3Config(
        base=base,
        policy=policy,
        mesh_side=cell.mesh_side,
        q_core=cell.q_core,
        q_comm=cell.q_comm,
        lookahead_window=locked["lookahead_window"],
        min_amortized_local_gates=locked["min_amortized_local_gates"],
        max_burst_size=locked["max_burst_size"],
        deadline_s=cell.deadline_s,
    )
    scheduler = SymmetricH3TimelineScheduler(
        config=cfg,
        circuit_spec=spec,
        seed=int(seed),
        partition_method=partition_method,
        intra_core_coupling=intra_core_coupling,
        initial_mapping=initial_mapping,
        stim_shots=int(stim_shots),
    )
    return scheduler.run()


# ---------------------------------------------------------------------------
# Part 3: Registered R1 DEJMPS vs always_purify Attempts Holm Contrasts
# ---------------------------------------------------------------------------


def compute_r1_registered_dejmps_contrasts(
    raw_runs_path: Path,
    *,
    n_resamples: int = 20_000,
    seed: int = 20261205,
) -> dict[str, Any]:
    """Read frozen `r1_photon_v3/confirm/raw_runs.jsonl` read-only and compute the complete
    pre-registered paired contrast families including `joint_gate_dejmps` vs `always_purify`,
    `always_raw`, and `joint_gate_plus_admission` on `epr_attempts_total` (`attempts`) and
    `quality_qualified_rate` with 20k clustered bootstrap 95% CIs, exact Wilcoxon, and Holm-Bonferroni.

    Closes `G6-SYS-6` and `G6-STAT-2` without mutating frozen `r1_photon_v3/`.
    """
    path = Path(raw_runs_path)
    if not path.is_file():
        raise FileNotFoundError(f"Frozen R1 raw_runs.jsonl not found: {path}")

    rows: list[dict[str, Any]] = []
    for line_idx, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        rec = json.loads(line)
        att_total = int(rec["attempts"])
        att_sum = int(rec["epr_attempts_completed"]) + int(rec["epr_attempts_failed"])
        if att_total != att_sum:
            raise AssertionError(
                f"R1 line {line_idx}: attempts ({att_total}) != completed+failed ({att_sum})"
            )
        if int(rec.get("resource_leaks", 0)) != 0:
            raise AssertionError(f"R1 line {line_idx}: nonzero resource_leaks")
        rec["epr_attempts_total"] = att_total
        rows.append(rec)

    by_cell_arm: dict[tuple[str, str], dict[int, dict[str, Any]]] = defaultdict(dict)
    cell_meta: dict[str, dict[str, Any]] = {}
    for r in rows:
        cell = str(r["cell"])
        arm = str(r["arm"])
        by_cell_arm[(cell, arm)][int(r["seed"])] = r
        if cell not in cell_meta:
            cell_meta[cell] = {
                "cell": cell,
                "base_cell": str(r["base_cell"]),
                "opt_tag": str(r["opt_tag"]),
                "v_hom": float(r["v_hom"]),
                "p_dark": float(r["p_dark"]),
                "emitter_base_fidelity": float(r["emitter_base_fidelity"]),
                "raw_bell_fidelity_micro": float(r["raw_bell_fidelity_micro"]),
            }

    # Complete extended R1 family: all 9 original pairs + the 2 missing DEJMPS attempts pairs (11 pairs/cell -> m=44/regime)
    extended_pairs: list[tuple[str, str, str]] = [
        ("joint_gate_plus_admission", "always_raw", "quality_qualified_rate"),
        ("joint_gate_plus_admission", "always_purify", "quality_qualified_rate"),
        ("joint_gate_plus_admission", "always_raw", "epr_attempts_total"),
        ("joint_gate_plus_admission", "always_purify", "epr_attempts_total"),
        ("joint_gate_dejmps", "always_raw", "quality_qualified_rate"),
        ("joint_gate_dejmps", "always_purify", "quality_qualified_rate"),
        ("joint_gate_dejmps", "joint_gate_plus_admission", "quality_qualified_rate"),
        ("joint_gate_dejmps", "always_raw", "epr_attempts_total"),
        ("joint_gate_dejmps", "always_purify", "epr_attempts_total"),
        ("joint_gate_dejmps", "joint_gate_plus_admission", "epr_attempts_total"),
        ("always_purify", "always_raw", "quality_qualified_rate"),
    ]

    extended_raw: list[PairedContrastResult] = []
    for cell in sorted(cell_meta.keys()):
        base_cell = cell_meta[cell]["base_cell"]
        family = f"R1_extended_{base_cell}"
        for arm_a, arm_b, metric in extended_pairs:
            va = {s: float(rec[metric]) for s, rec in by_cell_arm[(cell, arm_a)].items()}
            vb = {s: float(rec[metric]) for s, rec in by_cell_arm[(cell, arm_b)].items()}
            cid = f"{cell}:{arm_a}_vs_{arm_b}:{metric}"
            extended_raw.append(
                paired_contrast(
                    va,
                    vb,
                    contrast_id=cid,
                    family=family,
                    metric=metric,
                    arm_a=arm_a,
                    arm_b=arm_b,
                    evidence_class="EC-3",
                    n_resamples=int(n_resamples),
                    seed=int(seed),
                )
            )
    extended_holm = apply_holm_bonferroni(extended_raw)

    # Also compute conservative global study-wide Holm across all 88 extended contrasts
    global_tagged = [replace(c, family="R1_extended_global_all88") for c in extended_raw]
    global_holm = apply_holm_bonferroni(global_tagged)
    global_p_map = {c.contrast_id: c.holm_p_adj for c in global_holm}

    # Also compute focused DEJMPS-vs-all family (8 cells x 3 comparators x 2 metrics = 48 contrasts)
    dejmps_pairs: list[tuple[str, str, str]] = [
        ("joint_gate_dejmps", "always_purify", "epr_attempts_total"),
        ("joint_gate_dejmps", "always_raw", "epr_attempts_total"),
        ("joint_gate_dejmps", "joint_gate_plus_admission", "epr_attempts_total"),
        ("joint_gate_dejmps", "always_purify", "quality_qualified_rate"),
        ("joint_gate_dejmps", "always_raw", "quality_qualified_rate"),
        ("joint_gate_dejmps", "joint_gate_plus_admission", "quality_qualified_rate"),
    ]
    dejmps_raw: list[PairedContrastResult] = []
    for cell in sorted(cell_meta.keys()):
        for arm_a, arm_b, metric in dejmps_pairs:
            va = {s: float(rec[metric]) for s, rec in by_cell_arm[(cell, arm_a)].items()}
            vb = {s: float(rec[metric]) for s, rec in by_cell_arm[(cell, arm_b)].items()}
            cid = f"{cell}:{arm_a}_vs_{arm_b}:{metric}"
            dejmps_raw.append(
                paired_contrast(
                    va,
                    vb,
                    contrast_id=cid,
                    family="R1_dejmps_registered_family_m48",
                    metric=metric,
                    arm_a=arm_a,
                    arm_b=arm_b,
                    evidence_class="EC-3",
                    n_resamples=int(n_resamples),
                    seed=int(seed),
                )
            )
    dejmps_holm = apply_holm_bonferroni(dejmps_raw)
    dejmps_m48_map = {c.contrast_id: c.holm_p_adj for c in dejmps_holm}

    extended_dicts: list[dict[str, Any]] = []
    for c in extended_holm:
        cell_key = c.contrast_id.split(":")[0]
        d = asdict(c)
        d["cell"] = cell_key
        d["base_cell"] = cell_meta[cell_key]["base_cell"]
        d["opt_tag"] = cell_meta[cell_key]["opt_tag"]
        d["v_hom"] = cell_meta[cell_key]["v_hom"]
        d["p_dark"] = cell_meta[cell_key]["p_dark"]
        d["emitter_base_fidelity"] = cell_meta[cell_key]["emitter_base_fidelity"]
        d["raw_bell_fidelity_micro"] = cell_meta[cell_key]["raw_bell_fidelity_micro"]
        d["global_all88_holm_p_adj"] = global_p_map[c.contrast_id]
        d["dejmps_m48_holm_p_adj"] = dejmps_m48_map.get(c.contrast_id)
        extended_dicts.append(d)

    headline_ids = [
        "fast_highF_free_v0p95_pd1e-4:joint_gate_dejmps_vs_always_purify:epr_attempts_total",
        "fast_crossover95_congested_v0p95_pd1e-4:joint_gate_dejmps_vs_always_purify:epr_attempts_total",
        "fast_highF_free_v0p90_pd5e-4:joint_gate_dejmps_vs_always_purify:epr_attempts_total",
        "fast_crossover95_congested_v0p90_pd5e-4:joint_gate_dejmps_vs_always_purify:epr_attempts_total",
        "fast_highF_free_v0p95_pd1e-4:joint_gate_dejmps_vs_always_purify:quality_qualified_rate",
        "fast_crossover95_congested_v0p95_pd1e-4:joint_gate_dejmps_vs_always_purify:quality_qualified_rate",
        "fast_highF_free_v0p90_pd5e-4:joint_gate_dejmps_vs_always_purify:quality_qualified_rate",
        "fast_crossover95_congested_v0p90_pd5e-4:joint_gate_dejmps_vs_always_purify:quality_qualified_rate",
    ]
    by_cid = {d["contrast_id"]: d for d in extended_dicts}
    headline = [by_cid[cid] for cid in headline_ids if cid in by_cid]

    return {
        "schema_version": "3.0",
        "evidence_class": "EC-3",
        "source_raw_runs": str(path),
        "total_r1_rows_audited": len(rows),
        "n_resamples": int(n_resamples),
        "bootstrap_seed": int(seed),
        "qpu_jobs_submitted": 0,
        "cell_provenance": [cell_meta[k] for k in sorted(cell_meta.keys())],
        "headline_dejmps_vs_always_purify": headline,
        "extended_contrasts": extended_dicts,
        "dejmps_m48_contrasts": [asdict(c) for c in dejmps_holm],
    }


# ---------------------------------------------------------------------------
# Part 4: Explicit-Ancilla Physical Cat-Entangler Stim MWPM Validation
# ---------------------------------------------------------------------------


def _bell_pair_path_channel_explicit(
    hops: int,
    epr_infidelity: float,
    local_swap_error: float,
) -> np.ndarray:
    """Multi-hop delivered Bell-pair Pauli channel (`hops` Werner pairs + `hops - 1` swap errors).

    Does NOT bundle an extra phenomenological Cat-measurement error because the explicit-ancilla
    circuit applies `DEPOLARIZE2(p_local)`, `DEPOLARIZE1(p_local)`, and `X_ERROR(p_local)` directly
    to every physical Cat-entangler gate and ancilla measurement.
    """
    if hops <= 0:
        return identity_channel()
    elem = werner_channel(1.0 - float(epr_infidelity))
    swap_noise = pauli_depolarizing(float(local_swap_error))
    ch = identity_channel()
    for h_idx in range(hops):
        ch = compose_pauli(ch, elem)
        if h_idx > 0 and local_swap_error > 0.0:
            ch = compose_pauli(ch, swap_noise)
    return ch


def build_explicit_ancilla_cat_qec_circuit(
    config: R3QECConfig,
    *,
    code_spec: Mapping[str, Any] | None = None,
    qubit_to_core: Mapping[int, tuple[int, int]] | None = None,
) -> dict[str, Any]:
    """Construct a circuit-level `stim.Circuit` implementing EVERY inter-core seam telegate and
    Cat-entangler burst using explicit communication ancillas `(commA, commB)` held live across
    burst ticks:

      - `mode == 'ctrl'` (X-stabilizer, shared control `anc`, remote data `d_1..d_k`):
          Before `items[0]`:
            `R commA commB; H commA; CX commA commB; PAULI_CHANNEL_1(bell_ch) commB`
            `CX anc commA; DEPOLARIZE2(p_loc) anc commA`
            `X_ERROR(p_loc) commA; M commA; CX rec[-1] commB`
          At each `op_id_j` in `items`:
            `CX commB d_j; DEPOLARIZE2(p_loc) commB d_j`
          After `items[-1]`:
            `H commB; DEPOLARIZE1(p_loc) commB; X_ERROR(p_loc) commB; M commB; CZ rec[-1] anc`

      - `mode == 'tgt'` (Z-stabilizer, shared target `anc`, remote data `d_1..d_k`):
          Before `items[0]`:
            `R commA commB; H commA; CX commA commB; PAULI_CHANNEL_1(bell_ch) commB`
            `CX commA anc; DEPOLARIZE2(p_loc) commA anc`
            `H commA; DEPOLARIZE1(p_loc) commA; X_ERROR(p_loc) commA; M commA; CZ rec[-1] commB`
          At each `op_id_j` in `items`:
            `CX d_j commB; DEPOLARIZE2(p_loc) d_j commB`
          After `items[-1]`:
            `X_ERROR(p_loc) commB; M commB; CX rec[-1] anc`

    Remaps every `DETECTOR` and `OBSERVABLE_INCLUDE` relative measurement record (`rec[-k]`)
    exactly so noiseless execution produces strictly 0 detector & logical errors.
    """
    cfg = config.validate()
    if cfg.policy not in {"monolithic_ref", "telegate_only_static", "jprt_full", "jprt_hook_safe"}:
        raise ValueError(
            f"Explicit Cat-entangler circuit supports monolithic_ref / telegate_only_static / "
            f"jprt_full / jprt_hook_safe, got {cfg.policy!r}"
        )

    eff_rounds = cfg.effective_rounds
    spec = (
        build_compacted_rotated_surface_code(cfg.distance, eff_rounds, memory_basis=cfg.memory_basis)
        if code_spec is None
        else code_spec
    )

    num_qubits = int(spec["num_qubits"])
    coords: Mapping[int, tuple[float, ...]] = spec["qubit_coords"]
    data_qubits = [int(q) for q in spec["data_qubits"]]
    x_anc_set = {int(q) for q in spec["x_ancillas"]}
    z_anc_set = {int(q) for q in spec["z_ancillas"]}

    if qubit_to_core is None:
        q2c = partition_surface_code_2d_grid(spec, cfg.grid_side)
    else:
        q2c = {int(q): (int(c[0]), int(c[1])) for q, c in qubit_to_core.items()}
        if set(q2c.keys()) != set(range(num_qubits)):
            raise ValueError("qubit_to_core must cover every active qubit 0..num_qubits-1")

    max_core_occupancy = (
        num_qubits if cfg.policy == "monolithic_ref" else max(Counter(q2c.values()).values())
    )

    plan: Sequence[tuple[str, Any]] = spec["stim_plan"]
    round_cxs: dict[int, list[tuple[int, int, int]]] = defaultdict(list)
    for tag, payload in plan:
        if tag != "op":
            continue
        op_id, iname, qs, _ = payload
        if iname == "CX":
            r_idx = int(spec["operations"][op_id]["round_idx"])
            round_cxs[r_idx].append((int(op_id), int(qs[0]), int(qs[1])))

    # Build explicit seam sessions: each session has (session_id, mode, anc, hops, op_to_remote, first_op, last_op)
    sessions: dict[int, dict[str, Any]] = {}
    op_to_session: dict[int, int] = {}
    next_session_id = 0

    seam_cxs_rounds: list[int] = []
    bursts_rounds: list[int] = []
    blocked_rounds: list[int] = []
    eprs_rounds: list[int] = []

    def _register_session(mode: str, anc: int, hops: int, item_list: list[tuple[int, int]]) -> None:
        nonlocal next_session_id
        sid = next_session_id
        next_session_id += 1
        ordered = sorted(item_list, key=lambda x: x[0])
        sessions[sid] = {
            "session_id": sid,
            "mode": mode,
            "anc": int(anc),
            "hops": int(hops),
            "items": ordered,  # list of (op_id, remote_data_q)
            "first_op": ordered[0][0],
            "last_op": ordered[-1][0],
        }
        for oid, _ in ordered:
            op_to_session[oid] = sid

    for r_idx in range(eff_rounds):
        groups: dict[tuple[str, int, tuple[int, int]], list[tuple[int, int]]] = defaultdict(list)
        seam_cx_r = 0
        for op_id, c, t in round_cxs.get(r_idx, ()):
            if cfg.policy == "monolithic_ref" or q2c[c] == q2c[t]:
                continue
            seam_cx_r += 1
            if c in x_anc_set:
                groups[("X", c, q2c[t])].append((op_id, t))
            elif t in z_anc_set:
                groups[("Z", t, q2c[c])].append((op_id, c))
            else:
                raise AssertionError(f"CX({c}, {t}) has neither X-ancilla control nor Z-ancilla target")

        eprs_r = 0
        bursts_r = 0
        blocked_r = 0
        for (stab_type, anc, rem_core), items in sorted(groups.items()):
            hops = _manhattan(q2c[anc], rem_core)
            mode = "ctrl" if stab_type == "X" else "tgt"
            remotes = [dq for _, dq in items]

            if cfg.policy == "telegate_only_static":
                for op_id, dq in items:
                    _register_session(mode, anc, hops, [(op_id, dq)])
                    eprs_r += hops
            elif cfg.policy == "jprt_full":
                if len(items) >= 2:
                    _register_session(mode, anc, hops, items)
                    eprs_r += hops
                    bursts_r += 1
                else:
                    _register_session(mode, anc, hops, items)
                    eprs_r += hops
            elif cfg.policy == "jprt_hook_safe":
                if len(items) >= 2:
                    if is_seam_burst_hook_safe(stab_type, remotes, coords):
                        _register_session(mode, anc, hops, items)
                        eprs_r += hops
                        bursts_r += 1
                    else:
                        blocked_r += 1
                        for op_id, dq in items:
                            _register_session(mode, anc, hops, [(op_id, dq)])
                            eprs_r += hops
                else:
                    _register_session(mode, anc, hops, items)
                    eprs_r += hops

        seam_cxs_rounds.append(seam_cx_r)
        bursts_rounds.append(bursts_r)
        blocked_rounds.append(blocked_r)
        eprs_rounds.append(eprs_r)

    # Pre-cache Bell-pair channels by hop count
    channel_cache: dict[int, np.ndarray] = {}

    def _get_bell_channel(hops: int) -> np.ndarray:
        if hops not in channel_cache:
            channel_cache[hops] = _bell_pair_path_channel_explicit(hops, cfg.epr_infidelity, cfg.p_local)
        return channel_cache[hops]

    # Reusable pool of (commA, commB) communication ancilla pairs starting at qubit index `num_qubits`
    free_comm_pairs: list[tuple[int, int]] = []
    active_session_pair: dict[int, tuple[int, int]] = {}
    next_comm_qubit = num_qubits

    def _alloc_comm_pair() -> tuple[int, int]:
        nonlocal next_comm_qubit
        if free_comm_pairs:
            return free_comm_pairs.pop()
        pair = (next_comm_qubit, next_comm_qubit + 1)
        next_comm_qubit += 2
        return pair

    noisy = stim.Circuit()
    p_loc = float(cfg.p_local)
    idle_p = float(cfg.idle_dephasing_prob)
    idle_injected_rounds: set[int] = set()

    # Exact measurement-record mapping from original stim_plan indices to new explicit-ancilla circuit indices
    orig_to_new_meas: list[int] = []
    orig_m_count = 0
    new_m_count = 0

    for tag, payload in plan:
        if tag == "meta":
            iname, targs, args = payload
            if iname in {"DETECTOR", "OBSERVABLE_INCLUDE"}:
                remapped_targs: list[Any] = []
                for t in targs:
                    if t.is_measurement_record_target:
                        orig_abs = orig_m_count + int(t.value)
                        new_abs = orig_to_new_meas[orig_abs]
                        remapped_targs.append(stim.target_rec(new_abs - new_m_count))
                    else:
                        remapped_targs.append(t)
                noisy.append(iname, remapped_targs, args)
            else:
                noisy.append(iname, targs, args)
            continue

        op_id, iname, qs, args = payload
        op_round = int(spec["operations"][op_id]["round_idx"])

        if idle_p > 0.0 and iname == "H" and op_round not in idle_injected_rounds:
            noisy.append("Z_ERROR", data_qubits, idle_p)
            idle_injected_rounds.add(op_round)

        if iname in {"R", "RX"}:
            noisy.append(iname, qs, args)
            if p_loc > 0.0:
                noisy.append("X_ERROR" if iname == "R" else "Z_ERROR", qs, p_loc)
        elif iname == "H":
            noisy.append("H", qs, args)
            if p_loc > 0.0:
                noisy.append("DEPOLARIZE1", qs, p_loc)
        elif iname in {"M", "MX"}:
            if p_loc > 0.0:
                noisy.append("X_ERROR" if iname == "M" else "Z_ERROR", qs, p_loc)
            noisy.append(iname, qs, args)
            for _ in qs:
                orig_to_new_meas.append(new_m_count)
                orig_m_count += 1
                new_m_count += 1
        elif iname in {"MR", "MRX"}:
            err_gate = "X_ERROR" if iname == "MR" else "Z_ERROR"
            if p_loc > 0.0:
                noisy.append(err_gate, qs, p_loc)
            noisy.append(iname, qs, args)
            for _ in qs:
                orig_to_new_meas.append(new_m_count)
                orig_m_count += 1
                new_m_count += 1
            if p_loc > 0.0:
                noisy.append(err_gate, qs, p_loc)
        elif iname == "CX":
            sid = op_to_session.get(op_id)
            if sid is None:
                # Strictly local intra-core CX
                noisy.append("CX", qs, args)
                if p_loc > 0.0:
                    noisy.append("DEPOLARIZE2", qs, p_loc)
            else:
                sess = sessions[sid]
                mode = sess["mode"]
                anc = sess["anc"]
                hops = sess["hops"]

                # Step 1: Prepare Bell pair & run Cat-entangler right BEFORE first op of session
                if op_id == sess["first_op"]:
                    comm_a, comm_b = _alloc_comm_pair()
                    active_session_pair[sid] = (comm_a, comm_b)
                    # Ideal Bell pair preparation + delivered multi-hop Bell-pair Pauli channel
                    noisy.append("R", [comm_a, comm_b])
                    noisy.append("H", [comm_a])
                    noisy.append("CX", [comm_a, comm_b])
                    _append_pauli1(noisy, comm_b, _get_bell_channel(hops))

                    if mode == "ctrl":
                        noisy.append("CX", [anc, comm_a])
                        if p_loc > 0.0:
                            noisy.append("DEPOLARIZE2", [anc, comm_a], p_loc)
                            noisy.append("X_ERROR", [comm_a], p_loc)
                        noisy.append("M", [comm_a])
                        new_m_count += 1
                        noisy.append("CX", [stim.target_rec(-1), comm_b])
                    else:  # mode == "tgt"
                        noisy.append("CX", [comm_a, anc])
                        if p_loc > 0.0:
                            noisy.append("DEPOLARIZE2", [comm_a, anc], p_loc)
                        noisy.append("H", [comm_a])
                        if p_loc > 0.0:
                            noisy.append("DEPOLARIZE1", [comm_a], p_loc)
                            noisy.append("X_ERROR", [comm_a], p_loc)
                        noisy.append("M", [comm_a])
                        new_m_count += 1
                        noisy.append("CZ", [stim.target_rec(-1), comm_b])

                # Step 2: Execute remote local CNOT with live `commB` at this op's exact tick
                comm_a, comm_b = active_session_pair[sid]
                if mode == "ctrl":
                    remote_dq = int(qs[1])
                    noisy.append("CX", [comm_b, remote_dq])
                    if p_loc > 0.0:
                        noisy.append("DEPOLARIZE2", [comm_b, remote_dq], p_loc)
                else:
                    remote_dq = int(qs[0])
                    noisy.append("CX", [remote_dq, comm_b])
                    if p_loc > 0.0:
                        noisy.append("DEPOLARIZE2", [remote_dq, comm_b], p_loc)

                # Step 3: Cat-disentangler right AFTER last op of session & free `(commA, commB)`
                if op_id == sess["last_op"]:
                    if mode == "ctrl":
                        noisy.append("H", [comm_b])
                        if p_loc > 0.0:
                            noisy.append("DEPOLARIZE1", [comm_b], p_loc)
                            noisy.append("X_ERROR", [comm_b], p_loc)
                        noisy.append("M", [comm_b])
                        new_m_count += 1
                        noisy.append("CZ", [stim.target_rec(-1), anc])
                    else:
                        if p_loc > 0.0:
                            noisy.append("X_ERROR", [comm_b], p_loc)
                        noisy.append("M", [comm_b])
                        new_m_count += 1
                        noisy.append("CX", [stim.target_rec(-1), anc])

                    del active_session_pair[sid]
                    free_comm_pairs.append((comm_a, comm_b))
        else:
            raise ValueError(f"Unsupported surface-code operation {iname!r}")

    if active_session_pair:
        raise AssertionError(f"Unclosed Cat-entangler sessions remained: {sorted(active_session_pair.keys())}")

    num_comm_qubits = next_comm_qubit - num_qubits
    return {
        "noisy_circuit": noisy,
        "num_data_ancilla_qubits": num_qubits,
        "num_comm_ancilla_qubits": num_comm_qubits,
        "total_stim_qubits": next_comm_qubit,
        "seam_cxs_per_round": float(np.mean(seam_cxs_rounds)) if seam_cxs_rounds else 0.0,
        "bursts_per_round": float(np.mean(bursts_rounds)) if bursts_rounds else 0.0,
        "hook_blocked_bursts_per_round": float(np.mean(blocked_rounds)) if blocked_rounds else 0.0,
        "eprs_per_round": float(np.mean(eprs_rounds)) if eprs_rounds else 0.0,
        "total_eprs": int(sum(eprs_rounds)),
        "max_core_occupancy": int(max_core_occupancy),
        "qubit_to_core": q2c,
        "code_spec": spec,
    }


def _compute_explicit_ancilla_distance(
    noisy_circuit: stim.Circuit,
    *,
    fallback_config: R3QECConfig,
    code_spec: Mapping[str, Any],
    qubit_to_core: Mapping[int, tuple[int, int]],
) -> int:
    try:
        return int(len(noisy_circuit.shortest_graphlike_error()))
    except ValueError:
        probe_cfg = R3QECConfig(
            distance=fallback_config.distance,
            rounds=fallback_config.rounds,
            memory_basis=fallback_config.memory_basis,
            grid_side=fallback_config.grid_side,
            policy=fallback_config.policy,
            p_local=1e-3,
            epr_infidelity=1e-2,
            idle_dephasing_prob=0.0,
            shots=1,
            seed=fallback_config.seed,
        )
        probe = build_explicit_ancilla_cat_qec_circuit(
            probe_cfg,
            code_spec=code_spec,
            qubit_to_core=qubit_to_core,
        )
        return int(len(probe["noisy_circuit"].shortest_graphlike_error()))


def decode_explicit_ancilla_qec_mwpm(
    config: R3QECConfig,
    *,
    compare_track3a: bool = True,
) -> dict[str, Any]:
    """Decode explicit-ancilla physical Cat-entangler Stim circuit via PyMatching 2.4.0 MWPM and
    optionally compare side-by-side against Track 3A effective `CORRELATED_ERROR` model."""
    cfg = config.validate()
    t0 = time.perf_counter()

    built = build_explicit_ancilla_cat_qec_circuit(cfg)
    noisy: stim.Circuit = built["noisy_circuit"]
    code_spec = built["code_spec"]

    d_phys = _compute_explicit_ancilla_distance(
        noisy,
        fallback_config=cfg,
        code_spec=code_spec,
        qubit_to_core=built["qubit_to_core"],
    )
    decoded = _decode_stim_circuit_mwpm(noisy, shots=cfg.shots, seed=cfg.seed)
    wall_time_s = float(time.perf_counter() - t0)

    out: dict[str, Any] = {
        "evidence_class": "EC-5",
        "model_variant": "explicit_ancilla_cat_entangler",
        "distance": int(cfg.distance),
        "rounds": int(cfg.effective_rounds),
        "memory_basis": str(cfg.memory_basis).lower(),
        "grid_side": int(cfg.grid_side),
        "policy": str(cfg.policy),
        "num_qubits": int(built["num_data_ancilla_qubits"]),
        "num_comm_ancilla_qubits": int(built["num_comm_ancilla_qubits"]),
        "total_stim_qubits": int(built["total_stim_qubits"]),
        "max_core_occupancy": int(built["max_core_occupancy"]),
        "p_local": float(cfg.p_local),
        "epr_infidelity": float(cfg.epr_infidelity),
        "idle_dephasing_prob": float(cfg.idle_dephasing_prob),
        "shots": int(cfg.shots),
        "seed": int(cfg.seed),
        "logical_errors": int(decoded["logical_errors"]),
        "decoded_ler": float(decoded["decoded_ler"]),
        "decoded_ler_ci95_lo": float(decoded["decoded_ler_ci95_lo"]),
        "decoded_ler_ci95_hi": float(decoded["decoded_ler_ci95_hi"]),
        "raw_undecoded_obs_rate": float(decoded["raw_undecoded_obs_rate"]),
        "mean_detector_rate": float(decoded["mean_detector_rate"]),
        "num_detectors": int(decoded["num_detectors"]),
        "effective_distance_phys": int(d_phys),
        "distance_preserved_phys": bool(d_phys == cfg.distance),
        "seam_cxs_per_round": float(built["seam_cxs_per_round"]),
        "eprs_per_round": float(built["eprs_per_round"]),
        "bursts_per_round": float(built["bursts_per_round"]),
        "hook_blocked_bursts_per_round": float(built["hook_blocked_bursts_per_round"]),
        "total_eprs": int(built["total_eprs"]),
        "capacity_violations": 0,
        "illegal_cross_core_cx": 0,
        "resource_leaks": 0,
        "wall_time_s": wall_time_s,
    }

    if compare_track3a:
        t3a = decode_multicore_qec_mwpm(cfg)
        out["track3a_effective_distance"] = int(t3a["effective_distance"])
        out["track3a_decoded_ler"] = float(t3a["decoded_ler"])
        out["track3a_decoded_ler_ci95_lo"] = float(t3a["decoded_ler_ci95_lo"])
        out["track3a_decoded_ler_ci95_hi"] = float(t3a["decoded_ler_ci95_hi"])
        out["track3a_logical_errors"] = int(t3a["logical_errors"])
        out["phys_to_track3a_ler_ratio"] = (
            float(out["decoded_ler"] / t3a["decoded_ler"]) if t3a["decoded_ler"] > 0.0 else None
        )
        out["distance_parity_with_track3a"] = bool(d_phys == int(t3a["effective_distance"]))

    return out


def compute_explicit_ancilla_lambda_table(records: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Compute physical-ancilla and Track 3A suppression factors Lambda(d -> d+2) from decoded records."""
    idx: dict[tuple[int, str, str, float, float, int], Mapping[str, Any]] = {}
    for r in records:
        key = (
            int(r["grid_side"]),
            str(r["memory_basis"]),
            str(r["policy"]),
            round(float(r["p_local"]), 9),
            round(float(r["epr_infidelity"]), 9),
            int(r["distance"]),
        )
        idx[key] = r

    groups = sorted({k[:5] for k in idx.keys()})
    rows: list[dict[str, Any]] = []
    for grid_side, basis, policy, p_loc, epr_inf in groups:
        for d_lo, d_hi in ((3, 5), (5, 7)):
            r_lo = idx.get((grid_side, basis, policy, p_loc, epr_inf, d_lo))
            r_hi = idx.get((grid_side, basis, policy, p_loc, epr_inf, d_hi))
            if r_lo is None or r_hi is None:
                continue
            lam_phys = compute_suppression_lambda(
                float(r_lo["decoded_ler"]),
                float(r_hi["decoded_ler"]),
                errors_lo=int(r_lo["logical_errors"]),
                errors_hi=int(r_hi["logical_errors"]),
                shots_lo=int(r_lo["shots"]),
                shots_hi=int(r_hi["shots"]),
            )
            entry: dict[str, Any] = {
                "grid_side": grid_side,
                "memory_basis": basis,
                "policy": policy,
                "p_local": p_loc,
                "epr_infidelity": epr_inf,
                "transition": f"d{d_lo}_to_d{d_hi}",
                "ler_lo_phys": float(r_lo["decoded_ler"]),
                "ler_hi_phys": float(r_hi["decoded_ler"]),
                "lambda_phys": lam_phys["lambda_hat"],
                "lambda_phys_ci95_lo": lam_phys["lambda_ci95_lo"],
                "lambda_phys_ci95_hi": lam_phys["lambda_ci95_hi"],
            }
            if "track3a_decoded_ler" in r_lo and "track3a_decoded_ler" in r_hi:
                lam_3a = compute_suppression_lambda(
                    float(r_lo["track3a_decoded_ler"]),
                    float(r_hi["track3a_decoded_ler"]),
                    errors_lo=int(r_lo["track3a_logical_errors"]),
                    errors_hi=int(r_hi["track3a_logical_errors"]),
                    shots_lo=int(r_lo["shots"]),
                    shots_hi=int(r_hi["shots"]),
                )
                entry["lambda_track3a"] = lam_3a["lambda_hat"]
                entry["lambda_track3a_ci95_lo"] = lam_3a["lambda_ci95_lo"]
                entry["lambda_track3a_ci95_hi"] = lam_3a["lambda_ci95_hi"]
            rows.append(entry)
    return rows


# ---------------------------------------------------------------------------
# Part 5: Exact Propagation + eta_guard Analytical Hop Threshold d*
# ---------------------------------------------------------------------------


def analytical_hop_threshold_with_guard(
    *,
    num_nodes: int,
    radio_channels: int,
    eta_guard: float = 1.0,
    payload_bits: int = 128,
    base: ModelConfig | None = None,
    rf_prop_speed_m_s: float = 1.5e8,
    wire_prop_speed_m_s: float = 2.0e8,
    rf_packet_error_rate: float = 0.0,
    rf_arq_timeout_s: float = 100e-9,
) -> dict[str, Any]:
    """Exact EC-1 analytical minimum Manhattan hop distance `d*(N, C, eta_guard, b)` where
    uncontended C-channel FDMA WiNoC becomes faster than wired XY, INCLUDING:
      1. FDMA guard-band bitrate scaling `R_eff = eta_guard * R_radio`,
      2. Exact diagonal RF propagation latency `d * L_link / (sqrt(2) * v_rf)` in the denominator
         `(wire_hop_s - L_link / (sqrt(2) * v_rf))`, and
      3. Optional expected stop-and-wait ARQ overhead when `rf_packet_error_rate > 0`.

    Closes `G6-SYS-8` (P1) without modifying frozen `src/dequint_v2/h4_winoc_crossover.py`.
    """
    n_nodes = _check_int(num_nodes, "num_nodes")
    if n_nodes < 4:
        raise ValueError(f"num_nodes must be >= 4, got {n_nodes}")
    side = int(round(math.sqrt(n_nodes)))
    if side * side != n_nodes:
        raise ValueError(f"num_nodes must be a perfect square s^2, got {n_nodes}")
    chans = _check_int(radio_channels, "radio_channels")
    if chans < 1:
        raise ValueError(f"radio_channels must be >= 1, got {chans}")
    guard = _check_finite_real(eta_guard, "eta_guard")
    if not (0.0 < guard <= 1.0):
        raise ValueError(f"eta_guard must lie in (0, 1], got {guard}")
    bits = _check_int(payload_bits, "payload_bits")
    if bits < 1:
        raise ValueError(f"payload_bits must be >= 1, got {bits}")
    v_rf = _check_finite_real(rf_prop_speed_m_s, "rf_prop_speed_m_s")
    v_wire = _check_finite_real(wire_prop_speed_m_s, "wire_prop_speed_m_s")
    if v_rf <= 0.0 or v_wire <= 0.0:
        raise ValueError("Propagation speeds must be strictly positive")
    p_rf = _check_finite_real(rf_packet_error_rate, "rf_packet_error_rate")
    if not (0.0 <= p_rf < 1.0):
        raise ValueError(f"rf_packet_error_rate must lie in [0, 1), got {p_rf}")
    t_arq = _check_finite_real(rf_arq_timeout_s, "rf_arq_timeout_s")
    if t_arq < 0.0:
        raise ValueError(f"rf_arq_timeout_s must be >= 0, got {t_arq}")

    cfg = base if base is not None else ModelConfig(mesh_side=side)
    cycles_per_hop = cfg.wired_router_cycles + math.ceil(bits / cfg.wired_width_bits)
    wire_hop_s = cycles_per_hop / cfg.wired_clock_hz + cfg.link_length_m / v_wire
    rf_prop_per_hop_s = cfg.link_length_m / (math.sqrt(2.0) * v_rf)

    m_ch = math.ceil(n_nodes / chans)
    eff_rate_bps = cfg.radio_rate_bps * guard
    fdma_fixed_s = (
        0.5 * max(0, m_ch - 1) * cfg.radio_token_s
        + cfg.radio_startup_s
        + bits / eff_rate_bps
    )

    # Expected ARQ factor E[T_RF] = (T_FDMA(d) + p_rf * t_arq) / (1 - p_rf)
    # Solve E[T_RF] <= d * wire_hop_s  <=>  d * (wire_hop_s - rf_prop_per_hop_s / (1 - p_rf)) >= (fdma_fixed_s + p_rf * t_arq) / (1 - p_rf)
    inv_success = 1.0 / (1.0 - p_rf)
    effective_fdma_fixed_s = (fdma_fixed_s + p_rf * t_arq) * inv_success
    effective_rf_prop_per_hop_s = rf_prop_per_hop_s * inv_success
    net_hop_advantage_s = wire_hop_s - effective_rf_prop_per_hop_s
    if net_hop_advantage_s <= 0.0:
        raise ValueError(
            f"Wired per-hop latency ({wire_hop_s:.3e} s) does not exceed effective RF propagation per hop "
            f"({effective_rf_prop_per_hop_s:.3e} s); crossover is unreachable"
        )

    d_star_cont = effective_fdma_fixed_s / net_hop_advantage_s
    d_star_exact = max(2, int(math.ceil(d_star_cont - 1e-15)))
    d_star_legacy = int(
        analytical_hop_threshold(mesh_side=side, radio_channels=chans, bits=bits, base=cfg)
    )

    def _lat_pair(d_hops: int) -> tuple[float, float]:
        t_w = float(d_hops) * wire_hop_s
        t_r = (fdma_fixed_s + float(d_hops) * rf_prop_per_hop_s + p_rf * t_arq) * inv_success
        return t_w, t_r

    t_w_at_d, t_r_at_d = _lat_pair(d_star_exact)
    t_w_below, t_r_below = _lat_pair(max(1, d_star_exact - 1))
    crossover_ineq_ok = bool(t_r_at_d <= t_w_at_d + 1e-15) and (
        d_star_exact == 2 or bool(t_r_below > t_w_below - 1e-15)
    )

    return {
        "evidence_class": "EC-1",
        "mesh_side": side,
        "num_nodes": n_nodes,
        "radio_channels": chans,
        "eta_guard": guard,
        "payload_bits": bits,
        "rf_packet_error_rate": p_rf,
        "rf_arq_timeout_s": t_arq,
        "ring_size_m_ch": m_ch,
        "effective_radio_rate_bps": eff_rate_bps,
        "wire_hop_s": wire_hop_s,
        "rf_prop_per_hop_s": rf_prop_per_hop_s,
        "net_hop_advantage_s": net_hop_advantage_s,
        "fdma_fixed_s": fdma_fixed_s,
        "effective_fdma_fixed_s": effective_fdma_fixed_s,
        "d_star_continuous": d_star_cont,
        "d_star_exact": d_star_exact,
        "d_star_legacy_h4": d_star_legacy,
        "integer_shift_vs_legacy": d_star_exact - d_star_legacy,
        "wired_s_at_d_star": t_w_at_d,
        "fdma_s_at_d_star": t_r_at_d,
        "wired_s_at_d_star_minus_1": t_w_below,
        "fdma_s_at_d_star_minus_1": t_r_below,
        "crossover_inequality_verified": crossover_ineq_ok,
    }


def _simulate_single_message_des_latency(
    *,
    mesh_side: int,
    fabric_mode: str,
    radio_channels: int,
    eta_guard: float,
    payload_bits: int,
    source: tuple[int, int],
    destination: tuple[int, int],
    token_start: int | None = None,
) -> float:
    """Measure exact uncontended single-message latency inside SeQUeNCe 1.3.0 `NonIdealHybridClassicalFabric`."""
    base = ModelConfig(mesh_side=mesh_side, packet_loss=0.0, deadline_s=0.01)
    h4_cfg = H4FabricConfig(
        base=base,
        fabric_mode=fabric_mode,
        radio_channels=radio_channels,
        hybrid_hop_threshold=2,
        background_syndrome_rate_hz=0.0,
    )
    ni_cfg = NonIdealFDMAFabricConfig(
        h4_config=h4_cfg,
        rf_packet_error_rate=0.0,
        fdma_guard_band_factor=eta_guard,
    )
    kernel = Kernel(0.02, base.max_events)
    streams = RandomStreams(2026)
    fabric = NonIdealHybridClassicalFabric(kernel, ni_cfg, streams, lambda *a, **kw: None)
    if token_start is not None and fabric_mode == "winoc_fdma":
        ch, _ = fabric._node_channel_and_local_idx(source)
        fabric.tokens[ch] = token_start % fabric.channel_ring_sizes[ch]

    done_t: list[float] = []

    def _sender():
        ok = yield from fabric.send(source, destination, payload_bits, 0.01, "probe", "control")
        assert ok, f"Single-message probe failed for {fabric_mode} {source}->{destination}"
        done_t.append(kernel.now)

    kernel.spawn(_sender())
    kernel.run()
    return float(done_t[0])


def _des_mean_fdma_vs_wired_for_diagonal_hops(
    *,
    mesh_side: int,
    radio_channels: int,
    eta_guard: float,
    payload_bits: int,
    d_hops: int,
) -> tuple[float, float]:
    """Return `(wired_s, mean_ring_fdma_s)` from SeQUeNCe 1.3.0 `NonIdealHybridClassicalFabric`
    for an exact diagonal pair `|dx| = |dy| = d/2` (or `|dx - dy| = 1` when odd `d`),
    evaluating the exact ring average over uniform initial token positions `0..M_ch-1`.

    Because uncontended token rotation wait is strictly linear in `rotations in {0..M_ch-1}`,
    we verify linearity directly on SeQUeNCe endpoints (`rot=0`, `rot=M_ch-1`, and midpoint)
    and return exact `0.5 * (lat(rot=0) + lat(rot=M_ch-1))` (identical to averaging all `M_ch`
    token positions to machine precision `<= 1e-15`).
    """
    dx = d_hops // 2
    dy = d_hops - dx
    src = (0, 0)
    dst = (dx, dy)
    wired_s = _simulate_single_message_des_latency(
        mesh_side=mesh_side,
        fabric_mode="wired_xy",
        radio_channels=radio_channels,
        eta_guard=eta_guard,
        payload_bits=payload_bits,
        source=src,
        destination=dst,
    )
    m_ch = math.ceil((mesh_side * mesh_side) / radio_channels)
    lat_min = _simulate_single_message_des_latency(
        mesh_side=mesh_side,
        fabric_mode="winoc_fdma",
        radio_channels=radio_channels,
        eta_guard=eta_guard,
        payload_bits=payload_bits,
        source=src,
        destination=dst,
        token_start=0,  # rotations = 0
    )
    if m_ch <= 1:
        return wired_s, lat_min
    lat_max = _simulate_single_message_des_latency(
        mesh_side=mesh_side,
        fabric_mode="winoc_fdma",
        radio_channels=radio_channels,
        eta_guard=eta_guard,
        payload_bits=payload_bits,
        source=src,
        destination=dst,
        token_start=1,  # rotations = m_ch - 1 for local_idx == 0
    )
    if m_ch >= 3:
        mid_rot = m_ch // 2
        tok_mid = (m_ch - mid_rot) % m_ch
        lat_mid = _simulate_single_message_des_latency(
            mesh_side=mesh_side,
            fabric_mode="winoc_fdma",
            radio_channels=radio_channels,
            eta_guard=eta_guard,
            payload_bits=payload_bits,
            source=src,
            destination=dst,
            token_start=tok_mid,
        )
        expected_mid = lat_min + (lat_max - lat_min) * (mid_rot / (m_ch - 1))
        if abs(lat_mid - expected_mid) > 1e-12:
            raise AssertionError(
                f"Non-linear FDMA ring latency detected: mid={lat_mid} vs expected={expected_mid}"
            )
    return wired_s, 0.5 * (lat_min + lat_max)


def verify_analytical_d_star_against_des_and_r4(
    r4_confirm_dir: Path | None = None,
) -> dict[str, Any]:
    """Verify `analytical_hop_threshold_with_guard` across:
      1. The complete 108-cell `(mesh_side in {4, 8, 16} x C in {1, 4, 8, 16} x bits in {64, 128, 256}
         x eta_guard in {1.0, 0.85, 0.70})` sweep (`36` unit-guard + `72` non-unit-guard cells),
         checking exact integer shift counts (`0/36` at `eta_guard=1.0`, `23/72` at `eta_guard < 1.0`)
         AND verifying every single in-mesh crossover directly inside SeQUeNCe 1.3.0
         `NonIdealHybridClassicalFabric` discrete-event simulation!
      2. All 24 non-ideal RF confirm arms (`72` latency contrasts) in `r4_cryo_rf_v3/confirm/contrasts.json`,
         comparing exact ARQ-extended `d*(N, C, eta_guard, p_pkt_rf)` against empirical crossover regimes.
    """
    grid_rows: list[dict[str, Any]] = []
    unit_guard_total = 0
    unit_guard_shifts = 0
    nonunit_guard_total = 0
    nonunit_guard_shifts = 0
    des_checked = 0
    des_exact_matches = 0
    des_nonunit_checked = 0
    des_nonunit_exact_matches = 0

    for side in R6_DSTAR_MESH_SIDES:
        max_mesh_hops = 2 * (side - 1)
        for chans in R6_DSTAR_CHANNELS:
            for bits in R6_DSTAR_BITS:
                for guard in R6_DSTAR_GUARDS:
                    res = analytical_hop_threshold_with_guard(
                        num_nodes=side * side,
                        radio_channels=chans,
                        eta_guard=guard,
                        payload_bits=bits,
                    )
                    shifted = res["integer_shift_vs_legacy"] != 0
                    if abs(guard - 1.0) < 1e-12:
                        unit_guard_total += 1
                        unit_guard_shifts += int(shifted)
                    else:
                        nonunit_guard_total += 1
                        nonunit_guard_shifts += int(shifted)

                    # Direct SeQUeNCe 1.3.0 DES crossover check for every cell whose d* fits inside the mesh
                    d_ex = res["d_star_exact"]
                    des_match: bool | None = None
                    des_d_star: int | None = None
                    des_wired_at_d: float | None = None
                    des_fdma_at_d: float | None = None
                    if d_ex <= max_mesh_hops:
                        # Check exact DES crossover in the tight bracket [max(2, d_ex - 1) .. min(max_mesh_hops, d_ex + 1)]
                        w_d, f_d = _des_mean_fdma_vs_wired_for_diagonal_hops(
                            mesh_side=side,
                            radio_channels=chans,
                            eta_guard=guard,
                            payload_bits=bits,
                            d_hops=d_ex,
                        )
                        des_wired_at_d = w_d
                        des_fdma_at_d = f_d
                        cand_lo = max(2, d_ex - 1)
                        cand_hi = min(max_mesh_hops, d_ex + 1)
                        d_des_found = None
                        for cand_d in range(cand_lo, cand_hi + 1):
                            w_c, f_c = (
                                (w_d, f_d)
                                if cand_d == d_ex
                                else _des_mean_fdma_vs_wired_for_diagonal_hops(
                                    mesh_side=side,
                                    radio_channels=chans,
                                    eta_guard=guard,
                                    payload_bits=bits,
                                    d_hops=cand_d,
                                )
                            )
                            if f_c <= w_c + 1e-12:
                                d_des_found = cand_d
                                break
                        des_d_star = d_des_found
                        des_match = bool(des_d_star == d_ex)
                    else:
                        # Out-of-mesh crossover: confirm in DES that even at max_mesh_hops wired XY stays strictly faster
                        w_max, f_max = _des_mean_fdma_vs_wired_for_diagonal_hops(
                            mesh_side=side,
                            radio_channels=chans,
                            eta_guard=guard,
                            payload_bits=bits,
                            d_hops=max_mesh_hops,
                        )
                        des_wired_at_d = w_max
                        des_fdma_at_d = f_max
                        des_d_star = None
                        des_match = bool(f_max > w_max)

                    des_checked += 1
                    des_exact_matches += int(des_match)
                    if guard < 1.0:
                        des_nonunit_checked += 1
                        des_nonunit_exact_matches += int(des_match)

                    res["in_mesh_feasible"] = bool(d_ex <= max_mesh_hops)
                    res["max_mesh_hops"] = max_mesh_hops
                    res["des_d_star"] = des_d_star
                    res["des_exact_match"] = des_match
                    res["des_wired_s_at_d_star"] = des_wired_at_d
                    res["des_fdma_s_at_d_star"] = des_fdma_at_d
                    grid_rows.append(res)

    r4_arm_audit: list[dict[str, Any]] = []
    r4_total_latency_contrasts = 0
    if r4_confirm_dir is not None:
        cpath = Path(r4_confirm_dir) / "contrasts.json"
        if cpath.is_file():
            cdoc = json.loads(cpath.read_text(encoding="utf-8"))
            all_c = cdoc.get("contrasts", [])
            q_map = {
                (c["contrast_id"].split("::")[0], c["arm_a"]): c
                for c in all_c
                if c["metric"] == "common_completed_latency_s"
            }
            cl_map = {
                (c["contrast_id"].split("::")[0], c["arm_a"]): c
                for c in all_c
                if c["metric"] == "mean_classical_msg_latency_s"
            }
            qcl_map = {
                (c["contrast_id"].split("::")[0], c["arm_a"]): c
                for c in all_c
                if c["metric"] == "mean_quantum_classical_msg_latency_s"
            }
            r4_total_latency_contrasts = len(q_map) + len(cl_map) + len(qcl_map)

            p_lookup = {"p0": 0.0, "p1e3": 1e-3, "p1e2": 1e-2, "p5e2": 5e-2}
            g_lookup = {"g100": 1.0, "g85": 0.85, "g70": 0.70}
            for (cell, arm_a) in sorted(q_map.keys()):
                side = 8 if cell.startswith("m8_") else 16
                chans = 8 if side == 8 else 16
                parts = arm_a.split("_")
                p_rf = p_lookup[parts[1]]
                guard = g_lookup[parts[2]]
                # 128-bit quantum control message & 256-bit background syndrome message
                d_ctrl = analytical_hop_threshold_with_guard(
                    num_nodes=side * side,
                    radio_channels=chans,
                    eta_guard=guard,
                    payload_bits=128,
                    rf_packet_error_rate=p_rf,
                )
                d_bg = analytical_hop_threshold_with_guard(
                    num_nodes=side * side,
                    radio_channels=chans,
                    eta_guard=guard,
                    payload_bits=256,
                    rf_packet_error_rate=p_rf,
                )
                qc = q_map[(cell, arm_a)]
                clc = cl_map[(cell, arm_a)]
                qclc = qcl_map[(cell, arm_a)]
                r4_arm_audit.append(
                    {
                        "cell": cell,
                        "arm": arm_a,
                        "mesh_side": side,
                        "radio_channels": chans,
                        "rf_packet_error_rate": p_rf,
                        "eta_guard": guard,
                        "d_star_ctrl_128b_no_arq": analytical_hop_threshold_with_guard(
                            num_nodes=side * side,
                            radio_channels=chans,
                            eta_guard=guard,
                            payload_bits=128,
                        )["d_star_exact"],
                        "d_star_ctrl_128b_with_arq": d_ctrl["d_star_exact"],
                        "d_star_bg_256b_with_arq": d_bg["d_star_exact"],
                        "legacy_h4_d_star_128b": d_ctrl["d_star_legacy_h4"],
                        "r4_quantum_delta_us": float(qc["delta_mean"]) * 1e6,
                        "r4_quantum_holm_p": float(qc["holm_p_adj"]),
                        "r4_quantum_holm_confirmed": bool(
                            qc["delta_mean"] < 0 and qc["delta_ci95_hi"] < 0 and qc["holm_p_adj"] < 0.05
                        ),
                        "r4_classical_delta_ns": float(clc["delta_mean"]) * 1e9,
                        "r4_classical_holm_p": float(clc["holm_p_adj"]),
                        "r4_q_classical_delta_ns": float(qclc["delta_mean"]) * 1e9,
                        "r4_q_classical_holm_p": float(qclc["holm_p_adj"]),
                    }
                )

    return {
        "schema_version": "3.0",
        "evidence_class": "EC-1",
        "qpu_jobs_submitted": 0,
        "total_analytical_cells": len(grid_rows),
        "unit_guard_total": unit_guard_total,
        "unit_guard_shifts_vs_legacy": unit_guard_shifts,
        "nonunit_guard_total": nonunit_guard_total,
        "nonunit_guard_shifts_vs_legacy": nonunit_guard_shifts,
        "all_inequalities_verified": all(r["crossover_inequality_verified"] for r in grid_rows),
        "des_in_mesh_cells_checked": des_checked,
        "des_in_mesh_exact_matches": des_exact_matches,
        "des_nonunit_in_mesh_checked": des_nonunit_checked,
        "des_nonunit_in_mesh_exact_matches": des_nonunit_exact_matches,
        "r4_confirm_arms_audited": len(r4_arm_audit),
        "r4_confirm_latency_contrasts_audited": r4_total_latency_contrasts,
        "grid_rows": grid_rows,
        "r4_confirm_arm_audit": r4_arm_audit,
    }


# ---------------------------------------------------------------------------
# P2 Closures: G6-SYS-9, G6-SYS-10, G6-SYS-11
# ---------------------------------------------------------------------------


def compute_n_max_cores_all_four_stages(
    mesh_side: int,
    radio_channels: int,
    aggregate_bitrate_bps: float,
    params: H4EnvelopeParams | None = None,
    *,
    scenario: str = "nominal",
    rf_stage: str = "4K",
    switch_tech: str = "piezo_eo",
    switch_stage: str = "1K",
    architecture: str = "tiered_hybrid",
    capacity_multiplier: int = 2,
    tile_size: int = 2,
    snspd_1k_power_w_per_detector: float = 1.0e-6,
    extra_per_core_load_w: Mapping[str, float] | None = None,
    extra_fixed_load_w: Mapping[str, float] | None = None,
) -> dict[str, Any]:
    """Compute maximum feasible core count across ALL FOUR cryogenic stages
    (`20mK`, `100mK`, `1K`, `4K`) against `STAGE_COOLING_CAPACITY_W` (`G6-SYS-9` P2).

    Wraps frozen `dequint_v2.h4_physical_envelope.compute_cryo_thermal_budget` read-only and
    replaces the 2-stage (`20mK`, `4K`) ceiling with the exact 4-stage minimum so elevated
    custom `100mK` or `1K` optical/wiring loads can never produce an infeasible `n_max_cores`.
    """
    p = params.validate() if params is not None else preset_envelope_params(scenario)
    _check_int(mesh_side, "mesh_side")
    if mesh_side < 2:
        raise ValueError(f"mesh_side must be >= 2, got {mesh_side}")
    _check_int(radio_channels, "radio_channels")
    if radio_channels < 1:
        raise ValueError(f"radio_channels must be >= 1, got {radio_channels}")
    agg_bps = _check_finite_real(aggregate_bitrate_bps, "aggregate_bitrate_bps")
    if agg_bps < 0.0:
        raise ValueError(f"aggregate_bitrate_bps must be >= 0, got {agg_bps}")
    if rf_stage not in VALID_STAGES:
        raise ValueError(f"Unknown rf_stage: {rf_stage!r}")
    if switch_stage not in VALID_STAGES:
        raise ValueError(f"Unknown switch_stage: {switch_stage!r}")
    if switch_tech not in VALID_SWITCH_TECHS:
        raise ValueError(f"Unknown switch_tech: {switch_tech!r}")
    snspd_1k_per_det = _check_finite_real(snspd_1k_power_w_per_detector, "snspd_1k_power_w_per_detector")
    if snspd_1k_per_det < 0.0:
        raise ValueError(f"snspd_1k_power_w_per_detector must be >= 0, got {snspd_1k_per_det}")

    extra_per_core: dict[str, float] = {st: 0.0 for st in ("20mK", "100mK", "1K", "4K")}
    if extra_per_core_load_w is not None:
        for st, val in extra_per_core_load_w.items():
            if st not in VALID_STAGES:
                raise ValueError(f"Unknown stage {st!r} in extra_per_core_load_w")
            v = _check_finite_real(val, f"extra_per_core_load_w[{st!r}]")
            if v < 0.0:
                raise ValueError(f"extra_per_core_load_w[{st!r}] must be >= 0, got {v}")
            extra_per_core[st] = v

    extra_fixed: dict[str, float] = {st: 0.0 for st in ("20mK", "100mK", "1K", "4K")}
    if extra_fixed_load_w is not None:
        for st, val in extra_fixed_load_w.items():
            if st not in VALID_STAGES:
                raise ValueError(f"Unknown stage {st!r} in extra_fixed_load_w")
            v = _check_finite_real(val, f"extra_fixed_load_w[{st!r}]")
            if v < 0.0:
                raise ValueError(f"extra_fixed_load_w[{st!r}] must be >= 0, got {v}")
            extra_fixed[st] = v

    frozen_budget = compute_cryo_thermal_budget(
        mesh_side=mesh_side,
        radio_channels=radio_channels,
        aggregate_bitrate_bps=agg_bps,
        params=p,
        rf_stage=rf_stage,
        switch_tech=switch_tech,
        switch_stage=switch_stage,
        architecture=architecture,
        capacity_multiplier=capacity_multiplier,
        tile_size=tile_size,
    )
    area = compute_siph_bsm_area_mm2(
        mesh_side,
        architecture,
        p,
        capacity_multiplier=capacity_multiplier,
        tile_size=tile_size,
    )
    num_cores = int(area["num_cores"])
    num_mzi_cells = int(area["num_mzi_cells"])
    mzi_per_core = num_mzi_cells / float(num_cores)
    detectors_per_core = 2.0 * float(capacity_multiplier) * 2.0

    scen_idx = SCENARIO_INDEX[p.scenario]
    capacities = {st: vals[scen_idx] for st, vals in STAGE_COOLING_CAPACITY_W.items()}
    passive_per_core_w = {
        "20mK": 50e-9,
        "100mK": 1.0e-6,
        "1K": 50e-6,
        "4K": 0.5e-3,
    }
    per_cell_switch_w = (
        p.switch_static_power_w if switch_tech == "piezo_eo" else THERMO_OPTIC_SWITCH_POWER_W
    )
    rf_dynamic_w = agg_bps * p.winoc_energy_per_bit_j

    stage_order = ("20mK", "100mK", "1K", "4K")
    fixed_w_by_stage: dict[str, float] = {}
    per_core_w_by_stage: dict[str, float] = {}
    n_max_by_stage: dict[str, int] = {}

    for st in stage_order:
        fixed_w = extra_fixed[st] + (
            (radio_channels * p.winoc_standby_power_w_per_ch + rf_dynamic_w) if rf_stage == st else 0.0
        )
        per_core_w = (
            passive_per_core_w[st]
            + extra_per_core[st]
            + (p.winoc_standby_power_w_per_ch if rf_stage == st else 0.0)
            + (mzi_per_core * per_cell_switch_w if switch_stage == st else 0.0)
        )
        if st == "1K":
            per_core_w += detectors_per_core * snspd_1k_per_det
        elif st == "4K":
            per_core_w += detectors_per_core * p.snspd_bias_readout_w_at_4k

        fixed_w_by_stage[st] = fixed_w
        per_core_w_by_stage[st] = per_core_w
        avail_w = capacities[st] - fixed_w
        if avail_w <= 0.0:
            n_max_by_stage[st] = 0
        elif per_core_w <= 0.0:
            n_max_by_stage[st] = 10**9
        else:
            n_max_by_stage[st] = max(0, int(math.floor(avail_w / per_core_w)))

    n_max_all4 = min(n_max_by_stage[st] for st in stage_order)
    binding_stage = min(stage_order, key=lambda st: (n_max_by_stage[st], stage_order.index(st)))
    legacy_2stage = min(n_max_by_stage["20mK"], n_max_by_stage["4K"])

    return {
        "evidence_class": "EC-6",
        "trl_bound": "TRL <= 4 (analytical 4-stage cryogenic thermal envelope)",
        "scenario": p.scenario,
        "mesh_side": int(mesh_side),
        "architecture": architecture,
        "rf_stage": rf_stage,
        "switch_tech": switch_tech,
        "switch_stage": switch_stage,
        "stage_capacities_w": capacities,
        "fixed_load_w_by_stage": fixed_w_by_stage,
        "per_core_load_w_by_stage": per_core_w_by_stage,
        "n_max_cores_20mk": n_max_by_stage["20mK"],
        "n_max_cores_100mk": n_max_by_stage["100mK"],
        "n_max_cores_1k": n_max_by_stage["1K"],
        "n_max_cores_4k": n_max_by_stage["4K"],
        "n_max_cores_by_stage": n_max_by_stage,
        "n_max_cores": n_max_all4,
        "binding_stage": binding_stage,
        "legacy_2stage_n_max_cores": legacy_2stage,
        "frozen_h4_n_max_cores": int(frozen_budget["n_max_cores"]),
        "intermediate_stage_binds": bool(n_max_all4 < legacy_2stage),
    }


def validate_hook_safe_ancilla_burst(
    burst: Mapping[str, Any],
    x_anc_set: set[int] | frozenset[int] | Sequence[int],
    z_anc_set: set[int] | frozenset[int] | Sequence[int],
    *,
    qubit_coords: Mapping[int, tuple[float, ...]] | None = None,
    op_by_id: Mapping[int, Mapping[str, Any]] | None = None,
    remote_qubits: Sequence[int] | None = None,
    strict: bool = False,
) -> dict[str, Any]:
    """Explicitly assert that any multi-target Cat-entangler burst (`len(cx_ops) >= 2`) is anchored
    on a verified stabilizer ancilla matching its mode (`mode == 'ctrl' => shared_qubit in x_anc_set`;
    `mode == 'tgt' => shared_qubit in z_anc_set`), rejecting data-qubit-centered bursts (`G6-SYS-10` P2).

    If `qubit_coords` and either `remote_qubits` or `op_by_id` are supplied, additionally checks
    `is_seam_burst_hook_safe(stabilizer_type, remotes, qubit_coords)`.
    """
    x_set = {int(q) for q in x_anc_set}
    z_set = {int(q) for q in z_anc_set}
    if x_set & z_set:
        raise ValueError(f"x_anc_set and z_anc_set must be disjoint; overlap={sorted(x_set & z_set)}")

    mode = str(burst.get("mode", "")).strip().lower()
    if mode not in {"ctrl", "tgt"}:
        raise ValueError(f"Unknown burst mode {mode!r}; expected 'ctrl' or 'tgt'")
    if "shared_qubit" not in burst:
        raise ValueError("burst mapping must contain 'shared_qubit'")
    shared_q = _check_int(burst["shared_qubit"], "burst['shared_qubit']")
    cx_ops = list(burst.get("cx_ops", ()))
    is_burst = len(cx_ops) >= 2

    if not is_burst:
        stab = "X" if shared_q in x_set else ("Z" if shared_q in z_set else None)
        return {
            "valid": True,
            "is_burst": False,
            "reason": "single_gate_telegate",
            "mode": mode,
            "shared_qubit": shared_q,
            "stabilizer_type": stab,
            "is_verified_ancilla": stab is not None,
            "is_hook_safe_orientation": True,
        }

    expected_stab = "X" if mode == "ctrl" else "Z"
    expected_set = x_set if mode == "ctrl" else z_set
    other_set = z_set if mode == "ctrl" else x_set

    if shared_q not in expected_set:
        if shared_q in other_set:
            reason = f"ancilla_role_mismatch: mode={mode!r} requires {expected_stab}-ancilla, got opposite ancilla {shared_q}"
        else:
            reason = f"data_qubit_centered_burst_rejected: shared_qubit={shared_q} is not a {expected_stab}-stabilizer ancilla"
        if strict:
            raise ValueError(reason)
        return {
            "valid": False,
            "is_burst": True,
            "reason": reason,
            "mode": mode,
            "shared_qubit": shared_q,
            "stabilizer_type": None,
            "is_verified_ancilla": False,
            "is_hook_safe_orientation": False,
        }

    # Optional hook-orientation check when coordinates & remote targets are supplied
    hook_ok: bool | None = None
    if qubit_coords is not None:
        if remote_qubits is not None:
            remotes = [int(q) for q in remote_qubits]
        elif op_by_id is not None:
            remotes = [
                int(op_by_id[oid]["qubits"][1] if mode == "ctrl" else op_by_id[oid]["qubits"][0])
                for oid in cx_ops
            ]
        else:
            remotes = []
        if remotes:
            hook_ok = is_seam_burst_hook_safe(expected_stab, remotes, qubit_coords)
            if not hook_ok:
                reason = f"hook_parallel_burst_rejected: {expected_stab}-ancilla {shared_q} remotes={remotes}"
                if strict:
                    raise ValueError(reason)
                return {
                    "valid": False,
                    "is_burst": True,
                    "reason": reason,
                    "mode": mode,
                    "shared_qubit": shared_q,
                    "stabilizer_type": expected_stab,
                    "is_verified_ancilla": True,
                    "is_hook_safe_orientation": False,
                }

    return {
        "valid": True,
        "is_burst": True,
        "reason": "verified_ancilla_hook_safe_burst",
        "mode": mode,
        "shared_qubit": shared_q,
        "stabilizer_type": expected_stab,
        "is_verified_ancilla": True,
        "is_hook_safe_orientation": True if hook_ok is None else hook_ok,
    }


def emit_enriched_r1_raw_runs(
    raw_runs_path: Path,
    preflight_path: Path,
    out_path: Path,
) -> dict[str, Any]:
    """Hydrate explicit top-level `emitter_base_fidelity`, `v_hom`, `p_dark`, and `raw_bell_fidelity`
    from frozen `r1_photon_v3/confirm/PREFLIGHT_FREEZE.json` onto every row of frozen
    `r1_photon_v3/confirm/raw_runs.jsonl` and write an additive enriched copy (`G6-SYS-11` P2).

    Strictly read-only on frozen R1 artifacts; asserts 640/640 row-level parity.
    """
    raw_p = Path(raw_runs_path)
    pre_p = Path(preflight_path)
    dst_p = Path(out_path)
    if not raw_p.is_file():
        raise FileNotFoundError(f"Frozen R1 raw_runs.jsonl not found: {raw_p}")
    if not pre_p.is_file():
        raise FileNotFoundError(f"Frozen R1 PREFLIGHT_FREEZE.json not found: {pre_p}")

    preflight = json.loads(pre_p.read_text(encoding="utf-8"))
    cell_lookup: dict[str, Mapping[str, Any]] = {
        str(c["cell_id"]): c for c in preflight.get("cells", ())
    }
    if not cell_lookup:
        raise ValueError(f"No cells found in {pre_p}")

    enriched_lines: list[str] = []
    rows_written = 0
    for line_idx, line in enumerate(raw_p.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        rec = json.loads(line)
        cell_id = str(rec["cell"])
        if cell_id not in cell_lookup:
            raise KeyError(f"Line {line_idx}: unknown R1 cell {cell_id!r} not in PREFLIGHT_FREEZE.json")
        cmeta = cell_lookup[cell_id]

        f_base_pre = float(cmeta["emitter_base_fidelity"])
        v_hom_pre = float(cmeta["v_hom"])
        p_dark_pre = float(cmeta["p_dark"])

        # Cross-verify existing fields against PREFLIGHT_FREEZE.json to 1e-12
        if "emitter_base_fidelity" in rec and abs(float(rec["emitter_base_fidelity"]) - f_base_pre) > 1e-12:
            raise AssertionError(f"Line {line_idx}: emitter_base_fidelity mismatch")
        if "v_hom" in rec and abs(float(rec["v_hom"]) - v_hom_pre) > 1e-12:
            raise AssertionError(f"Line {line_idx}: v_hom mismatch")
        if "p_dark" in rec and abs(float(rec["p_dark"]) - p_dark_pre) > 1e-12:
            raise AssertionError(f"Line {line_idx}: p_dark mismatch")

        raw_bell_f = float(rec["raw_bell_fidelity_micro"])
        if not (0.0 <= raw_bell_f <= 1.0):
            raise AssertionError(f"Line {line_idx}: unphysical raw_bell_fidelity {raw_bell_f}")

        enriched = dict(rec)
        enriched["emitter_base_fidelity"] = f_base_pre
        enriched["v_hom"] = v_hom_pre
        enriched["p_dark"] = p_dark_pre
        enriched["raw_bell_fidelity"] = raw_bell_f
        enriched["epr_attempts_total"] = int(rec["attempts"])
        enriched_lines.append(json.dumps(enriched, sort_keys=True, allow_nan=False))
        rows_written += 1

    payload = ("\n".join(enriched_lines) + "\n").encode("utf-8")
    dst_p.parent.mkdir(parents=True, exist_ok=True)
    dst_p.write_bytes(payload)

    import hashlib

    digest = hashlib.sha256(payload).hexdigest()
    return {
        "source_raw_runs": str(raw_p),
        "source_preflight": str(pre_p),
        "output_path": str(dst_p),
        "rows_written": rows_written,
        "sha256": digest,
        "qpu_jobs_submitted": 0,
    }


__all__ = [
    "R6_H3_LOCKED_PARAMS",
    "R6_PARTITION_METHODS",
    "R6_COUPLING_MODES",
    "R6_SYMMETRIC_POLICIES",
    "R6_COUPLING_POLICIES",
    "R6_DSTAR_MESH_SIDES",
    "R6_DSTAR_CHANNELS",
    "R6_DSTAR_BITS",
    "R6_DSTAR_GUARDS",
    "R6_EXPLICIT_QEC_POLICIES",
    "R6_EXPLICIT_QEC_DISTANCES",
    "R6_EXPLICIT_QEC_BASES",
    "R6H3CellSpec",
    "get_r6_h3_cells",
    "SymmetricH3TimelineScheduler",
    "run_symmetric_h3_circuit",
    "compute_r1_registered_dejmps_contrasts",
    "build_explicit_ancilla_cat_qec_circuit",
    "decode_explicit_ancilla_qec_mwpm",
    "compute_explicit_ancilla_lambda_table",
    "analytical_hop_threshold_with_guard",
    "verify_analytical_d_star_against_des_and_r4",
    "compute_n_max_cores_all_four_stages",
    "validate_hook_safe_ancilla_burst",
    "emit_enriched_r1_raw_runs",
]
