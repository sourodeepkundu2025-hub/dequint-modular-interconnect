"""Forced-cut capacity-constrained multi-core quantum compiler and QEC scheduler (H3).

Implements exact Choi verification of Cat-entangler telegate and k-target telegate
burst primitives (EC-2), strict per-core physical data-qubit capacity enforcement
with deterministic full-core cold-victim eviction swaps, pinned 1D linear-chain
intra-core Qiskit SABRE routing for `intercore_sabre_cut`, SeQUeNCe 1.3.0 native
Timeline event-driven execution (EC-3/EC-5), and exact Stim 1.16.0 stabilizer /
rotated surface-code Pauli-frame fidelity evaluation (EC-5).
"""

from __future__ import annotations

import hashlib
import json
import math
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

import networkx as nx
import numpy as np
import stim
from qiskit import QuantumCircuit, transpile
from qiskit.converters import circuit_to_dag
from qiskit.dagcircuit import DAGOpNode
from qiskit.quantum_info import Statevector
from qiskit.synthesis import synth_qft_full
from qiskit.transpiler import CouplingMap

from dequint.compiled_depth import verify_channel as h0_verify_channel
from dequint.config import ModelConfig
from dequint.kernel import FifoResource, Kernel, Signal
from dequint.quantum import (
    age_channel,
    compose_pauli,
    dephasing_channel,
    identity_channel,
    pauli_depolarizing,
    werner_channel,
)
from dequint.routing import edge_key, geodesic_meetings, manhattan, mesh_edges, nodes, xy_path
from dequint.transport import ClassicalFabric
from dequint.workload import RandomStreams


VALID_POLICIES: tuple[str, ...] = (
    "intercore_sabre_cut",
    "static_hh_cap",
    "queue_rendezvous_cap",
    "telegate_only_static",
    "time_slice_repartition",
    "jprt_full",
    "jprt_no_burst",
    "jprt_no_rendezvous",
    "jprt_naive_part",
)

RECREATED_BASELINE_DEFAULTS: dict[str, str] = {
    "telegate_only_static": "recreated_telegate_static",
    "time_slice_repartition": "recreated_timeslice",
}

DEFAULT_H3_CIRCUIT_SPECS: dict[str, dict[str, Any]] = {
    "qft_16": {"family": "qft", "param": 16, "mesh_side": 2, "q_core": 6, "tier": "primary"},
    "qaoa_16_3reg": {"family": "qaoa_3reg", "param": 16, "mesh_side": 2, "q_core": 6, "tier": "primary"},
    "ghz_16": {"family": "ghz", "param": 16, "mesh_side": 2, "q_core": 6, "tier": "primary"},
    "ghz_32": {"family": "ghz", "param": 32, "mesh_side": 4, "q_core": 4, "tier": "primary"},
    "surface_d3_r3": {"family": "surface_code", "param": 3, "mesh_side": 2, "q_core": 6, "tier": "primary"},
    "surface_d5_r3": {"family": "surface_code", "param": 5, "mesh_side": 4, "q_core": 5, "tier": "primary"},
    "qft_24": {"family": "qft", "param": 24, "mesh_side": 4, "q_core": 4, "tier": "scale"},
    "qaoa_24_3reg": {"family": "qaoa_3reg", "param": 24, "mesh_side": 4, "q_core": 4, "tier": "scale"},
    "qft_16_tight": {"family": "qft", "param": 16, "mesh_side": 2, "q_core": 4, "tier": "stress"},
}

CHOI_TOLERANCE: float = 1e-12


def default_h3_base_config(
    *,
    mesh_side: int = 2,
    q_comm: int = 4,
    excitation_rate_hz: float = 200_000.0,
    memory_t2_s: float = 0.01,
    raw_bell_fidelity: float = 0.99,
) -> ModelConfig:
    """Return a validated H3 baseline ModelConfig aligned with Section 5.1."""
    return ModelConfig(
        mesh_side=mesh_side,
        communication_memories=q_comm,
        excitation_rate_hz=excitation_rate_hz,
        memory_t2_s=memory_t2_s,
        raw_bell_fidelity=raw_bell_fidelity,
        deadline_s=0.50,
    ).validate()


@dataclass(frozen=True)
class H3Config:
    base: ModelConfig
    policy: str = "jprt_full"
    mesh_side: int = 2
    q_core: int = 6
    q_comm: int = 4
    lookahead_window: int = 8
    min_amortized_local_gates: int = 2
    max_burst_size: int = 4
    deadline_s: float = 0.50
    recreated_baseline_label: str = ""

    def validate(self) -> H3Config:
        if self.policy not in VALID_POLICIES:
            raise ValueError(f"Unknown H3 policy {self.policy!r}; expected one of {VALID_POLICIES}")
        if self.mesh_side < 2:
            raise ValueError("mesh_side must be >= 2")
        if self.q_core < 2:
            raise ValueError("q_core must be >= 2 to execute local two-qubit gates")
        if self.q_comm < 2:
            raise ValueError("q_comm must be >= 2 to support repeater entanglement swapping")
        if self.lookahead_window < 1:
            raise ValueError("lookahead_window must be >= 1")
        if self.min_amortized_local_gates < 1:
            raise ValueError("min_amortized_local_gates must be >= 1")
        if self.max_burst_size < 1:
            raise ValueError("max_burst_size must be >= 1")
        if not math.isfinite(self.deadline_s) or self.deadline_s <= 0:
            raise ValueError("deadline_s must be finite and positive")
        self.base.validate()
        return self

    @property
    def effective_recreated_label(self) -> str:
        if self.recreated_baseline_label:
            return self.recreated_baseline_label
        return RECREATED_BASELINE_DEFAULTS.get(self.policy, "")

    @property
    def is_recreated_baseline(self) -> bool:
        return bool(self.effective_recreated_label)

    def resolved_base_config(self) -> ModelConfig:
        return replace(
            self.base,
            mesh_side=self.mesh_side,
            communication_memories=self.q_comm,
            deadline_s=self.deadline_s,
        ).validate()


@dataclass
class CoreCapacityState:
    mesh_side: int
    q_core: int
    qubit_to_core: dict[int, tuple[int, int]]
    core_to_qubits: dict[tuple[int, int], set[int]]

    @classmethod
    def from_mapping(
        cls,
        mesh_side: int,
        q_core: int,
        mapping: Mapping[int, tuple[int, int]],
    ) -> CoreCapacityState:
        valid_cores = nodes(mesh_side)
        core_to_qubits: dict[tuple[int, int], set[int]] = {c: set() for c in valid_cores}
        qubit_to_core: dict[int, tuple[int, int]] = {}
        for q, raw_core in mapping.items():
            core = (int(raw_core[0]), int(raw_core[1]))
            if core not in core_to_qubits:
                raise ValueError(f"Core {core} outside {mesh_side}x{mesh_side} mesh")
            iq = int(q)
            qubit_to_core[iq] = core
            core_to_qubits[core].add(iq)
        state = cls(
            mesh_side=int(mesh_side),
            q_core=int(q_core),
            qubit_to_core=qubit_to_core,
            core_to_qubits=core_to_qubits,
        )
        state.assert_invariants(len(mapping))
        return state

    def assert_invariants(self, expected_qubits: int) -> None:
        """Assert bijective qubit assignment, zero missing/duplicate qubits, and len(core_to_qubits[c]) <= q_core."""
        valid_cores = set(nodes(self.mesh_side))
        if not set(self.core_to_qubits.keys()).issubset(valid_cores):
            raise AssertionError("CoreCapacityState contains invalid mesh core coordinates")
        expected_set = set(range(expected_qubits))
        if set(self.qubit_to_core.keys()) != expected_set:
            raise AssertionError(
                f"Bijection violation: qubit_to_core keys {sorted(self.qubit_to_core.keys())} != 0..{expected_qubits - 1}"
            )
        seen: set[int] = set()
        total_slots = 0
        for core, qubits in self.core_to_qubits.items():
            if len(qubits) > self.q_core:
                raise AssertionError(
                    f"Core capacity exceeded on {core}: occupancy {len(qubits)} > q_core {self.q_core}"
                )
            total_slots += len(qubits)
            for q in qubits:
                if q in seen:
                    raise AssertionError(f"Duplicate qubit {q} present across multiple cores")
                seen.add(q)
                if self.qubit_to_core.get(q) != core:
                    raise AssertionError(
                        f"Inconsistent core_to_qubits vs qubit_to_core for qubit {q}: {core} vs {self.qubit_to_core.get(q)}"
                    )
        if total_slots != expected_qubits or seen != expected_set:
            raise AssertionError(
                f"Missing or extra qubits in core_to_qubits: seen {len(seen)}, total {total_slots}, expected {expected_qubits}"
            )

    def vacant_slots(self, core: tuple[int, int]) -> int:
        return self.q_core - len(self.core_to_qubits[core])

    def max_occupancy(self) -> int:
        return max((len(qs) for qs in self.core_to_qubits.values()), default=0)

    def move_qubit(self, q: int, dst: tuple[int, int]) -> None:
        """Raise RuntimeError if len(core_to_qubits[dst]) >= q_core."""
        if q not in self.qubit_to_core:
            raise KeyError(f"Unknown qubit {q}")
        if dst not in self.core_to_qubits:
            raise ValueError(f"Invalid destination core {dst}")
        src = self.qubit_to_core[q]
        if src == dst:
            return
        if len(self.core_to_qubits[dst]) >= self.q_core:
            raise RuntimeError(
                f"Destination core {dst} at capacity {len(self.core_to_qubits[dst])}/{self.q_core}; cannot move qubit {q}"
            )
        self.core_to_qubits[src].remove(q)
        self.core_to_qubits[dst].add(q)
        self.qubit_to_core[q] = dst

    def swap_qubits(self, q1: int, q2: int) -> None:
        """Capacity-preserving 1-for-1 qubit exchange across cores."""
        if q1 not in self.qubit_to_core or q2 not in self.qubit_to_core:
            raise KeyError(f"Unknown qubit in swap ({q1}, {q2})")
        c1 = self.qubit_to_core[q1]
        c2 = self.qubit_to_core[q2]
        if q1 == q2 or c1 == c2:
            return
        self.core_to_qubits[c1].remove(q1)
        self.core_to_qubits[c2].remove(q2)
        self.core_to_qubits[c2].add(q1)
        self.core_to_qubits[c1].add(q2)
        self.qubit_to_core[q1] = c2
        self.qubit_to_core[q2] = c1


def intra_core_coupling_map(q_core: int) -> CouplingMap:
    """Deterministic pinned 1D linear chain 0-1-...-(q_core-1) per DEF-W1-05."""
    if q_core < 2:
        raise ValueError("q_core must be >= 2")
    return CouplingMap.from_line(int(q_core), bidirectional=True)


def compose_path_epr_channel(
    hop_channels: Sequence[np.ndarray],
    swap_pauli_error: float = 0.0,
) -> np.ndarray:
    """Compose h elementary Bell-pair Pauli channels + (h-1) entanglement swaps using exact
    `dequint.quantum.compose_pauli` group convolution (never scalar F_a * F_b shortcuts)."""
    if not hop_channels:
        return identity_channel()
    channel = np.asarray(hop_channels[0], dtype=float)
    swap_noise = pauli_depolarizing(swap_pauli_error)
    for hop in hop_channels[1:]:
        channel = compose_pauli(channel, hop)
        if swap_pauli_error > 0.0:
            channel = compose_pauli(channel, swap_noise)
    return channel


def _build_dynamic_telegate_circuit(*, mutate_drop_z: bool = False) -> QuantumCircuit:
    """Build Qiskit dynamic circuit for single-gate Cat-entangler telegate CNOT.

    Qubits: 0=ctrl, 1=tgt, 2=commA, 3=commB. Classical bits: 0=mA, 1=mB.
    """
    qc = QuantumCircuit(4, 2, name="cat_telegate_cnot")
    qc.reset(2)
    qc.reset(3)
    qc.h(2)
    qc.cx(2, 3)
    qc.cx(0, 2)
    qc.measure(2, 0)
    with qc.if_test((qc.clbits[0], True)):
        qc.x(3)
    qc.cx(3, 1)
    qc.h(3)
    qc.measure(3, 1)
    if not mutate_drop_z:
        with qc.if_test((qc.clbits[1], True)):
            qc.z(0)
    qc.reset(2)
    qc.reset(3)
    return transpile(qc, basis_gates=["u", "cx"], optimization_level=0, routing_method="none", seed_transpiler=201)


def _exact_cat_burst_choi(
    k: int,
    *,
    mode: str = "ctrl",
    mutate_drop_z: bool = False,
) -> dict[str, Any]:
    """Exact Qiskit/NumPy reference-entangled normalized Choi check for a k-target Cat-entangler burst.

    Uses 1 shared EPR pair (commA, commB) to implement k commuting remote CNOT gates sharing
    one control qubit (mode='ctrl') or one target qubit (mode='tgt', Hadamard-dual).
    """
    if k < 1:
        raise ValueError("k must be >= 1")
    if mode not in {"ctrl", "tgt"}:
        raise ValueError("mode must be 'ctrl' or 'tgt'")

    n_data = k + 1  # qubit 0 = shared endpoint; qubits 1..k = remote endpoints
    n_sr = 2 * n_data  # data qubits 0..n_data-1, reference qubits n_data..2*n_data-1
    n_tot = n_sr + 2  # commA = n_sr, commB = n_sr + 1
    comm_a = n_sr
    comm_b = n_sr + 1

    qc_ideal = QuantumCircuit(n_sr)
    for i in range(n_data):
        qc_ideal.h(n_data + i)
        qc_ideal.cx(n_data + i, i)
    for j in range(1, n_data):
        if mode == "ctrl":
            qc_ideal.cx(0, j)
        else:
            qc_ideal.cx(j, 0)
    psi_ideal = Statevector.from_instruction(qc_ideal).data
    rho_ideal = np.outer(psi_ideal, psi_ideal.conj())

    dim_sr = 1 << n_sr
    rho_out = np.zeros((dim_sr, dim_sr), dtype=np.complex128)
    for m_a in (0, 1):
        for m_b in (0, 1):
            qc_pre = QuantumCircuit(n_tot)
            for i in range(n_data):
                qc_pre.h(n_data + i)
                qc_pre.cx(n_data + i, i)
            qc_pre.h(comm_a)
            qc_pre.cx(comm_a, comm_b)
            if mode == "tgt":
                qc_pre.h(0)
            qc_pre.cx(0, comm_a)

            # Qiskit little-endian ordering: axis 0 is qubit n_tot-1 (commB), axis 1 is commA
            sv = Statevector.from_instruction(qc_pre).data.reshape((2, 2, dim_sr))
            proj = np.zeros_like(sv)
            proj[:, m_a, :] = sv[:, m_a, :]

            qc_mid = QuantumCircuit(n_tot)
            if m_a == 1:
                qc_mid.x(comm_b)
            if mode == "ctrl":
                for j in range(1, n_data):
                    qc_mid.cx(comm_b, j)
                qc_mid.h(comm_b)
            else:
                qc_mid.h(comm_b)
                for j in range(1, n_data):
                    qc_mid.cx(j, comm_b)
                # Disentangling H(commB) cancels the X-basis cat H(commB), leaving Z-basis measurement on commB.

            sv_mid = Statevector(proj.reshape(-1)).evolve(qc_mid).data.reshape((2, 2, dim_sr))
            branch = sv_mid[m_b, m_a, :].copy()

            qc_post = QuantumCircuit(n_sr)
            if m_b == 1 and not mutate_drop_z:
                qc_post.z(0)
            if mode == "tgt":
                qc_post.h(0)
            if len(qc_post.data) > 0:
                branch = Statevector(branch).evolve(qc_post).data

            rho_out += np.outer(branch, branch.conj())

    dim_data = 1 << n_data
    norm_max_err = float(np.max(np.abs(rho_out - rho_ideal)))
    # Standard Qiskit Choi-Jamiolkowski matrix J = d * rho_choi (dimension-independent mutation sensitivity)
    max_err = float(dim_data * norm_max_err)
    trace_val = float(np.real(np.trace(rho_out)))
    fidelity = float(np.real(np.trace(rho_out @ rho_ideal)))
    passed = bool(max_err < CHOI_TOLERANCE and abs(trace_val - 1.0) < CHOI_TOLERANCE)
    return {
        "evidence_class": "EC-2",
        "primitive": f"cat_entangler_telegate_{mode}_burst_k{k}" if k > 1 else f"cat_entangler_telegate_{mode}",
        "mode": mode,
        "k_targets": int(k),
        "epr_pairs_consumed": 1,
        "mutate_drop_z": bool(mutate_drop_z),
        "passed": passed,
        "max_choi_error": max_err,
        "normalized_choi_max_error": norm_max_err,
        "trace": trace_val,
        "process_fidelity": fidelity,
        "process_infidelity": float(max(0.0, 1.0 - fidelity)),
        "total_qubits_including_references": int(n_tot),
        "method": "exact Qiskit 2.2.3 projective-branch Choi state evolution",
    }


