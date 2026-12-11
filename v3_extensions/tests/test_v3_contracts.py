"""Wave 8 (DEQUINT v3) AST init hygiene, banlist, frozen-baseline, and confirm artifact contract tests."""

from __future__ import annotations

import ast
import csv
import hashlib
import json
import math
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from dequint_v3 import (
    CONFIRM_SEEDS,
    DEV_SEEDS,
    EVIDENCE_CLASSES,
    SCALE_CONFIRM_SEEDS,
    V3_SCHEMA_VERSION,
    WAVE8_CRITIQUES,
    __version__,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
V3_ROOT = REPO_ROOT / "v3_extensions"
SOURCE_DATA_SHA_FILE = REPO_ROOT / "Source_Data" / "SHA256SUMS.txt"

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

V3_CONFIRM_STUDIES: tuple[tuple[str, str, str], ...] = (
    ("r1_photon_v3", "r1_microscopic_ec1_ec2.json", "R1_SUMMARY.md"),
    ("r2_kstage_v3", "r2_kstage_crossover_ec1.json", "R2_SUMMARY.md"),
    ("r3_decoded_qec_v3", "r3_threshold_and_lambda.json", "R3_SUMMARY.md"),
    ("r4_cryo_rf_v3", "r4_cryo_rf_link_budget_ec6.json", "R4_SUMMARY.md"),
    ("r5_crossval_v3", "r5_tost_and_native_crossval.json", "R5_SUMMARY.md"),
)


def _scan_banlist(text: str) -> list[str]:
    return sorted(ban_id for ban_id, pat in BAN_PATTERNS.items() if pat.search(text))


def _load_json_no_nan(path: Path) -> Any:
    def _reject_constant(token: str) -> Any:
        raise ValueError(f"Non-standard JSON constant {token!r} in {path}")

    return json.loads(path.read_text(encoding="utf-8"), parse_constant=_reject_constant)


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _walk_finite_fidelity_and_qpu(obj: Any, *, path_label: str, key_name: str = "") -> None:
    """Recursively enforce finite floats, physical fidelities in [0, 1], and qpu_jobs_submitted == 0."""
    if isinstance(obj, bool) or obj is None or isinstance(obj, str):
        return
    if isinstance(obj, int):
        if key_name == "qpu_jobs_submitted":
            if path_label == "v3_extensions/experiments/h5_heron_v3/RESULTS.json":
                assert obj == 1, f"Expected exactly 1 owner-authorized H5 QPU job at {path_label}, got {obj}"
                pref_p = V3_ROOT / "experiments" / "h5_heron_v3" / "PREFLIGHT.json"
                assert pref_p.is_file(), "Missing H5 PREFLIGHT.json for H5 RESULTS.json"
                assert json.loads(pref_p.read_text(encoding="utf-8")).get("qpu_jobs_submitted") == 0
            else:
                assert obj == 0, f"Forbidden nonzero qpu_jobs_submitted={obj} at {path_label}"
        return
    if isinstance(obj, float):
        assert math.isfinite(obj), f"Non-finite float {obj!r} at {path_label}:{key_name}"
        k_low = key_name.lower()
        is_physical_fidelity = (
            "fidelity" in k_low
            and not any(
                skip in k_low
                for skip in (
                    "delta",
                    "diff",
                    "rom",
                    "ci95",
                    "ci90",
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
                    "shift",
                    "drop",
                    "shed",
                    "ratio",
                    "slope",
                )
            )
        )
        if is_physical_fidelity:
            assert 0.0 <= obj <= 1.0, f"Unphysical fidelity {obj} at {path_label}:{key_name}"
        return
    if isinstance(obj, dict):
        for k, v in obj.items():
            _walk_finite_fidelity_and_qpu(v, path_label=path_label, key_name=str(k))
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            _walk_finite_fidelity_and_qpu(item, path_label=f"{path_label}[{idx}]", key_name=key_name)


def test_dequint_v3_init_ast_zero_eager_imports_and_constants() -> None:
    """Contract Section 2: v3_extensions/dequint_v3/__init__.py MUST have ZERO eager imports."""
    init_path = V3_ROOT / "dequint_v3" / "__init__.py"
    assert init_path.is_file(), f"Missing {init_path}"

    tree = ast.parse(init_path.read_text(encoding="utf-8"), filename=str(init_path))
    disallowed_imports: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            disallowed_imports.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if not (node.module == "__future__" and all(a.name == "annotations" for a in node.names)):
                disallowed_imports.append(f"from {node.module} import {[a.name for a in node.names]}")
    assert disallowed_imports == [], f"Disallowed imports in dequint_v3/__init__.py: {disallowed_imports}"

    # Verify literal contract constants
    assert __version__ == "3.0.0"
    assert V3_SCHEMA_VERSION == "3.0"
    assert DEV_SEEDS == tuple(range(1001, 1011))
    assert CONFIRM_SEEDS == tuple(range(2001, 2021))
    assert SCALE_CONFIRM_SEEDS == tuple(range(2001, 2013))
    assert set(WAVE8_CRITIQUES.keys()) == {"R-NPJ-1", "R-NPJ-2", "R-NPJ-3", "R-NPJ-4", "R-NPJ-5"}
    assert {"EC-1", "EC-2", "EC-3", "EC-4", "EC-5", "EC-6", "EC-7a", "EC-7b"} <= set(EVIDENCE_CLASSES.keys())

    # Subprocess verification: importing dequint_v3 loads ZERO heavy or submodule dependencies
    code = (
        "import json, sys, dequint_v3; "
        "forbidden = ("
        "'numpy','scipy','stim','pymatching','simpy','qiskit','sequence','dequint','dequint_v2',"
        "'dequint_v3.r1_photon_indistinguishability','dequint_v3.r2_kstage_tile_scaling',"
        "'dequint_v3.r3_decoded_qec_mwpm','dequint_v3.r4_cryo_rf_nonideal',"
        "'dequint_v3.r5_simpy_native_crossval'"
        "); "
        "leaked = sorted(m for m in sys.modules if any(m == f or m.startswith(f + '.') for f in forbidden)); "
        "print(json.dumps({'version': dequint_v3.__version__, 'leaked': leaked}))"
    )
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    out = subprocess.check_output([sys.executable, "-B", "-c", code], text=True, env=env)
    payload = json.loads(out)
    assert payload["version"] == "3.0.0"
    assert payload["leaked"] == [], f"Eager imports leaked via dequint_v3.__init__: {payload['leaked']}"


def test_zero_banlist_contamination_in_v3_sources_scripts_and_summaries() -> None:
    targets = [
        *sorted((V3_ROOT / "dequint_v3").rglob("*.py")),
        *sorted((V3_ROOT / "scripts").rglob("*.py")),
        *sorted((V3_ROOT / "experiments").rglob("*SUMMARY*.md")),
    ]
    assert len(targets) >= 9, f"Expected all v3 modules and runner scripts to exist, found {len(targets)}"
    violations: dict[str, list[str]] = {}
    for file_path in targets:
        hits = _scan_banlist(file_path.read_text(encoding="utf-8"))
        if hits:
            violations[file_path.relative_to(REPO_ROOT).as_posix()] = hits
    assert violations == {}, f"BAN-01..BAN-14 contamination in v3_extensions: {violations}"


def test_zero_pyc_files_outside_venv() -> None:
    scan_dirs = [
        REPO_ROOT / "src",
        REPO_ROOT / "scripts",
        REPO_ROOT / "tests",
        REPO_ROOT / "experiments",
        V3_ROOT,
    ]
    pyc_files = []
    for root in scan_dirs:
        if root.exists():
            pyc_files.extend(str(p) for p in root.rglob("*.pyc"))
    assert pyc_files == [], f"Found forbidden .pyc files outside .venv/: {pyc_files[:20]}"


def test_v3_source_data_sha256_manifest_verified() -> None:
    assert SOURCE_DATA_SHA_FILE.is_file(), "Missing Source_Data/SHA256SUMS.txt"
    entries = [l.strip() for l in SOURCE_DATA_SHA_FILE.read_text(encoding="utf-8").splitlines() if l.strip()]
    assert len(entries) >= 8
    for line in entries:
        expected, rel = line.split("  ", 1)
        target = REPO_ROOT / "Source_Data" / rel.strip()
        assert target.is_file(), f"Missing Source_Data entry: {rel}"
        assert _sha256_file(target) == expected.strip(), f"SHA mismatch on {rel}"


@pytest.mark.parametrize("study,companion_json,summary_md", V3_CONFIRM_STUDIES)
def test_v3_confirmatory_study_artifacts_satisfy_contracts(
    study: str, companion_json: str, summary_md: str
) -> None:
    """Validate all 5 Wave 8 confirm bundles: strict JSON (no NaN/Inf), physical fidelities,
    schema_version='3.0', single-EC segregation, all-offered denominators, qpu_jobs_submitted=0,
    resource_leaks=0, and exact receipt SHA-256 hashes."""
    study_dir = V3_ROOT / "experiments" / study
    confirm_dir = study_dir / "confirm"
    assert confirm_dir.is_dir(), f"Missing confirm directory: {confirm_dir}"
    assert (study_dir / summary_md).is_file(), f"Missing study summary markdown: {study_dir / summary_md}"

    required_files = [
        "PREFLIGHT_FREEZE.json",
        "raw_runs.jsonl",
        "summary.csv",
        "contrasts.json",
        "receipt.json",
        companion_json,
    ]
    for fname in required_files:
        assert (confirm_dir / fname).is_file(), f"Missing required v3 artifact: {confirm_dir / fname}"

    # 1. PREFLIGHT_FREEZE.json
    preflight = _load_json_no_nan(confirm_dir / "PREFLIGHT_FREEZE.json")
    _walk_finite_fidelity_and_qpu(preflight, path_label=f"{study}/PREFLIGHT_FREEZE.json")
    assert preflight.get("schema_version") == V3_SCHEMA_VERSION
    assert preflight.get("qpu_jobs_submitted") == 0
    ecs = preflight.get("evidence_classes", [])
    assert len(ecs) >= 1 and all(ec in EVIDENCE_CLASSES for ec in ecs)
    if "frozen_v2_baseline_sha256" in preflight:
        assert len(str(preflight["frozen_v2_baseline_sha256"])) == 64
    if "frozen_baseline_sha256" in preflight:
        assert len(str(preflight["frozen_baseline_sha256"])) == 64

    # 2. receipt.json & artifact SHA-256 verification
    receipt = _load_json_no_nan(confirm_dir / "receipt.json")
    _walk_finite_fidelity_and_qpu(receipt, path_label=f"{study}/receipt.json")
    assert receipt.get("ok") is True
    assert receipt.get("resource_leaks") == 0
    assert receipt.get("qpu_jobs_submitted") == 0
    assert int(receipt.get("total_runs", 0)) > 0
    for rel_name, expected_sha in receipt.get("artifact_sha256s", {}).items():
        candidates = [confirm_dir / rel_name, study_dir / rel_name, V3_ROOT / rel_name, REPO_ROOT / rel_name]
        target = next((c for c in candidates if c.is_file()), None)
        assert target is not None, f"Receipt references missing file {rel_name!r} in {study}"
        assert _sha256_file(target) == expected_sha, f"Receipt SHA mismatch on {target}"

    # 3. contrasts.json: segregated Evidence Classes (zero cross-class pooling!)
    contrasts_doc = _load_json_no_nan(confirm_dir / "contrasts.json")
    _walk_finite_fidelity_and_qpu(contrasts_doc, path_label=f"{study}/contrasts.json")
    assert contrasts_doc.get("schema_version") == V3_SCHEMA_VERSION
    c_list = contrasts_doc.get("contrasts", [])
    assert len(c_list) > 0, f"Empty contrasts list in {study}"
    for c in c_list:
        ec = c.get("evidence_class")
        assert ec in EVIDENCE_CLASSES, (
            f"Invalid or cross-class pooled evidence_class {ec!r} in {study} contrast {c.get('contrast_id')}"
        )
        p_val = c.get("wilcoxon_p")
        if p_val is not None:
            assert 0.0 <= float(p_val) <= 1.0
        h_val = c.get("holm_p_adj")
        if h_val is not None:
            assert 0.0 <= float(h_val) <= 1.0
            if p_val is not None:
                assert float(h_val) >= float(p_val) - 1e-12

    # 4. Companion EC-1/EC-2/EC-5/EC-6/EC-4 JSON
    companion = _load_json_no_nan(confirm_dir / companion_json)
    _walk_finite_fidelity_and_qpu(companion, path_label=f"{study}/{companion_json}")

    # 5. raw_runs.jsonl: strict finite parse, single EC, zero leaks, all-offered denominators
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
        _walk_finite_fidelity_and_qpu(row, path_label=f"{study}/raw_runs.jsonl:{line_idx + 1}")
        assert row.get("evidence_class") in EVIDENCE_CLASSES, (
            f"Invalid evidence_class {row.get('evidence_class')!r} in {study}/raw_runs.jsonl:{line_idx + 1}"
        )
        assert row.get("resource_leaks", 0) == 0

        if "offered" in row and "terminal_partition" in row and isinstance(row["terminal_partition"], dict):
            offered = int(row["offered"])
            part = row["terminal_partition"]
            assert sum(int(v) for v in part.values()) == offered, (
                f"All-offered denominator mismatch in {study} run {row.get('run_id')}: sum({part}) != {offered}"
            )
            if "completed" in row:
                assert int(row["completed"]) <= offered
            if "quality_qualified" in row and "completed" in row:
                assert int(row["quality_qualified"]) <= int(row["completed"])

        if study == "r3_decoded_qec_v3":
            assert row.get("capacity_violations", 0) == 0
            assert row.get("illegal_cross_core_cx", 0) == 0

    # 6. summary.csv: zero NaN/Inf strings
    with (confirm_dir / "summary.csv").open("r", encoding="utf-8", newline="") as fh:
        csv_rows = list(csv.DictReader(fh))
        assert len(csv_rows) > 0, f"Empty summary.csv in {study}"
        for r_idx, r in enumerate(csv_rows):
            for col, cell in r.items():
                if cell is None:
                    continue
                norm = cell.strip().lower()
                assert norm not in {"nan", "inf", "-inf", "+inf", "infinity", "-infinity"}, (
                    f"Non-finite token {cell!r} in {study}/summary.csv row {r_idx} col {col}"
                )


def test_every_json_under_v3_experiments_strict_finite_and_zero_qpu_jobs() -> None:
    exp_root = V3_ROOT / "experiments"
    json_files = sorted(exp_root.rglob("*.json")) if exp_root.exists() else []
    assert len(json_files) >= 20, f"Expected all Wave 8 confirm JSON artifacts, found {len(json_files)}"
    for jf in json_files:
        payload = _load_json_no_nan(jf)
        _walk_finite_fidelity_and_qpu(payload, path_label=jf.relative_to(REPO_ROOT).as_posix())
