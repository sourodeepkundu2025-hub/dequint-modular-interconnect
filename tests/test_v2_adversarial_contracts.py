"""Cross-cutting adversarial contract, banlist, palette, hygiene, and artifact integrity tests."""

from __future__ import annotations

import csv
import hashlib
import json
import math
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from dequint_v2 import DEQUINT_COLORS, EVIDENCE_CLASSES, FORBIDDEN_HEXES

REPO_ROOT = Path(__file__).resolve().parents[1]
SOURCE_DATA_SHA_FILE = REPO_ROOT / "Source_Data" / "SHA256SUMS.txt"
ROOT_SHA_FILE = REPO_ROOT / "SHA256SUMS.txt"

BAN_PATTERNS: dict[str, re.Pattern[str]] = {
    "BAN-01": re.compile(
        r"740(?:\.6)?\s*(?:±\s*45\s*)?pairs/s|>540(?:,000|k)\s*pairs/s|\b185\s*pairs/s",
        re.IGNORECASE,
    ),
    "BAN-02": re.compile(
        r"24[–-]50%\s*(?:circuit[- ]?)?depth|31[–-]33%\s*(?:circuit[- ]?)?depth|2,300\s*extra\s*(?:QEC|surface[- ]code|syndrome)",
        re.IGNORECASE,
    ),
    "BAN-03": re.compile(
        r"O\(\s*log\s*N\s*\)\s*(?:latency|scaling)\s*(?:on\s*(?:a\s*)?2D|via\s*WiNoC)",
        re.IGNORECASE,
    ),
    "BAN-04": re.compile(
        r"0\.31\s*ms.{0,60}0\.48\s*ms|0\.28\s*ms.{0,60}0\.41\s*ms",
        re.IGNORECASE | re.DOTALL,
    ),
    "BAN-05": re.compile(
        r"14\.4\s*mm(?:\^2|²)|2\s*\\?sqrt\{?N\}?\s*\(\s*N\s*[-−]\s*\\?sqrt\{?N\}?\s*\)",
        re.IGNORECASE,
    ),
    "BAN-06": re.compile(
        r"(?:ΔT|Delta\s*T)\s*<\s*0\.5\s*K",
        re.IGNORECASE,
    ),
    "BAN-07": re.compile(
        r"Raha.{0,40}1\.3\s*s|\bt_c\s*=\s*1\.3\s*s",
        re.IGNORECASE,
    ),
    "BAN-08": re.compile(
        r"29\.5%\s*WiNoC|0\.271\s*(?:->|→)\s*0\.191\s*ms",
        re.IGNORECASE,
    ),
    "BAN-09": re.compile(
        r"0\.320\s*(?:vs\.?|->)\s*0\.195\s*ms|39\.3%\s*(?:HH|TWT|latency)",
        re.IGNORECASE,
    ),
    "BAN-10": re.compile(
        r"sourodeepkundu/DEQUINT-SeQUeNCe|v1\.0-dequint",
        re.IGNORECASE,
    ),
    "BAN-11": re.compile(
        r"10\.1109/ACCESS\.2019\.2952111|Recent work on lithium-niobate integrated",
        re.IGNORECASE,
    ),
    "BAN-12": re.compile(
        r"results[/\\]batch_v1\b",
        re.IGNORECASE,
    ),
    "BAN-13": re.compile(
        r"granted\s+patent.{0,40}GRANTED_PATENT_PLACEHOLDER|GRANTED_PATENT_PLACEHOLDER.{0,40}granted\s+patent|\bTRL\s*(?:4[–-]5|5)\b",
        re.IGNORECASE,
    ),
    "BAN-14": re.compile(
        r"Stage[- ]8\s+entanglement\s+verification|Q-Fly\s+(?:v4\s+)?is\s+simulation[- ]only",
        re.IGNORECASE,
    ),
}


def scan_banlist(text: str) -> list[str]:
    """Return sorted list of BAN-01..BAN-14 IDs matched in `text`."""
    return sorted(ban_id for ban_id, pat in BAN_PATTERNS.items() if pat.search(text))


def _load_json_no_nan(path: Path) -> Any:
    def _reject_constant(token: str) -> Any:
        raise ValueError(f"Non-standard JSON constant {token!r} in {path}")

    return json.loads(path.read_text(encoding="utf-8"), parse_constant=_reject_constant)