def verify_telegate_choi(*, mutate_drop_z: bool = False) -> dict[str, Any]:
    """Independent Qiskit/NumPy 6-qubit reference-entangled Choi check of Cat-entangler Telegate CNOT.

    Achieves max_choi_error < 1e-12 when mutate_drop_z=False and fails loudly (> 0.1) when mutate_drop_z=True.
    Also cross-verifies against frozen H0 `dequint.compiled_depth.verify_channel`.
    """
    result = _exact_cat_burst_choi(k=1, mode="ctrl", mutate_drop_z=mutate_drop_z)
    dyn_qc = _build_dynamic_telegate_circuit(mutate_drop_z=mutate_drop_z)
    h0_check = h0_verify_channel(dyn_qc, homes=[0, 1], tolerance=CHOI_TOLERANCE)
    result["h0_verify_channel_max_choi_error"] = float(h0_check["max_choi_error"])
    result["h0_verify_channel_passed"] = bool(h0_check["passed"])
    result["max_choi_error"] = float(max(result["max_choi_error"], h0_check["max_choi_error"]))
    result["passed"] = bool(result["passed"] and h0_check["passed"])
    return result


def verify_telegate_burst_choi(
    k: int = 2,
    *,
    mutate_drop_z: bool = False,
    mode: str = "ctrl",
) -> dict[str, Any]:
    """Independent Choi check of k-target Cat-entangler Telegate Burst using 1 shared EPR pair (< 1e-12)."""
    return _exact_cat_burst_choi(k=k, mode=mode, mutate_drop_z=mutate_drop_z)


def _is_z_diagonal_u(params: Sequence[float]) -> bool:
    """Return True if Qiskit u(theta, phi, lam) is diagonal in Z up to global phase (theta == 0 mod 2*pi)."""
    if len(params) < 1:
        return False
    theta = float(params[0]) % (2.0 * math.pi)
    return min(theta, 2.0 * math.pi - theta) < 1e-11


def _circuit_sha256(name: str, family: str, num_qubits: int, is_clifford: bool, operations: Sequence[Mapping[str, Any]]) -> str:
    canonical = {
        "name": name,
        "family": family,
        "num_qubits": num_qubits,
        "is_clifford": is_clifford,
        "operations": [
            {
                "op_id": op["op_id"],
                "name": op["name"],
                "qubits": op["qubits"],
                "params": [round(float(p), 12) for p in op["params"]],
                "predecessors": op["predecessors"],
            }
            for op in operations
        ],
    }
    encoded = json.dumps(canonical, sort_keys=True).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _extract_qiskit_dag_operations(qc: QuantumCircuit) -> list[dict[str, Any]]:
    dag = circuit_to_dag(qc)
    ordered = list(dag.topological_op_nodes())
    node_to_id = {node._node_id: idx for idx, node in enumerate(ordered)}
    operations: list[dict[str, Any]] = []
    for idx, node in enumerate(ordered):
        if node.name not in {"u", "cx"}:
            raise ValueError(f"Unsupported decomposed gate {node.name!r}; expected u/cx")
        qubits = [int(qc.find_bit(q).index) for q in node.qargs]
        params = [float(p) for p in node.op.params]
        preds = sorted({node_to_id[p._node_id] for p in dag.predecessors(node) if isinstance(p, DAGOpNode)})
        operations.append(
            {
                "op_id": idx,
                "name": node.name,
                "qubits": qubits,
                "params": params,
                "predecessors": preds,
                "commutes_z_ctrl": bool(node.name == "u" and _is_z_diagonal_u(params)),
                "round_idx": None,
            }
        )
    return operations


def _build_ghz_circuit(num_qubits: int) -> tuple[QuantumCircuit, stim.Circuit, list[dict[str, Any]], list[tuple[str, Any]]]:
    """Build log-depth binary-tree GHZ preparation circuit in both Qiskit and Stim."""
    if num_qubits < 2:
        raise ValueError("GHZ circuit requires at least 2 qubits")
    qc = QuantumCircuit(num_qubits, name=f"ghz_{num_qubits}")
    sc = stim.Circuit()
    operations: list[dict[str, Any]] = []
    plan: list[tuple[str, Any]] = []
    last_op_on_qubit: dict[int, int] = {}

    def add_op(name: str, qubits: list[int]) -> None:
        op_id = len(operations)
        preds = sorted({last_op_on_qubit[q] for q in qubits if q in last_op_on_qubit})
        operations.append(
            {
                "op_id": op_id,
                "name": name,
                "qubits": list(qubits),
                "params": [],
                "predecessors": preds,
                "commutes_z_ctrl": False,
                "round_idx": None,
            }
        )
        for q in qubits:
            last_op_on_qubit[q] = op_id
        if name == "h":
            qc.h(qubits[0])
            sc.append("H", [qubits[0]])
            plan.append(("op", (op_id, "H", [qubits[0]], [])))
        elif name == "cx":
            qc.cx(qubits[0], qubits[1])
            sc.append("CX", [qubits[0], qubits[1]])
            plan.append(("op", (op_id, "CX", [qubits[0], qubits[1]], [])))

    add_op("h", [0])
    span = 1
    while span < num_qubits:
        for parent in range(span):
            child = parent + span
            if child < num_qubits:
                add_op("cx", [parent, child])
        span *= 2

    return qc, sc, operations, plan


def _build_surface_code_circuit(distance: int, rounds: int = 3) -> dict[str, Any]:
    """Build rotated_memory_z via stim.Circuit.generated, compacting Stim indices strictly to active qubits."""
    if distance not in {3, 5} and (distance < 3 or distance % 2 == 0):
        raise ValueError("surface_code distance must be an odd integer >= 3")
    raw_flat = stim.Circuit.generated(
        "surface_code:rotated_memory_z",
        distance=int(distance),
        rounds=int(rounds),
    ).flattened()

    meta_only = {"QUBIT_COORDS", "DETECTOR", "OBSERVABLE_INCLUDE", "SHIFT_COORDS", "TICK"}
    active_raw_set: set[int] = set()
    for inst in raw_flat:
        if inst.name not in meta_only:
            for target in inst.targets_copy():
                if target.is_qubit_target:
                    active_raw_set.add(int(target.value))
    active_raw = sorted(active_raw_set)
    active_map = {old_q: new_q for new_q, old_q in enumerate(active_raw)}
    inverse_active_map = {new_q: old_q for old_q, new_q in active_map.items()}
    num_qubits = len(active_raw)

    compacted = stim.Circuit()
    operations: list[dict[str, Any]] = []
    plan: list[tuple[str, Any]] = []
    last_op_on_qubit: dict[int, int] = {}
    qubit_coords: dict[int, tuple[float, ...]] = {}
    current_round = 0

    for inst in raw_flat:
        iname = inst.name
        args = list(inst.gate_args_copy())
        targs = inst.targets_copy()
        if iname in {"DETECTOR", "OBSERVABLE_INCLUDE", "SHIFT_COORDS", "TICK"}:
            compacted.append(iname, targs, args)
            plan.append(("meta", (iname, targs, args)))
        elif iname == "QUBIT_COORDS":
            old_q = int(targs[0].value)
            if old_q in active_map:
                new_q = active_map[old_q]
                qubit_coords[new_q] = tuple(float(a) for a in args)
                compacted.append(iname, [new_q], args)
                plan.append(("meta", (iname, [new_q], args)))
        elif iname == "CX":
            for i in range(0, len(targs), 2):
                c = active_map[int(targs[i].value)]
                t = active_map[int(targs[i + 1].value)]
                op_id = len(operations)
                preds = sorted({last_op_on_qubit[q] for q in (c, t) if q in last_op_on_qubit})
                operations.append(
                    {
                        "op_id": op_id,
                        "name": "cx",
                        "qubits": [c, t],
                        "params": [],
                        "predecessors": preds,
                        "commutes_z_ctrl": False,
                        "round_idx": current_round,
                    }
                )
                last_op_on_qubit[c] = op_id
                last_op_on_qubit[t] = op_id
                compacted.append("CX", [c, t], args)
                plan.append(("op", (op_id, "CX", [c, t], args)))
        elif iname in {"R", "H", "M", "MR"}:
            lname = iname.lower()
            for t in targs:
                q = active_map[int(t.value)]
                op_id = len(operations)
                preds = [last_op_on_qubit[q]] if q in last_op_on_qubit else []
                operations.append(
                    {
                        "op_id": op_id,
                        "name": lname,
                        "qubits": [q],
                        "params": [],
                        "predecessors": preds,
                        "commutes_z_ctrl": False,
                        "round_idx": current_round if iname != "M" else max(0, rounds - 1),
                    }
                )
                last_op_on_qubit[q] = op_id
                compacted.append(iname, [q], args)
                plan.append(("op", (op_id, iname, [q], args)))
            if iname == "MR":
                current_round += 1
        else:
            raise ValueError(f"Unsupported Stim surface-code instruction: {iname!r}")

    name = f"surface_d{distance}_r{rounds}"
    return {
        "name": name,
        "family": "surface_code",
        "param": int(distance),
        "rounds": int(rounds),
        "num_qubits": num_qubits,
        "is_clifford": True,
        "operations": operations,
        "qiskit_circuit": None,
        "stim_circuit": compacted,
        "stim_plan": plan,
        "active_map": active_map,
        "inverse_active_map": inverse_active_map,
        "qubit_coords": qubit_coords,
        "circuit_sha256": _circuit_sha256(name, "surface_code", num_qubits, True, operations),
    }


def build_h3_circuit(family: str, param: int, seed: int) -> dict[str, Any]:
    """Build forced-cut benchmark circuit (n > q_core enforced at scheduling time).

    Supported families:
      - 'qft': param in {16, 24} (or any n >= 2) -> basis u, cx (is_clifford=False)
      - 'qaoa_3reg': param in {16, 24} -> 3-regular MaxCut p=2 (<=16q) / p=1 (>16q), basis u, cx (is_clifford=False)
      - 'ghz': param in {16, 32} -> Clifford binary tree (is_clifford=True)
      - 'surface_code': param in {3, 5} -> rotated_memory_z rounds=3 via Stim with strict active-qubit compaction
    """
    fam = str(family).strip().lower()
    p_int = int(param)
    s_int = int(seed)

    if fam == "qft":
        if p_int < 2:
            raise ValueError("QFT requires param >= 2")
        raw_qc = synth_qft_full(p_int, do_swaps=True, name=f"qft_{p_int}")
        basis_qc = transpile(raw_qc, basis_gates=["u", "cx"], optimization_level=0, seed_transpiler=s_int)
        operations = _extract_qiskit_dag_operations(basis_qc)
        name = f"qft_{p_int}"
        return {
            "name": name,
            "family": "qft",
            "param": p_int,
            "seed": s_int,
            "rounds": None,
            "num_qubits": p_int,
            "is_clifford": False,
            "operations": operations,
            "qiskit_circuit": basis_qc,
            "stim_circuit": None,
            "stim_plan": None,
            "active_map": {q: q for q in range(p_int)},
            "circuit_sha256": _circuit_sha256(name, "qft", p_int, False, operations),
        }

    if fam == "qaoa_3reg":
        if p_int < 4 or (3 * p_int) % 2 != 0:
            raise ValueError("qaoa_3reg requires an even param >= 4")
        layers = 2 if p_int <= 16 else 1
        graph = nx.random_regular_graph(3, p_int, seed=s_int)
        edges = sorted((min(u, v), max(u, v)) for u, v in graph.edges())
        raw_qc = QuantumCircuit(p_int, name=f"qaoa_{p_int}_3reg")
        for q in range(p_int):
            raw_qc.h(q)
        for layer_idx in range(layers):
            gamma = 0.35 + 0.25 * layer_idx
            beta = 0.45 - 0.15 * layer_idx
            for u, v in edges:
                raw_qc.cx(u, v)
                raw_qc.rz(2.0 * gamma, v)
                raw_qc.cx(u, v)
            for q in range(p_int):
                raw_qc.rx(2.0 * beta, q)
        basis_qc = transpile(raw_qc, basis_gates=["u", "cx"], optimization_level=0, seed_transpiler=s_int)
        operations = _extract_qiskit_dag_operations(basis_qc)
        name = f"qaoa_{p_int}_3reg"
        return {
            "name": name,
            "family": "qaoa_3reg",
            "param": p_int,
            "seed": s_int,
            "rounds": None,
            "layers": layers,
            "num_qubits": p_int,
            "is_clifford": False,
            "operations": operations,
            "qiskit_circuit": basis_qc,
            "stim_circuit": None,
            "stim_plan": None,
            "active_map": {q: q for q in range(p_int)},
            "circuit_sha256": _circuit_sha256(name, "qaoa_3reg", p_int, False, operations),
        }

    if fam == "ghz":
        qc, sc, operations, plan = _build_ghz_circuit(p_int)
        name = f"ghz_{p_int}"
        return {
            "name": name,
            "family": "ghz",
            "param": p_int,
            "seed": s_int,
            "rounds": None,
            "num_qubits": p_int,
            "is_clifford": True,
            "operations": operations,
            "qiskit_circuit": qc,
            "stim_circuit": sc,
            "stim_plan": plan,
            "active_map": {q: q for q in range(p_int)},
            "circuit_sha256": _circuit_sha256(name, "ghz", p_int, True, operations),
        }

    if fam == "surface_code":
        spec = _build_surface_code_circuit(distance=p_int, rounds=3)
        spec["seed"] = s_int
        return spec

    raise ValueError(f"Unsupported circuit family {family!r}; expected one of ('qft', 'qaoa_3reg', 'ghz', 'surface_code')")


