"""Comprehensive unit & adversarial contract tests for dequint_v2.stats & seed splits."""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

import numpy as np
import pytest
from scipy.stats import wilcoxon

import dequint_v2
from dequint_v2 import (
    CONFIRM_SEEDS,
    DEV_SEEDS,
    EVIDENCE_CLASSES,
    SCALE_CONFIRM_SEEDS,
)
from dequint_v2.stats import (
    ClusterSummary,
    PairedContrastResult,
    apply_holm_bonferroni,
    build_run_provenance,
    clustered_bootstrap_ci,
    paired_contrast,
    verify_all_offered_denominators,
    write_json_strict,
)


def test_seed_partitions_disjoint_and_exact() -> None:
    assert DEV_SEEDS == tuple(range(1001, 1011))
    assert CONFIRM_SEEDS == tuple(range(2001, 2021))
    assert SCALE_CONFIRM_SEEDS == tuple(range(2001, 2013))
    assert len(DEV_SEEDS) == 10
    assert len(CONFIRM_SEEDS) == 20
    assert len(SCALE_CONFIRM_SEEDS) == 12
    assert set(DEV_SEEDS).isdisjoint(set(CONFIRM_SEEDS))
    assert set(DEV_SEEDS).isdisjoint(set(SCALE_CONFIRM_SEEDS))
    assert set(SCALE_CONFIRM_SEEDS).issubset(set(CONFIRM_SEEDS))
    assert len(set(DEV_SEEDS)) == len(DEV_SEEDS)
    assert len(set(CONFIRM_SEEDS)) == len(CONFIRM_SEEDS)


def test_clustered_bootstrap_20k_determinism_and_statistics() -> None:
    vals = [0.21, 0.25, 0.19, 0.30, 0.28, 0.22, 0.27, 0.24, 0.26, 0.29]
    s1 = clustered_bootstrap_ci(vals, n_resamples=20_000, alpha=0.05, seed=20261202)
    s2 = clustered_bootstrap_ci(vals, n_resamples=20_000, alpha=0.05, seed=20261202)
    s_other_seed = clustered_bootstrap_ci(vals, n_resamples=20_000, alpha=0.05, seed=99999)

    assert isinstance(s1, ClusterSummary)
    assert s1 == s2  # exact bit-for-bit determinism
    assert s1.n_clusters == len(vals)
    assert s1.n_resamples == 20_000
    assert s1.mean == pytest.approx(float(np.mean(vals)), abs=1e-15)
    assert s1.median == pytest.approx(float(np.median(vals)), abs=1e-15)
    assert s1.iqr_lo == pytest.approx(float(np.quantile(vals, 0.25)), abs=1e-15)
    assert s1.iqr_hi == pytest.approx(float(np.quantile(vals, 0.75)), abs=1e-15)
    assert s1.ci95_lo is not None and s1.ci95_hi is not None
    assert s1.ci95_lo < s1.mean < s1.ci95_hi
    assert s1.ci95_lo >= min(vals) - 1e-12
    assert s1.ci95_hi <= max(vals) + 1e-12
    # Different seed should still agree closely on CI bounds
    assert abs(s1.ci95_lo - s_other_seed.ci95_lo) < 0.01
    assert abs(s1.ci95_hi - s_other_seed.ci95_hi) < 0.01


def test_clustered_bootstrap_edge_cases_and_none_filtering() -> None:
    empty = clustered_bootstrap_ci([], n_resamples=1000)
    assert empty.n_clusters == 0
    assert empty.mean is None and empty.ci95_lo is None and empty.ci95_hi is None

    all_none = clustered_bootstrap_ci([None, None], n_resamples=1000)
    assert all_none.n_clusters == 0
    assert all_none.mean is None

    singleton = clustered_bootstrap_ci([None, 0.75, None], n_resamples=1000)
    assert singleton.n_clusters == 1
    assert singleton.mean == pytest.approx(0.75)
    assert singleton.median == pytest.approx(0.75)
    assert singleton.ci95_lo == pytest.approx(0.75)
    assert singleton.ci95_hi == pytest.approx(0.75)

    with pytest.raises(ValueError):
        clustered_bootstrap_ci([1.0, 2.0], n_resamples=0)
    with pytest.raises(ValueError):
        clustered_bootstrap_ci([1.0, 2.0], alpha=0.0)
    with pytest.raises(ValueError):
        clustered_bootstrap_ci([1.0, 2.0], alpha=1.0)