def _walk_finite_and_fidelity(obj: Any, *, path_label: str, key_name: str = "") -> None:
    """Recursively assert zero NaN/Inf floats and valid [0, 1] physical fidelities."""
    if isinstance(obj, bool) or obj is None or isinstance(obj, (int, str)):
        return
    if isinstance(obj, float):
        assert math.isfinite(obj), f"Non-finite float {obj!r} at {path_label}:{key_name}"
        k_low = key_name.lower()
        is_physical_fidelity_field = (
            "fidelity" in k_low
            and not any(
                skip in k_low
                for skip in (
                    "delta",
                    "diff",
                    "rom",
                    "ci95",
                    "ci_",
                    "infidelity",
                    "margin",
                    "tol",
                    "threshold",
                    "weight",
                    "gain",
                    "std",
                    "iqr",
                    "err",
                )
            )
        )
        if is_physical_fidelity_field:
            assert 0.0 <= obj <= 1.0, f"Unphysical fidelity {obj} at {path_label}:{key_name}"
        return
    if isinstance(obj, dict):
        for k, v in obj.items():
            _walk_finite_and_fidelity(v, path_label=path_label, key_name=str(k))
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            _walk_finite_and_fidelity(item, path_label=f"{path_label}[{idx}]", key_name=key_name)


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def test_palette_disjointness_zero_overlap_with_forbidden_sibling_hexes() -> None:
    assert len(DEQUINT_COLORS) == 18
    assert len(FORBIDDEN_HEXES) == 40
    hex_pat = re.compile(r"^#[0-9A-F]{6}$")
    dequint_upper = {v.upper() for v in DEQUINT_COLORS.values()}
    forbidden_upper = {v.upper() for v in FORBIDDEN_HEXES}
    for token, code in DEQUINT_COLORS.items():
        assert hex_pat.match(code.upper()), f"Invalid hex {code!r} for {token}"
    overlap = dequint_upper & forbidden_upper
    assert overlap == set(), f"Forbidden sibling hex overlap detected: {sorted(overlap)}"


def test_lazy_init_hygiene_zero_eager_submodule_imports() -> None:
    code = (
        "import json, sys, dequint_v2; "
        "heavy = [m for m in ("
        "'dequint_v2.stats','dequint_v2.h1_purification','dequint_v2.h2_hybrid_bsm',"
        "'dequint_v2.h3_multicore_compiler','dequint_v2.h4_winoc_crossover',"
        "'dequint_v2.h4_physical_envelope','numpy','scipy','qiskit','stim','sequence'"
        ") if m in sys.modules]; "
        "print(json.dumps({'version': dequint_v2.__version__, 'eager': heavy}))"
    )
    out = subprocess.check_output([sys.executable, "-B", "-c", code], text=True)
    payload = json.loads(out)
    assert payload["version"] == "2.0.0"
    assert payload["eager"] == [], f"Eager imports leaked into dequint_v2.__init__: {payload['eager']}"


def test_banlist_scanner_catches_all_14_positive_and_passes_clean_text() -> None:
    positives = {
        "BAN-01": "Legacy claim reported 740 pairs/s and >540,000 pairs/s vs 185 pairs/s.",
        "BAN-02": "Claimed 24-50% circuit depth reduction and 2,300 extra QEC rounds.",
        "BAN-03": "Achieves O(log N) latency on 2D mesh via WiNoC.",
        "BAN-04": "Dummy projection 0.31 ms (64 cores) and 0.48 ms (256 cores).",
        "BAN-05": "Miscomputed 24 x 600 um^2 = 14.4 mm^2 using 2*sqrt(N)(N - sqrt(N)).",
        "BAN-06": "Heating stays within ΔT < 0.5 K at mixing chamber.",
        "BAN-07": "Raha et al. (2020) reported 1.3 s spin coherence.",
        "BAN-08": "Universal 29.5% WiNoC speedup from 0.271 -> 0.191 ms.",
        "BAN-09": "Unmatched 39.3% latency speedup (0.320 vs 0.195 ms).",
        "BAN-10": "Code at sourodeepkundu/DEQUINT-SeQUeNCe tag v1.0-dequint.",
        "BAN-11": "DOI 10.1109/ACCESS.2019.2952111 and Recent work on lithium-niobate integrated.",
        "BAN-12": "Aggregated from results/batch_v1/summary.csv.",
        "BAN-13": "Granted patent GRANTED_PATENT_PLACEHOLDER validated at TRL 4-5.",
        "BAN-14": "Uses Stage-8 entanglement verification; Q-Fly is simulation-only.",
    }
    assert set(positives.keys()) == {f"BAN-{i:02d}" for i in range(1, 15)}
    for ban_id, sample in positives.items():
        hits = scan_banlist(sample)
        assert ban_id in hits, f"Scanner failed to catch {ban_id} on {sample!r}"

    clean_samples = [
        "Published Indian Patent Application No. GRANTED_PATENT_PLACEHOLDER (2026), TRL <= 4 simulation only.",
        "Exact nearest-neighbor grid edge count E = 2 * s * (s - 1) = 24; 24 * 600 um^2 = 0.0144 mm^2.",
        "Al Cooper-pair breaking threshold 2*Delta_Al/h = 87.05 GHz; 4 K cryo-CMOS vs 20 mK 15 uW budget.",
        "Pinned upstream SeQUeNCe v1.3.0; classical pair_id resource association; two-sided midpoint rendezvous.",
    ]
    for clean in clean_samples:
        assert scan_banlist(clean) == [], f"False positive banlist hit on clean text: {clean!r}"


