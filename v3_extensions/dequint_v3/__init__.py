from __future__ import annotations

__version__: str = "3.0.0"
V3_SCHEMA_VERSION: str = "3.0"
DEV_SEEDS: tuple[int, ...] = tuple(range(1001, 1011))          # n = 10
CONFIRM_SEEDS: tuple[int, ...] = tuple(range(2001, 2021))      # n = 20
SCALE_CONFIRM_SEEDS: tuple[int, ...] = tuple(range(2001, 2013))  # n = 12
WAVE8_CRITIQUES: dict[str, str] = {
    "R-NPJ-1": "Microscopic Barrett-Kok HOM visibility & detector dark-count model",
    "R-NPJ-2": "Equal-capacity k-stage optical switch-depth & tile-size scaling sweep",
    "R-NPJ-3": "MWPM-decoded rotated surface-code QEC (d=3,5,7) & Hook-Safe Seam-Aware JPRT",
    "R-NPJ-4": "First-principles 4 K 60 GHz cryo-RF link budget & non-ideal FDMA sensitivity",
    "R-NPJ-5": "Independent Pure-SimPy DES & native photonic SeQUeNCe component cross-validation",
}
EVIDENCE_CLASSES: dict[str, str] = {
    "EC-1": "Exact Analytical & Topological Proofs",
    "EC-2": "Exact Quantum Primitive & Channel Checks",
    "EC-3": "Abstract Resource-Aware Event-Network Simulation",
    "EC-4": "Native Photonic Component Simulation",
    "EC-5": "Capacity-Constrained Multi-Core Application & QEC Replay",
    "EC-6": "First-Principles Analytical Physical-Envelope Model",
    "EC-7a": "Optional Superconducting Dynamic-Circuit Primitive Check",
    "EC-7b": "Distributed Optical Multi-Core Hardware Prototype (Out of Scope)",
}