def test_paired_contrast_determinism_wilcoxon_and_rom() -> None:
    seeds = list(range(2001, 2011))
    vals_b = {s: 0.40 + 0.01 * i for i, s in enumerate(seeds)}
    vals_a = {s: vals_b[s] + 0.05 + 0.003 * (i % 3) for i, s in enumerate(seeds)}
    # Add extra unmatched keys that MUST be ignored by intersection pairing
    vals_a[9999] = 999.0
    vals_b[8888] = -999.0

    r1 = paired_contrast(
        vals_a,
        vals_b,
        contrast_id="c1",
        family="H1",
        metric="qualified_fraction",
        arm_a="joint_gate",
        arm_b="always_raw",
        evidence_class="EC-3",
        n_common_requests=420,
        n_resamples=20_000,
        seed=20261202,
    )
    r2 = paired_contrast(
        vals_a,
        vals_b,
        contrast_id="c1",
        family="H1",
        metric="qualified_fraction",
        arm_a="joint_gate",
        arm_b="always_raw",
        evidence_class="EC-3",
        n_common_requests=420,
        n_resamples=20_000,
        seed=20261202,
    )
    assert isinstance(r1, PairedContrastResult)
    assert r1 == r2
    assert r1.n_clusters == 10
    assert r1.n_common_requests == 420
    assert r1.wins_a == 10 and r1.ties == 0 and r1.losses_a == 0
    assert r1.holm_p_adj is None

    arr_a = np.array([vals_a[s] for s in seeds], dtype=float)
    arr_b = np.array([vals_b[s] for s in seeds], dtype=float)
    deltas = arr_a - arr_b
    expected_wilcox = wilcoxon(deltas, zero_method="wilcox", alternative="two-sided", method="exact")
    assert r1.wilcoxon_stat == pytest.approx(float(expected_wilcox.statistic), abs=1e-15)
    assert r1.wilcoxon_p == pytest.approx(float(expected_wilcox.pvalue), abs=1e-15)
    assert r1.wilcoxon_p == pytest.approx(2.0 / (2 ** 10), abs=1e-15)

    expected_rom = float((arr_a.mean() - arr_b.mean()) / arr_b.mean())
    assert r1.rom == pytest.approx(expected_rom, abs=1e-14)
    assert r1.rom_ci95_lo is not None and r1.rom_ci95_hi is not None
    assert r1.rom_ci95_lo < r1.rom < r1.rom_ci95_hi
    assert r1.delta_ci95_lo is not None and r1.delta_ci95_hi is not None
    assert 0.0 < r1.delta_ci95_lo <= r1.delta_mean <= r1.delta_ci95_hi


def test_paired_contrast_all_zero_ties_and_partial_ties() -> None:
    # All-zero tie vector -> wilcoxon_stat == 0.0, wilcoxon_p == 1.0
    same = {s: 0.5 + 0.01 * i for i, s in enumerate(range(10))}
    res_zero = paired_contrast(
        same,
        same,
        contrast_id="ties_all",
        family="H1",
        metric="m",
        arm_a="a",
        arm_b="b",
        evidence_class="EC-3",
        n_resamples=2_000,
    )
    assert res_zero.n_clusters == 10
    assert res_zero.wins_a == 0 and res_zero.losses_a == 0 and res_zero.ties == 10
    assert res_zero.delta_mean == pytest.approx(0.0, abs=1e-15)
    assert res_zero.wilcoxon_stat == 0.0
    assert res_zero.wilcoxon_p == 1.0

    # Partial ties (zeros dropped by zero_method="wilcox")
    b = {0: 1.0, 1: 1.0, 2: 1.0, 3: 1.0, 4: 1.0, 5: 1.0}
    a = {0: 1.0, 1: 1.0, 2: 1.2, 3: 1.4, 4: 1.6, 5: 1.8}
    res_part = paired_contrast(
        a,
        b,
        contrast_id="ties_part",
        family="H2",
        metric="m",
        arm_a="a",
        arm_b="b",
        evidence_class="EC-3",
        n_resamples=2_000,
    )
    assert res_part.wins_a == 4 and res_part.ties == 2 and res_part.losses_a == 0
    expected = wilcoxon([0.0, 0.0, 0.2, 0.4, 0.6, 0.8], zero_method="wilcox", alternative="two-sided", method="exact")
    assert res_part.wilcoxon_stat == pytest.approx(float(expected.statistic), abs=1e-15)
    assert res_part.wilcoxon_p == pytest.approx(float(expected.pvalue), abs=1e-15)