def test_zero_banlist_contamination_in_src_and_scripts() -> None:
    targets = [
        *sorted((REPO_ROOT / "src" / "dequint_v2").rglob("*.py")),
        *sorted((REPO_ROOT / "scripts").rglob("*.py")),
    ]
    assert len(targets) >= 7, "Expected all src/dequint_v2 modules to exist"
    violations: dict[str, list[str]] = {}
    for py_file in targets:
        hits = scan_banlist(py_file.read_text(encoding="utf-8"))
        if hits:
            violations[py_file.relative_to(REPO_ROOT).as_posix()] = hits
    assert violations == {}, f"BAN-01..BAN-14 contamination in source/scripts: {violations}"


def test_zero_pyc_files_in_foundry_and_frozen_research() -> None:
    scan_dirs = [
        REPO_ROOT / "src",
        REPO_ROOT / "scripts",
        REPO_ROOT / "tests",
        REPO_ROOT / "experiments",
    ]
    pyc_files = []
    for root in scan_dirs:
        if root.exists():
            pyc_files.extend(str(p) for p in root.rglob("*.pyc"))
    assert pyc_files == [], f"Found forbidden .pyc files: {pyc_files[:20]}"


def test_public_release_sha256_manifests_and_zero_leaks() -> None:
    assert SOURCE_DATA_SHA_FILE.is_file(), "Missing Source_Data/SHA256SUMS.txt"
    for line in SOURCE_DATA_SHA_FILE.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        expected, rel = line.split("  ", 1)
        target = REPO_ROOT / "Source_Data" / rel.strip()
        assert target.is_file(), f"Missing Source_Data file: {target}"
        assert _sha256_file(target) == expected.strip(), f"Source_Data SHA drift: {rel}"

    assert ROOT_SHA_FILE.is_file(), "Missing root SHA256SUMS.txt"
    for line in ROOT_SHA_FILE.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        expected, rel = line.split("  ", 1)
        target = REPO_ROOT / rel.strip()
        assert target.is_file(), f"Missing archived artifact: {target}"
        assert _sha256_file(target) == expected.strip(), f"Artifact SHA drift: {rel}"


