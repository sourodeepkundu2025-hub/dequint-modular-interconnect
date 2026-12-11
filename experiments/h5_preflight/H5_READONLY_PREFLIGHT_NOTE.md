# H5 Optional Read-Only Preflight Note — IBM Heron r2 Dynamic-Circuit Primitive Check (`EC-7a`)

- **Document Role:** Strictly Read-Only, Owner-Gated Hardware Feasibility & Preflight Design Note
- **Evidence Class:** **`EC-7a`** (*Optional Superconducting Dynamic-Circuit Primitive Check*)
- **Hardware Execution Status:** **`qpu_jobs_submitted = 0`** (zero quantum jobs compiled for submission, queued, or executed)
- **Readiness Bound:** Simulation and analytical models in H1–H4 remain `TRL <= 4`; any future execution of H5 remains strictly scoped to **`EC-7a`** monolithic superconducting mid-circuit feed-forward primitives and **never** substitutes for distributed optical Barrett–Kok BSMs or cryogenic WiNoC hardware (`EC-7b`, out of scope).

---

## 1. Strict Evidence-Class Boundary (`EC-7a` vs. `EC-7b`)

A monolithic superconducting processor (IBM Heron r2 heavy-hex lattice) does **not** possess inter-module photonic Barrett–Kok Bell-state analyzers, telecom-band Er-ion optical memories, or cryogenic mm-wave WiNoC transceivers. Accordingly:

1. **What `EC-7a` Can Validate:** Whether real-time classical mid-circuit measurement (`measure_2`) and conditional feed-forward (`if_else`) implementing Cat-entangler telegate and midpoint-rendezvous dynamic teleportation preserve phase-sensitive $\{X, Y, Z\}$ correlations across heavy-hex distances $d \in \{2, 4, 6\}$ relative to a matched unitary SWAP-chain CNOT baseline (directly extending `baumer2024prxquantum` and `carreravazquez2024nature`).
2. **What `EC-7a` Cannot Validate:** Distributed optical entanglement heralding, silicon-photonic MZI switch insertion loss, cryogenic 4 K vs. 20 mK thermal budgets, or multi-channel FDMA/CDMA WiNoC MAC contention. Those domains remain governed strictly by `EC-1` through `EC-6` (and `EC-7b` is explicitly declared out of scope).
3. **Manuscript Independence Rule:** The upgraded DEQUINT manuscript is engineered to be **100% submission-ready on Pillars H1–H4 (`EC-1`–`EC-6`) alone** with `qpu_jobs_submitted = 0`. H5 is strictly an optional, owner-authorized silicon addendum contingent on full Gate 4 approval.

---

## 2. Cached Read-Only Heron r2 Telemetry Summary (`qpu_jobs_submitted = 0`)

Inspected strictly read-only from the archived telemetry snapshot (`quantum-nnc-research/experiments/p2_heron_probe/LIVE_3QPU_TELEMETRY.json`, fetched `2026-11-29T02:16:06Z`, `read_only_telemetry = true`, `qpu_jobs_submitted = 0`; zero credentials or API tokens inspected or logged):

| Backend (156q Heron r2) | Version | `dt` (ns) | Median `cz` Error (`dur`) | Median `measure_2` Error (`dur`) | Median `T1` (µs) | Median `T2` (µs) | Preflight Suitability |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **`ibm_kingston`** | `1.0.0` | `4.0` | **`0.00181`** (`68.0 ns`) | **`0.00952`** (`1,380 ns`) | **`272.5`** | **`138.3`** | **Primary candidate** (lowest `cz` & `measure_2` error, longest `T2`) |
| **`ibm_fez`** | `1.3.37` | `4.0` | `0.00254` (`68.0 ns`) | `0.01343` (`1,340 ns`) | `129.9` | `95.1` | Backup candidate (fastest `measure_2`) |
| **`ibm_marrakesh`** | `1.0.21` | `4.0` | `0.00277` (`68.0 ns`) | `0.02234` (`1,884 ns`) | — | — | Secondary backup (higher `measure_2` error) |

- **Native Dynamic-Circuit Operations Confirmed:** `cz`, `delay`, `if_else`, `measure`, `measure_2`, `measure_reset`, `reset`, `rz`, `sx`, `x`.
- **Quota Accounting (Read-Only Snapshot):** `usage_limit_seconds = 600 s`; `usage_consumed_seconds_before = usage_consumed_seconds_after = 145 s` in the `2026-11-29` snapshot (`~226 s` remaining free-tier quota recorded at prior dynamic-circuit studies Checkpoint 14). A fresh read-only `service.usage()` check is mandatory immediately prior to any owner-authorized submission.

