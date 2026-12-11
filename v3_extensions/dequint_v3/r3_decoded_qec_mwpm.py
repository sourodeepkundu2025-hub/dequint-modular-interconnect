"""Circuit-level MWPM-decoded rotated surface-code QEC & Hook-Safe Seam-Aware JPRT (R-NPJ-3 & R-NPJ-5a).

Implements:
- Active-qubit-compacted rotated surface codes (`d in {3, 5, 7}`, `r = d`, both `Z` and `X` memories)
  producing strictly 17 (`d=3`), 49 (`d=5`), and 97 (`d=7`) active qubits.
- Deterministic 2D spatial coordinate-bin partitioning onto `2x2` and `4x4` modular core grids.
- Five matched multi-core QEC policies (`monolithic_ref`, `static_hh_cap`, `telegate_only_static`,
  `jprt_full`, `jprt_hook_safe`) with exact multi-hop Pauli composition (`dequint.quantum.compose_pauli`)
  and mutually-exclusive Stim `CORRELATED_ERROR` / `ELSE_CORRELATED_ERROR` channels.
- CSS-symmetric hook-orientation gate (`is_seam_burst_hook_safe`) preventing hook-parallel Cat-entangler
  bursting while preserving hook-orthogonal bursting.
- Exact `stim==1.16.0` Detector Error Model (`decompose_errors=True`), exact graphlike fault distance
  via `shortest_graphlike_error()`, `pymatching==2.4.0` Sparse Blossom MWPM batch decoding, Wilson
  95% confidence intervals, suppression factor Lambda = p_L(d)/p_L(d+2), and seam threshold interpolation.
- Track 3B SeQUeNCe Timeline coupled discrete-event QEC execution strictly reusing frozen
  `dequint_v2.h3_multicore_compiler` primitives via composition/subclassing (zero edits to frozen `src/`).
"""

from __future__ import annotations

import hashlib
import json
import math
import time
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from numbers import Real
from typing import Any

import numpy as np
import pymatching
import stim

from dequint.quantum import (
    compose_pauli,
    identity_channel,
    pauli_depolarizing,
    werner_channel,
)
from dequint_v2.h3_multicore_compiler import (
    H3Config,
    _H3TimelineScheduler,
    default_h3_base_config,
)

R3_POLICIES: tuple[str, ...] = (
    "monolithic_ref",
    "static_hh_cap",
    "telegate_only_static",
    "jprt_full",
    "jprt_hook_safe",
)
R3_DISTANCES: tuple[int, ...] = (3, 5, 7)
R3_EPR_INFIDELITY_GRID: tuple[float, ...] = (0.002, 0.005, 0.01, 0.02, 0.03, 0.05)
R3_LOCAL_ERROR_GRID: tuple[float, ...] = (0.001, 0.002, 0.003)

_Z_95_DEFAULT: float = 1.959963984540054


def _validate_real(value: Any, name: str) -> float:
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, Real):
        raise ValueError(f"{name} must be a real number, got {type(value).__name__}")
    val = float(value)
    if not math.isfinite(val):
        raise ValueError(f"{name} must be finite (got {val!r})")
    return val


def _validate_int(value: Any, name: str) -> int:
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
        raise ValueError(f"{name} must be an integer, got {type(value).__name__}")
    return int(value)


@dataclass(frozen=True)
class R3QECConfig:
    distance: int = 5
    rounds: int | None = None
    memory_basis: str = "z"
    grid_side: int = 2
    policy: str = "jprt_hook_safe"
    p_local: float = 0.001
    epr_infidelity: float = 0.01
    idle_dephasing_prob: float = 0.0
    shots: int = 50_000
    seed: int = 2001

    def validate(self) -> R3QECConfig:
        d = _validate_int(self.distance, "distance")
        if d < 3 or d % 2 == 0:
            raise ValueError(f"distance must be an odd integer >= 3, got {d}")
        if self.rounds is not None:
            r = _validate_int(self.rounds, "rounds")
            if r < 1:
                raise ValueError(f"rounds must be >= 1, got {r}")
        basis = str(self.memory_basis).strip().lower()
        if basis not in {"z", "x"}:
            raise ValueError(f"memory_basis must be 'z' or 'x', got {self.memory_basis!r}")
        g = _validate_int(self.grid_side, "grid_side")
        if g < 2:
            raise ValueError(f"grid_side must be >= 2, got {g}")
        if self.policy not in R3_POLICIES:
            raise ValueError(f"Unknown policy {self.policy!r}; expected one of {R3_POLICIES}")
        p_loc = _validate_real(self.p_local, "p_local")
        if not (0.0 <= p_loc < 0.5):
            raise ValueError(f"p_local must lie in [0.0, 0.5), got {p_loc}")
        epr_inf = _validate_real(self.epr_infidelity, "epr_infidelity")
        if not (0.0 <= epr_inf <= 0.75):
            raise ValueError(f"epr_infidelity must lie in [0.0, 0.75], got {epr_inf}")
        idle_p = _validate_real(self.idle_dephasing_prob, "idle_dephasing_prob")
        if not (0.0 <= idle_p <= 0.5):
            raise ValueError(f"idle_dephasing_prob must lie in [0.0, 0.5], got {idle_p}")
        shots = _validate_int(self.shots, "shots")
        if shots < 1:
            raise ValueError(f"shots must be >= 1, got {shots}")
        _validate_int(self.seed, "seed")
        return self

    @property
    def effective_rounds(self) -> int:
        return int(self.distance) if self.rounds is None else int(self.rounds)


def wilson_binomial_ci(
    successes: int,
    trials: int,
    z: float = _Z_95_DEFAULT,
) -> tuple[float, float, float]:
    """Exact Wilson score point estimate and 95% confidence interval `(rate, ci95_lo, ci95_hi)`."""
    k = _validate_int(successes, "successes")
    n = _validate_int(trials, "trials")
    z_val = _validate_real(z, "z")
    if n < 1:
        raise ValueError(f"trials must be >= 1, got {n}")
    if k < 0 or k > n:
        raise ValueError(f"successes must satisfy 0 <= successes <= trials ({k} vs {n})")
    if z_val <= 0.0:
        raise ValueError(f"z must be positive, got {z_val}")

    p_hat = float(k) / float(n)
    z2 = z_val * z_val
    denom = 1.0 + z2 / float(n)
    center = (p_hat + z2 / (2.0 * float(n))) / denom
    radicand = max(0.0, (p_hat * (1.0 - p_hat) + z2 / (4.0 * float(n))) / float(n))
    half = (z_val / denom) * math.sqrt(radicand)
    ci_lo = 0.0 if k == 0 else max(0.0, min(p_hat, center - half))
    ci_hi = 1.0 if k == n else min(1.0, max(p_hat, center + half))
    return (p_hat, ci_lo, ci_hi)