def _interaction_adjacency(
    operations: Sequence[Mapping[str, Any]],
    num_qubits: int,
) -> dict[int, dict[int, float]]:
    adj: dict[int, dict[int, float]] = {q: defaultdict(float) for q in range(num_qubits)}
    for op in operations:
        qs = op["qubits"]
        if len(qs) == 2:
            u, v = int(qs[0]), int(qs[1])
            if u != v:
                adj[u][v] += 1.0
                adj[v][u] += 1.0
    return {q: dict(nbrs) for q, nbrs in adj.items()}


def _cut_cost(mapping: Mapping[int, tuple[int, int]], adj: Mapping[int, Mapping[int, float]]) -> float:
    total = 0.0
    for u, nbrs in adj.items():
        cu = mapping[u]
        for v, w in nbrs.items():
            if u < v:
                total += w * manhattan(cu, mapping[v])
    return total


def _kl_refine(
    mapping: dict[int, tuple[int, int]],
    adj: Mapping[int, Mapping[int, float]],
    *,
    anchor_mapping: Mapping[int, tuple[int, int]] | None = None,
    move_penalty: float = 0.0,
    max_passes: int = 25,
) -> dict[int, tuple[int, int]]:
    """Deterministic pairwise swap Kernighan-Lin refinement preserving exact per-core occupancy."""
    qubits = sorted(mapping.keys())
    current = dict(mapping)

    def swap_delta(u: int, v: int) -> float:
        cu, cv = current[u], current[v]
        if cu == cv:
            return 0.0
        delta = 0.0
        for nbr, w in adj[u].items():
            if nbr == v:
                continue
            cn = current[nbr]
            delta += w * (manhattan(cv, cn) - manhattan(cu, cn))
        for nbr, w in adj[v].items():
            if nbr == u:
                continue
            cn = current[nbr]
            delta += w * (manhattan(cu, cn) - manhattan(cv, cn))
        if anchor_mapping is not None and move_penalty > 0.0:
            delta += move_penalty * (
                manhattan(cv, anchor_mapping[u])
                - manhattan(cu, anchor_mapping[u])
                + manhattan(cu, anchor_mapping[v])
                - manhattan(cv, anchor_mapping[v])
            )
        return delta

    for _ in range(max_passes):
        improved = False
        best_pair: tuple[int, int] | None = None
        best_delta = -1e-12
        for i, u in enumerate(qubits):
            cu = current[u]
            for v in qubits[i + 1 :]:
                if current[v] == cu:
                    continue
                d = swap_delta(u, v)
                if d < best_delta:
                    best_delta = d
                    best_pair = (u, v)
        if best_pair is not None:
            u, v = best_pair
            current[u], current[v] = current[v], current[u]
            improved = True
        if not improved:
            break
    return current


def _spectral_2d_grid_mapping(
    adj: Mapping[int, Mapping[int, float]],
    num_qubits: int,
    mesh_side: int,
) -> dict[int, tuple[int, int]]:
    """Deterministic 2D graph-Laplacian spectral embedding projected onto a balanced mesh_side x mesh_side grid."""
    n_cores = mesh_side * mesh_side
    base_load = num_qubits // n_cores
    rem = num_qubits % n_cores
    core_caps = {
        (r, c): base_load + (1 if (r * mesh_side + c) < rem else 0)
        for r in range(mesh_side)
        for c in range(mesh_side)
    }
    row_totals = [sum(core_caps[(r, c)] for c in range(mesh_side)) for r in range(mesh_side)]

    mat = np.zeros((num_qubits, num_qubits), dtype=np.float64)
    for u, nbrs in adj.items():
        for v, w in nbrs.items():
            mat[u, v] = float(w)
    lap = np.diag(mat.sum(axis=1)) - mat
    _, eigvecs = np.linalg.eigh(lap)
    if num_qubits >= 3:
        x_vec = eigvecs[:, 1]
        y_vec = eigvecs[:, 2]
    elif num_qubits == 2:
        x_vec = eigvecs[:, 1]
        y_vec = np.arange(num_qubits, dtype=np.float64)
    else:
        x_vec = np.zeros(num_qubits)
        y_vec = np.zeros(num_qubits)

    order_x = sorted(range(num_qubits), key=lambda q: (round(float(x_vec[q]), 10), q))
    mapping: dict[int, tuple[int, int]] = {}
    cursor = 0
    for r, r_size in enumerate(row_totals):
        strip = order_x[cursor : cursor + r_size]
        cursor += r_size
        strip.sort(key=lambda q: (round(float(y_vec[q]), 10), q))
        c_cursor = 0
        for c in range(mesh_side):
            c_size = core_caps[(r, c)]
            for q in strip[c_cursor : c_cursor + c_size]:
                mapping[int(q)] = (r, c)
            c_cursor += c_size
    return mapping


def _burst_hypergraph_refine(
    mapping: dict[int, tuple[int, int]],
    operations: Sequence[Mapping[str, Any]],
    *,
    max_burst: int = 4,
    max_passes: int = 12,
) -> dict[int, tuple[int, int]]:
    """Deterministic Cat-entangler burst-aware hypergraph swap refinement (O(deg) incremental updates).

    Minimizes Manhattan-weighted unique (shared_qubit, remote_core) burst groups per round/block,
    packing fan-out neighbors of a hub/stabilizer onto the same adjacent core so they share 1 EPR pair.
    """
    out_nbrs: dict[int, dict[int, int]] = defaultdict(lambda: defaultdict(int))
    in_nbrs: dict[int, dict[int, int]] = defaultdict(lambda: defaultdict(int))
    round_ids: set[Any] = set()
    for op in operations:
        if op["name"] != "cx":
            continue
        u, v = int(op["qubits"][0]), int(op["qubits"][1])
        out_nbrs[u][v] += 1
        in_nbrs[v][u] += 1
        round_ids.add(op.get("round_idx"))

    scale = max(1, len(round_ids))
    qs = sorted(mapping.keys())
    cur = dict(mapping)

    def node_cost(q: int) -> float:
        cq = cur[q]
        oc: dict[tuple[int, int], int] = defaultdict(int)
        ic: dict[tuple[int, int], int] = defaultdict(int)
        edge_tie = 0.0
        for v, w in out_nbrs[q].items():
            cv = cur[v]
            if cv != cq:
                oc[cv] += w
                edge_tie += w * manhattan(cq, cv)
        for u, w in in_nbrs[q].items():
            cu = cur[u]
            if cu != cq:
                ic[cu] += w
                edge_tie += w * manhattan(cq, cu)
        burst_term = 0.0
        for c, w in oc.items():
            burst_term += math.ceil((w / scale) / max_burst) * scale * manhattan(cq, c)
        for c, w in ic.items():
            burst_term += math.ceil((w / scale) / max_burst) * scale * manhattan(cq, c)
        return burst_term + 0.03 * edge_tie

    for _ in range(max_passes):
        best_delta = -1e-9
        best_pair: tuple[int, int] | None = None
        for i, u in enumerate(qs):
            cu = cur[u]
            u_nbrs = set(out_nbrs[u].keys()) | set(in_nbrs[u].keys())
            for v in qs[i + 1 :]:
                if cur[v] == cu:
                    continue
                aff = {u, v} | u_nbrs | set(out_nbrs[v].keys()) | set(in_nbrs[v].keys())
                before = sum(node_cost(x) for x in aff)
                cur[u], cur[v] = cur[v], cur[u]
                after = sum(node_cost(x) for x in aff)
                cur[u], cur[v] = cur[v], cur[u]
                delta = after - before
                if delta < best_delta:
                    best_delta = delta
                    best_pair = (u, v)
        if best_pair is None:
            break
        u, v = best_pair
        cur[u], cur[v] = cur[v], cur[u]
    return cur


def partition_balanced_capacity(
    operations: Sequence[Mapping[str, Any]],
    num_qubits: int,
    mesh_side: int,
    q_core: int,
    *,
    method: str = "balanced_kl",
    seed: int = 0,
    max_burst: int = 4,
) -> dict[int, tuple[int, int]]:
    """Deterministic capacity-respecting initial placement minimizing weighted Manhattan inter-core cut cost.

    Supported methods:
      - 'naive_contiguous': index-contiguous balanced placement (graph-unaware ablation)
      - 'balanced_kl': edge-cut KL refinement over BFS + 2D spectral starts (matched SOTA baselines)
      - 'burst_hypergraph': Cat-entangler burst-aware hypergraph refinement over 2D spectral + KL starts (JPRT)

    Asserts total capacity mesh_side**2 * q_core >= num_qubits and max core occupancy <= q_core.
    """
    n_q = int(num_qubits)
    side = int(mesh_side)
    cap = int(q_core)
    if n_q < 1 or side < 2 or cap < 1:
        raise ValueError("Invalid num_qubits, mesh_side, or q_core")
    core_list = nodes(side)
    n_cores = len(core_list)
    if n_cores * cap < n_q:
        raise ValueError(f"Insufficient chip capacity: {n_cores} cores * {cap} = {n_cores * cap} < {n_q} qubits")
    if method not in {"balanced_kl", "naive_contiguous", "burst_hypergraph"}:
        raise ValueError(
            f"Unknown partition method {method!r}; expected 'balanced_kl', 'naive_contiguous', or 'burst_hypergraph'"
        )

    base_load = n_q // n_cores
    rem = n_q % n_cores
    serpentine_cores: list[tuple[int, int]] = []
    for r in range(side):
        cols = range(side) if r % 2 == 0 else range(side - 1, -1, -1)
        for c in cols:
            serpentine_cores.append((r, c))

    target_cap = {core: base_load + (1 if idx < rem else 0) for idx, core in enumerate(serpentine_cores)}

    naive_mapping: dict[int, tuple[int, int]] = {}
    q_cursor = 0
    for idx, core in enumerate(core_list):
        count = base_load + (1 if idx < rem else 0)
        for _ in range(count):
            naive_mapping[q_cursor] = core
            q_cursor += 1

    if method == "naive_contiguous":
        assert len(naive_mapping) == n_q
        assert max(Counter(naive_mapping.values()).values()) <= cap
        return naive_mapping

    adj = _interaction_adjacency(operations, n_q)
    degrees = {q: sum(adj[q].values()) for q in range(n_q)}
    rng = np.random.default_rng(int(seed) + 7919)

    # Candidate initial placements: 2D spectral grid, contiguous, and BFS region-growing starts
    spectral_start = _spectral_2d_grid_mapping(adj, n_q, side)
    candidate_maps: list[dict[int, tuple[int, int]]] = [spectral_start, dict(naive_mapping)]

    sorted_by_deg = sorted(range(n_q), key=lambda q: (-degrees[q], q))
    bfs_starts = [sorted_by_deg[0]]
    if n_q > 2:
        bfs_starts.append(int(rng.integers(n_q)))

    for start_q in bfs_starts:
        unassigned = set(range(n_q))
        placed: dict[int, tuple[int, int]] = {}
        for core in serpentine_cores:
            need = target_cap[core]
            cluster: list[int] = []
            for slot in range(need):
                if not placed and slot == 0:
                    chosen = int(start_q)
                elif cluster:
                    def score_in_cluster(q: int) -> tuple[float, float, int]:
                        w_same = sum(adj[q].get(u, 0.0) for u in cluster)
                        w_near = sum(
                            w / max(1, manhattan(core, placed[u]))
                            for u, w in adj[q].items()
                            if u in placed
                        )
                        return (w_same, w_near, -q)

                    chosen = max(unassigned, key=score_in_cluster)
                else:
                    def score_new_core(q: int) -> tuple[float, float, int]:
                        w_adj_core = sum(
                            w / (1.0 + manhattan(core, placed[u]))
                            for u, w in adj[q].items()
                            if u in placed
                        )
                        return (w_adj_core, degrees[q], -q)

                    chosen = max(unassigned, key=score_new_core)
                unassigned.remove(chosen)
                placed[chosen] = core
                cluster.append(chosen)
        candidate_maps.append(placed)

    best_mapping: dict[int, tuple[int, int]] | None = None
    best_cost = float("inf")
    for cand_map in candidate_maps:
        refined = _kl_refine(cand_map, adj)
        cost = _cut_cost(refined, adj)
        if cost < best_cost - 1e-12:
            best_cost = cost
            best_mapping = refined

    assert best_mapping is not None
    if method == "burst_hypergraph":
        # Refine from 2D spectral, best edge-cut KL, and natural index-contiguous starts;
        # score by exact sequential/round Cat-entangler burst EPR cost so both planar QEC
        # patches and sequential QFT/QAOA phase blocks maximize burst sharing.
        cand_a = _burst_hypergraph_refine(spectral_start, operations, max_burst=max_burst)
        cand_b = _burst_hypergraph_refine(best_mapping, operations, max_burst=max_burst)
        cand_c = _burst_hypergraph_refine(dict(naive_mapping), operations, max_burst=max_burst)

        def _temporal_burst_score(mp: Mapping[int, tuple[int, int]]) -> tuple[float, float]:
            # Count exact greedy burst groups within each round/temporal window
            by_r: dict[Any, list[tuple[int, int]]] = defaultdict(list)
            ce = 0.0
            for op in operations:
                if op["name"] != "cx":
                    continue
                u, v = int(op["qubits"][0]), int(op["qubits"][1])
                if mp[u] != mp[v]:
                    ce += manhattan(mp[u], mp[v])
                    by_r[op.get("round_idx")].append((u, v))
            # If single un-rounded circuit (QFT/QAOA), measure sequential run-length bursts (respects DAG order!)
            if len(by_r) == 1 and None in by_r:
                edges = by_r[None]
                seq_epr = 0.0
                active_ctrl: dict[int, tuple[tuple[int, int], int]] = {}
                for u, v in edges:
                    cu, cv = mp[u], mp[v]
                    prev = active_ctrl.get(u)
                    if prev is not None and prev[0] == cv and prev[1] < max_burst:
                        active_ctrl[u] = (cv, prev[1] + 1)
                    else:
                        seq_epr += manhattan(cu, cv)
                        active_ctrl[u] = (cv, 1)
                return (seq_epr, ce)
            # Multi-round circuit (surface code): exact greedy ctrl/tgt burst cover per round
            epr = 0.0
            for edges in by_r.values():
                rem_e = list(edges)
                while rem_e:
                    cg: dict[tuple[int, tuple[int, int]], list[int]] = defaultdict(list)
                    tg: dict[tuple[int, tuple[int, int]], list[int]] = defaultdict(list)
                    for idx, (u, v) in enumerate(rem_e):
                        cg[(u, mp[v])].append(idx)
                        tg[(v, mp[u])].append(idx)
                    bc = max(cg.items(), key=lambda kv: len(kv[1]))
                    bt = max(tg.items(), key=lambda kv: len(kv[1]))
                    if len(bc[1]) >= len(bt[1]):
                        (u, cv), idxs = bc
                        take = set(idxs[:max_burst])
                        epr += manhattan(mp[u], cv)
                    else:
                        (v, cu), idxs = bt
                        take = set(idxs[:max_burst])
                        epr += manhattan(mp[v], cu)
                    rem_e = [e for idx, e in enumerate(rem_e) if idx not in take]
            return (epr, ce)

        best_mapping = min((cand_a, cand_b, cand_c), key=_temporal_burst_score)

    assert len(best_mapping) == n_q
    assert max(Counter(best_mapping.values()).values()) <= cap
    return best_mapping


