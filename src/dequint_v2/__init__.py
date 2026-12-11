"""DEQUINT v2 package constants (lazy-safe; zero eager submodule imports)."""

from __future__ import annotations

__version__: str = "2.0.0"

DEV_SEEDS: tuple[int, ...] = tuple(range(1001, 1011))         # n = 10
CONFIRM_SEEDS: tuple[int, ...] = tuple(range(2001, 2021))     # n = 20
SCALE_CONFIRM_SEEDS: tuple[int, ...] = tuple(range(2001, 2013))  # n = 12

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

DEQUINT_COLORS: dict[str, str] = {
    "cobalt": "#1B3B8C",
    "cerulean": "#0284A8",
    "amber": "#BF7A00",
    "magenta": "#B8185B",
    "violet": "#8A3FFC",
    "viridian": "#0B5D3B",
    "ink": "#161B22",
    "slate": "#424D5C",
    "muted": "#677382",
    "rule": "#CBD4DE",
    "white": "#FFFFFF",
    "tint_cobalt": "#ECEFFA",
    "tint_cerulean": "#E5F5FA",
    "tint_amber": "#FDF6E2",
    "tint_magenta": "#FCEBF2",
    "tint_violet": "#F3EEFB",
    "tint_viridian": "#E6F4EC",
    "tint_canvas": "#F6F8FA",
}

FORBIDDEN_HEXES: frozenset[str] = frozenset({
    # Reserved external palette hexes
    "#0072B2", "#009E73", "#D55E00", "#E69F00", "#56B4E9",
    # Reserved external palette hexes
    "#223052", "#8E294B", "#5A6F99", "#7E5C75", "#B83227", "#A67C2E",
    "#4F5864", "#6E5678", "#B5541F", "#1A1E26", "#C9D0DA", "#5A6370",
    "#F4F5F7", "#F3F5F9", "#FAF2F5", "#FBF4EF", "#FBF8F1", "#FDF2F1",
    # Reserved external palette hexes
    "#134E4A", "#1C232B", "#1E5B7A", "#3F6E47", "#46505A", "#642C5E",
    "#75808C", "#8F6214", "#A83B24", "#C8D1DA", "#E8F4F2", "#E9F2F7",
    "#ECF4ED", "#F4ECF3", "#F5F7F9", "#F9F3E5", "#FAECE8",
})

__all__ = [
    "__version__",
    "DEV_SEEDS",
    "CONFIRM_SEEDS",
    "SCALE_CONFIRM_SEEDS",
    "EVIDENCE_CLASSES",
    "DEQUINT_COLORS",
    "FORBIDDEN_HEXES",
]