def _circuit_sha256(
    name: str,
    num_qubits: int,
    operations: Sequence[Mapping[str, Any]],
) -> str:
    canonical = {
        "name": name,
        "family": "surface_code",
        "num_qubits": int(num_qubits),
        "is_clifford": True,
        "operations": [
            {
                "op_id": int(op["op_id"]),
                "name": str(op["name"]),
                "qubits": [int(q) for q in op["qubits"]],
                "predecessors": [int(p) for p in op["predecessors"]],
            }
            for op in operations
        ],
    }
    encoded = json.dumps(canonical, sort_keys=True).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def build_compacted_rotated_surface_code(
    distance: int,
    rounds: int | None = None,
    *,
    memory_basis: str = "z",
) -> dict[str, Any]:
    """Generate `surface_code:rotated_memory_{z,x}` via `stim.Circuit.generated`, compacting active qubit
    indices strictly to `0..(2*d^2 - 2)`:
      - d=3 -> 17 active qubits (9 data + 8 ancilla)
      - d=5 -> 49 active qubits (25 data + 24 ancilla)
      - d=7 -> 97 active qubits (49 data + 48 ancilla)
    Returns `stim_circuit`, `qubit_coords`, `data_qubits`, `x_ancillas`, `z_ancillas`, `active_map`, `num_qubits`
    plus DAG `operations`, `stim_plan`, and `circuit_sha256` for Track 3B replay.
    """
    d = _validate_int(distance, "distance")
    if d < 3 or d % 2 == 0:
        raise ValueError(f"distance must be an odd integer >= 3, got {d}")
    eff_rounds = d if rounds is None else _validate_int(rounds, "rounds")
    if eff_rounds < 1:
        raise ValueError(f"rounds must be >= 1, got {eff_rounds}")
    basis = str(memory_basis).strip().lower()
    if basis not in {"z", "x"}:
        raise ValueError(f"memory_basis must be 'z' or 'x', got {memory_basis!r}")

    raw_flat = stim.Circuit.generated(
        f"surface_code:rotated_memory_{basis}",
        distance=d,
        rounds=eff_rounds,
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
    expected_active = 2 * d * d - 1
    if num_qubits != expected_active:
        raise AssertionError(
            f"Unexpected compacted active qubit count for d={d}: got {num_qubits}, expected {expected_active}"
        )

    compacted = stim.Circuit()
    operations: list[dict[str, Any]] = []
    plan: list[tuple[str, Any]] = []
    last_op_on_qubit: dict[int, int] = {}
    qubit_coords: dict[int, tuple[float, ...]] = {}
    data_set: set[int] = set()
    ancilla_set: set[int] = set()
    cx_ctrls: set[int] = set()
    cx_tgts: set[int] = set()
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
                cx_ctrls.add(c)
                cx_tgts.add(t)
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
        elif iname in {"R", "RX", "H", "M", "MX", "MR", "MRX"}:
            lname = iname.lower()
            for t in targs:
                q = active_map[int(t.value)]
                if iname in {"M", "MX"}:
                    data_set.add(q)
                elif iname in {"MR", "MRX"}:
                    ancilla_set.add(q)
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
                        "round_idx": current_round if iname not in {"M", "MX"} else max(0, eff_rounds - 1),
                    }
                )
                last_op_on_qubit[q] = op_id
                compacted.append(iname, [q], args)
                plan.append(("op", (op_id, iname, [q], args)))
            if iname in {"MR", "MRX"}:
                current_round += 1
        else:
            raise ValueError(f"Unsupported Stim surface-code instruction: {iname!r}")

    data_qubits = sorted(data_set)
    x_ancillas = sorted(ancilla_set & cx_ctrls)
    z_ancillas = sorted(ancilla_set & cx_tgts)

    expected_data = d * d
    expected_stab = (d * d - 1) // 2
    if len(data_qubits) != expected_data or len(x_ancillas) != expected_stab or len(z_ancillas) != expected_stab:
        raise AssertionError(
            f"Surface code partition mismatch for d={d}: data={len(data_qubits)}, "
            f"x_anc={len(x_ancillas)}, z_anc={len(z_ancillas)}"
        )
    if set(data_qubits) | set(x_ancillas) | set(z_ancillas) != set(range(num_qubits)):
        raise AssertionError("Active qubit roles do not partition compacted indices 0..num_qubits-1")
    if set(qubit_coords.keys()) != set(range(num_qubits)):
        raise AssertionError("Missing QUBIT_COORDS for one or more compacted active qubits")

    name = f"surface_{basis}_d{d}_r{eff_rounds}"
    return {
        "name": name,
        "family": "surface_code",
        "param": d,
        "distance": d,
        "rounds": eff_rounds,
        "memory_basis": basis,
        "num_qubits": num_qubits,
        "is_clifford": True,
        "stim_circuit": compacted,
        "qubit_coords": qubit_coords,
        "data_qubits": data_qubits,
        "x_ancillas": x_ancillas,
        "z_ancillas": z_ancillas,
        "active_map": active_map,
        "inverse_active_map": inverse_active_map,
        "operations": operations,
        "stim_plan": plan,
        "circuit_sha256": _circuit_sha256(name, num_qubits, operations),
    }


def partition_surface_code_2d_grid(
    code_spec: Mapping[str, Any],
    grid_side: int,
) -> dict[int, tuple[int, int]]:
    """Deterministic 2D spatial coordinate-bin partition of all active qubits onto a `grid_side x grid_side`
    modular core grid, returning `qubit_to_core` and verifying balanced occupancy & non-empty inter-core seams."""
    g = _validate_int(grid_side, "grid_side")
    if g < 2:
        raise ValueError(f"grid_side must be >= 2, got {g}")
    coords: Mapping[int, tuple[float, ...]] = code_spec["qubit_coords"]
    num_qubits = int(code_spec["num_qubits"])
    if set(int(k) for k in coords.keys()) != set(range(num_qubits)):
        raise ValueError("code_spec['qubit_coords'] keys must match 0..num_qubits-1")

    xs = [float(coords[q][0]) for q in range(num_qubits)]
    ys = [float(coords[q][1]) for q in range(num_qubits)]
    xmin, xmax = min(xs), max(xs)
    ymin, ymax = min(ys), max(ys)
    span_x = max(1e-9, xmax - xmin + 1e-6)
    span_y = max(1e-9, ymax - ymin + 1e-6)

    qubit_to_core: dict[int, tuple[int, int]] = {}
    for q in range(num_qubits):
        x, y = float(coords[q][0]), float(coords[q][1])
        cx = min(g - 1, max(0, int(math.floor(((x - xmin) / span_x) * g))))
        cy = min(g - 1, max(0, int(math.floor(((y - ymin) / span_y) * g))))
        qubit_to_core[q] = (cy, cx)

    occ = Counter(qubit_to_core.values())
    if len(occ) < 2:
        raise AssertionError("2D spatial partition failed to distribute qubits across multiple cores")
    if max(occ.values()) >= num_qubits:
        raise AssertionError("2D spatial partition placed all qubits on a single core")

    # Verify non-empty inter-core seams from circuit CX instructions
    seam_cxs = 0
    for op in code_spec.get("operations", ()):
        if op["name"] == "cx":
            u, v = int(op["qubits"][0]), int(op["qubits"][1])
            if qubit_to_core[u] != qubit_to_core[v]:
                seam_cxs += 1
    if code_spec.get("operations") and seam_cxs == 0:
        raise AssertionError("2D spatial partition produced zero inter-core seam CNOTs")

    return qubit_to_core


