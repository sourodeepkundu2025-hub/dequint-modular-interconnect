"""Shared statistical engine, provenance, and strict JSON I/O for DEQUINT v2."""

from __future__ import annotations

import dataclasses
import hashlib
import importlib.metadata
import json
import math
import platform
import subprocess
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
from numbers import Real
from pathlib import Path
from typing import Any

import numpy as np
from scipy.stats import wilcoxon

from dequint_v2 import EVIDENCE_CLASSES, __version__


@dataclass(frozen=True)
class ClusterSummary:
    n_clusters: int
    mean: float | None
    median: float | None
    iqr_lo: float | None
    iqr_hi: float | None
    ci95_lo: float | None
    ci95_hi: float | None
    n_resamples: int


@dataclass(frozen=True)
class PairedContrastResult:
    contrast_id: str
    family: str
    metric: str
    arm_a: str
    arm_b: str
    evidence_class: str
    n_clusters: int
    n_common_requests: int | None
    mean_a: float | None
    mean_b: float | None
    delta_mean: float | None
    delta_ci95_lo: float | None
    delta_ci95_hi: float | None
    rom: float | None
    rom_ci95_lo: float | None
    rom_ci95_hi: float | None
    wilcoxon_stat: float | None
    wilcoxon_p: float | None
    holm_p_adj: float | None
    wins_a: int
    ties: int
    losses_a: int
    n_resamples: int
    bootstrap_seed: int


def _validate_finite_float(value: Any, name: str) -> float:
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, Real):
        raise ValueError(f"{name} must be a real number, got {type(value).__name__}")
    val = float(value)
    if not math.isfinite(val):
        raise ValueError(f"{name} must be finite (got {val!r})")
    return val