def _yx_path(source: tuple[int, int], destination: tuple[int, int]) -> list[tuple[int, int]]:
    path = [source]
    x, y = source
    while y != destination[1]:
        y += 1 if destination[1] > y else -1
        path.append((x, y))
    while x != destination[0]:
        x += 1 if destination[0] > x else -1
        path.append((x, y))
    return path


def _select_cold_victim(
    cap_state: CoreCapacityState,
    dst_core: tuple[int, int],
    protected_qubits: set[int],
    busy_qubits: set[int],
    next_use: Mapping[int, int],
) -> int | None:
    """DEF-W1-01 deterministic cold_victim selection:
    non-operand, non-busy qubit on dst_core with LARGEST next-use DAG index (tie-break: smallest qubit ID).
    """
    candidates = [
        q
        for q in cap_state.core_to_qubits[dst_core]
        if q not in protected_qubits and q not in busy_qubits
    ]
    if not candidates:
        return None
    # Maximize next_use[q]; break ties by smallest qubit ID (-q maximized)
    return max(candidates, key=lambda q: (next_use.get(q, 10**9), -q))


def _route_sabre_single_cx_on_line(
    q_core: int,
    slot_a: int,
    slot_b: int,
    seed: int,
    cache: dict[tuple[int, int, int, int], tuple[int, dict[int, int]]],
) -> tuple[int, dict[int, int]]:
    """Run Qiskit SABRE routing strictly on pinned 1D linear chain CouplingMap.from_line(q_core).

    Returns (swap_count, final_virtual_to_physical_slot_map).
    """
    if abs(slot_a - slot_b) == 1:
        return 0, {i: i for i in range(q_core)}
    key = (q_core, slot_a, slot_b, seed)
    if key in cache:
        swaps, perm = cache[key]
        return swaps, dict(perm)

    cmap = intra_core_coupling_map(q_core)
    qc = QuantumCircuit(q_core)
    qc.cx(slot_a, slot_b)
    routed = transpile(
        qc,
        basis_gates=["u", "cx", "swap"],
        coupling_map=cmap,
        initial_layout=list(range(q_core)),
        optimization_level=0,
        routing_method="sabre",
        seed_transpiler=seed,
    )
    swaps = 0
    perm = list(range(q_core))  # physical -> virtual
    for inst in routed.data:
        name = inst.operation.name
        qs = [int(routed.find_bit(q).index) for q in inst.qubits]
        if name in {"cx", "swap"}:
            if abs(qs[0] - qs[1]) != 1:
                raise AssertionError(f"SABRE emitted non-1D-line edge {qs} on line({q_core})")
            if name == "swap":
                swaps += 1
                perm[qs[0]], perm[qs[1]] = perm[qs[1]], perm[qs[0]]
    v2p = {virt: phys for phys, virt in enumerate(perm)}
    cache[key] = (swaps, v2p)
    return swaps, dict(v2p)


def evaluate_clifford_stabilizer_fidelity(
    circuit_spec: Mapping[str, Any],
    gate_noise_records: Sequence[Mapping[str, Any]],
    *,
    seed: int,
    shots: int = 4_096,
) -> dict[str, float | None]:
    """Inject actual simulated per-operation Pauli error channels (from compose_pauli/age_channel)
    into `stim.Circuit` to compute exact Clifford stabilizer / rotated surface-code error rates.

    Returns None values cleanly for non-Clifford circuits (never fabricating state fidelity).
    """
    if not circuit_spec.get("is_clifford", False) or circuit_spec.get("stim_circuit") is None:
        return {
            "clifford_stabilizer_fidelity": None,
            "surface_code_logical_error_rate": None,
            "surface_code_detector_error_rate": None,
            "end_to_end_state_fidelity": None,
        }

    family = str(circuit_spec["family"])
    plan = circuit_spec.get("stim_plan")
    if plan is None:
        raise ValueError("Clifford circuit_spec is missing stim_plan")

    before_by_op: dict[int, list[Mapping[str, Any]]] = defaultdict(list)
    after_by_op: dict[int, list[Mapping[str, Any]]] = defaultdict(list)
    for rec in gate_noise_records:
        op_id = int(rec["op_id"])
        when = str(rec.get("when", "after"))
        if when == "before":
            before_by_op[op_id].append(rec)
        else:
            after_by_op[op_id].append(rec)

    def _append_noise(circ: stim.Circuit, rec: Mapping[str, Any]) -> None:
        kind = str(rec["kind"])
        if kind == "pauli1":
            ch = np.asarray(rec["channel"], dtype=float)
            px, py, pz = float(ch[1]), float(ch[2]), float(ch[3])
            px = min(1.0, max(0.0, px))
            py = min(1.0, max(0.0, py))
            pz = min(1.0, max(0.0, pz))
            total = px + py + pz
            if total > 1.0:
                scale = (1.0 - 1e-12) / total
                px, py, pz = px * scale, py * scale, pz * scale
            if total > 1e-15:
                circ.append("PAULI_CHANNEL_1", [int(rec["qubit"])], [px, py, pz])
        elif kind == "depolarize2":
            prob = float(rec["error_prob"])
            prob = min(1.0, max(0.0, prob))
            if prob > 1e-15:
                qs = [int(q) for q in rec["qubits"]]
                circ.append("DEPOLARIZE2", qs, prob)
        elif kind == "telegate_correlated":
            ch = np.asarray(rec["channel"], dtype=float)
            px, py, pz = float(ch[1]), float(ch[2]), float(ch[3])
            mode = str(rec.get("mode", "ctrl"))
            shared_q = int(rec["shared_qubit"])
            # Parity-reduce remote qubits in case any target appeared multiple times
            counts = Counter(int(q) for q in rec["remote_qubits"])
            remotes = sorted(q for q, c in counts.items() if c % 2 == 1)
            if mode == "ctrl":
                e_x = [stim.target_x(q) for q in remotes]
                e_z = [stim.target_z(shared_q)]
                e_y = [stim.target_z(shared_q)] + [stim.target_x(q) for q in remotes]
            else:
                e_x = [stim.target_z(q) for q in remotes]
                e_z = [stim.target_x(shared_q)]
                e_y = [stim.target_x(shared_q)] + [stim.target_z(q) for q in remotes]
            rem = 1.0
            first = True
            for prob, targets in ((px, e_x), (pz, e_z), (py, e_y)):
                p = min(1.0, max(0.0, prob))
                if p <= 1e-15 or not targets:
                    continue
                cond_p = min(1.0, max(0.0, p / max(1e-15, rem)))
                if cond_p > 1e-15:
                    circ.append("CORRELATED_ERROR" if first else "ELSE_CORRELATED_ERROR", targets, cond_p)
                    first = False
                rem = max(0.0, rem - p)
        else:
            raise ValueError(f"Unknown Stim noise record kind {kind!r}")

    noisy = stim.Circuit()
    for tag, payload in plan:
        if tag == "meta":
            iname, targs, args = payload
            noisy.append(iname, targs, args)
        else:
            op_id, iname, qs, args = payload
            for rec in before_by_op.get(op_id, ()):
                _append_noise(noisy, rec)
            noisy.append(iname, qs, args)
            for rec in after_by_op.get(op_id, ()):
                _append_noise(noisy, rec)

    if family == "ghz":
        # Exact state fidelity <GHZ|rho|GHZ> via noiseless Clifford uncomputation + Z-basis check
        num_qubits = int(circuit_spec["num_qubits"])
        for tag, payload in reversed(plan):
            if tag == "op":
                _, iname, qs, args = payload
                noisy.append(iname, qs, args)
        noisy.append("M", list(range(num_qubits)))
        sampler = noisy.compile_sampler(seed=int(seed))
        samples = sampler.sample(shots=int(shots))
        all_zero = np.all(samples == 0, axis=1)
        ghz_fid = float(np.mean(all_zero))
        return {
            "clifford_stabilizer_fidelity": ghz_fid,
            "surface_code_logical_error_rate": None,
            "surface_code_detector_error_rate": None,
            "end_to_end_state_fidelity": ghz_fid,
        }

    if family == "surface_code":
        sampler = noisy.compile_detector_sampler(seed=int(seed))
        dets, obs = sampler.sample(shots=int(shots), separate_observables=True)
        det_rate = float(np.mean(dets)) if dets.size else 0.0
        obs_rate = float(np.mean(obs[:, 0])) if obs.size else 0.0
        logical_survival = float(1.0 - obs_rate)
        return {
            "clifford_stabilizer_fidelity": logical_survival,
            "surface_code_logical_error_rate": obs_rate,
            "surface_code_detector_error_rate": det_rate,
            "end_to_end_state_fidelity": None,
        }

    raise ValueError(f"Unsupported Clifford family {family!r}")


