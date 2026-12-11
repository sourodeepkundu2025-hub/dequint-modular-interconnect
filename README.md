# DEQUINT: Visibility-Aware Phase-Aligned Entanglement Purification for Fault-Tolerant Modular Quantum Interconnects

Official open-source companion code, confirmatory simulation records, decoded surface-code benchmarks, sanitized single-chip superconducting dynamic-circuit measurements, Source Data tables, and programmatic vector figure generators accompanying:

> **Visibility-aware phase-aligned entanglement purification for fault-tolerant modular quantum interconnects**  
> Sourodeep Kundu and Anindita Kundu*  
> School of Computer Science and Engineering (SCOPE), Vellore Institute of Technology (VIT), Vellore, Tamil Nadu, 632014, India  
> *Correspondence: `anindita.kundu@vit.ac.in`

---

## Repository Map

| Directory / File | Contents |
| :--- | :--- |
| `src/dequint_v2/` | Core modular interconnect engines: coherence-budgeted adaptive purification & admission gating (`h1_adaptive_purification.py`), equal-capacity tiled BSM switching (`h2_hybrid_bsm.py`), forced-cut multi-core JPRT compilation (`h3_multicore_compiler.py`), plane-separated FDMA wireless & cryogenic feasibility envelope (`h4_winoc_crossover.py`), and paired workload-clustered Holm--Bonferroni statistics (`stats_protocol.py`). |
| `v3_extensions/dequint_v3/` | Extended physical-layer & verification modules: microscopic Barrett--Kok finite-visibility HOM / dark-count channels & phase-aligned DEJMPS (`r1_microscopic_photon_purification.py`), multi-depth $k=2\text{--}8$ tile scaling (`r2_kstage_tile_scaling.py`), Stim 1.16.0 / PyMatching 2.4.0 decoded hook-safe surface-code QEC (`r3_decoded_qec_mwpm.py`), 4 K Callen--Welton 60 GHz RF link budget (`r4_cryo_rf_nonideal.py`), zero-import Pure-SimPy discrete-event re-implementation & native photonic SeQUeNCe checks (`r5_simpy_native_crossval.py`), symmetric fairness & explicit-ancilla Cat-entangler QEC controls (`r6_g6_fairness_controls.py`), and single-chip IBM Heron r2 (`ibm_kingston`) dynamic-circuit preflight/analysis (`h5_heron_qpu_primitive.py`). |
| `scripts/` & `v3_extensions/scripts/` | Deterministic drivers reproducing all held-out confirmation sweeps (`13,133` simulation runs across non-pooled domains plus the `108`-circuit counterbalanced IBM Heron r2 verification batch). |
| `tests/` & `v3_extensions/tests/` | Automated regression, negative-control, algebraic, Choi/density-matrix, and data-integrity test suites (`329` self-contained public tests matching the `330` co-design foundry test contracts; reference baseline tests live in [`dequint-research`](https://github.com/sourodeepkundu2025-hub/dequint-research)). |
| `experiments/` & `v3_extensions/experiments/` | Archived held-out confirmation outputs (`PREFLIGHT_FREEZE.json`, `raw_runs.jsonl`, `summary.csv`, `contrasts.json`, `receipt.json`), sanitized single-chip `ibm_kingston` endpoint counts (`v3_extensions/experiments/h5_heron_v3/RESULTS.json`), and cryptographic provenance receipts. |
| `Source_Data/` | Machine-readable CSV plotting tables backing Main Figs. 3--6, Supplementary Figs. S1--S3, and the single-chip IBM Heron r2 hardware table (`Source_Data_Table_Heron_r2.csv`), with `README.txt` and `SHA256SUMS.txt`. |
| `figure_generators/` | Programmatic Matplotlib (`generate_figures.py`) and TikZ (`build_tikz_figures.py`) vector figure scripts driven directly from frozen JSON/CSV artifacts. |
| `SHA256SUMS.txt` | Cryptographic SHA-256 checksums covering all `Source_Data` tables and confirmatory experiment receipts/summaries. |

---

## Key Scientific Scope & Verification Boundaries

- **Non-Pooled Evidence Domains:** Closed-form analytical proofs, exact Qiskit density-matrix/Choi checks (`499` primitive checks), discrete-event network sweeps, native photonic component checks, Stim/PyMatching circuit-level QEC decoding ($d=3,5,7$, $r=d$ rounds), literature-anchored cryogenic/RF analytical envelopes ($\mathrm{TRL} \le 4$), and single-chip superconducting dynamic-circuit measurements are kept strictly segregated without cross-domain pooling.
- **Discrete-Event Re-Implementation Scope:** `v3_extensions/dequint_v3/r5_simpy_native_crossval.py` provides a zero-import Pure-SimPy (`simpy==4.1.1`) re-implementation of the shared physical and medium-access equations (code- and event-kernel-level verification, not model-level independence from NetSquid/QuISP), complemented by upstream native photonic `SeQUeNCe 1.3.0` checks scoped strictly to single-link heralding and wired raw mesh transport.
- **Single-Chip Superconducting Hardware Scope:** `v3_extensions/experiments/h5_heron_v3/RESULTS.json` archives sanitized endpoint counts from a single `108`-circuit counterbalanced interleaved batch (`165,888` shots) on `ibm_kingston` (IBM Heron r2) verifying **on-chip dynamic Cat-entangler feed-forward only** against a matched unitary SWAP-chain control (never substituting for distributed optical BSMs or cryogenic wireless links). Job identifiers are archived solely as SHA-256 digests (`job_id_sha256`); zero account credentials or CRNs are stored.

---

## Quick-Start Reproduction (Python 3.12)

```bash
python -m venv .venv
# Activate .venv, then install exact dependencies:
pip install -r requirements.txt

# Install pinned upstream SeQUeNCe v1.3.0 (commit 88f92cca8aaa6dbf82bccc6a759465120afbdd34):
git clone https://github.com/sequence-toolbox/SeQUeNCe.git third_party/SeQUeNCe
git -C third_party/SeQUeNCe checkout 88f92cca8aaa6dbf82bccc6a759465120afbdd34
pip install --no-deps -e third_party/SeQUeNCe

# Run the complete automated verification suite (zero bytecode debris, headless Matplotlib):
PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 MPLBACKEND=Agg \
  PYTHONPATH=src:v3_extensions python -B -m pytest tests v3_extensions/tests -q
```

On Windows PowerShell 5.1:
```powershell
$env:PYTHONDONTWRITEBYTECODE="1"
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD="1"
$env:MPLBACKEND="Agg"
$env:PYTHONPATH="src;v3_extensions"
python -B -m pytest tests v3_extensions/tests -q
```

---

## Baseline Reference Repository

The frozen reference baseline (`1,258` baseline records, `472` exact primitive checks, `292` baseline framework tests) is archived separately at [`sourodeepkundu2025-hub/dequint-research`](https://github.com/sourodeepkundu2025-hub/dequint-research).

## License

Released under the [MIT License](LICENSE).