def _bootstrap_indices(n: int, n_resamples: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng(int(seed))
    return rng.integers(0, n, size=(n_resamples, n))


def clustered_bootstrap_ci(
    values: Sequence[float | None],
    *,
    n_resamples: int = 20_000,
    alpha: float = 0.05,
    seed: int = 20261202,
) -> ClusterSummary:
    """Cluster-level percentile bootstrap summary over finite seed-level observations."""
    if n_resamples < 1:
        raise ValueError("n_resamples must be >= 1")
    alpha_val = _validate_finite_float(alpha, "alpha")
    if not (0.0 < alpha_val < 1.0):
        raise ValueError("alpha must lie strictly in (0, 1)")

    clean: list[float] = []
    for idx, v in enumerate(values):
        if v is None:
            continue
        clean.append(_validate_finite_float(v, f"values[{idx}]"))

    n = len(clean)
    if n == 0:
        return ClusterSummary(
            n_clusters=0,
            mean=None,
            median=None,
            iqr_lo=None,
            iqr_hi=None,
            ci95_lo=None,
            ci95_hi=None,
            n_resamples=int(n_resamples),
        )

    arr = np.asarray(clean, dtype=np.float64)
    iqr_lo, median, iqr_hi = (float(q) for q in np.quantile(arr, [0.25, 0.50, 0.75]))
    mean_val = float(arr.mean())

    if n == 1:
        return ClusterSummary(
            n_clusters=1,
            mean=mean_val,
            median=median,
            iqr_lo=iqr_lo,
            iqr_hi=iqr_hi,
            ci95_lo=mean_val,
            ci95_hi=mean_val,
            n_resamples=int(n_resamples),
        )

    idx_mat = _bootstrap_indices(n, int(n_resamples), seed)
    boot_means = arr[idx_mat].mean(axis=1)
    ci_lo, ci_hi = (float(q) for q in np.quantile(boot_means, [alpha_val / 2.0, 1.0 - alpha_val / 2.0]))
    return ClusterSummary(
        n_clusters=n,
        mean=mean_val,
        median=median,
        iqr_lo=iqr_lo,
        iqr_hi=iqr_hi,
        ci95_lo=ci_lo,
        ci95_hi=ci_hi,
        n_resamples=int(n_resamples),
    )


def paired_contrast(
    values_a: Mapping[int, float | None],
    values_b: Mapping[int, float | None],
    *,
    contrast_id: str,
    family: str,
    metric: str,
    arm_a: str,
    arm_b: str,
    evidence_class: str,
    n_common_requests: int | None = None,
    n_resamples: int = 20_000,
    seed: int = 20261202,
) -> PairedContrastResult:
    """Compute paired cluster-level contrast (arm_a - arm_b) with bootstrap CI, RoM, and exact Wilcoxon."""
    if evidence_class not in EVIDENCE_CLASSES:
        raise ValueError(
            f"Unknown evidence_class {evidence_class!r}; expected one of {sorted(EVIDENCE_CLASSES)}"
        )
    if n_resamples < 1:
        raise ValueError("n_resamples must be >= 1")

    common_keys = sorted(set(values_a.keys()) & set(values_b.keys()))
    paired_a: list[float] = []
    paired_b: list[float] = []
    for key in common_keys:
        va = values_a[key]
        vb = values_b[key]
        if va is None or vb is None:
            continue
        paired_a.append(_validate_finite_float(va, f"values_a[{key!r}]"))
        paired_b.append(_validate_finite_float(vb, f"values_b[{key!r}]"))

    n = len(paired_a)
    tie_tol = 1e-15
    wins_a = sum(1 for a, b in zip(paired_a, paired_b) if (a - b) > tie_tol)
    losses_a = sum(1 for a, b in zip(paired_a, paired_b) if (a - b) < -tie_tol)
    ties = n - wins_a - losses_a

    if n < 2:
        return PairedContrastResult(
            contrast_id=contrast_id,
            family=family,
            metric=metric,
            arm_a=arm_a,
            arm_b=arm_b,
            evidence_class=evidence_class,
            n_clusters=n,
            n_common_requests=n_common_requests,
            mean_a=None,
            mean_b=None,
            delta_mean=None,
            delta_ci95_lo=None,
            delta_ci95_hi=None,
            rom=None,
            rom_ci95_lo=None,
            rom_ci95_hi=None,
            wilcoxon_stat=None,
            wilcoxon_p=None,
            holm_p_adj=None,
            wins_a=wins_a,
            ties=ties,
            losses_a=losses_a,
            n_resamples=int(n_resamples),
            bootstrap_seed=int(seed),
        )

    arr_a = np.asarray(paired_a, dtype=np.float64)
    arr_b = np.asarray(paired_b, dtype=np.float64)
    deltas = arr_a - arr_b

    mean_a = float(arr_a.mean())
    mean_b = float(arr_b.mean())
    delta_mean = float(deltas.mean())

    idx_mat = _bootstrap_indices(n, int(n_resamples), seed)
    boot_a = arr_a[idx_mat].mean(axis=1)
    boot_b = arr_b[idx_mat].mean(axis=1)
    boot_delta = boot_a - boot_b
    delta_ci95_lo, delta_ci95_hi = (float(q) for q in np.quantile(boot_delta, [0.025, 0.975]))

    denom_tol = 1e-12
    if abs(mean_b) < denom_tol:
        rom: float | None = None
        rom_ci95_lo: float | None = None
        rom_ci95_hi: float | None = None
    else:
        rom = float((mean_a - mean_b) / mean_b)
        if np.all(np.abs(boot_b) >= denom_tol):
            boot_rom = (boot_a - boot_b) / boot_b
            rom_ci95_lo, rom_ci95_hi = (float(q) for q in np.quantile(boot_rom, [0.025, 0.975]))
        else:
            rom_ci95_lo = None
            rom_ci95_hi = None

    clean_deltas = np.where(np.abs(deltas) <= tie_tol, 0.0, deltas)
    n_nonzero = int(np.count_nonzero(clean_deltas))
    if n_nonzero == 0:
        wilcoxon_stat = 0.0
        wilcoxon_p = 1.0
    else:
        res = wilcoxon(clean_deltas, zero_method="wilcox", alternative="two-sided", method="exact")
        wilcoxon_stat = float(res.statistic)
        wilcoxon_p = float(res.pvalue)

    return PairedContrastResult(
        contrast_id=contrast_id,
        family=family,
        metric=metric,
        arm_a=arm_a,
        arm_b=arm_b,
        evidence_class=evidence_class,
        n_clusters=n,
        n_common_requests=n_common_requests,
        mean_a=mean_a,
        mean_b=mean_b,
        delta_mean=delta_mean,
        delta_ci95_lo=delta_ci95_lo,
        delta_ci95_hi=delta_ci95_hi,
        rom=rom,
        rom_ci95_lo=rom_ci95_lo,
        rom_ci95_hi=rom_ci95_hi,
        wilcoxon_stat=wilcoxon_stat,
        wilcoxon_p=wilcoxon_p,
        holm_p_adj=None,
        wins_a=wins_a,
        ties=ties,
        losses_a=losses_a,
        n_resamples=int(n_resamples),
        bootstrap_seed=int(seed),
    )


def apply_holm_bonferroni(
    contrasts: Sequence[PairedContrastResult],
) -> list[PairedContrastResult]:
    """Adjust wilcoxon_p independently within each distinct `family` using step-down Holm-Bonferroni."""
    by_family: dict[str, list[int]] = defaultdict(list)
    for idx, contrast in enumerate(contrasts):
        by_family[contrast.family].append(idx)

    adjusted_p: dict[int, float | None] = {idx: None for idx in range(len(contrasts))}
    for indices in by_family.values():
        valid = [idx for idx in indices if contrasts[idx].wilcoxon_p is not None]
        m = len(valid)
        if m == 0:
            continue
        valid_sorted = sorted(valid, key=lambda idx: (float(contrasts[idx].wilcoxon_p), idx))
        running_max = 0.0
        for rank, idx in enumerate(valid_sorted):
            raw_p = _validate_finite_float(contrasts[idx].wilcoxon_p, f"contrasts[{idx}].wilcoxon_p")
            adj = min(1.0, (m - rank) * raw_p)
            running_max = max(running_max, adj)
            adjusted_p[idx] = running_max

    return [replace(c, holm_p_adj=adjusted_p[idx]) for idx, c in enumerate(contrasts)]


def verify_all_offered_denominators(
    rows: Sequence[Mapping[str, Any]],
    *,
    expected_offered: int,
) -> dict[str, int]:
    """Assert len(rows) == expected_offered and partition into completed_qualified, completed_unqualified,
    admission_shed, and failed:<reason> summing strictly to expected_offered."""
    if expected_offered < 0:
        raise ValueError("expected_offered must be non-negative")
    if len(rows) != expected_offered:
        raise ValueError(
            f"All-offered denominator mismatch: got {len(rows)} rows, expected {expected_offered}"
        )

    partition: dict[str, int] = {
        "completed_qualified": 0,
        "completed_unqualified": 0,
        "admission_shed": 0,
    }
    for idx, row in enumerate(rows):
        completed = bool(row.get("completed", False))
        qualified = bool(row.get("quality_qualified", False))
        reason = str(row.get("terminal_reason", "") or "").strip()

        if completed:
            if qualified:
                partition["completed_qualified"] += 1
            else:
                partition["completed_unqualified"] += 1
        else:
            if qualified:
                raise ValueError(f"Row {idx} has quality_qualified=True while completed=False")
            if reason == "admission_shed" or reason.startswith("admission_shed_"):
                partition["admission_shed"] += 1
            else:
                fail_key = f"failed:{reason if reason else 'unknown'}"
                partition[fail_key] = partition.get(fail_key, 0) + 1

    total = sum(partition.values())
    if total != expected_offered:
        raise ValueError(f"Terminal partition sum {total} != expected_offered {expected_offered}")
    return partition


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path | str) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _git_head(repo_dir: Path) -> str | None:
    if not repo_dir.exists():
        return None
    try:
        out = subprocess.check_output(
            ["git", "-C", str(repo_dir), "rev-parse", "HEAD"],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=5,
        )
        return out.strip()
    except (OSError, subprocess.SubprocessError):
        return None