@pytest.mark.parametrize("study", ["h1_v2", "h2_v2", "h3_v2", "h4_v2"])
def test_confirmatory_study_artifacts_exist_and_satisfy_contracts(study: str) -> None:
    """Validate H1-H4 confirm experiment JSON/JSONL/CSV contracts: zero NaN/Inf, zero unphysical fidelity,
    zero silent denominator dropping, zero cross-EC pooling, zero QPU jobs, and exact receipt hashes."""
    required_files = [
        "PREFLIGHT_FREEZE.json",
        "raw_runs.jsonl",
        "summary.csv",
        "contrasts.json",
        "receipt.json",
    ]
    confirm_dir = REPO_ROOT / "experiments" / study / "confirm"
    assert confirm_dir.is_dir(), f"Missing confirmatory study directory: {confirm_dir}"
    for fname in required_files:
        assert (confirm_dir / fname).is_file(), f"Missing required artifact {confirm_dir / fname}"

    # 1. PREFLIGHT_FREEZE.json
    preflight = _load_json_no_nan(confirm_dir / "PREFLIGHT_FREEZE.json")
    _walk_finite_and_fidelity(preflight, path_label=f"{study}/PREFLIGHT_FREEZE.json")
    assert preflight.get("schema_version") == "2.0"
    assert preflight.get("qpu_jobs_submitted") == 0
    ecs = preflight.get("evidence_classes", [])
    assert len(ecs) >= 1 and all(ec in EVIDENCE_CLASSES for ec in ecs)

    # 2. receipt.json & artifact SHA-256 verification
    receipt = _load_json_no_nan(confirm_dir / "receipt.json")
    _walk_finite_and_fidelity(receipt, path_label=f"{study}/receipt.json")
    assert receipt.get("ok") is True
    assert receipt.get("resource_leaks") == 0
    assert receipt.get("qpu_jobs_submitted") == 0
    assert int(receipt.get("total_runs", 0)) > 0
    for rel_name, expected_sha in receipt.get("artifact_sha256s", {}).items():
        candidates = [confirm_dir / rel_name, confirm_dir.parent / rel_name, REPO_ROOT / rel_name]
        target = next((c for c in candidates if c.is_file()), None)
        assert target is not None, f"Receipt references missing file {rel_name} in {study}"
        assert _sha256_file(target) == expected_sha, f"Receipt SHA mismatch on {target}"

    # 3. contrasts.json: strict single Evidence Class per contrast, valid bounds, zero NaN/Inf
    contrasts_doc = _load_json_no_nan(confirm_dir / "contrasts.json")
    _walk_finite_and_fidelity(contrasts_doc, path_label=f"{study}/contrasts.json")
    assert contrasts_doc.get("schema_version") == "2.0"
    c_list = contrasts_doc.get("contrasts", [])
    assert len(c_list) > 0, f"Empty contrasts list in {study}"
    for c in c_list:
        ec = c.get("evidence_class")
        assert ec in EVIDENCE_CLASSES, f"Invalid or pooled evidence_class {ec!r} in {study} contrast {c.get('contrast_id')}"
        p_val = c.get("wilcoxon_p")
        if p_val is not None:
            assert 0.0 <= p_val <= 1.0
        h_val = c.get("holm_p_adj")
        if h_val is not None:
            assert 0.0 <= h_val <= 1.0
            if p_val is not None:
                assert h_val >= p_val - 1e-12

    # 4. raw_runs.jsonl: all-offered denominators, zero leaks, single EC, physical fidelities
    raw_lines = [
        line for line in (confirm_dir / "raw_runs.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()
    ]
    assert len(raw_lines) > 0, f"Empty raw_runs.jsonl in {study}"
    for line_idx, line in enumerate(raw_lines):
        row = json.loads(
            line,
            parse_constant=lambda tok: (_ for _ in ()).throw(
                ValueError(f"Non-finite constant {tok!r} in {study}/raw_runs.jsonl:{line_idx + 1}")
            ),
        )
        _walk_finite_and_fidelity(row, path_label=f"{study}/raw_runs.jsonl:{line_idx + 1}")
        assert row.get("evidence_class") in EVIDENCE_CLASSES
        assert row.get("resource_leaks", 0) == 0

        if "offered" in row and "terminal_partition" in row and isinstance(row["terminal_partition"], dict):
            offered = int(row["offered"])
            part = row["terminal_partition"]
            assert sum(int(v) for v in part.values()) == offered, (
                f"Silent denominator drop in {study} run {row.get('run_id')}: sum({part}) != {offered}"
            )
            assert int(row["completed"]) <= offered
            assert int(row["quality_qualified"]) <= int(row["completed"])

        if study == "h3_v2":
            assert row.get("capacity_violations") == 0
            assert row.get("illegal_cross_core_cx") == 0
            if row.get("is_clifford") is False:
                assert row.get("end_to_end_state_fidelity") is None, (
                    f"Fabricated non-Clifford fidelity in H3 run {row.get('run_id')}"
                )

    # 5. summary.csv: zero NaN/Inf tokens
    with (confirm_dir / "summary.csv").open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        csv_rows = list(reader)
        assert len(csv_rows) > 0, f"Empty summary.csv in {study}"
        for r_idx, r in enumerate(csv_rows):
            for col, cell in r.items():
                if cell is None:
                    continue
                norm = cell.strip().lower()
                assert norm not in {"nan", "inf", "-inf", "+inf", "infinity", "-infinity"}, (
                    f"Non-finite token {cell!r} in {study}/summary.csv row {r_idx} col {col}"
                )


def test_every_json_under_experiments_has_zero_nan_inf_and_valid_fidelities() -> None:
    exp_root = REPO_ROOT / "experiments"
    json_files = sorted(exp_root.rglob("*.json")) if exp_root.exists() else []
    assert len(json_files) > 0, "Expected experiment JSON files under experiments/"
    for jf in json_files:
        payload = _load_json_no_nan(jf)
        _walk_finite_and_fidelity(payload, path_label=jf.relative_to(REPO_ROOT).as_posix())