def test_paired_contrast_rom_zero_denominator_and_small_n_safety() -> None:
    # Exact zero baseline -> rom and rom_ci95 must be None (never inf/nan/ZeroDivisionError)
    a = {1: 0.2, 2: 0.3, 3: 0.4, 4: 0.5}
    b_zero = {1: 0.0, 2: 0.0, 3: 0.0, 4: 0.0}
    res_z = paired_contrast(
        a, b_zero, contrast_id="z", family="H1", metric="m", arm_a="a", arm_b="b",
        evidence_class="EC-3", n_resamples=2_000,
    )
    assert res_z.rom is None
    assert res_z.rom_ci95_lo is None
    assert res_z.rom_ci95_hi is None
    assert res_z.delta_mean == pytest.approx(0.35)

    # Near-zero baseline (< 1e-12) -> rom None
    b_tiny = {1: 1e-14, 2: -1e-14, 3: 5e-14, 4: 0.0}
    res_t = paired_contrast(
        a, b_tiny, contrast_id="t", family="H1", metric="m", arm_a="a", arm_b="b",
        evidence_class="EC-3", n_resamples=2_000,
    )
    assert res_t.rom is None
    assert res_t.rom_ci95_lo is None and res_t.rom_ci95_hi is None

    # Sparse baseline where mean_b > 0 but some bootstrap resamples have boot_b == 0
    b_sparse = {1: 0.0, 2: 0.0, 3: 0.0, 4: 1.0}
    res_s = paired_contrast(
        a, b_sparse, contrast_id="s", family="H1", metric="m", arm_a="a", arm_b="b",
        evidence_class="EC-3", n_resamples=5_000, seed=42,
    )
    assert res_s.rom == pytest.approx((0.35 - 0.25) / 0.25)
    # With 3/4 zeros and 5000 resamples, P(all zeros in a draw) = (3/4)^4 ~ 31.6% -> CI must safely be None
    assert res_s.rom_ci95_lo is None and res_s.rom_ci95_hi is None

    # n < 2 paired clusters (including None filtering) returns clean None stats without crashing
    res_one = paired_contrast(
        {1: 0.5, 2: None}, {1: 0.4, 2: 0.3},
        contrast_id="one", family="H1", metric="m", arm_a="a", arm_b="b",
        evidence_class="EC-3", n_resamples=1_000,
    )
    assert res_one.n_clusters == 1
    assert res_one.mean_a is None and res_one.delta_mean is None and res_one.wilcoxon_p is None

    # Unknown evidence class must raise ValueError
    with pytest.raises(ValueError, match="evidence_class"):
        paired_contrast(
            a, a, contrast_id="bad_ec", family="H1", metric="m", arm_a="a", arm_b="b",
            evidence_class="EC-99",
        )


def test_holm_bonferroni_exact_stepdown_monotonicity_and_family_scoping() -> None:
    def _dummy(cid: str, fam: str, p: float | None) -> PairedContrastResult:
        return PairedContrastResult(
            contrast_id=cid, family=fam, metric="m", arm_a="a", arm_b="b",
            evidence_class="EC-3", n_clusters=20, n_common_requests=None,
            mean_a=1.0, mean_b=0.5, delta_mean=0.5, delta_ci95_lo=0.2, delta_ci95_hi=0.8,
            rom=1.0, rom_ci95_lo=0.5, rom_ci95_hi=1.5,
            wilcoxon_stat=10.0 if p is not None else None,
            wilcoxon_p=p, holm_p_adj=None, wins_a=15, ties=0, losses_a=5,
            n_resamples=20_000, bootstrap_seed=20261202,
        )

    # Family H1: raw p-values [0.01, 0.04, 0.03, 0.20] + one None (m = 4)
    # Sorted: 0.01 (x4=0.04), 0.03 (x3=0.09), 0.04 (x2=0.08 -> monotone max=0.09!), 0.20 (x1=0.20)
    # Family H2: raw p-values [0.02, 0.60] (m = 2) -> [0.04, 0.60] independently!
    items = [
        _dummy("h1_a", "H1", 0.04),
        _dummy("h2_a", "H2", 0.60),
        _dummy("h1_b", "H1", 0.01),
        _dummy("h1_none", "H1", None),
        _dummy("h1_c", "H1", 0.20),
        _dummy("h2_b", "H2", 0.02),
        _dummy("h1_d", "H1", 0.03),
    ]
    adj = apply_holm_bonferroni(items)
    by_id = {c.contrast_id: c for c in adj}

    assert by_id["h1_b"].holm_p_adj == pytest.approx(0.04, abs=1e-15)
    assert by_id["h1_d"].holm_p_adj == pytest.approx(0.09, abs=1e-15)
    # Step-down monotonicity enforcement: 2 * 0.04 = 0.08 must be lifted to max(0.09, 0.08) = 0.09
    assert by_id["h1_a"].holm_p_adj == pytest.approx(0.09, abs=1e-15)
    assert by_id["h1_c"].holm_p_adj == pytest.approx(0.20, abs=1e-15)
    assert by_id["h1_none"].holm_p_adj is None

    # Family H2 completely independent of H1's m=4
    assert by_id["h2_b"].holm_p_adj == pytest.approx(0.04, abs=1e-15)
    assert by_id["h2_a"].holm_p_adj == pytest.approx(0.60, abs=1e-15)

    # Verify capping at 1.0
    capped = apply_holm_bonferroni([_dummy("x1", "H3", 0.55), _dummy("x2", "H3", 0.80)])
    assert capped[0].holm_p_adj == 1.0
    assert capped[1].holm_p_adj == 1.0