def _package_version(dist_name: str) -> str | None:
    try:
        return importlib.metadata.version(dist_name)
    except importlib.metadata.PackageNotFoundError:
        return None


def build_run_provenance(
    *,
    study_id: str,
    evidence_classes: Sequence[str],
    phase: str,
    seeds: Sequence[int],
    source_files: Sequence[Path | str],
    extra: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Record UTC timestamp, git HEADs, SHA-256 of source files + qa/frozen_baseline.json, package versions,
    and `qpu_jobs_submitted: 0`."""
    ec_list = list(evidence_classes)
    if not ec_list:
        raise ValueError("evidence_classes must be non-empty")
    for ec in ec_list:
        if ec not in EVIDENCE_CLASSES:
            raise ValueError(f"Unknown evidence class: {ec!r}")

    foundry_root = Path(__file__).resolve().parents[2]
    frozen_research_root = foundry_root.parent / "dequint-research"
    sequence_root = foundry_root / "third_party" / "SeQUeNCe"
    frozen_baseline_path = foundry_root / "qa" / "frozen_baseline.json"
    if not frozen_baseline_path.exists():
        frozen_baseline_path = foundry_root / "SHA256SUMS.txt"

    source_sha256s: dict[str, str] = {}
    for sf in source_files:
        p = Path(sf)
        resolved = p if p.is_absolute() else (foundry_root / p)
        if not resolved.exists():
            raise FileNotFoundError(f"Source file for provenance not found: {resolved}")
        try:
            key = resolved.resolve().relative_to(foundry_root.resolve()).as_posix()
        except ValueError:
            key = resolved.resolve().as_posix()
        source_sha256s[key] = sha256_file(resolved)

    frozen_baseline_sha256 = sha256_file(frozen_baseline_path) if frozen_baseline_path.exists() else None

    package_versions = {
        "python": platform.python_version(),
        "dequint_v2": __version__,
        "numpy": _package_version("numpy"),
        "scipy": _package_version("scipy"),
        "pandas": _package_version("pandas"),
        "simpy": _package_version("simpy"),
        "networkx": _package_version("networkx"),
        "sequence": _package_version("sequence"),
        "qiskit": _package_version("qiskit"),
        "qiskit-aer": _package_version("qiskit-aer"),
        "stim": _package_version("stim"),
        "pytest": _package_version("pytest"),
    }

    provenance: dict[str, Any] = {
        "schema_version": "2.0",
        "study_id": str(study_id),
        "phase": str(phase),
        "evidence_classes": ec_list,
        "seeds": [int(s) for s in seeds],
        "utc_timestamp": datetime.now(timezone.utc).isoformat(),
        "git_heads": {
            "dequint_q1_foundry": _git_head(foundry_root),
            "dequint_research": _git_head(frozen_research_root),
            "sequence": _git_head(sequence_root),
        },
        "frozen_baseline_sha256": frozen_baseline_sha256,
        "source_sha256s": source_sha256s,
        "package_versions": package_versions,
        "qpu_jobs_submitted": 0,
    }
    if extra:
        for k, v in extra.items():
            if k == "qpu_jobs_submitted" and v != 0:
                raise ValueError("qpu_jobs_submitted must remain strictly 0")
            provenance[k] = v
    return provenance


def _sanitize_json(obj: Any) -> Any:
    if obj is None or isinstance(obj, (bool, int, str)):
        return obj
    if isinstance(obj, float):
        if not math.isfinite(obj):
            raise ValueError(f"Non-finite float {obj!r} rejected by write_json_strict")
        return obj
    if isinstance(obj, np.bool_):
        return bool(obj)
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.floating):
        val = float(obj)
        if not math.isfinite(val):
            raise ValueError(f"Non-finite numpy float {val!r} rejected by write_json_strict")
        return val
    if isinstance(obj, np.ndarray):
        return [_sanitize_json(x) for x in obj.tolist()]
    if isinstance(obj, Path):
        return obj.as_posix()
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        return _sanitize_json(asdict(obj))
    if isinstance(obj, Mapping):
        return {str(k): _sanitize_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_sanitize_json(x) for x in obj]
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


def write_json_strict(path: Path | str, payload: Any) -> str:
    """Serialize JSON with `allow_nan=False`, rejecting NaN/Inf (raises ValueError); returns SHA-256 hex."""
    sanitized = _sanitize_json(payload)
    text = json.dumps(sanitized, indent=2, sort_keys=True, allow_nan=False) + "\n"
    encoded = text.encode("utf-8")
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(encoded)
    return sha256_bytes(encoded)


__all__ = [
    "ClusterSummary",
    "PairedContrastResult",
    "clustered_bootstrap_ci",
    "paired_contrast",
    "apply_holm_bonferroni",
    "verify_all_offered_denominators",
    "build_run_provenance",
    "write_json_strict",
    "sha256_file",
    "sha256_bytes",
]
