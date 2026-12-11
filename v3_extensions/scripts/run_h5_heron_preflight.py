"""Generate frozen H5 Heron r2 PREFLIGHT.json & ISA.json (qpu_jobs_submitted = 0)."""
from __future__ import annotations
import json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "v3_extensions"))
sys.path.insert(0, str(ROOT / "src"))

from dequint_v3.h5_heron_qpu_primitive import build_counterbalanced_h5_manifest

def main() -> int:
    out_dir = ROOT / "v3_extensions" / "experiments" / "h5_heron_v3"
    out_dir.mkdir(parents=True, exist_ok=True)
    preflight, isa = build_counterbalanced_h5_manifest(
        shots=1536, backend_name="ibm_kingston", quota_remaining_seconds=508.0
    )
    (out_dir / "PREFLIGHT.json").write_text(json.dumps(preflight, indent=2) + "\n", encoding="utf-8")
    (out_dir / "ISA.json").write_text(json.dumps(isa, indent=2) + "\n", encoding="utf-8")
    print(
        f"H5_PREFLIGHT_WRITTEN n={preflight['num_circuits']} shots={preflight['shots_per_circuit']} "
        f"est_s={preflight['estimated_qpu_seconds']} max_tvd={preflight['max_tvd']:.3e} "
        f"mut_tvd={preflight['mutation_drop_z_check']['observed_mutation_tvd']} "
        f"isa_sha={preflight['isa_bundle_sha256'][:16]}"
    )
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