def test_nan_inf_and_bool_rejection_everywhere(tmp_path: Path) -> None:
    for bad in [float("nan"), float("inf"), float("-inf"), np.nan, np.inf, True]:
        with pytest.raises(ValueError):
            clustered_bootstrap_ci([0.1, bad, 0.3], n_resamples=100)
        with pytest.raises(ValueError):
            paired_contrast(
                {1: 0.1, 2: bad}, {1: 0.1, 2: 0.2},
                contrast_id="bad", family="H1", metric="m", arm_a="a", arm_b="b",
                evidence_class="EC-3", n_resamples=100,
            )

    out_path = tmp_path / "strict.json"
    for bad_payload in [
        {"x": float("nan")},
        {"nested": [1.0, float("inf")]},
        {"np_val": np.float64("-inf")},
    ]:
        with pytest.raises(ValueError):
            write_json_strict(out_path, bad_payload)
        assert not out_path.exists()

    good_payload = {"ok": True, "val": 0.12345, "none_field": None, "arr": np.array([1, 2, 3])}
    digest = write_json_strict(out_path, good_payload)
    raw = out_path.read_bytes()
    assert digest == hashlib.sha256(raw).hexdigest()
    loaded = json.loads(raw.decode("utf-8"))
    assert loaded == {"arr": [1, 2, 3], "none_field": None, "ok": True, "val": 0.12345}


def test_verify_all_offered_denominators() -> None:
    rows = [
        {"completed": True, "quality_qualified": True, "terminal_reason": "completed"},
        {"completed": True, "quality_qualified": False, "terminal_reason": "completed"},
        {"completed": False, "quality_qualified": False, "terminal_reason": "admission_shed_infeasible"},
        {"completed": False, "quality_qualified": False, "terminal_reason": "deadline"},
        {"completed": False, "quality_qualified": False, "terminal_reason": "memory_cutoff"},
    ]
    part = verify_all_offered_denominators(rows, expected_offered=5)
    assert part == {
        "completed_qualified": 1,
        "completed_unqualified": 1,
        "admission_shed": 1,
        "failed:deadline": 1,
        "failed:memory_cutoff": 1,
    }
    assert sum(part.values()) == 5

    # Dropping even 1 request must raise ValueError
    with pytest.raises(ValueError, match="denominator mismatch"):
        verify_all_offered_denominators(rows[:-1], expected_offered=5)

    # Uncompleted request claiming quality_qualified=True must raise ValueError
    bad_rows = [{"completed": False, "quality_qualified": True, "terminal_reason": "deadline"}]
    with pytest.raises(ValueError, match="quality_qualified=True"):
        verify_all_offered_denominators(bad_rows, expected_offered=1)


def test_build_run_provenance_enforces_zero_qpu_and_hashes() -> None:
    prov = build_run_provenance(
        study_id="test_study",
        evidence_classes=["EC-1", "EC-3"],
        phase="smoke",
        seeds=DEV_SEEDS[:2],
        source_files=["src/dequint_v2/stats.py"],
    )
    assert prov["schema_version"] == "2.0"
    assert prov["qpu_jobs_submitted"] == 0
    assert prov["evidence_classes"] == ["EC-1", "EC-3"]
    assert prov["seeds"] == [1001, 1002]
    assert prov["frozen_baseline_sha256"] is not None and len(prov["frozen_baseline_sha256"]) == 64
    assert "src/dequint_v2/stats.py" in prov["source_sha256s"]
    assert prov["package_versions"]["dequint_v2"] == dequint_v2.__version__
    assert prov["package_versions"]["sequence"] == "1.3.0"
    assert prov["package_versions"]["qiskit"] == "2.2.3"

    with pytest.raises(ValueError, match="qpu_jobs_submitted"):
        build_run_provenance(
            study_id="bad",
            evidence_classes=["EC-3"],
            phase="smoke",
            seeds=[1001],
            source_files=["src/dequint_v2/stats.py"],
            extra={"qpu_jobs_submitted": 1},
        )
    with pytest.raises(ValueError, match="Unknown evidence class"):
        build_run_provenance(
            study_id="bad",
            evidence_classes=["EC-99"],
            phase="smoke",
            seeds=[1001],
            source_files=["src/dequint_v2/stats.py"],
        )