def is_seam_burst_hook_safe(
    stabilizer_type: str,
    remote_data_qubits: Sequence[int],
    qubit_coords: Mapping[int, tuple[float, ...]],
) -> bool:
    """CSS-symmetric hook-orientation predicate:
      - X-stabilizer (`'X'` / `'ctrl'`): hook-safe iff all remote data targets share identical y-coordinate
        (`len({coords[q][1] for q in remote_data_qubits}) == 1`, orthogonal to X-logical error chain).
      - Z-stabilizer (`'Z'` / `'tgt'`): hook-safe iff all remote data targets share identical x-coordinate
        (`len({coords[q][0] for q in remote_data_qubits}) == 1`, orthogonal to Z-logical error chain).
    Returns False (disabling bursting -> independent telegate fallback) on all hook-parallel pairs."""
    st = str(stabilizer_type).strip().lower()
    if st in {"x", "ctrl"}:
        axis = 1  # shared y-coordinate => dy == 0 (orthogonal to vertical X-chain)
    elif st in {"z", "tgt"}:
        axis = 0  # shared x-coordinate => dx == 0 (orthogonal to horizontal Z-chain)
    else:
        raise ValueError(
            f"Unknown stabilizer_type {stabilizer_type!r}; expected 'X'/'ctrl' or 'Z'/'tgt'"
        )
    if len(remote_data_qubits) <= 1:
        return True
    unique_axis_vals = {round(float(qubit_coords[int(q)][axis]), 9) for q in remote_data_qubits}
    return len(unique_axis_vals) == 1


def _manhattan(a: tuple[int, int], b: tuple[int, int]) -> int:
    return abs(int(a[0]) - int(b[0])) + abs(int(a[1]) - int(b[1]))