---

## 3. Compact Preregistered Protocol (`EXP-DEQ-05`, `<= 20 s` QPU Budget)

To fit cleanly inside a **`<= 20 s`** QPU execution budget (hard budget ceiling `20 s`, zero auto-retries):

- **Three Matched Primitive Arms (Identical Pinned Heavy-Hex Qubit Chain):**
  1. **`swap_chain_cnot`:** Unitary SWAP-chain CNOT routing control and target across $d$ heavy-hex edges (3 CZ per SWAP, zero mid-circuit measurement).
  2. **`telegate_cat_dynamic`:** Cat-entangler dynamic telegate CNOT using `measure_2` + real-time classical `if_else` Pauli-$X$ and Pauli-$Z$ feed-forward corrections (`baumer2024prxquantum`).
  3. **`rendezvous_midpoint_dynamic`:** Two-sided midpoint dynamic teleportation meeting at center index $\lfloor d/2 \rfloor$ with local native `cz` + conditional feed-forward.
- **Factor Grid (108 Circuits Total):**
  - Heavy-hex chain distances: $d \in \{2, 4, 6\}$ (`3`, `5`, `7` qubits along the lowest-error contiguous heavy-hex chain selected offline from fresh calibration telemetry).
  - Phase-sensitive input probes (`4` states spanning $Z$, $X$, and $Y$ bases to catch dropped-$Z$ / phase-flip errors identically to H3 Choi mutation checks): $\{|00\rangle, |10\rangle, |+0\rangle, |+i, +\rangle\}$.
  - Informationally diagnostic Pauli measurement bases (`3` bases): $\{X, Y, Z\}$ on both logical endpoint qubits.
  - Total circuits: $3\text{ arms} \times 3\text{ distances} \times 4\text{ probes} \times 3\text{ bases} = \mathbf{108\text{ circuits}}$.
  - Shot count: `2,048` shots per circuit (`221,184` total shots across `1` batched `SamplerV2` pub) $\implies$ estimated QPU execution time **`14–18 s`** (strictly within the **`<= 20 s`** QPU budget).
- **Phase-Sensitive Choi / Process Witness Estimands:**
  - Compare reconstructed two-qubit Pauli transfer correlations $\langle P_a \otimes P_b \rangle$ across $\{X, Y, Z\}^{\otimes 2}$ against exact ideal CNOT predictions (`0` dropped-$Z$ blind spots), reporting finite-shot ideal reference ceilings alongside observed hardware contrasts via `dequint_v2.stats` clustered bootstrap intervals.

---

## 4. Mandatory 5-Stage Pre-Submission Gate (Not Yet Triggered)

No IBM Quantum job may be submitted unless ALL five gates pass sequentially:

1. **Stage 1 — Fresh Read-Only Telemetry (`0` jobs):** Re-query `ibm_kingston` / `ibm_fez` calibration & `service.usage()` confirming operational status and remaining quota $\ge 40\,\text{s}$ (`2\times` safety margin over the `<= 20 s` budget).
2. **Stage 2 — Frozen Native-ISA Compilation & Exact Noiseless Verification:** Compile all `108` circuits strictly to native Heron r2 ISA (`optimization_level=0`, fixed physical layout) and verify noiseless Qiskit `AerSimulator` TVD `<= 1e-10` against ideal CNOT amplitudes AND mutation rejection (`mutate_drop_z=True` fails loudly with TVD `> 0.25`).
3. **Stage 3 — Automated Preflight Audit:** Run read-only preflight audit verifying zero dynamic-circuit syntax errors, `max_circuits <= 108`, `estimated_qpu_seconds <= 20.0`, and SHA-256 circuit freeze.
4. **Stage 4 — Blind Gate 4 Authorization:** Independent blind reviewer confirms H1–H4 pass Gate 4 and sets `qpu_submission_authorized = true`.
5. **Stage 5 — Explicit Owner Approval:** Project owner explicitly authorizes QPU quota spend prior to executing the single `<= 20 s` batched submission.

Until Stages 1–5 are completed, **`qpu_jobs_submitted` remains strictly `0`**.