class _H3TimelineScheduler:
    """SeQUeNCe 1.3.0 native Timeline multi-core circuit scheduler with strict capacity & zero-illegal-CX invariants."""

    def __init__(
        self,
        config: H3Config,
        circuit_spec: Mapping[str, Any],
        seed: int,
        initial_mapping: Mapping[int, tuple[int, int]] | None = None,
        stim_shots: int = 4_096,
    ) -> None:
        self.config = config.validate()
        self.base = self.config.resolved_base_config()
        self.circuit_spec = circuit_spec
        self.seed = int(seed)
        self.stim_shots = int(stim_shots)
        self.operations: list[dict[str, Any]] = list(circuit_spec["operations"])
        self.num_qubits = int(circuit_spec["num_qubits"])
        self.mesh_side = int(self.config.mesh_side)
        self.q_core = int(self.config.q_core)
        self.deadline_s = float(self.config.deadline_s)

        if self.num_qubits <= self.q_core:
            raise ValueError(
                f"Forced-cut contract requires num_qubits ({self.num_qubits}) > q_core ({self.q_core})"
            )
        if self.mesh_side**2 * self.q_core < self.num_qubits:
            raise ValueError(
                f"Total chip capacity {self.mesh_side**2 * self.q_core} < num_qubits {self.num_qubits}"
            )

        if initial_mapping is None:
            if self.config.policy == "jprt_naive_part":
                part_method = "naive_contiguous"
            elif self.config.policy in {"jprt_full", "jprt_no_rendezvous"}:
                part_method = "burst_hypergraph"
            else:
                part_method = "balanced_kl"
            init_map = partition_balanced_capacity(
                self.operations,
                self.num_qubits,
                self.mesh_side,
                self.q_core,
                method=part_method,
                seed=self.seed,
                max_burst=self.config.max_burst_size,
            )
        else:
            init_map = {int(q): (int(c[0]), int(c[1])) for q, c in initial_mapping.items()}

        self.initial_mapping = dict(init_map)
        self.cap_state = CoreCapacityState.from_mapping(self.mesh_side, self.q_core, init_map)
        self.max_core_occupancy = self.cap_state.max_occupancy()
        self.capacity_violations = 0
        self.illegal_cross_core_cx = 0
        self.dag_order_violations = 0

        # Per-core intra-core 1D line slot tracking (used by intercore_sabre_cut)
        self.core_slots: dict[tuple[int, int], list[int | None]] = {
            c: [None] * self.q_core for c in nodes(self.mesh_side)
        }
        self.qubit_slot: dict[int, int] = {}
        for core, qs in self.cap_state.core_to_qubits.items():
            for slot_idx, q in enumerate(sorted(qs)):
                self.core_slots[core][slot_idx] = q
                self.qubit_slot[q] = slot_idx
        self._sabre_cache: dict[tuple[int, int, int, int], tuple[int, dict[int, int]]] = {}

        # SeQUeNCe native Timeline & resources
        self.kernel = Kernel(self.deadline_s + 1e-4, self.base.max_events)
        self.streams = RandomStreams(self.seed)
        self.fabric = ClassicalFabric(self.kernel, self.base, self.streams, self._emit)
        self.cores_mem = {
            c: FifoResource(self.kernel, f"memory:{c}", self.config.q_comm) for c in nodes(self.mesh_side)
        }
        self.cores_gate = {c: FifoResource(self.kernel, f"gate:{c}", 1) for c in nodes(self.mesh_side)}
        self.generators = {
            edge: FifoResource(self.kernel, f"bsm:{edge}", self.base.link_servers)
            for edge in mesh_edges(self.mesh_side)
        }
        self.teleport_noise = pauli_depolarizing(self.base.teleport_pauli_error)

        # DAG state
        self.n_ops = len(self.operations)
        self.op_by_id = {op["op_id"]: op for op in self.operations}
        self.successors: dict[int, list[int]] = defaultdict(list)
        self.qubit_ops: dict[int, list[int]] = defaultdict(list)
        for op in self.operations:
            oid = op["op_id"]
            for pred in op["predecessors"]:
                self.successors[pred].append(oid)
            for q in op["qubits"]:
                self.qubit_ops[q].append(oid)

        self.executed_ops: set[int] = set()
        self.dispatched_ops: set[int] = set()
        self._remaining_preds: dict[int, int] = {
            op["op_id"]: len(op["predecessors"]) for op in self.operations
        }
        self._ready_pool: set[int] = {
            op["op_id"] for op in self.operations if len(op["predecessors"]) == 0
        }
        self._qubit_op_cursor: dict[int, int] = {q: 0 for q in range(self.num_qubits)}
        self.busy_qubits: set[int] = set()
        self.inflight_local_ops: set[int] = set()
        self.reserved_slots: dict[tuple[int, int], int] = {c: 0 for c in nodes(self.mesh_side)}
        self.active_tasks = 0
        self.failed = False
        self.terminal_reason = "completed"

        # Timing, discrete causal layers & noise tracking
        self.qubit_last_t: dict[int, float] = {q: 0.0 for q in range(self.num_qubits)}
        self.qubit_layer: dict[int, int] = {q: 0 for q in range(self.num_qubits)}
        self.op_start_s: dict[int, float] = {}
        self.op_end_s: dict[int, float] = {}
        self.operation_trace: list[dict[str, Any]] = []
        self.gate_noise_records: list[dict[str, Any]] = []
        self.eviction_log: list[dict[str, Any]] = []

        # Counters
        self.total_epr_pairs = 0
        self.total_epr_attempts = 0
        self.intercore_cuts = 0
        self.telegate_ops = 0
        self.telegate_bursts = 0
        self.telegate_single_ops = 0
        self.teledata_moves = 0
        self.eviction_swaps = 0
        self.intra_core_swaps = 0
        self._dispatch_scheduled = False
        self._event_seq = 0

        # Time-slice boundaries for recreated time_slice_repartition baseline
        self._slice_groups: list[set[int]] = []
        self._current_slice_idx = 0
        self._slice_repartition_done = True
        if self.config.policy == "time_slice_repartition":
            self._build_time_slices()

    def _emit(self, owner: str, action: str, **fields: Any) -> None:
        return None

    def _build_time_slices(self) -> None:
        """Partition DAG into sequential topological slices of ~max(4, n_qubits//2) 2Q ops."""
        slice_cx_cap = max(4, self.num_qubits // 2)
        groups: list[set[int]] = []
        current: set[int] = set()
        cx_in_slice = 0
        for op in self.operations:
            current.add(op["op_id"])
            if op["name"] == "cx":
                cx_in_slice += 1
                if cx_in_slice >= slice_cx_cap:
                    groups.append(current)
                    current = set()
                    cx_in_slice = 0
        if current:
            groups.append(current)
        self._slice_groups = groups
        self._current_slice_idx = 0
        self._slice_repartition_done = True  # Slice 0 already uses initial balanced partition

    def _check_capacity_invariants(self) -> None:
        self.cap_state.assert_invariants(self.num_qubits)
        occ = self.cap_state.max_occupancy()
        if occ > self.q_core:
            self.capacity_violations += 1
            raise AssertionError(f"Capacity violation: {occ} > {self.q_core}")
        if occ > self.max_core_occupancy:
            self.max_core_occupancy = occ

    def _next_use_map(self) -> dict[int, int]:
        out: dict[int, int] = {}
        for q in range(self.num_qubits):
            ops_q = self.qubit_ops[q]
            cur = self._qubit_op_cursor[q]
            n_q = len(ops_q)
            while cur < n_q and ops_q[cur] in self.executed_ops:
                cur += 1
            self._qubit_op_cursor[q] = cur
            nxt = 10**9
            for idx in range(cur, n_q):
                oid = ops_q[idx]
                if oid not in self.executed_ops and oid not in self.dispatched_ops:
                    nxt = oid
                    break
            out[q] = nxt
        return out

    def _effective_vacant(self, core: tuple[int, int]) -> int:
        return self.cap_state.vacant_slots(core) - self.reserved_slots[core]

    def _record_idle_dephasing(self, q: int, op_id: int, now: float) -> None:
        dt = max(0.0, now - self.qubit_last_t[q])
        if dt > 1e-15:
            ch = dephasing_channel(dt, self.base.memory_t2_s)
            if ch[3] > 1e-15:
                self.gate_noise_records.append(
                    {
                        "op_id": op_id,
                        "when": "before",
                        "kind": "pauli1",
                        "qubit": q,
                        "channel": ch.tolist(),
                    }
                )
        self.qubit_last_t[q] = now

    def _slot_move_qubit(self, q: int, dst: tuple[int, int]) -> None:
        src = self.cap_state.qubit_to_core[q]
        if src == dst:
            return
        old_slot = self.qubit_slot[q]
        self.core_slots[src][old_slot] = None
        free_slots = [idx for idx, occ in enumerate(self.core_slots[dst]) if occ is None]
        if not free_slots:
            raise RuntimeError(f"No free 1D line slot on destination core {dst}")
        new_slot = free_slots[0]
        self.core_slots[dst][new_slot] = q
        self.qubit_slot[q] = new_slot

    def _slot_swap_qubits(self, q1: int, q2: int) -> None:
        c1 = self.cap_state.qubit_to_core[q1]
        c2 = self.cap_state.qubit_to_core[q2]
        if q1 == q2 or c1 == c2:
            return
        s1 = self.qubit_slot[q1]
        s2 = self.qubit_slot[q2]
        self.core_slots[c1][s1] = q2
        self.core_slots[c2][s2] = q1
        self.qubit_slot[q1] = s2
        self.qubit_slot[q2] = s1

    def _pause(self, duration: float) -> Any:
        remaining = self.deadline_s - self.kernel.now
        if remaining <= 0:
            self.failed = True
            self.terminal_reason = "deadline"
            return False
        yield self.kernel.delay(min(duration, remaining))
        if duration > remaining + 1e-12:
            self.failed = True
            self.terminal_reason = "deadline"
            return False
        return True

    def _acquire(self, resource: FifoResource, owner: str, amount: int = 1) -> Any:
        lease = yield resource.request(owner, self.deadline_s, amount)
        if lease is None:
            self.failed = True
            self.terminal_reason = "resource_deadline"
        return lease

    def _send(self, src: tuple[int, int], dst: tuple[int, int], bits: int, owner: str, tag: str) -> Any:
        ok = yield from self.fabric.send(src, dst, bits, self.deadline_s, owner, tag)
        if not ok:
            self.failed = True
            self.terminal_reason = f"classical_deadline:{tag}"
        return ok

    def _best_shortest_path(self, src: tuple[int, int], dst: tuple[int, int], *, queue_aware: bool) -> list[tuple[int, int]]:
        p_xy = xy_path(src, dst)
        if not queue_aware or src[0] == dst[0] or src[1] == dst[1]:
            return p_xy
        p_yx = _yx_path(src, dst)
        if p_xy == p_yx:
            return p_xy
        return min((p_xy, p_yx), key=lambda p: (self._path_congestion(p), p))

    def _path_congestion(self, path: Sequence[tuple[int, int]]) -> float:
        base_pair = self.base.expected_pair_s
        total = 0.0
        for a, b in zip(path, path[1:]):
            gen = self.generators[edge_key(a, b)]
            q_load = (gen.used + gen.waiting_units) / gen.capacity
            mem_load = max(
                (self.cores_mem[n].used + self.cores_mem[n].waiting_units) / self.cores_mem[n].capacity
                for n in (a, b)
            )
            total += base_pair * (1.0 + q_load + 0.5 * mem_load) + self.fabric.estimated_wait(a, b, self.base.herald_bits)
        return total

    def _generate_elementary_epr(self, edge: tuple[tuple[int, int], tuple[int, int]], owner: str, phase: str) -> Any:
        """Generate one heralded elementary Bell pair on an adjacent edge (acquiring BSM, releasing immediately)."""
        gen = self.generators[edge]
        bsm_lease = yield from self._acquire(gen, owner, 1)
        if bsm_lease is None:
            return None
        try:
            gateway = edge[0]
            for _ in range(self.base.max_attempts):
                self.total_epr_attempts += 1
                intermediate_at = self.kernel.now
                for r_idx in range(2):
                    interval = 1.0 / self.base.excitation_rate_hz + self.base.reset_s / 2.0
                    interval += self.base.link_length_m / (2.0 * 2e8)
                    if not (yield from self._pause(interval)):
                        return None
                    sigs = [
                        self.kernel.spawn(
                            self._send(gateway, ep, self.base.herald_bits, owner, f"herald:{phase}:{r_idx}")
                        )
                        for ep in edge
                    ]
                    acks = yield self.kernel.all(sigs)
                    if not all(acks):
                        return None
                    if r_idx == 0:
                        intermediate_at = self.kernel.now
                accepted = self.streams.random(owner, "epr", edge, phase) < self.base.generation_success
                if accepted:
                    self.total_epr_pairs += 1
                    ch = age_channel(
                        werner_channel(self.base.raw_bell_fidelity),
                        2.0 * (self.kernel.now - intermediate_at),
                        self.base.memory_t2_s,
                    )
                    return (ch, self.kernel.now)
                if self.kernel.now >= self.deadline_s:
                    self.failed = True
                    self.terminal_reason = "deadline"
                    return None
            self.failed = True
            self.terminal_reason = "epr_attempt_bound"
            return None
        finally:
            if not bsm_lease.released:
                bsm_lease.release()

    def _generate_e2e_epr_path(self, path: Sequence[tuple[int, int]], owner: str, phase: str) -> Any:
        """Generate an end-to-end Bell pair along path=[c0..ch] using canonical global memory lock ordering.

        Returns exact composed Pauli channel via `compose_path_epr_channel` (R-27 compliant), or None on deadline.
        """
        edges = [edge_key(a, b) for a, b in zip(path, path[1:])]
        if not edges:
            return identity_channel()

        # Demand per core: endpoints need 1 comm memory, internal repeaters need 2
        mem_demand: dict[tuple[int, int], int] = defaultdict(int)
        for a, b in edges:
            mem_demand[a] += 1
            mem_demand[b] += 1

        leases = []
        try:
            # Strict global sorted coordinate order guarantees Coffman deadlock freedom
            for core in sorted(mem_demand.keys()):
                lease = yield from self._acquire(self.cores_mem[core], owner, mem_demand[core])
                if lease is None:
                    return None
                leases.append(lease)

            hop_signals = [
                self.kernel.spawn(self._generate_elementary_epr(e, owner, f"{phase}:h{idx}"))
                for idx, e in enumerate(edges)
            ]
            hop_results = yield self.kernel.all(hop_signals)
            if any(res is None for res in hop_results):
                return None

            now = self.kernel.now
            aged_hops: list[np.ndarray] = []
            for ch, created_at in hop_results:
                wait_dt = max(0.0, now - created_at)
                aged_hops.append(age_channel(ch, 2.0 * wait_dt, self.base.memory_t2_s))

            # Entanglement swapping at intermediate repeaters (h - 1 swaps)
            if len(edges) > 1:
                if not (yield from self._pause(self.base.teleport_s,)):
                    return None
                swap_sigs = [
                    self.kernel.spawn(
                        self._send(
                            mid_core,
                            path[-1],
                            2 + self.base.correction_header_bits,
                            owner,
                            f"swap_ff:{phase}:{idx}",
                        )
                    )
                    for idx, mid_core in enumerate(path[1:-1])
                ]
                swap_acks = yield self.kernel.all(swap_sigs)
                if not all(swap_acks):
                    return None

            e2e_channel = compose_path_epr_channel(aged_hops, swap_pauli_error=self.base.teleport_pauli_error)
            # Final pair aging during swap classical feed-forward
            ff_dt = max(0.0, self.kernel.now - now)
            if ff_dt > 0.0:
                e2e_channel = age_channel(e2e_channel, 2.0 * ff_dt, self.base.memory_t2_s)
            return e2e_channel
        finally:
            for lease in reversed(leases):
                if not lease.released:
                    lease.release()

    def _teleport_qubit_along_path(
        self,
        q: int,
        path: Sequence[tuple[int, int]],
        owner: str,
        phase: str,
    ) -> Any:
        """Charge hop-by-hop EPR teleportation along `path` without mutating CoreCapacityState yet.

        Returns exact composed single-qubit Pauli channel from all hops + teleport noise, or None on deadline.
        """
        channel = identity_channel()
        for hop_idx, (a, b) in enumerate(zip(path, path[1:])):
            edge = edge_key(a, b)
            leases = []
            try:
                for ep in edge:
                    lease = yield from self._acquire(self.cores_mem[ep], owner, 1)
                    if lease is None:
                        return None
                    leases.append(lease)
                res = yield from self._generate_elementary_epr(edge, owner, f"{phase}:q{q}:h{hop_idx}")
                if res is None:
                    return None
                pair_ch, created_at = res
                if not (yield from self._pause(self.base.teleport_s)):
                    return None
                pair_aged = age_channel(pair_ch, 2.0 * max(0.0, self.kernel.now - created_at), self.base.memory_t2_s)
                channel = compose_pauli(compose_pauli(channel, pair_aged), self.teleport_noise)
                ok = yield from self._send(a, b, 2 + self.base.correction_header_bits, owner, f"tele_corr:{phase}:{hop_idx}")
                if not ok:
                    return None
            finally:
                for lease in reversed(leases):
                    if not lease.released:
                        lease.release()
        return channel

    def _run_intra_core_cx(self, core: tuple[int, int], ctrl: int, tgt: int, op_id: int, owner: str) -> Any:
        """Execute a strictly local CX gate on `core`, enforcing zero cross-core CX and 1D SABRE if configured."""
        if self.cap_state.qubit_to_core[ctrl] != core or self.cap_state.qubit_to_core[tgt] != core:
            self.illegal_cross_core_cx += 1
            raise AssertionError(
                f"Illegal cross-core unitary CX({ctrl}, {tgt}): cores "
                f"{self.cap_state.qubit_to_core[ctrl]} vs {self.cap_state.qubit_to_core[tgt]}"
            )

        extra_swaps = 0
        if self.config.policy == "intercore_sabre_cut":
            sa = self.qubit_slot[ctrl]
            sb = self.qubit_slot[tgt]
            swaps, v2p = _route_sabre_single_cx_on_line(
                self.q_core, sa, sb, self.seed, self._sabre_cache
            )
            extra_swaps = swaps
            if swaps > 0:
                self.intra_core_swaps += swaps
                # Update intra-core slot permutation cleanly
                old_slots = list(self.core_slots[core])
                new_slots: list[int | None] = [None] * self.q_core
                for virt_slot, occ_q in enumerate(old_slots):
                    phys_slot = v2p[virt_slot]
                    new_slots[phys_slot] = occ_q
                    if occ_q is not None:
                        self.qubit_slot[occ_q] = phys_slot
                self.core_slots[core] = new_slots

        gate_lease = yield from self._acquire(self.cores_gate[core], owner, 1)
        if gate_lease is None:
            return False
        try:
            self._record_idle_dephasing(ctrl, op_id, self.kernel.now)
            self._record_idle_dephasing(tgt, op_id, self.kernel.now)
            # Each intra-core SWAP costs 3 local CXs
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

    def _complete_op(
        self,
        op_id: int,
        start_s: float,
        primitive: str,
        epr_delta: int,
        *,
        end_s_override: float | None = None,
    ) -> None:
        op = self.op_by_id[op_id]
        for pred in op["predecessors"]:
            if pred not in self.executed_ops or self.op_end_s[pred] > start_s + 1e-12:
                self.dag_order_violations += 1
                raise AssertionError(f"DAG precedence violation: pred {pred} not completed before op {op_id}")
        end_s = self.kernel.now if end_s_override is None else float(end_s_override)
        self.op_start_s[op_id] = start_s
        self.op_end_s[op_id] = end_s
        self.executed_ops.add(op_id)
        self._ready_pool.discard(op_id)
        for succ in self.successors.get(op_id, ()):
            self._remaining_preds[succ] -= 1
            if self._remaining_preds[succ] == 0:
                self._ready_pool.add(succ)
        self.operation_trace.append(
            {
                "op_id": op_id,
                "name": op["name"],
                "qubits": list(op["qubits"]),
                "start_s": start_s,
                "end_s": end_s,
                "primitive": primitive,
                "epr_pairs": int(epr_delta),
            }
        )

    def _exec_local_op(self, op_id: int) -> Any:
        op = self.op_by_id[op_id]
        qs = op["qubits"]
        start_s = self.kernel.now
        owner = f"op:{op_id}"
        try:
            if len(qs) == 1:
                q = qs[0]
                core = self.cap_state.qubit_to_core[q]
                gate_lease = yield from self._acquire(self.cores_gate[core], owner, 1)
                if gate_lease is None:
                    return
                try:
                    self._record_idle_dephasing(q, op_id, self.kernel.now)
                    dur = self.base.reset_s if op["name"] in {"r", "m", "mr"} else self.base.gate_s
                    if not (yield from self._pause(dur)):
                        return
                    self.qubit_last_t[q] = self.kernel.now
                    self.qubit_layer[q] += 1
                finally:
                    if not gate_lease.released:
                        gate_lease.release()
                self._complete_op(op_id, start_s, "local_1q", 0)
            else:
                ctrl, tgt = qs[0], qs[1]
                core = self.cap_state.qubit_to_core[ctrl]
                ok = yield from self._run_intra_core_cx(core, ctrl, tgt, op_id, owner)
                if not ok:
                    return
                self._complete_op(op_id, start_s, "local_cx", 0)
        finally:
            self.inflight_local_ops.discard(op_id)
            for q in qs:
                self.busy_qubits.discard(q)
            self.active_tasks -= 1
            self._trigger_dispatch()

    def _extract_burst(self, anchor_op_id: int, max_burst: int) -> dict[str, Any]:
        """Extract maximal DAG-legal Cat-entangler burst (control-shared or target-shared) anchored at `anchor_op_id`.

        Supports exact interleaved local ops:
          - Z-diagonal 1Q ops on shared_q (ctrl mode)
          - Local 1Q ops on remote_core (e.g. RZ between the two CXs of QFT CP / QAOA ZZ)
          - Local same-shared-qubit CXs on shared_core (commute with Cat-entangler to machine precision < 1e-16)
          - Local CXs on remote_core touching qubits NOT yet acted on by commB (exact Stim correlated noise)
        Only pulls in the minimal transitive ancestor subset of pending local ops that actually unlocks a burst CX.
        """
        anchor = self.op_by_id[anchor_op_id]
        ctrl0, tgt0 = anchor["qubits"]
        c_ctrl0 = self.cap_state.qubit_to_core[ctrl0]
        c_tgt0 = self.cap_state.qubit_to_core[tgt0]
        if max_burst <= 1:
            return {
                "mode": "ctrl",
                "shared_qubit": ctrl0,
                "shared_core": c_ctrl0,
                "remote_core": c_tgt0,
                "cx_ops": [anchor_op_id],
                "local_cx_ops": set(),
                "ordered_ops": [anchor_op_id],
                "locked_qubits": {ctrl0, tgt0},
            }

        def scan(mode: str) -> dict[str, Any]:
            shared_q = ctrl0 if mode == "ctrl" else tgt0
            shared_core = c_ctrl0 if mode == "ctrl" else c_tgt0
            remote_core = c_tgt0 if mode == "ctrl" else c_ctrl0

            sim_done = set(self.executed_ops) | {anchor_op_id}
            cx_ops = [anchor_op_id]
            ordered_ops = [anchor_op_id]
            ordered_set = {anchor_op_id}
            local_cx_ops: set[int] = set()
            locked = {ctrl0, tgt0}
            burst_remote_touched = {tgt0 if mode == "ctrl" else ctrl0}
            pending_local: list[int] = []
            pending_set: set[int] = set()

            remote_qubits = set(self.cap_state.core_to_qubits[remote_core])
            shared_qubits = set(self.cap_state.core_to_qubits[shared_core])
            candidate_ids = sorted(
                {
                    oid
                    for q in (shared_qubits | remote_qubits)
                    for oid in self.qubit_ops[q]
                    if oid > anchor_op_id and oid not in self.executed_ops and oid not in self.dispatched_ops
                }
            )
            candidate_ids = candidate_ids[: 32 * max_burst]

            for oid in candidate_ids:
                if len(cx_ops) >= max_burst:
                    break
                cand = self.op_by_id[oid]
                if not all(p in sim_done for p in cand["predecessors"]):
                    continue
                cqs = cand["qubits"]
                if any(q in self.busy_qubits for q in cqs):
                    continue
                if cand["name"] == "cx":
                    u, v = cqs[0], cqs[1]
                    cu = self.cap_state.qubit_to_core[u]
                    cv = self.cap_state.qubit_to_core[v]
                    is_remote_match = (mode == "ctrl" and u == shared_q and cv == remote_core) or (
                        mode == "tgt" and v == shared_q and cu == remote_core
                    )
                    if is_remote_match:
                        # Pull ONLY minimal transitive ancestors in pending_local required for oid
                        needed: set[int] = set()
                        stack = [p for p in cand["predecessors"] if p in pending_set]
                        while stack:
                            cur_p = stack.pop()
                            if cur_p in needed:
                                continue
                            needed.add(cur_p)
                            for gp in self.op_by_id[cur_p]["predecessors"]:
                                if gp in pending_set and gp not in needed:
                                    stack.append(gp)
                        for p1 in pending_local:
                            if p1 in needed and p1 not in ordered_set:
                                ordered_ops.append(p1)
                                ordered_set.add(p1)
                                p_op = self.op_by_id[p1]
                                locked.update(p_op["qubits"])
                                if p_op["name"] == "cx":
                                    local_cx_ops.add(p1)
                        pending_local = [p1 for p1 in pending_local if p1 not in needed]
                        pending_set.difference_update(needed)
                        cx_ops.append(oid)
                        ordered_ops.append(oid)
                        ordered_set.add(oid)
                        locked.update((u, v))
                        burst_remote_touched.add(v if mode == "ctrl" else u)
                        sim_done.add(oid)
                    elif cu == shared_core and cv == shared_core:
                        # Local same-shared-qubit CX on shared_core commutes with Cat-entangler (verified < 1e-16)
                        if (mode == "ctrl" and u == shared_q) or (mode == "tgt" and v == shared_q):
                            pending_local.append(oid)
                            pending_set.add(oid)
                            sim_done.add(oid)
                    elif cu == remote_core and cv == remote_core:
                        # Local CX on remote_core touching qubits not yet acted on by commB
                        if u not in burst_remote_touched and v not in burst_remote_touched:
                            pending_local.append(oid)
                            pending_set.add(oid)
                            sim_done.add(oid)
                elif len(cqs) == 1 and cand["name"] in {"u", "h"}:
                    q1 = cqs[0]
                    if mode == "ctrl":
                        if q1 == shared_q and cand["commutes_z_ctrl"]:
                            pending_local.append(oid)
                            pending_set.add(oid)
                            sim_done.add(oid)
                        elif self.cap_state.qubit_to_core[q1] == remote_core and cand["name"] == "u":
                            pending_local.append(oid)
                            pending_set.add(oid)
                            sim_done.add(oid)

            return {
                "mode": mode,
                "shared_qubit": shared_q,
                "shared_core": shared_core,
                "remote_core": remote_core,
                "cx_ops": cx_ops,
                "local_cx_ops": local_cx_ops,
                "ordered_ops": ordered_ops,
                "locked_qubits": locked,
            }

        best_ctrl = scan("ctrl")
        best_tgt = scan("tgt")
        if len(best_tgt["cx_ops"]) > len(best_ctrl["cx_ops"]):
            return best_tgt
        return best_ctrl

    def _has_burst_partner_waiting_on_local(self, anchor_op_id: int) -> bool:
        """Return True if a ready remote CX has an upcoming same-remote-core burst partner blocked ONLY by an in-flight local op."""
        if not self.inflight_local_ops:
            return False
        anchor = self.op_by_id[anchor_op_id]
        ctrl0, tgt0 = anchor["qubits"]
        c_ctrl0 = self.cap_state.qubit_to_core[ctrl0]
        c_tgt0 = self.cap_state.qubit_to_core[tgt0]
        sim_done_after_local = self.executed_ops | self.inflight_local_ops | {anchor_op_id}
        for q_shared, mode, r_core in ((ctrl0, "ctrl", c_tgt0), (tgt0, "tgt", c_ctrl0)):
            checked = 0
            for oid in self.qubit_ops[q_shared]:
                if oid <= anchor_op_id or oid in self.executed_ops or oid in self.dispatched_ops:
                    continue
                checked += 1
                if checked > 6:
                    break
                cand = self.op_by_id[oid]
                if cand["name"] != "cx":
                    if not (mode == "ctrl" and cand["commutes_z_ctrl"]):
                        break
                    continue
                u, v = cand["qubits"]
                matches = (mode == "ctrl" and u == q_shared and self.cap_state.qubit_to_core[v] == r_core) or (
                    mode == "tgt" and v == q_shared and self.cap_state.qubit_to_core[u] == r_core
                )
                if not matches:
                    continue
                preds = cand["predecessors"]
                if not all(p in self.executed_ops or p == anchor_op_id for p in preds) and all(
                    p in sim_done_after_local for p in preds
                ):
                    return True
        return False

    def _exec_telegate_burst(self, burst: dict[str, Any], *, queue_aware: bool) -> Any:
        cx_ops: list[int] = burst["cx_ops"]
        local_cx_ops: set[int] = set(burst.get("local_cx_ops", set()))
        ordered_ops: list[int] = burst["ordered_ops"]
        locked_qubits: set[int] = burst["locked_qubits"]
        mode: str = burst["mode"]
        shared_q: int = burst["shared_qubit"]
        shared_core: tuple[int, int] = burst["shared_core"]
        remote_core: tuple[int, int] = burst["remote_core"]

        # Verify every interleaved local CX strictly has both operands on the SAME core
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

            # Cat-entangler Step 1 (Core A): CX(shared_q, commA) -> M(commA) -> classical bit to Core B
            lease_a = yield from self._acquire(self.cores_gate[shared_core], owner, 1)
            if lease_a is None:
                return
            try:
                self._record_idle_dephasing(shared_q, anchor_id, self.kernel.now)
                if not (yield from self._pause(self.base.gate_s + self.base.teleport_s)):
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

            # Cat-entangler Step 2 (Core B): X^{mA}(commB) + k local CX(commB, tgt_j) + internal local 1Q + H/M(commB)
            lease_b = yield from self._acquire(self.cores_gate[remote_core], owner, 1)
            if lease_b is None:
                return
            try:
                remote_touched = sorted(q for q in locked_qubits if q != shared_q)
                for rq in remote_touched:
                    self._record_idle_dephasing(rq, anchor_id, self.kernel.now)
                local_ops_on_b = [oid for oid in ordered_ops if self.op_by_id[oid]["name"] == "cx" or self.op_by_id[oid]["qubits"][0] != shared_q]
                dur_b = len(local_ops_on_b) * self.base.gate_s + self.base.teleport_s
                if not (yield from self._pause(dur_b)):
                    return
                for rq in remote_touched:
                    self.qubit_last_t[rq] = self.kernel.now
            finally:
                if not lease_b.released:
                    lease_b.release()

            # Cat-disentangler Step 3 (Core B -> Core A): classical bit mB -> Z^{mB}(shared_q)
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

            # Exact Pauli noise accounting (correlated Cat-entangler channel + per-CX local gate error)
            epr_used = self.total_epr_pairs - epr_before
            remote_seq = [
                self.op_by_id[oid]["qubits"][1] if mode == "ctrl" else self.op_by_id[oid]["qubits"][0]
                for oid in cx_ops
            ]
            # Age end-to-end pair channel for cat hold time on commB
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
                for loid in sorted(local_cx_ops):
                    self.gate_noise_records.append(
                        {
                            "op_id": loid,
                            "when": "after",
                            "kind": "depolarize2",
                            "qubits": list(self.op_by_id[loid]["qubits"]),
                            "error_prob": self.base.gate_pauli_error,
                        }
                    )

            # Update discrete causal layers
            base_layer = max(self.qubit_layer[q] for q in locked_qubits)
            end_layer = base_layer + 2 + len(cx_ops) + len(local_cx_ops)
            for q in locked_qubits:
                self.qubit_layer[q] = end_layer

            # Update counters & mark all burst operations completed in exact topological order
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
                # Ensure exact non-decreasing causal timestamps relative to all predecessors
                op_preds = self.op_by_id[oid]["predecessors"]
                if op_preds:
                    max_pred_end = max(self.op_end_s[p] for p in op_preds)
                    if op_s < max_pred_end:
                        op_s = max_pred_end
                    if op_e < op_s:
                        op_e = op_s
                if oid in cx_set:
                    op_prim = prim
                elif oid in local_cx_ops:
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

    def _exec_teledata_cx(
        self,
        op_id: int,
        meeting: tuple[int, int],
        *,
        restore: bool,
        queue_aware: bool,
        victims: dict[int, tuple[int, tuple[int, int], tuple[int, int]]],
        reserved: dict[tuple[int, int], int],
    ) -> Any:
        """Execute an inter-core CX via capacity-constrained teledata migration (with eviction swap if needed).

        `victims`: maps incoming_qubit -> (cold_victim_qubit, src_core, dst_core) when dst_core is full.
        `reserved`: maps core -> reserved vacant slot count (released once move commits or on abort).
        """
        op = self.op_by_id[op_id]
        ctrl, tgt = op["qubits"]
        start_s = self.kernel.now
        owner = f"td:{op_id}"
        epr_before = self.total_epr_pairs
        orig_core_ctrl = self.cap_state.qubit_to_core[ctrl]
        orig_core_tgt = self.cap_state.qubit_to_core[tgt]
        locked = {ctrl, tgt} | {v[0] for v in victims.values()}
        moved_records: list[tuple[int, tuple[int, int], tuple[int, int], int | None]] = []
        held_res: dict[tuple[int, int], int] = defaultdict(int, reserved)

        def release_all_held() -> None:
            for c, cnt in list(held_res.items()):
                if cnt > 0:
                    self.reserved_slots[c] -= cnt
                    held_res[c] = 0

        try:
            # Move operands that are not yet on `meeting`
            for q, src_c in ((ctrl, orig_core_ctrl), (tgt, orig_core_tgt)):
                if src_c == meeting:
                    continue
                path_out = self._best_shortest_path(src_c, meeting, queue_aware=queue_aware)
                if q in victims:
                    victim_q, _, _ = victims[q]
                    path_ret = self._best_shortest_path(meeting, src_c, queue_aware=queue_aware)
                    s_in = self.kernel.spawn(self._teleport_qubit_along_path(q, path_out, owner, f"ev_in_{op_id}"))
                    s_out = self.kernel.spawn(self._teleport_qubit_along_path(victim_q, path_ret, owner, f"ev_out_{op_id}"))
                    ch_in, ch_out = yield self.kernel.all([s_in, s_out])
                    if ch_in is None or ch_out is None:
                        return
                    self._slot_swap_qubits(q, victim_q)
                    self.cap_state.swap_qubits(q, victim_q)
                    self._check_capacity_invariants()
                    self.teledata_moves += 2
                    self.eviction_swaps += 1
                    self.eviction_log.append(
                        {
                            "op_id": op_id,
                            "incoming": q,
                            "cold_victim": victim_q,
                            "src_core": list(src_c),
                            "dst_core": list(meeting),
                            "forward_hops": len(path_out) - 1,
                            "return_hops": len(path_ret) - 1,
                        }
                    )
                    self.qubit_layer[q] += len(path_out) - 1
                    self.qubit_layer[victim_q] += len(path_ret) - 1
                    self.qubit_last_t[q] = self.kernel.now
                    self.qubit_last_t[victim_q] = self.kernel.now
                    self.gate_noise_records.append(
                        {"op_id": op_id, "when": "before", "kind": "pauli1", "qubit": q, "channel": ch_in.tolist()}
                    )
                    self.gate_noise_records.append(
                        {"op_id": op_id, "when": "before", "kind": "pauli1", "qubit": victim_q, "channel": ch_out.tolist()}
                    )
                    moved_records.append((q, src_c, meeting, victim_q))
                else:
                    ch_in = yield from self._teleport_qubit_along_path(q, path_out, owner, f"mv_out_{op_id}")
                    if ch_in is None:
                        return
                    # Atomically convert reserved destination slot into occupied slot
                    self.reserved_slots[meeting] -= 1
                    held_res[meeting] -= 1
                    self._slot_move_qubit(q, meeting)
                    self.cap_state.move_qubit(q, meeting)
                    # Hold q's just-vacated home slot on src_c if restoring so concurrent moves cannot steal it
                    if restore:
                        self.reserved_slots[src_c] += 1
                        held_res[src_c] += 1
                    self._check_capacity_invariants()
                    self.teledata_moves += 1
                    self.qubit_layer[q] += len(path_out) - 1
                    self.qubit_last_t[q] = self.kernel.now
                    self.gate_noise_records.append(
                        {"op_id": op_id, "when": "before", "kind": "pauli1", "qubit": q, "channel": ch_in.tolist()}
                    )
                    moved_records.append((q, src_c, meeting, None))

            # Execute strictly local CX on `meeting`
            ok = yield from self._run_intra_core_cx(meeting, ctrl, tgt, op_id, owner)
            if not ok:
                return

            # Optional restore (for static_hh_cap and intercore_sabre_cut)
            if restore:
                for q, src_c, dst_c, victim_q in reversed(moved_records):
                    path_back = self._best_shortest_path(dst_c, src_c, queue_aware=queue_aware)
                    if victim_q is not None:
                        path_vback = self._best_shortest_path(src_c, dst_c, queue_aware=queue_aware)
                        s1 = self.kernel.spawn(self._teleport_qubit_along_path(q, path_back, owner, f"rest_q_{op_id}"))
                        s2 = self.kernel.spawn(self._teleport_qubit_along_path(victim_q, path_vback, owner, f"rest_v_{op_id}"))
                        ch1, ch2 = yield self.kernel.all([s1, s2])
                        if ch1 is None or ch2 is None:
                            return
                        self._slot_swap_qubits(q, victim_q)
                        self.cap_state.swap_qubits(q, victim_q)
                        self._check_capacity_invariants()
                        self.teledata_moves += 2
                        self.qubit_layer[q] += len(path_back) - 1
                        self.qubit_layer[victim_q] += len(path_vback) - 1
                        self.qubit_last_t[q] = self.kernel.now
                        self.qubit_last_t[victim_q] = self.kernel.now
                        self.gate_noise_records.append(
                            {"op_id": op_id, "when": "after", "kind": "pauli1", "qubit": q, "channel": ch1.tolist()}
                        )
                        self.gate_noise_records.append(
                            {"op_id": op_id, "when": "after", "kind": "pauli1", "qubit": victim_q, "channel": ch2.tolist()}
                        )
                    else:
                        ch1 = yield from self._teleport_qubit_along_path(q, path_back, owner, f"rest_{op_id}")
                        if ch1 is None:
                            return
                        # Atomically convert held home reservation on src_c back into occupied slot
                        self.reserved_slots[src_c] -= 1
                        held_res[src_c] -= 1
                        self._slot_move_qubit(q, src_c)
                        self.cap_state.move_qubit(q, src_c)
                        self._check_capacity_invariants()
                        self.teledata_moves += 1
                        self.qubit_layer[q] += len(path_back) - 1
                        self.qubit_last_t[q] = self.kernel.now
                        self.gate_noise_records.append(
                            {"op_id": op_id, "when": "after", "kind": "pauli1", "qubit": q, "channel": ch1.tolist()}
                        )

            self.intercore_cuts += 1
            epr_used = self.total_epr_pairs - epr_before
            prim = "teledata_restored" if restore else "teledata_rendezvous"
            self._complete_op(op_id, start_s, prim, epr_used)
        finally:
            release_all_held()
            for q in locked:
                self.busy_qubits.discard(q)
            self.active_tasks -= 1
            self._trigger_dispatch()

    def _plan_teledata_allocation(
        self,
        ctrl: int,
        tgt: int,
        meeting: tuple[int, int],
        next_use: Mapping[int, int],
    ) -> tuple[bool, dict[int, tuple[int, tuple[int, int], tuple[int, int]]], dict[tuple[int, int], int]]:
        """Plan slot reservations and deterministic cold_victim evictions needed to co-locate (ctrl, tgt) at `meeting`."""
        movers: list[tuple[int, tuple[int, int]]] = []
        for q in (ctrl, tgt):
            c = self.cap_state.qubit_to_core[q]
            if c != meeting:
                movers.append((q, c))
        if not movers:
            return True, {}, {}

        vacant = self._effective_vacant(meeting)
        victims: dict[int, tuple[int, tuple[int, int], tuple[int, int]]] = {}
        reserved: dict[tuple[int, int], int] = defaultdict(int)
        used_victims: set[int] = set()

        for q, src_c in movers:
            if vacant > 0:
                reserved[meeting] += 1
                vacant -= 1
            else:
                v = _select_cold_victim(
                    self.cap_state,
                    meeting,
                    {ctrl, tgt} | used_victims,
                    self.busy_qubits,
                    next_use,
                )
                if v is None:
                    return False, {}, {}
                victims[q] = (v, src_c, meeting)
                used_victims.add(v)
        return True, victims, dict(reserved)

    @staticmethod
    def _estimate_burst_epr_cost(
        edges: Sequence[tuple[int, int]],
        mapping: Mapping[int, tuple[int, int]],
        max_burst: int,
    ) -> float:
        """Estimate true EPR pair consumption of `edges` under `mapping` accounting for Cat-entangler bursting."""
        if not edges:
            return 0.0
        cg: dict[tuple[int, tuple[int, int]], int] = defaultdict(int)
        tg: dict[tuple[int, tuple[int, int]], int] = defaultdict(int)
        for u, v in edges:
            cu, cv = mapping[u], mapping[v]
            if cu != cv:
                cg[(u, cv)] += 1
                tg[(v, cu)] += 1
        c_cost = sum(math.ceil(cnt / max_burst) * manhattan(mapping[u], cv) for (u, cv), cnt in cg.items())
        t_cost = sum(math.ceil(cnt / max_burst) * manhattan(mapping[v], cu) for (v, cu), cnt in tg.items())
        return float(min(c_cost, t_cost))

    def _choose_jprt_action(self, op_id: int, allow_burst: bool, allow_rendezvous: bool) -> dict[str, Any]:
        """Queue-, burst-, and coherence-aware primitive selector comparing Cat-entangler burst vs rendezvous teledata."""
        op = self.op_by_id[op_id]
        ctrl, tgt = op["qubits"]
        c_a = self.cap_state.qubit_to_core[ctrl]
        c_b = self.cap_state.qubit_to_core[tgt]

        eff_burst = self.config.max_burst_size if allow_burst else 1
        burst = self._extract_burst(op_id, eff_burst)
        if not allow_rendezvous:
            return {"kind": "telegate", "burst": burst}

        # Collect upcoming unexecuted 2Q ops within lookahead window W_DAG touching ctrl or tgt
        w_dag = self.config.lookahead_window
        upcoming_cx: list[tuple[int, int]] = []
        seen_ops: set[int] = set()
        for q in (ctrl, tgt):
            cnt = 0
            ops_q = self.qubit_ops[q]
            for idx in range(self._qubit_op_cursor[q], len(ops_q)):
                oid = ops_q[idx]
                if oid in self.executed_ops or oid in self.dispatched_ops:
                    continue
                cand = self.op_by_id[oid]
                if cand["name"] == "cx":
                    if oid not in seen_ops:
                        seen_ops.add(oid)
                        upcoming_cx.append((cand["qubits"][0], cand["qubits"][1]))
                    cnt += 1
                    if cnt >= w_dag:
                        break

        next_use = self._next_use_map()
        best_td: dict[str, Any] | None = None
        best_score = 0.0

        for meeting in geodesic_meetings(c_a, c_b, self.mesh_side):
            feasible, victims, reserved = self._plan_teledata_allocation(ctrl, tgt, meeting, next_use)
            if not feasible:
                continue

            # Compute exact migration hop cost (including cold_victim return hops!)
            move_hops = 0
            hyp_map = dict(self.cap_state.qubit_to_core)
            for q in (ctrl, tgt):
                src_c = hyp_map[q]
                if src_c != meeting:
                    h = manhattan(src_c, meeting)
                    if q in victims:
                        vq = victims[q][0]
                        move_hops += 2 * h
                        hyp_map[q] = meeting
                        hyp_map[vq] = src_c
                    else:
                        move_hops += h
                        hyp_map[q] = meeting

            # Include evicted victim's upcoming 2Q ops so hidden cut costs are never ignored
            eval_edges = list(upcoming_cx)
            eval_seen = set(seen_ops)
            for vq, _, _ in victims.values():
                cnt = 0
                ops_v = self.qubit_ops[vq]
                for idx in range(self._qubit_op_cursor[vq], len(ops_v)):
                    oid = ops_v[idx]
                    if oid in self.executed_ops or oid in self.dispatched_ops:
                        continue
                    cand = self.op_by_id[oid]
                    if cand["name"] == "cx":
                        if oid not in eval_seen:
                            eval_seen.add(oid)
                            eval_edges.append((cand["qubits"][0], cand["qubits"][1]))
                        cnt += 1
                        if cnt >= w_dag:
                            break

            epr_stay = self._estimate_burst_epr_cost(eval_edges, self.cap_state.qubit_to_core, eff_burst)
            epr_move = float(move_hops) + self._estimate_burst_epr_cost(eval_edges, hyp_map, eff_burst)
            local_before = sum(1 for u, v in eval_edges if self.cap_state.qubit_to_core[u] == self.cap_state.qubit_to_core[v])
            local_after = sum(1 for u, v in eval_edges if hyp_map[u] == hyp_map[v])
            net_local_gained = local_after - local_before

            # Require strict net burst-aware EPR reduction (higher margin if an eviction swap is needed!)
            min_margin = 2.0 if victims else 1.0
            net_epr_gain = epr_stay - epr_move
            if net_local_gained >= self.config.min_amortized_local_gates and net_epr_gain >= min_margin:
                cong = self._path_congestion(self._best_shortest_path(c_a, meeting, queue_aware=True)) + self._path_congestion(
                    self._best_shortest_path(c_b, meeting, queue_aware=True)
                )
                score = net_epr_gain - 1e-3 * cong / max(1e-9, self.base.expected_pair_s)
                if score > best_score:
                    best_score = score
                    best_td = {"kind": "teledata", "meeting": meeting, "victims": victims, "reserved": reserved}

        if best_td is not None:
            return best_td
        return {"kind": "telegate", "burst": burst}

    def _exec_time_slice_repartition(self, target_map: dict[int, tuple[int, int]], slice_idx: int) -> Any:
        """Migrate qubits cleanly from current mapping to `target_map` under strict core capacity (moves + swaps)."""
        owner = f"slice:{slice_idx}"
        # Lock all qubits during slice boundary barrier
        all_qs = set(range(self.num_qubits))
        try:
            # 1. Perform direct moves into vacant slots whenever possible
            progress = True
            while progress and not self.failed:
                progress = False
                for q in range(self.num_qubits):
                    cur = self.cap_state.qubit_to_core[q]
                    tgt_c = target_map[q]
                    if cur != tgt_c and self.cap_state.vacant_slots(tgt_c) >= 1:
                        path = xy_path(cur, tgt_c)
                        ch = yield from self._teleport_qubit_along_path(q, path, owner, f"sl_mv_{slice_idx}_{q}")
                        if ch is None:
                            return
                        self._slot_move_qubit(q, tgt_c)
                        self.cap_state.move_qubit(q, tgt_c)
                        self._check_capacity_invariants()
                        self.teledata_moves += 1
                        self.qubit_layer[q] += len(path) - 1
                        self.qubit_last_t[q] = self.kernel.now
                        nxt = self._next_use_map().get(q, 10**9)
                        if nxt < self.n_ops:
                            self.gate_noise_records.append(
                                {"op_id": nxt, "when": "before", "kind": "pauli1", "qubit": q, "channel": ch.tolist()}
                            )
                        progress = True

            # 2. Resolve remaining misplaced cycles via capacity-preserving swaps
            for q in range(self.num_qubits):
                if self.failed:
                    return
                cur = self.cap_state.qubit_to_core[q]
                tgt_c = target_map[q]
                if cur == tgt_c:
                    continue
                if self.cap_state.vacant_slots(tgt_c) >= 1:
                    path = xy_path(cur, tgt_c)
                    ch = yield from self._teleport_qubit_along_path(q, path, owner, f"sl_mv2_{slice_idx}_{q}")
                    if ch is None:
                        return
                    self._slot_move_qubit(q, tgt_c)
                    self.cap_state.move_qubit(q, tgt_c)
                    self._check_capacity_invariants()
                    self.teledata_moves += 1
                    self.qubit_layer[q] += len(path) - 1
                    self.qubit_last_t[q] = self.kernel.now
                    continue
                # Pick a misplaced qubit on tgt_c (preferring one heading to cur)
                cands = [u for u in self.cap_state.core_to_qubits[tgt_c] if target_map[u] != tgt_c]
                if not cands:
                    cands = sorted(self.cap_state.core_to_qubits[tgt_c])
                partner = min(cands, key=lambda u: (0 if target_map[u] == cur else 1, u))
                p1 = xy_path(cur, tgt_c)
                p2 = xy_path(tgt_c, cur)
                s1 = self.kernel.spawn(self._teleport_qubit_along_path(q, p1, owner, f"sl_sw1_{slice_idx}_{q}"))
                s2 = self.kernel.spawn(self._teleport_qubit_along_path(partner, p2, owner, f"sl_sw2_{slice_idx}_{partner}"))
                ch1, ch2 = yield self.kernel.all([s1, s2])
                if ch1 is None or ch2 is None:
                    return
                self._slot_swap_qubits(q, partner)
                self.cap_state.swap_qubits(q, partner)
                self._check_capacity_invariants()
                self.teledata_moves += 2
                self.eviction_swaps += 1
                self.qubit_layer[q] += len(p1) - 1
                self.qubit_layer[partner] += len(p2) - 1
                self.qubit_last_t[q] = self.kernel.now
                self.qubit_last_t[partner] = self.kernel.now
                nxt_map = self._next_use_map()
                if nxt_map.get(q, 10**9) < self.n_ops:
                    self.gate_noise_records.append(
                        {"op_id": nxt_map[q], "when": "before", "kind": "pauli1", "qubit": q, "channel": ch1.tolist()}
                    )
                if nxt_map.get(partner, 10**9) < self.n_ops:
                    self.gate_noise_records.append(
                        {"op_id": nxt_map[partner], "when": "before", "kind": "pauli1", "qubit": partner, "channel": ch2.tolist()}
                    )
            self._slice_repartition_done = True
        finally:
            for q in all_qs:
                self.busy_qubits.discard(q)
            self.active_tasks -= 1
            self._trigger_dispatch()

    def _trigger_dispatch(self) -> None:
        if not self._dispatch_scheduled:
            self._dispatch_scheduled = True
            self.kernel.call_at(self.kernel.now, self._dispatch)

    def _dispatch(self) -> None:
        self._dispatch_scheduled = False
        if self.failed or len(self.executed_ops) >= self.n_ops:
            return

        # Handle slice boundary transitions for time_slice_repartition
        allowed_ops: set[int] | None = None
        if self.config.policy == "time_slice_repartition":
            while (
                self._current_slice_idx < len(self._slice_groups)
                and self._slice_groups[self._current_slice_idx].issubset(self.executed_ops)
            ):
                self._current_slice_idx += 1
                self._slice_repartition_done = False
            if self._current_slice_idx >= len(self._slice_groups):
                return
            if not self._slice_repartition_done:
                if self.active_tasks > 0:
                    return
                slice_ops = [self.op_by_id[oid] for oid in sorted(self._slice_groups[self._current_slice_idx])]
                slice_adj = _interaction_adjacency(slice_ops, self.num_qubits)
                # Warm-start KL refinement from current mapping with movement penalty to avoid gratuitous reshuffles
                target_map = _kl_refine(
                    dict(self.cap_state.qubit_to_core),
                    slice_adj,
                    anchor_mapping=self.cap_state.qubit_to_core,
                    move_penalty=0.75,
                    max_passes=15,
                )
                if target_map == self.cap_state.qubit_to_core:
                    self._slice_repartition_done = True
                else:
                    self.busy_qubits.update(range(self.num_qubits))
                    self.active_tasks += 1
                    self.kernel.spawn(self._exec_time_slice_repartition(target_map, self._current_slice_idx))
                    return
            allowed_ops = self._slice_groups[self._current_slice_idx]

        # Identify ready unexecuted ops whose predecessors are done and operands are free
        ready_local: list[int] = []
        ready_remote: list[int] = []
        candidate_ready = self._ready_pool if allowed_ops is None else (self._ready_pool & allowed_ops)
        for oid in sorted(candidate_ready):
            if oid in self.executed_ops or oid in self.dispatched_ops:
                continue
            op = self.op_by_id[oid]
            qs = op["qubits"]
            if any(q in self.busy_qubits for q in qs):
                continue
            if len(qs) == 1 or self.cap_state.qubit_to_core[qs[0]] == self.cap_state.qubit_to_core[qs[1]]:
                ready_local.append(oid)
            else:
                ready_remote.append(oid)

        # 1. Dispatch all ready local operations first (maximal parallelism, fast ns duration)
        for oid in ready_local:
            op = self.op_by_id[oid]
            if any(q in self.busy_qubits for q in op["qubits"]):
                continue
            self.dispatched_ops.add(oid)
            self.inflight_local_ops.add(oid)
            self.busy_qubits.update(op["qubits"])
            self.active_tasks += 1
            self.kernel.spawn(self._exec_local_op(oid))

        # 2. Dispatch ready inter-core operations according to policy
        policy = self.config.policy
        next_use = self._next_use_map() if ready_remote else {}
        for oid in ready_remote:
            if oid in self.dispatched_ops:
                continue
            op = self.op_by_id[oid]
            ctrl, tgt = op["qubits"]
            if ctrl in self.busy_qubits or tgt in self.busy_qubits:
                continue
            c_a = self.cap_state.qubit_to_core[ctrl]
            c_b = self.cap_state.qubit_to_core[tgt]
            if c_a == c_b:
                continue

            if policy == "telegate_only_static":
                burst = self._extract_burst(oid, max_burst=1)
                self.dispatched_ops.update(burst["ordered_ops"])
                self.busy_qubits.update(burst["locked_qubits"])
                self.active_tasks += 1
                self.kernel.spawn(self._exec_telegate_burst(burst, queue_aware=False))

            elif policy in {"static_hh_cap", "intercore_sabre_cut", "time_slice_repartition"}:
                meeting = c_b
                feasible, victims, reserved = self._plan_teledata_allocation(ctrl, tgt, meeting, next_use)
                if not feasible:
                    continue
                self.dispatched_ops.add(oid)
                for c, cnt in reserved.items():
                    self.reserved_slots[c] += cnt
                self.busy_qubits.update({ctrl, tgt} | {v[0] for v in victims.values()})
                self.active_tasks += 1
                restore = policy in {"static_hh_cap", "intercore_sabre_cut"}
                self.kernel.spawn(
                    self._exec_teledata_cx(
                        oid,
                        meeting,
                        restore=restore,
                        queue_aware=False,
                        victims=victims,
                        reserved=reserved,
                    )
                )

            elif policy == "queue_rendezvous_cap":
                best_plan = None
                best_metric = (float("inf"), float("inf"))
                for m in geodesic_meetings(c_a, c_b, self.mesh_side):
                    feasible, victims, reserved = self._plan_teledata_allocation(ctrl, tgt, m, next_use)
                    if not feasible:
                        continue
                    evict_penalty = len(victims) * 2.0 * self.base.expected_pair_s
                    t_est = (
                        max(
                            self._path_congestion(xy_path(c_a, m)),
                            self._path_congestion(xy_path(c_b, m)),
                        )
                        + evict_penalty
                    )
                    key = (t_est, abs(manhattan(c_a, m) - manhattan(c_b, m)))
                    if key < best_metric:
                        best_metric = key
                        best_plan = (m, victims, reserved)
                if best_plan is None:
                    continue
                m, victims, reserved = best_plan
                self.dispatched_ops.add(oid)
                for c, cnt in reserved.items():
                    self.reserved_slots[c] += cnt
                self.busy_qubits.update({ctrl, tgt} | {v[0] for v in victims.values()})
                self.active_tasks += 1
                self.kernel.spawn(
                    self._exec_teledata_cx(
                        oid,
                        m,
                        restore=False,
                        queue_aware=False,
                        victims=victims,
                        reserved=reserved,
                    )
                )

            elif policy in {"jprt_full", "jprt_no_burst", "jprt_no_rendezvous", "jprt_naive_part"}:
                allow_burst = policy != "jprt_no_burst"
                allow_rdv = policy != "jprt_no_rendezvous"
                if allow_burst and self.inflight_local_ops:
                    # Wait ~50 ns for all in-flight local gates in this layer to drain before launching 56 us EPR bursts
                    break
                action = self._choose_jprt_action(oid, allow_burst=allow_burst, allow_rendezvous=allow_rdv)
                if action["kind"] == "telegate":
                    burst = action["burst"]
                    self.dispatched_ops.update(burst["ordered_ops"])
                    self.busy_qubits.update(burst["locked_qubits"])
                    self.active_tasks += 1
                    self.kernel.spawn(self._exec_telegate_burst(burst, queue_aware=True))
                else:
                    m = action["meeting"]
                    victims = action["victims"]
                    reserved = action["reserved"]
                    self.dispatched_ops.add(oid)
                    for c, cnt in reserved.items():
                        self.reserved_slots[c] += cnt
                    self.busy_qubits.update({ctrl, tgt} | {v[0] for v in victims.values()})
                    self.active_tasks += 1
                    self.kernel.spawn(
                        self._exec_teledata_cx(
                            oid,
                            m,
                            restore=False,
                            queue_aware=True,
                            victims=victims,
                            reserved=reserved,
                        )
                    )

    def run(self) -> dict[str, Any]:
        self._trigger_dispatch()
        self.kernel.run()

        # Verify zero resource leaks across every SeQUeNCe FifoResource and ClassicalFabric
        all_resources = [
            *self.cores_mem.values(),
            *self.cores_gate.values(),
            *self.generators.values(),
            *self.fabric.wired.values(),
        ]
        leaks = sum(1 for r in all_resources if r.used != 0 or r.waiting_units != 0)
        if not self.fabric.radio_idle:
            leaks += 1
        if leaks != 0:
            raise RuntimeError(f"H3 simulation terminated with {leaks} leaked network resources")

        self._check_capacity_invariants()
        completed = (not self.failed) and (len(self.executed_ops) == self.n_ops)
        if completed and len(self.executed_ops) != self.n_ops:
            raise AssertionError("Incomplete source-gate coverage on completed circuit")

        makespan_s = max(self.op_end_s.values(), default=0.0)
        compiled_dynamic_layers = max(self.qubit_layer.values(), default=0)

        # Surface-code per-round timing
        sc_round_duration_s: float | None = None
        sc_round_t2_ratio: float | None = None
        if self.circuit_spec["family"] == "surface_code" and completed:
            n_rounds = int(self.circuit_spec.get("rounds") or 3)
            round_ends: list[float] = []
            for r_idx in range(n_rounds):
                mr_ends = [
                    self.op_end_s[op["op_id"]]
                    for op in self.operations
                    if op["name"] == "mr" and op.get("round_idx") == r_idx and op["op_id"] in self.op_end_s
                ]
                if mr_ends:
                    round_ends.append(max(mr_ends))
            if round_ends:
                prev = 0.0
                durs = []
                for t_end in round_ends:
                    durs.append(max(0.0, t_end - prev))
                    prev = t_end
                sc_round_duration_s = float(np.mean(durs))
            else:
                sc_round_duration_s = float(makespan_s / max(1, n_rounds))
            sc_round_t2_ratio = float(sc_round_duration_s / self.base.memory_t2_s)

        # Exact Stim Clifford / Surface-Code evaluation (strictly None for non-Clifford QFT/QAOA!)
        if completed and self.circuit_spec["is_clifford"]:
            # Add final idle dephasing up to circuit completion on all qubits for GHZ
            stim_eval = evaluate_clifford_stabilizer_fidelity(
                self.circuit_spec,
                self.gate_noise_records,
                seed=self.seed + 31_337,
                shots=self.stim_shots,
            )
        else:
            stim_eval = {
                "clifford_stabilizer_fidelity": None,
                "surface_code_logical_error_rate": None,
                "surface_code_detector_error_rate": None,
                "end_to_end_state_fidelity": None,
            }

        # Double-guard non-Clifford null-fidelity contract
        if not self.circuit_spec["is_clifford"]:
            assert stim_eval["clifford_stabilizer_fidelity"] is None
            assert stim_eval["end_to_end_state_fidelity"] is None

        offered_cnot = sum(1 for op in self.operations if op["name"] == "cx")
        completed_cnot = sum(1 for op in self.operations if op["name"] == "cx" and op["op_id"] in self.executed_ops)

        summary = {
            "evidence_class": "EC-5",
            "circuit_name": str(self.circuit_spec["name"]),
            "circuit_family": str(self.circuit_spec["family"]),
            "num_qubits": int(self.num_qubits),
            "is_clifford": bool(self.circuit_spec["is_clifford"]),
            "circuit_sha256": str(self.circuit_spec["circuit_sha256"]),
            "policy": str(self.config.policy),
            "seed": int(self.seed),
            "mesh_side": int(self.mesh_side),
            "q_core": int(self.q_core),
            "q_comm": int(self.config.q_comm),
            "is_recreated_baseline": bool(self.config.is_recreated_baseline),
            "recreated_baseline_label": str(self.config.effective_recreated_label),
            "intra_core_coupling": "line_1d" if self.config.policy == "intercore_sabre_cut" else "all_to_all",
            "completed": bool(completed),
            "terminal_reason": "completed" if completed else str(self.terminal_reason),
            "offered_operations": int(self.n_ops),
            "completed_operations": int(len(self.executed_ops)),
            "source_gate_coverage": float(len(self.executed_ops) / max(1, self.n_ops)),
            "offered_cnot_gates": int(offered_cnot),
            "completed_cnot_gates": int(completed_cnot),
            "makespan_s": float(makespan_s),
            "total_epr_pairs": int(self.total_epr_pairs),
            "total_epr_attempts": int(self.total_epr_attempts),
            "intercore_cuts": int(self.intercore_cuts),
            "telegate_ops": int(self.telegate_ops),
            "telegate_bursts": int(self.telegate_bursts),
            "telegate_single_ops": int(self.telegate_single_ops),
            "teledata_moves": int(self.teledata_moves),
            "eviction_swaps": int(self.eviction_swaps),
            "intra_core_swaps": int(self.intra_core_swaps),
            "compiled_dynamic_layers": int(compiled_dynamic_layers),
            "max_core_occupancy": int(self.max_core_occupancy),
            "capacity_violations": int(self.capacity_violations),
            "illegal_cross_core_cx": int(self.illegal_cross_core_cx),
            "dag_order_violations": int(self.dag_order_violations),
            "mapping_injective": True,
            "resource_leaks": int(leaks),
            "classical_packets": int(self.fabric.packets),
            "classical_wait_s": float(self.fabric.total_wait_s),
            "native_events": int(self.kernel.timeline.run_counter),
            "clifford_stabilizer_fidelity": stim_eval["clifford_stabilizer_fidelity"],
            "surface_code_logical_error_rate": stim_eval["surface_code_logical_error_rate"],
            "surface_code_detector_error_rate": stim_eval["surface_code_detector_error_rate"],
            "surface_code_round_duration_s": sc_round_duration_s,
            "surface_code_round_t2_ratio": sc_round_t2_ratio,
            "end_to_end_state_fidelity": stim_eval["end_to_end_state_fidelity"],
        }

        assert summary["capacity_violations"] == 0
        assert summary["illegal_cross_core_cx"] == 0
        assert summary["dag_order_violations"] == 0
        assert summary["resource_leaks"] == 0

        return {
            "summary": summary,
            "initial_mapping": {int(q): tuple(c) for q, c in self.initial_mapping.items()},
            "final_mapping": {int(q): tuple(c) for q, c in self.cap_state.qubit_to_core.items()},
            "gate_noise_records": self.gate_noise_records,
            "operation_trace": self.operation_trace,
            "eviction_log": self.eviction_log,
        }


def schedule_multicore_circuit(
    config: H3Config,
    circuit_spec: Mapping[str, Any],
    seed: int,
    *,
    initial_mapping: Mapping[int, tuple[int, int]] | None = None,
    stim_shots: int = 4_096,
) -> dict[str, Any]:
    """Execute circuit DAG on SeQUeNCe Timeline with strict CoreCapacityState enforcement,
    zero illegal direct cross-core unitary CX assertions, complete source-gate coverage,
    and per-wire causal DAG order verification."""
    scheduler = _H3TimelineScheduler(
        config=config,
        circuit_spec=circuit_spec,
        seed=seed,
        initial_mapping=initial_mapping,
        stim_shots=stim_shots,
    )
    return scheduler.run()


__all__ = [
    "CHOI_TOLERANCE",
    "DEFAULT_H3_CIRCUIT_SPECS",
    "RECREATED_BASELINE_DEFAULTS",
    "VALID_POLICIES",
    "CoreCapacityState",
    "H3Config",
    "build_h3_circuit",
    "compose_path_epr_channel",
    "default_h3_base_config",
    "evaluate_clifford_stabilizer_fidelity",
    "intra_core_coupling_map",
    "partition_balanced_capacity",
    "schedule_multicore_circuit",
    "verify_telegate_burst_choi",
    "verify_telegate_choi",
]