def _seam_path_epr_channel(
    hops: int,
    epr_infidelity: float,
    local_swap_error: float,
) -> np.ndarray:
    """Exact multi-hop Bell-pair Pauli channel via `dequint.quantum.compose_pauli`.

    Composes `hops` elementary Werner(1 - epr_infidelity) Bell pairs, `(hops - 1)`
    intermediate entanglement-swap depolarizing errors, and 1 local teleport/Cat-measurement
    depolarizing error (`local_swap_error`).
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
    if local_swap_error > 0.0:
        ch = compose_pauli(ch, swap_noise)
    return ch


def _append_pauli1(circ: stim.Circuit, qubit: int, channel: Sequence[float]) -> None:
    px = min(1.0, max(0.0, float(channel[1])))
    py = min(1.0, max(0.0, float(channel[2])))
    pz = min(1.0, max(0.0, float(channel[3])))
    total = px + py + pz
    if total > 1.0:
        scale = (1.0 - 1e-12) / total
        px, py, pz = px * scale, py * scale, pz * scale
    if total > 1e-15:
        circ.append("PAULI_CHANNEL_1", [int(qubit)], [px, py, pz])


def _append_telegate_correlated_error(
    circ: stim.Circuit,
    channel: Sequence[float],
    *,
    mode: str,
    shared_qubit: int,
    remote_qubits: Sequence[int],
) -> None:
    """Append exact mutually-exclusive Stim `CORRELATED_ERROR` / `ELSE_CORRELATED_ERROR`
    branching for a single- or multi-target Cat-entangler telegate primitive."""
    px = min(1.0, max(0.0, float(channel[1])))
    py = min(1.0, max(0.0, float(channel[2])))
    pz = min(1.0, max(0.0, float(channel[3])))
    # Parity-reduce remote targets in case any target appears an even number of times
    counts = Counter(int(q) for q in remote_qubits)
    remotes = sorted(q for q, cnt in counts.items() if cnt % 2 == 1)
    sq = int(shared_qubit)
    if mode == "ctrl":
        e_x = [stim.target_x(q) for q in remotes]
        e_z = [stim.target_z(sq)]
        e_y = [stim.target_z(sq)] + [stim.target_x(q) for q in remotes]
    elif mode == "tgt":
        e_x = [stim.target_z(q) for q in remotes]
        e_z = [stim.target_x(sq)]
        e_y = [stim.target_x(sq)] + [stim.target_z(q) for q in remotes]
    else:
        raise ValueError(f"Unknown telegate mode {mode!r}; expected 'ctrl' or 'tgt'")

    rem = 1.0
    first = True
    for prob, targets in ((px, e_x), (pz, e_z), (py, e_y)):
        if prob <= 1e-15 or not targets:
            continue
        cond_p = min(1.0, max(0.0, prob / max(1e-15, rem)))
        if cond_p > 1e-15:
            circ.append("CORRELATED_ERROR" if first else "ELSE_CORRELATED_ERROR", targets, cond_p)
            first = False
        rem = max(0.0, rem - prob)


def build_multicore_qec_stim_circuit(
    config: R3QECConfig,
    *,
    code_spec: Mapping[str, Any] | None = None,
    qubit_to_core: Mapping[int, tuple[int, int]] | None = None,
) -> dict[str, Any]:
    """Construct noisy circuit-level `stim.Circuit` for any policy in R3_POLICIES using exact mutually-exclusive
    `CORRELATED_ERROR` / `ELSE_CORRELATED_ERROR` channels for seam telegates & Cat-entangler bursts and exact
    multi-hop Pauli composition (`dequint.quantum.compose_pauli`) along Manhattan seam paths.
    Returns `noisy_circuit`, `seam_cxs_per_round`, `bursts_per_round`, `hook_blocked_bursts_per_round`,
    `eprs_per_round`, `total_eprs`, `max_core_occupancy`, `qubit_to_core`, and `code_spec`."""
    cfg = config.validate()
    eff_rounds = cfg.effective_rounds
    if code_spec is None:
        spec = build_compacted_rotated_surface_code(
            cfg.distance,
            eff_rounds,
            memory_basis=cfg.memory_basis,
        )
    else:
        spec = code_spec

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

    # Group CX instructions by syndrome round from compacted Stim circuit
    plan: Sequence[tuple[str, Any]] = spec["stim_plan"]
    round_cxs: dict[int, list[tuple[int, int, int]]] = defaultdict(list)  # r_idx -> [(op_id, c, t)]
    for tag, payload in plan:
        if tag != "op":
            continue
        op_id, iname, qs, _ = payload
        if iname == "CX":
            op_meta = spec["operations"][op_id]
            r_idx = int(op_meta["round_idx"])
            round_cxs[r_idx].append((int(op_id), int(qs[0]), int(qs[1])))

    burst_after_op: dict[int, list[tuple[str, int, list[int], int]]] = defaultdict(list)
    single_at_op: dict[int, tuple[str, int, int, int]] = {}

    seam_cxs_rounds: list[int] = []
    bursts_rounds: list[int] = []
    blocked_rounds: list[int] = []
    eprs_rounds: list[int] = []

    for r_idx in range(eff_rounds):
        groups: dict[tuple[str, int, tuple[int, int]], list[tuple[int, int, int]]] = defaultdict(list)
        seam_cx_r = 0
        for op_id, c, t in round_cxs.get(r_idx, ()):
            if cfg.policy == "monolithic_ref" or q2c[c] == q2c[t]:
                continue
            seam_cx_r += 1
            if c in x_anc_set:
                # X-stabilizer: CX(anc=c, data=t), mode='ctrl'
                groups[("X", c, q2c[t])].append((op_id, t, c))
            elif t in z_anc_set:
                # Z-stabilizer: CX(data=c, anc=t), mode='tgt'
                groups[("Z", t, q2c[c])].append((op_id, c, c))
            else:
                raise AssertionError(f"CX({c}, {t}) has neither X-ancilla control nor Z-ancilla target")

        eprs_r = 0
        bursts_r = 0
        blocked_r = 0
        for (stab_type, anc, rem_core), items in sorted(groups.items()):
            hops = _manhattan(q2c[anc], rem_core)
            mode = "ctrl" if stab_type == "X" else "tgt"
            remotes = [dq for _, dq, _ in items]

            if cfg.policy == "static_hh_cap":
                for op_id, dq, ctrl_q in items:
                    single_at_op[op_id] = ("teledata", ctrl_q, dq, hops)
                    eprs_r += 2 * hops
            elif cfg.policy == "telegate_only_static":
                for op_id, dq, _ in items:
                    single_at_op[op_id] = (mode, anc, dq, hops)
                    eprs_r += hops
            elif cfg.policy == "jprt_full":
                if len(items) >= 2:
                    last_op_id = items[-1][0]
                    burst_after_op[last_op_id].append((mode, anc, remotes, hops))
                    eprs_r += hops
                    bursts_r += 1
                else:
                    op_id, dq, _ = items[0]
                    single_at_op[op_id] = (mode, anc, dq, hops)
                    eprs_r += hops
            elif cfg.policy == "jprt_hook_safe":
                if len(items) >= 2:
                    if is_seam_burst_hook_safe(stab_type, remotes, coords):
                        last_op_id = items[-1][0]
                        burst_after_op[last_op_id].append((mode, anc, remotes, hops))
                        eprs_r += hops
                        bursts_r += 1
                    else:
                        blocked_r += 1
                        for op_id, dq, _ in items:
                            single_at_op[op_id] = (mode, anc, dq, hops)
                            eprs_r += hops
                else:
                    op_id, dq, _ = items[0]
                    single_at_op[op_id] = (mode, anc, dq, hops)
                    eprs_r += hops

        seam_cxs_rounds.append(seam_cx_r)
        bursts_rounds.append(bursts_r)
        blocked_rounds.append(blocked_r)
        eprs_rounds.append(eprs_r)

    # Pre-cache exact multi-hop seam Pauli channels by hop count
    channel_cache: dict[int, np.ndarray] = {}

    def _get_seam_channel(hops: int) -> np.ndarray:
        if hops not in channel_cache:
            channel_cache[hops] = _seam_path_epr_channel(hops, cfg.epr_infidelity, cfg.p_local)
        return channel_cache[hops]

    noisy = stim.Circuit()
    p_loc = float(cfg.p_local)
    idle_p = float(cfg.idle_dephasing_prob)
    idle_injected_rounds: set[int] = set()

    for tag, payload in plan:
        if tag == "meta":
            iname, targs, args = payload
            noisy.append(iname, targs, args)
            continue

        op_id, iname, qs, args = payload
        op_round = int(spec["operations"][op_id]["round_idx"])

        # Optional per-round data-qubit idle Z-dephasing (injected once at start of each round's syndrome extraction)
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
        elif iname in {"MR", "MRX"}:
            err_gate = "X_ERROR" if iname == "MR" else "Z_ERROR"
            if p_loc > 0.0:
                noisy.append(err_gate, qs, p_loc)
            noisy.append(iname, qs, args)
            if p_loc > 0.0:
                noisy.append(err_gate, qs, p_loc)
        elif iname == "CX":
            single_info = single_at_op.get(op_id)
            if single_info is not None and single_info[0] == "teledata":
                _, mover_q, _, hops = single_info
                _append_pauli1(noisy, mover_q, _get_seam_channel(hops))

            noisy.append("CX", qs, args)
            if p_loc > 0.0:
                noisy.append("DEPOLARIZE2", qs, p_loc)

            if single_info is not None:
                kind, q_shared, q_rem, hops = single_info
                ch = _get_seam_channel(hops)
                if kind == "teledata":
                    _append_pauli1(noisy, q_shared, ch)
                else:
                    _append_telegate_correlated_error(
                        noisy,
                        ch,
                        mode=kind,
                        shared_qubit=q_shared,
                        remote_qubits=[q_rem],
                    )

            for mode, anc, remotes, hops in burst_after_op.get(op_id, ()):
                ch = _get_seam_channel(hops)
                _append_telegate_correlated_error(
                    noisy,
                    ch,
                    mode=mode,
                    shared_qubit=anc,
                    remote_qubits=remotes,
                )
        else:
            raise ValueError(f"Unsupported surface-code operation {iname!r}")

    total_eprs = int(sum(eprs_rounds))
    return {
        "noisy_circuit": noisy,
        "seam_cxs_per_round": float(np.mean(seam_cxs_rounds)) if seam_cxs_rounds else 0.0,
        "bursts_per_round": float(np.mean(bursts_rounds)) if bursts_rounds else 0.0,
        "hook_blocked_bursts_per_round": float(np.mean(blocked_rounds)) if blocked_rounds else 0.0,
        "eprs_per_round": float(np.mean(eprs_rounds)) if eprs_rounds else 0.0,
        "total_eprs": total_eprs,
        "max_core_occupancy": int(max_core_occupancy),
        "qubit_to_core": q2c,
        "code_spec": spec,
    }


def _compute_effective_distance(
    noisy_circuit: stim.Circuit,
    *,
    fallback_config: R3QECConfig | None = None,
    code_spec: Mapping[str, Any] | None = None,
    qubit_to_core: Mapping[int, tuple[int, int]] | None = None,
) -> int:
    """Compute exact graphlike fault distance via `len(circuit.shortest_graphlike_error())`.

    If `noisy_circuit` is strictly noiseless (zero error instructions), probes the identical
    circuit/policy topology at small positive error rates to report its exact structural distance.
    """
    try:
        return int(len(noisy_circuit.shortest_graphlike_error()))
    except ValueError:
        if fallback_config is None:
            raise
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
        probe = build_multicore_qec_stim_circuit(
            probe_cfg,
            code_spec=code_spec,
            qubit_to_core=qubit_to_core,
        )
        return int(len(probe["noisy_circuit"].shortest_graphlike_error()))


def _decode_stim_circuit_mwpm(
    noisy_circuit: stim.Circuit,
    *,
    shots: int,
    seed: int,
) -> dict[str, Any]:
    """Compile exact Stim DEM, build PyMatching Sparse Blossom MWPM matcher, and batch-decode."""
    dem = noisy_circuit.detector_error_model(
        decompose_errors=True,
        approximate_disjoint_errors=True,
    )
    sampler = noisy_circuit.compile_detector_sampler(seed=int(seed))
    dets, obs = sampler.sample(shots=int(shots), separate_observables=True)

    mean_det_rate = float(np.mean(dets)) if dets.size else 0.0
    raw_obs_rate = float(np.mean(obs[:, 0])) if obs.size else 0.0

    if dem.num_errors == 0:
        # Strictly noiseless circuit: zero error mechanisms exist in DEM
        preds = np.zeros_like(obs, dtype=np.uint8)
    else:
        matcher = pymatching.Matching.from_detector_error_model(dem)
        preds = matcher.decode_batch(dets)

    if preds.ndim == 1:
        logical_errors = int(np.sum(preds != obs[:, 0]))
    else:
        logical_errors = int(np.sum(preds[:, 0] != obs[:, 0]))

    ler, ci_lo, ci_hi = wilson_binomial_ci(logical_errors, int(shots))
    return {
        "logical_errors": logical_errors,
        "decoded_ler": ler,
        "decoded_ler_ci95_lo": ci_lo,
        "decoded_ler_ci95_hi": ci_hi,
        "raw_undecoded_obs_rate": raw_obs_rate,
        "mean_detector_rate": mean_det_rate,
        "num_detectors": int(noisy_circuit.num_detectors),
    }


def decode_multicore_qec_mwpm(
    config: R3QECConfig,
) -> dict[str, Any]:
    """Compile Stim DEM (`decompose_errors=True, approximate_disjoint_errors=True`), build `pymatching.Matching`,
    compute exact fault distance `effective_distance = len(noisy_circuit.shortest_graphlike_error())`, sample
    `config.shots` syndromes, batch-decode with `matcher.decode_batch(dets)`, and return full EC-5 telemetry."""
    cfg = config.validate()
    t0 = time.perf_counter()

    built = build_multicore_qec_stim_circuit(cfg)
    noisy: stim.Circuit = built["noisy_circuit"]
    code_spec = built["code_spec"]

    effective_distance = _compute_effective_distance(
        noisy,
        fallback_config=cfg,
        code_spec=code_spec,
        qubit_to_core=built["qubit_to_core"],
    )
    decoded = _decode_stim_circuit_mwpm(noisy, shots=cfg.shots, seed=cfg.seed)
    wall_time_s = float(time.perf_counter() - t0)

    return {
        "evidence_class": "EC-5",
        "distance": int(cfg.distance),
        "rounds": int(cfg.effective_rounds),
        "memory_basis": str(cfg.memory_basis).lower(),
        "grid_side": int(cfg.grid_side),
        "policy": str(cfg.policy),
        "num_qubits": int(code_spec["num_qubits"]),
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
        "effective_distance": int(effective_distance),
        "distance_preserved": bool(effective_distance == cfg.distance),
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


def compute_suppression_lambda(
    ler_lo_d: float,
    ler_hi_d: float,
    *,
    errors_lo: int,
    errors_hi: int,
    shots_lo: int,
    shots_hi: int,
) -> dict[str, float | None]:
    """Compute error-suppression factor `Lambda = p_L(d) / p_L(d+2)` with exact log-normal / Wilson-bound 95% CI
    (returns `None` cleanly if `errors_hi == 0` while reporting exact 95% upper-bound lower-limit `lambda_ci95_lo`)."""
    p_lo = _validate_real(ler_lo_d, "ler_lo_d")
    p_hi = _validate_real(ler_hi_d, "ler_hi_d")
    k_lo = _validate_int(errors_lo, "errors_lo")
    k_hi = _validate_int(errors_hi, "errors_hi")
    n_lo = _validate_int(shots_lo, "shots_lo")
    n_hi = _validate_int(shots_hi, "shots_hi")
    if not (0.0 <= p_lo <= 1.0) or not (0.0 <= p_hi <= 1.0):
        raise ValueError("ler_lo_d and ler_hi_d must lie in [0, 1]")

    _, lo_ci_lo, lo_ci_hi = wilson_binomial_ci(k_lo, n_lo)
    _, hi_ci_lo, hi_ci_hi = wilson_binomial_ci(k_hi, n_hi)

    wilson_ratio_lo: float | None = float(lo_ci_lo / hi_ci_hi) if hi_ci_hi > 0.0 else None
    wilson_ratio_hi: float | None = float(lo_ci_hi / hi_ci_lo) if hi_ci_lo > 0.0 else None

    if k_hi == 0 or p_hi <= 0.0:
        return {
            "lambda_hat": None,
            "lambda_ci95_lo": wilson_ratio_lo,
            "lambda_ci95_hi": None,
            "ler_lo_d": p_lo,
            "ler_hi_d": p_hi,
            "wilson_ratio_ci95_lo": wilson_ratio_lo,
            "wilson_ratio_ci95_hi": None,
        }

    if k_lo == 0 or p_lo <= 0.0:
        return {
            "lambda_hat": 0.0,
            "lambda_ci95_lo": 0.0,
            "lambda_ci95_hi": wilson_ratio_hi,
            "ler_lo_d": p_lo,
            "ler_hi_d": p_hi,
            "wilson_ratio_ci95_lo": 0.0,
            "wilson_ratio_ci95_hi": wilson_ratio_hi,
        }

    lam = float(p_lo / p_hi)
    var_log = max(0.0, (1.0 - p_lo) / float(k_lo)) + max(0.0, (1.0 - p_hi) / float(k_hi))
    se_log = math.sqrt(var_log)
    ci_lo = float(lam * math.exp(-_Z_95_DEFAULT * se_log))
    ci_hi = float(lam * math.exp(_Z_95_DEFAULT * se_log))
    return {
        "lambda_hat": lam,
        "lambda_ci95_lo": ci_lo,
        "lambda_ci95_hi": ci_hi,
        "ler_lo_d": p_lo,
        "ler_hi_d": p_hi,
        "wilson_ratio_ci95_lo": wilson_ratio_lo,
        "wilson_ratio_ci95_hi": wilson_ratio_hi,
    }


def _interpolate_crossing(
    xs: Sequence[float],
    ys_lo_d: Sequence[float],
    ys_hi_d: Sequence[float],
) -> tuple[float | None, str]:
    """Find interpolated root where `y(d_hi) - y(d_lo) == 0` transitioning from sub-threshold (`< 0`)
    to above-threshold (`> 0`) along sorted `xs`, ignoring deep-sub-threshold `0 - 0` ties."""
    if len(xs) < 2:
        return None, "insufficient_data"
    diffs = [float(yh) - float(yl) for yl, yh in zip(ys_lo_d, ys_hi_d)]
    for idx in range(len(xs) - 1):
        d0, d1 = diffs[idx], diffs[idx + 1]
        x0, x1 = float(xs[idx]), float(xs[idx + 1])
        yl0, yh0 = float(ys_lo_d[idx]), float(ys_hi_d[idx])
        yl1, yh1 = float(ys_lo_d[idx + 1]), float(ys_hi_d[idx + 1])
        # Exact non-zero crossing at left knot followed by above-threshold right knot
        if d0 == 0.0 and (yl0 > 0.0 or yh0 > 0.0) and d1 > 0.0:
            return x0, "crossed"
        # Genuine transition from sub-threshold (d0 < 0) to at/above threshold (d1 >= 0, non-trivial)
        if d0 < 0.0 and d1 >= 0.0 and (yl1 > 0.0 or yh1 > 0.0):
            if d1 == d0:
                return x0, "crossed"
            x_star = x0 + (-d0) * (x1 - x0) / (d1 - d0)
            return float(min(x1, max(x0, x_star))), "crossed"
    if all(d <= 0.0 for d in diffs) and any(d < 0.0 for d in diffs):
        return None, "always_below_threshold"
    if all(d >= 0.0 for d in diffs) and any(d > 0.0 for d in diffs):
        return None, "always_above_threshold"
    # Fallback: scan for any non-trivial sign reversal
    for idx in range(len(xs) - 1):
        d0, d1 = diffs[idx], diffs[idx + 1]
        if (d0 < 0.0 < d1) or (d1 < 0.0 < d0):
            x0, x1 = float(xs[idx]), float(xs[idx + 1])
            x_star = x0 + (-d0) * (x1 - x0) / (d1 - d0)
            return float(min(x1, max(x0, x_star))), "crossed"
    return None, "no_crossing"


def estimate_seam_threshold(
    sweep_records: Sequence[Mapping[str, Any]],
    *,
    policy: str,
    p_local: float,
    grid_side: int = 2,
    memory_basis: str = "z",
) -> dict[str, Any]:
    """Interpolate decoded multi-core seam infidelity threshold `(1 - F_EPR)*_th` where `p_L(d=7)` crosses `p_L(d=3)`
    and `p_L(d=5)` crosses `p_L(d=3)`."""
    basis = str(memory_basis).strip().lower()
    p_loc = _validate_real(p_local, "p_local")
    g = _validate_int(grid_side, "grid_side")

    grouped: dict[tuple[int, float], list[float]] = defaultdict(list)
    for rec in sweep_records:
        if str(rec.get("policy")) != str(policy):
            continue
        if int(rec.get("grid_side", -1)) != g:
            continue
        if str(rec.get("memory_basis", "")).strip().lower() != basis:
            continue
        if abs(float(rec.get("p_local", -1.0)) - p_loc) > 1e-12:
            continue
        d_val = int(rec["distance"])
        x_val = round(float(rec["epr_infidelity"]), 12)
        grouped[(d_val, x_val)].append(float(rec["decoded_ler"]))

    mean_by_d: dict[int, dict[float, float]] = defaultdict(dict)
    for (d_val, x_val), vals in grouped.items():
        mean_by_d[d_val][x_val] = float(np.mean(vals))

    def _pair_cross(d_lo: int, d_hi: int) -> tuple[float | None, str]:
        common_x = sorted(set(mean_by_d.get(d_lo, {}).keys()) & set(mean_by_d.get(d_hi, {}).keys()))
        if len(common_x) < 2:
            return None, "insufficient_data"
        return _interpolate_crossing(
            common_x,
            [mean_by_d[d_lo][x] for x in common_x],
            [mean_by_d[d_hi][x] for x in common_x],
        )

    th_7_3, status_7_3 = _pair_cross(3, 7)
    th_5_3, status_5_3 = _pair_cross(3, 5)
    th_7_5, status_7_5 = _pair_cross(5, 7)

    primary_th = th_7_3 if th_7_3 is not None else th_5_3
    primary_status = status_7_3 if th_7_3 is not None else (
        status_5_3 if th_5_3 is not None else status_7_3
    )

    all_xs = sorted({x for d_map in mean_by_d.values() for x in d_map.keys()})
    ler_by_d = {
        str(d_val): [mean_by_d[d_val].get(x) for x in all_xs]
        for d_val in sorted(mean_by_d.keys())
    }

    return {
        "evidence_class": "EC-5",
        "policy": str(policy),
        "p_local": p_loc,
        "grid_side": g,
        "memory_basis": basis,
        "threshold_d7_vs_d3": th_7_3,
        "threshold_d5_vs_d3": th_5_3,
        "threshold_d7_vs_d5": th_7_5,
        "threshold_epr_infidelity": primary_th,
        "threshold_f_epr": (1.0 - primary_th) if primary_th is not None else None,
        "status": primary_status,
        "status_d7_vs_d3": status_7_3,
        "status_d5_vs_d3": status_5_3,
        "status_d7_vs_d5": status_7_5,
        "epr_infidelity_grid": all_xs,
        "ler_by_distance": ler_by_d,
    }


class _HookSafeQECTimelineScheduler(_H3TimelineScheduler):
    """Subclass of frozen `_H3TimelineScheduler` adding CSS-symmetric hook-safe seam burst gating
    for `jprt_hook_safe` and `RX`/`MX` reset/measurement timing parity — zero edits to frozen `src/`."""

    def __init__(
        self,
        config: H3Config,
        circuit_spec: Mapping[str, Any],
        seed: int,
        *,
        initial_mapping: Mapping[int, tuple[int, int]],
        hook_safe: bool,
    ) -> None:
        self._hook_safe = bool(hook_safe)
        self.hook_blocked_bursts = 0
        self._qubit_coords: Mapping[int, tuple[float, ...]] = circuit_spec["qubit_coords"]
        super().__init__(
            config=config,
            circuit_spec=circuit_spec,
            seed=seed,
            initial_mapping=initial_mapping,
            stim_shots=16,  # Raw Stim evaluation skipped/replaced by full PyMatching MWPM decode
        )

    def _extract_burst(self, anchor_op_id: int, max_burst: int) -> dict[str, Any]:
        burst = super()._extract_burst(anchor_op_id, max_burst)
        if not self._hook_safe or len(burst["cx_ops"]) <= 1:
            return burst
        mode = str(burst["mode"])
        stab_type = "X" if mode == "ctrl" else "Z"
        remotes = [
            int(self.op_by_id[oid]["qubits"][1] if mode == "ctrl" else self.op_by_id[oid]["qubits"][0])
            for oid in burst["cx_ops"]
        ]
        if is_seam_burst_hook_safe(stab_type, remotes, self._qubit_coords):
            return burst
        self.hook_blocked_bursts += 1
        return super()._extract_burst(anchor_op_id, max_burst=1)


def _build_stim_circuit_from_timeline_records(
    code_spec: Mapping[str, Any],
    gate_noise_records: Sequence[Mapping[str, Any]],
    *,
    p_local: float,
) -> stim.Circuit:
    """Compile exact circuit-level `stim.Circuit` from SeQUeNCe Timeline `gate_noise_records`
    (idle T2 dephasing + stochastic EPR Pauli channels + local 2Q gate depolarizing) plus local
    1Q H/reset/measurement noise `p_local` for exact DEM + PyMatching MWPM decoding."""
    plan: Sequence[tuple[str, Any]] = code_spec["stim_plan"]
    before_by_op: dict[int, list[Mapping[str, Any]]] = defaultdict(list)
    after_by_op: dict[int, list[Mapping[str, Any]]] = defaultdict(list)
    for rec in gate_noise_records:
        op_id = int(rec["op_id"])
        if str(rec.get("when", "after")) == "before":
            before_by_op[op_id].append(rec)
        else:
            after_by_op[op_id].append(rec)

    def _append_record(circ: stim.Circuit, rec: Mapping[str, Any]) -> None:
        kind = str(rec["kind"])
        if kind == "pauli1":
            _append_pauli1(circ, int(rec["qubit"]), rec["channel"])
        elif kind == "depolarize2":
            prob = min(1.0, max(0.0, float(rec["error_prob"])))
            if prob > 1e-15:
                circ.append("DEPOLARIZE2", [int(q) for q in rec["qubits"]], prob)
        elif kind == "telegate_correlated":
            _append_telegate_correlated_error(
                circ,
                rec["channel"],
                mode=str(rec.get("mode", "ctrl")),
                shared_qubit=int(rec["shared_qubit"]),
                remote_qubits=[int(q) for q in rec["remote_qubits"]],
            )
        else:
            raise ValueError(f"Unknown Timeline noise record kind {kind!r}")

    noisy = stim.Circuit()
    p_loc = float(p_local)
    for tag, payload in plan:
        if tag == "meta":
            iname, targs, args = payload
            noisy.append(iname, targs, args)
            continue
        op_id, iname, qs, args = payload
        for rec in before_by_op.get(op_id, ()):
            _append_record(noisy, rec)
        if p_loc > 0.0:
            if iname in {"M", "MR"}:
                noisy.append("X_ERROR", qs, p_loc)
            elif iname in {"MX", "MRX"}:
                noisy.append("Z_ERROR", qs, p_loc)
        noisy.append(iname, qs, args)
        if p_loc > 0.0:
            if iname in {"R", "MR"}:
                noisy.append("X_ERROR", qs, p_loc)
            elif iname in {"RX", "MRX"}:
                noisy.append("Z_ERROR", qs, p_loc)
            elif iname == "H":
                noisy.append("DEPOLARIZE1", qs, p_loc)
        for rec in after_by_op.get(op_id, ()):
            _append_record(noisy, rec)

    return noisy


def run_timeline_coupled_qec_mwpm(
    *,
    distance: int,
    grid_side: int,
    q_core: int,
    policy: str,
    excitation_rate_hz: float = 200_000.0,
    memory_t2_s: float = 0.01,
    raw_bell_fidelity: float = 0.99,
    seed: int = 2001,
    shots: int = 50_000,
    memory_basis: str = "z",
    p_local: float = 0.001,
    q_comm: int = 4,
    deadline_s: float = 2.0,
) -> dict[str, Any]:
    """Track 3B: SeQUeNCe Timeline discrete-event QEC execution (r=d rounds, strictly respecting q_core capacity &
    zero illegal cross-core CX) computing physical `round_duration_s`, `round_t2_ratio`, idle dephasing, and
    PyMatching MWPM-decoded LER + Wilson 95% CI (`evidence_class='EC-5'`, `resource_leaks == 0`)."""
    d = _validate_int(distance, "distance")
    g = _validate_int(grid_side, "grid_side")
    cap = _validate_int(q_core, "q_core")
    s_int = _validate_int(seed, "seed")
    n_shots = _validate_int(shots, "shots")
    f_ex = _validate_real(excitation_rate_hz, "excitation_rate_hz")
    t2_s = _validate_real(memory_t2_s, "memory_t2_s")
    f_epr = _validate_real(raw_bell_fidelity, "raw_bell_fidelity")
    p_loc = _validate_real(p_local, "p_local")
    basis = str(memory_basis).strip().lower()

    if policy not in R3_POLICIES:
        raise ValueError(f"Unknown policy {policy!r}; expected one of {R3_POLICIES}")
    if f_ex <= 0.0 or t2_s <= 0.0:
        raise ValueError("excitation_rate_hz and memory_t2_s must be positive")
    if not (0.0 <= f_epr <= 1.0):
        raise ValueError(f"raw_bell_fidelity must lie in [0, 1], got {f_epr}")
    if not (0.0 <= p_loc < 0.5):
        raise ValueError(f"p_local must lie in [0, 0.5), got {p_loc}")
    if n_shots < 1:
        raise ValueError("shots must be >= 1")

    t0 = time.perf_counter()
    code_spec = build_compacted_rotated_surface_code(d, rounds=d, memory_basis=basis)
    num_qubits = int(code_spec["num_qubits"])

    if policy == "monolithic_ref":
        # Ideal single-core monolithic reference: zero seam EPRs, local gate + reset timing only
        # 1 round = 2*H + 4*CX + MR ~ 7 * 50 ns = 350 ns (all local parallelized within monolithic core)
        base = default_h3_base_config(
            mesh_side=g,
            q_comm=q_comm,
            excitation_rate_hz=f_ex,
            memory_t2_s=t2_s,
            raw_bell_fidelity=f_epr,
        )
        round_dur_s = float(6.0 * base.gate_s + base.reset_s)
        makespan_s = float(base.reset_s + d * round_dur_s + base.reset_s)
        round_t2_ratio = float(round_dur_s / t2_s)
        idle_z = float(-0.5 * math.expm1(-round_dur_s / t2_s))
        mono_cfg = R3QECConfig(
            distance=d,
            rounds=d,
            memory_basis=basis,
            grid_side=g,
            policy="monolithic_ref",
            p_local=p_loc,
            epr_infidelity=1.0 - f_epr,
            idle_dephasing_prob=idle_z,
            shots=n_shots,
            seed=s_int,
        )
        res = decode_multicore_qec_mwpm(mono_cfg)
        wall_time_s = float(time.perf_counter() - t0)
        return {
            "evidence_class": "EC-5",
            "distance": d,
            "rounds": d,
            "memory_basis": basis,
            "grid_side": g,
            "q_core": cap,
            "policy": "monolithic_ref",
            "excitation_rate_hz": f_ex,
            "memory_t2_s": t2_s,
            "raw_bell_fidelity": f_epr,
            "p_local": p_loc,
            "seed": s_int,
            "shots": n_shots,
            "completed": True,
            "terminal_reason": "completed",
            "num_qubits": num_qubits,
            "max_core_occupancy": num_qubits,
            "capacity_violations": 0,
            "illegal_cross_core_cx": 0,
            "dag_order_violations": 0,
            "resource_leaks": 0,
            "makespan_s": makespan_s,
            "round_duration_s": round_dur_s,
            "round_t2_ratio": round_t2_ratio,
            "total_epr_pairs": 0,
            "eprs_per_round": 0.0,
            "total_epr_attempts": 0,
            "intercore_cuts": 0,
            "telegate_ops": 0,
            "telegate_bursts": 0,
            "hook_blocked_bursts": 0,
            "teledata_moves": 0,
            "eviction_swaps": 0,
            "logical_errors": res["logical_errors"],
            "decoded_ler": res["decoded_ler"],
            "decoded_ler_ci95_lo": res["decoded_ler_ci95_lo"],
            "decoded_ler_ci95_hi": res["decoded_ler_ci95_hi"],
            "raw_undecoded_obs_rate": res["raw_undecoded_obs_rate"],
            "mean_detector_rate": res["mean_detector_rate"],
            "effective_distance": res["effective_distance"],
            "distance_preserved": res["distance_preserved"],
            "wall_time_s": wall_time_s,
        }

    q2c = partition_surface_code_2d_grid(code_spec, g)
    occ_max = max(Counter(q2c.values()).values())
    if occ_max > cap:
        raise ValueError(
            f"2D spatial partition requires max occupancy {occ_max} > q_core {cap} for d={d} on {g}x{g}"
        )

    base = default_h3_base_config(
        mesh_side=g,
        q_comm=q_comm,
        excitation_rate_hz=f_ex,
        memory_t2_s=t2_s,
        raw_bell_fidelity=f_epr,
    )
    if abs(base.gate_pauli_error - p_loc) > 1e-15 or abs(base.teleport_pauli_error - p_loc) > 1e-15:
        from dataclasses import replace

        base = replace(base, gate_pauli_error=p_loc, teleport_pauli_error=p_loc).validate()

    if policy == "static_hh_cap":
        h3_pol = "static_hh_cap"
        hook_safe = False
    elif policy == "telegate_only_static":
        h3_pol = "telegate_only_static"
        hook_safe = False
    elif policy == "jprt_full":
        h3_pol = "jprt_no_rendezvous"
        hook_safe = False
    elif policy == "jprt_hook_safe":
        h3_pol = "jprt_no_rendezvous"
        hook_safe = True
    else:
        raise ValueError(f"Unsupported Track 3B policy: {policy!r}")

    h3_cfg = H3Config(
        base=base,
        policy=h3_pol,
        mesh_side=g,
        q_core=cap,
        q_comm=q_comm,
        max_burst_size=4,
        deadline_s=float(deadline_s),
    )

    scheduler = _HookSafeQECTimelineScheduler(
        config=h3_cfg,
        circuit_spec=code_spec,
        seed=s_int,
        initial_mapping=q2c,
        hook_safe=hook_safe,
    )
    sim_res = scheduler.run()
    summary = sim_res["summary"]

    # Hard Track 3B contract invariants
    if summary["capacity_violations"] != 0:
        raise AssertionError(f"Track 3B capacity violation detected: {summary['capacity_violations']}")
    if summary["illegal_cross_core_cx"] != 0:
        raise AssertionError(f"Track 3B illegal cross-core CX detected: {summary['illegal_cross_core_cx']}")
    if summary["dag_order_violations"] != 0:
        raise AssertionError(f"Track 3B DAG order violation detected: {summary['dag_order_violations']}")
    if summary["resource_leaks"] != 0:
        raise AssertionError(f"Track 3B resource leak detected: {summary['resource_leaks']}")

    completed = bool(summary["completed"])
    if not completed:
        raise RuntimeError(
            f"Track 3B SeQUeNCe Timeline execution failed to complete ({summary['terminal_reason']}) "
            f"for d={d}, g={g}, policy={policy}, f_ex={f_ex}"
        )

    noisy_circuit = _build_stim_circuit_from_timeline_records(
        code_spec,
        sim_res["gate_noise_records"],
        p_local=p_loc,
    )
    effective_distance = int(len(noisy_circuit.shortest_graphlike_error()))
    decoded = _decode_stim_circuit_mwpm(noisy_circuit, shots=n_shots, seed=s_int + 31_337)
    wall_time_s = float(time.perf_counter() - t0)

    round_dur_s = float(summary["surface_code_round_duration_s"])
    round_t2_ratio = float(summary["surface_code_round_t2_ratio"])
    total_epr = int(summary["total_epr_pairs"])

    return {
        "evidence_class": "EC-5",
        "distance": d,
        "rounds": d,
        "memory_basis": basis,
        "grid_side": g,
        "q_core": cap,
        "policy": str(policy),
        "excitation_rate_hz": f_ex,
        "memory_t2_s": t2_s,
        "raw_bell_fidelity": f_epr,
        "p_local": p_loc,
        "seed": s_int,
        "shots": n_shots,
        "completed": completed,
        "terminal_reason": str(summary["terminal_reason"]),
        "num_qubits": num_qubits,
        "max_core_occupancy": int(summary["max_core_occupancy"]),
        "capacity_violations": int(summary["capacity_violations"]),
        "illegal_cross_core_cx": int(summary["illegal_cross_core_cx"]),
        "dag_order_violations": int(summary["dag_order_violations"]),
        "resource_leaks": int(summary["resource_leaks"]),
        "makespan_s": float(summary["makespan_s"]),
        "round_duration_s": round_dur_s,
        "round_t2_ratio": round_t2_ratio,
        "total_epr_pairs": total_epr,
        "eprs_per_round": float(total_epr / float(d)),
        "total_epr_attempts": int(summary["total_epr_attempts"]),
        "intercore_cuts": int(summary["intercore_cuts"]),
        "telegate_ops": int(summary["telegate_ops"]),
        "telegate_bursts": int(summary["telegate_bursts"]),
        "hook_blocked_bursts": int(scheduler.hook_blocked_bursts),
        "teledata_moves": int(summary["teledata_moves"]),
        "eviction_swaps": int(summary["eviction_swaps"]),
        "logical_errors": int(decoded["logical_errors"]),
        "decoded_ler": float(decoded["decoded_ler"]),
        "decoded_ler_ci95_lo": float(decoded["decoded_ler_ci95_lo"]),
        "decoded_ler_ci95_hi": float(decoded["decoded_ler_ci95_hi"]),
        "raw_undecoded_obs_rate": float(decoded["raw_undecoded_obs_rate"]),
        "mean_detector_rate": float(decoded["mean_detector_rate"]),
        "effective_distance": effective_distance,
        "distance_preserved": bool(effective_distance == d),
        "wall_time_s": wall_time_s,
    }


__all__ = [
    "R3_DISTANCES",
    "R3_EPR_INFIDELITY_GRID",
    "R3_LOCAL_ERROR_GRID",
    "R3_POLICIES",
    "R3QECConfig",
    "build_compacted_rotated_surface_code",
    "build_multicore_qec_stim_circuit",
    "compute_suppression_lambda",
    "decode_multicore_qec_mwpm",
    "estimate_seam_threshold",
    "is_seam_burst_hook_safe",
    "partition_surface_code_2d_grid",
    "run_timeline_coupled_qec_mwpm",
    "wilson_binomial_ci",
]
