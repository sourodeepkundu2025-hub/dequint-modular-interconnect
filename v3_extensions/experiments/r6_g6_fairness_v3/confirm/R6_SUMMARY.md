# R6 Summary — Gate 6 Round-2 Symmetric Fairness Controls & Code-Parity Closure (`confirm`)

- **Study ID:** `EXP-NPJ-06-G6-FAIRNESS` | **Schema Version:** `3.0` | **Wall Time:** `295.78 s`
- **Symmetric H3 Runs (`EC-5`):** `2496` (`0` capacity violations, `0` illegal cross-core CX, `0` resource leaks, `qpu_jobs_submitted = 0`)
- **Evidence Classes (Strictly Non-Pooled):** `EC-1` (`d*` analytical formula) | `EC-3` (R1 registered DEJMPS contrasts & SeQUeNCe `NonIdealHybridClassicalFabric` DES) | `EC-5` (Symmetric H3 compiler controls & Explicit-Ancilla Cat-Entangler Stim MWPM).

---

## 1. `G6-SYS-1` (P0) — Symmetric Initial-Partitioner Decomposition (`balanced_kl` vs `burst_hypergraph`, `all_to_all`)

Every arm within Arm Set A receives the identical `balanced_kl` initial partition; every arm within Arm Set B receives the identical `burst_hypergraph` initial partition (`W=4, B_max=4, m_loc=2`, `n=20` primary / `n=12` scale-stress).

### 1A. Mean EPR Pairs Across All 10 Symmetric-Partition Arms

| Cell (`n`) | `SH(KL)` | `TL(KL)` | `NB(KL)` | `NR(KL)` | `JF(KL)` | `SH(BH)` | `TL(BH)` | `NB(BH)` | `NR(BH)` | `JF(BH)` |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `qft_16` (`20`) | 527.9 | 256.0 | 126.2 | 120.0 | 93.0 | 535.6 | 256.0 | 99.0 | 64.0 | 64.0 |
| `qaoa_16_3reg` (`20`) | 88.6 | 43.2 | 32.5 | 21.1 | 20.2 | 88.9 | 43.6 | 32.2 | 21.3 | 20.4 |
| `ghz_16` (`20`) | 6.0 | 3.0 | 3.0 | 3.0 | 3.0 | 6.0 | 3.0 | 3.0 | 3.0 | 3.0 |
| `ghz_32` (`20`) | 40.0 | 20.0 | 20.0 | 20.0 | 20.0 | 40.0 | 20.0 | 20.0 | 20.0 | 20.0 |
| `surface_d3_r3` (`20`) | 59.8 | 24.0 | 24.0 | 21.0 | 21.0 | 59.8 | 24.0 | 24.0 | 21.0 | 21.0 |
| `surface_d5_r3` (`20`) | 360.0 | 180.0 | 171.0 | 177.8 | 174.4 | 348.0 | 174.0 | 165.0 | 167.3 | 166.4 |
| `qft_24` (`12`) | 2808.0 | 1404.0 | 406.2 | 708.0 | 396.5 | 2892.0 | 1446.0 | 383.2 | 497.0 | 358.9 |
| `qaoa_24_3reg` (`12`) | 170.0 | 85.0 | 47.9 | 41.8 | 38.3 | 168.7 | 84.3 | 47.6 | 40.9 | 37.9 |
| `qft_16_tight` (`12`) | 1024.0 | 256.0 | 232.1 | 120.0 | 117.4 | 1024.0 | 256.0 | 219.0 | 64.0 | 64.0 |

### 1B. Clean Three-Way Causal EPR Decomposition (20k Clustered Bootstrap 95% CI & Holm-Bonferroni)

| Cell | (i) Partitioner `JF(BH) vs JF(KL)` | Holm $p$ | (ii-KL) Runtime Burst `JF(KL) vs NB(KL)` | Holm $p$ | (ii-BH) Runtime Burst `JF(BH) vs NB(BH)` | Holm $p$ | (iii-KL) Rendezvous `JF(KL) vs NR(KL)` | Holm $p$ | (iii-BH) Rendezvous `JF(BH) vs NR(BH)` | Holm $p$ | Fair KL `JF(KL) vs TL(KL)` | Fair BH `JF(BH) vs TL(BH)` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `qft_16` | -31.18% (-29.0) | 5.722e-05 | -26.28% (-33.1) | 6.294e-04 | -35.39% (-35.0) | 2.289e-05 | -22.50% (-27.0) | 1.907e-04 | +0.00% (+0.0) | 1.0000 | -63.67% | -75.00% |
| `qaoa_16_3reg` | +0.74% (+0.1) | 1.0000 | -37.75% (-12.2) | 2.289e-05 | -36.90% (-11.9) | 2.289e-05 | -4.49% (-0.9) | 0.0022 | -4.46% (-0.9) | 0.0022 | -53.24% | -53.33% |
| `ghz_16` | +0.00% (+0.0) | 1.0000 | +0.00% (+0.0) | 1.0000 | +0.00% (+0.0) | 1.0000 | +0.00% (+0.0) | 1.0000 | +0.00% (+0.0) | 1.0000 | +0.00% | +0.00% |
| `ghz_32` | +0.00% (+0.0) | 1.0000 | +0.00% (+0.0) | 1.0000 | +0.00% (+0.0) | 1.0000 | +0.00% (+0.0) | 1.0000 | +0.00% (+0.0) | 1.0000 | +0.00% | +0.00% |
| `surface_d3_r3` | +0.00% (+0.0) | 1.0000 | -12.50% (-3.0) | 2.289e-05 | -12.50% (-3.0) | 2.289e-05 | +0.00% (+0.0) | 1.0000 | +0.00% (+0.0) | 1.0000 | -12.50% | -12.50% |
| `surface_d5_r3` | -4.61% (-8.1) | 5.722e-05 | +2.02% (+3.5) | 2.289e-05 | +0.85% (+1.4) | 0.2228 | -1.91% (-3.4) | 6.866e-05 | -0.54% (-0.9) | 8.392e-05 | -3.08% | -4.37% |
| `qft_24` | -9.48% (-37.6) | 0.0146 | -2.38% (-9.7) | 0.4697 | -6.33% (-24.2) | 0.1279 | -44.00% (-311.5) | 0.0029 | -27.78% (-138.1) | 0.0029 | -71.76% | -75.18% |
| `qaoa_24_3reg` | -1.09% (-0.4) | 1.0000 | -20.00% (-9.6) | 0.0029 | -20.32% (-9.7) | 0.0029 | -8.37% (-3.5) | 0.0073 | -7.33% (-3.0) | 0.0029 | -54.90% | -55.04% |
| `qft_16_tight` | -45.49% (-53.4) | 0.0073 | -49.41% (-114.7) | 0.0029 | -70.78% (-155.0) | 0.0029 | -2.15% (-2.6) | 0.3525 | +0.00% (+0.0) | 1.0000 | -54.13% | -75.00% |

### 1C. Honestly Disclosed Neutral / Negative Decomposition Cells

| Cell | Contrast (`Arm A vs Arm B`) | Mean A | Mean B | Delta EPR [95% CI] | RoM | Holm $p$ | Class |
| :--- | :--- | ---: | ---: | :---: | ---: | :---: | :--- |
| `ghz_16` | `jprt_full@bh@all_to_all` vs `jprt_full@kl@all_to_all` | 3.0 | 3.0 | +0.00 [+0.00, +0.00] | +0.00% | 1.0000 | `exact_tie` |
| `ghz_16` | `jprt_full@kl@all_to_all` vs `jprt_no_burst@kl@all_to_all` | 3.0 | 3.0 | +0.00 [+0.00, +0.00] | +0.00% | 1.0000 | `exact_tie` |
| `ghz_16` | `jprt_full@bh@all_to_all` vs `jprt_no_burst@bh@all_to_all` | 3.0 | 3.0 | +0.00 [+0.00, +0.00] | +0.00% | 1.0000 | `exact_tie` |
| `ghz_16` | `jprt_full@kl@all_to_all` vs `jprt_no_rendezvous@kl@all_to_all` | 3.0 | 3.0 | +0.00 [+0.00, +0.00] | +0.00% | 1.0000 | `exact_tie` |
| `ghz_16` | `jprt_full@bh@all_to_all` vs `jprt_no_rendezvous@bh@all_to_all` | 3.0 | 3.0 | +0.00 [+0.00, +0.00] | +0.00% | 1.0000 | `exact_tie` |
| `ghz_16` | `jprt_full@kl@all_to_all` vs `telegate_only_static@kl@all_to_all` | 3.0 | 3.0 | +0.00 [+0.00, +0.00] | +0.00% | 1.0000 | `exact_tie` |
| `ghz_16` | `jprt_full@bh@all_to_all` vs `telegate_only_static@bh@all_to_all` | 3.0 | 3.0 | +0.00 [+0.00, +0.00] | +0.00% | 1.0000 | `exact_tie` |
| `ghz_32` | `jprt_full@bh@all_to_all` vs `jprt_full@kl@all_to_all` | 20.0 | 20.0 | +0.00 [+0.00, +0.00] | +0.00% | 1.0000 | `exact_tie` |
| `ghz_32` | `jprt_full@kl@all_to_all` vs `jprt_no_burst@kl@all_to_all` | 20.0 | 20.0 | +0.00 [+0.00, +0.00] | +0.00% | 1.0000 | `exact_tie` |
| `ghz_32` | `jprt_full@bh@all_to_all` vs `jprt_no_burst@bh@all_to_all` | 20.0 | 20.0 | +0.00 [+0.00, +0.00] | +0.00% | 1.0000 | `exact_tie` |
| `ghz_32` | `jprt_full@kl@all_to_all` vs `jprt_no_rendezvous@kl@all_to_all` | 20.0 | 20.0 | +0.00 [+0.00, +0.00] | +0.00% | 1.0000 | `exact_tie` |
| `ghz_32` | `jprt_full@bh@all_to_all` vs `jprt_no_rendezvous@bh@all_to_all` | 20.0 | 20.0 | +0.00 [+0.00, +0.00] | +0.00% | 1.0000 | `exact_tie` |
| `ghz_32` | `jprt_full@kl@all_to_all` vs `telegate_only_static@kl@all_to_all` | 20.0 | 20.0 | +0.00 [+0.00, +0.00] | +0.00% | 1.0000 | `exact_tie` |
| `ghz_32` | `jprt_full@bh@all_to_all` vs `telegate_only_static@bh@all_to_all` | 20.0 | 20.0 | +0.00 [+0.00, +0.00] | +0.00% | 1.0000 | `exact_tie` |
| `qaoa_16_3reg` | `jprt_full@bh@all_to_all` vs `jprt_full@kl@all_to_all` | 20.4 | 20.2 | +0.15 [-0.15, +0.60] | +0.74% | 1.0000 | `negative_worse_epr` |
| `qaoa_24_3reg` | `jprt_full@bh@all_to_all` vs `jprt_full@kl@all_to_all` | 37.9 | 38.3 | -0.42 [-1.58, +0.75] | -1.09% | 1.0000 | `non_significant_reduction` |
| `qft_16` | `jprt_full@bh@all_to_all` vs `jprt_no_rendezvous@bh@all_to_all` | 64.0 | 64.0 | +0.00 [+0.00, +0.00] | +0.00% | 1.0000 | `exact_tie` |
| `qft_16_tight` | `jprt_full@kl@all_to_all` vs `jprt_no_rendezvous@kl@all_to_all` | 117.4 | 120.0 | -2.58 [-5.50, +0.42] | -2.15% | 0.3525 | `non_significant_reduction` |
| `qft_16_tight` | `jprt_full@bh@all_to_all` vs `jprt_no_rendezvous@bh@all_to_all` | 64.0 | 64.0 | +0.00 [+0.00, +0.00] | +0.00% | 1.0000 | `exact_tie` |
| `qft_24` | `jprt_full@kl@all_to_all` vs `jprt_no_burst@kl@all_to_all` | 396.5 | 406.2 | -9.67 [-32.58, +13.33] | -2.38% | 0.4697 | `non_significant_reduction` |
| `qft_24` | `jprt_full@bh@all_to_all` vs `jprt_no_burst@bh@all_to_all` | 358.9 | 383.2 | -24.25 [-43.83, -4.92] | -6.33% | 0.1279 | `non_significant_reduction` |
| `surface_d3_r3` | `jprt_full@bh@all_to_all` vs `jprt_full@kl@all_to_all` | 21.0 | 21.0 | +0.00 [+0.00, +0.00] | +0.00% | 1.0000 | `exact_tie` |
| `surface_d3_r3` | `jprt_full@kl@all_to_all` vs `jprt_no_rendezvous@kl@all_to_all` | 21.0 | 21.0 | +0.00 [+0.00, +0.00] | +0.00% | 1.0000 | `exact_tie` |
| `surface_d3_r3` | `jprt_full@bh@all_to_all` vs `jprt_no_rendezvous@bh@all_to_all` | 21.0 | 21.0 | +0.00 [+0.00, +0.00] | +0.00% | 1.0000 | `exact_tie` |
| `surface_d5_r3` | `jprt_full@kl@all_to_all` vs `jprt_no_burst@kl@all_to_all` | 174.4 | 171.0 | +3.45 [+3.15, +3.70] | +2.02% | 2.289e-05 | `negative_worse_epr` |
| `surface_d5_r3` | `jprt_full@bh@all_to_all` vs `jprt_no_burst@bh@all_to_all` | 166.4 | 165.0 | +1.40 [+0.20, +2.50] | +0.85% | 0.2228 | `negative_worse_epr` |

---

## 2. `G6-SYS-5` (P0) — Symmetric Intra-Core Topology Controls (`all_to_all` vs `line_1d` SABRE SWAPs)

| Cell | `ISC@kl@a2a` EPR / SWAPs / ms | `ISC@kl@1d` EPR / SWAPs / ms | `JF@kl@a2a` EPR / SWAPs / ms | `JF@kl@1d` EPR / SWAPs / ms | `JF@bh@1d` EPR / SWAPs / ms | Fair `a2a` `JF vs ISC` EPR | Fair `1d` `JF vs ISC` EPR |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `qft_16` | 527.9 / 0.0 / 13.31 | 527.8 / 158.0 / 13.27 | 93.0 / 0.0 / 2.69 | 93.4 / 72.3 / 2.72 | 64.0 / 33.1 / 1.87 | -82.38% ($p=9.155e-05$) | -82.30% ($p=9.155e-05$) |
| `qaoa_16_3reg` | 88.6 / 0.0 / 2.57 | 88.4 / 67.4 / 2.59 | 20.2 / 0.0 / 0.60 | 20.2 / 27.4 / 0.60 | 20.4 / 26.1 / 0.59 | -77.20% ($p=9.155e-05$) | -77.15% ($p=9.155e-05$) |
| `ghz_16` | 6.0 / 0.0 / 0.25 | 6.0 / 23.6 / 0.25 | 3.0 / 0.0 / 0.11 | 3.0 / 8.4 / 0.11 | 3.0 / 8.4 / 0.11 | -50.00% ($p=9.155e-05$) | -50.00% ($p=9.155e-05$) |
| `ghz_32` | 40.0 / 0.0 / 0.91 | 40.0 / 23.2 / 0.91 | 20.0 / 0.0 / 0.40 | 20.0 / 0.0 / 0.40 | 20.0 / 0.0 / 0.40 | -50.00% ($p=9.155e-05$) | -50.00% ($p=9.155e-05$) |
| `surface_d3_r3` | 59.8 / 0.0 / 1.82 | 59.8 / 74.5 / 1.83 | 21.0 / 0.0 / 0.68 | 21.0 / 37.0 / 0.68 | 21.0 / 37.0 / 0.68 | -64.88% ($p=9.155e-05$) | -64.88% ($p=9.155e-05$) |
| `surface_d5_r3` | 360.0 / 0.0 / 2.95 | 360.0 / 186.7 / 2.95 | 174.4 / 0.0 / 1.30 | 174.4 / 47.4 / 1.30 | 166.4 / 36.1 / 1.28 | -51.54% ($p=9.155e-05$) | -51.56% ($p=9.155e-05$) |
| `qft_24` | 2808.0 / 0.0 / 38.82 | 2808.0 / 48.9 / 38.79 | 396.5 / 0.0 / 5.97 | 395.7 / 46.6 / 6.02 | 357.1 / 42.4 / 5.68 | -85.88% ($p=0.0117$) | -85.91% ($p=0.0117$) |
| `qaoa_24_3reg` | 170.0 / 0.0 / 2.83 | 170.0 / 10.5 / 2.83 | 38.3 / 0.0 / 0.64 | 38.3 / 4.1 / 0.64 | 37.9 / 3.5 / 0.59 | -77.45% ($p=0.0117$) | -77.45% ($p=0.0117$) |
| `qft_16_tight` | 1024.0 / 0.0 / 25.44 | 1024.0 / 112.6 / 25.44 | 117.4 / 0.0 / 3.21 | 118.1 / 28.7 / 3.23 | 64.0 / 34.4 / 1.87 | -88.53% ($p=0.0117$) | -88.47% ($p=0.0117$) |

- **Exact `all_to_all` Collapse Check:** Across all 9 cells, `max |EPR(intercore_sabre_cut@kl@all_to_all) - EPR(static_hh_cap@kl@all_to_all)| = 0.0000` (confirming `intercore_sabre_cut` under `all_to_all` is identical to `static_hh_cap`, whereas under symmetric `line_1d`, BOTH `jprt_full` and `intercore_sabre_cut` incur Qiskit 1D-line SABRE SWAPs while JPRT retains identical inter-core EPR savings).

---

## 3. `G6-SYS-6` / `G6-STAT-2` (P1) — Registered R1 `DEJMPS vs always_purify` Attempts & Quality-Rate Holm Contrasts (`EC-3`)

Audited `640` frozen R1 confirmation runs (`n=20` seeds/cell, `20,000` bootstrap resamples, exact Wilcoxon + Holm-Bonferroni in extended `m=44`/regime family AND global `m=88` family).

| Cell | $V_{\mathrm{HOM}}, p_d$ | $F_{\mathrm{base}} \to F_0$ | Metric | Mean DEJMPS | Mean Uncond. | $\Delta$ [95% CI] | RoM | Raw $p$ | Holm $p_{44}$ | Global $p_{88}$ |
| :--- | :---: | :---: | :--- | ---: | ---: | :---: | ---: | :---: | :---: | :---: |
| `fast_highF_free_v0p95_pd1e-4` | `0.95, 1e-04` | `0.98 -> 0.9550` | `epr_attempts_total` | 1402 | 1482 | -79.5 [-113, -48.2] | -5.37% | 8.202e-05 | **7.381e-04** | 0.0014 |
| `fast_crossover95_congested_v0p95_pd1e-4` | `0.95, 1e-04` | `0.95 -> 0.9260` | `epr_attempts_total` | 381.3 | 1576 | -1195 [-1.28e+03, -1.11e+03] | -75.81% | 1.907e-06 | **8.392e-05** | 1.678e-04 |
| `fast_highF_free_v0p90_pd5e-4` | `0.90, 5e-04` | `0.98 -> 0.9282` | `epr_attempts_total` | 1239 | 1543 | -303.6 [-371, -244] | -19.68% | 1.907e-06 | **8.392e-05** | 1.678e-04 |
| `fast_crossover95_congested_v0p90_pd5e-4` | `0.90, 5e-04` | `0.95 -> 0.9003` | `epr_attempts_total` | 478.2 | 1615 | -1137 [-1.23e+03, -1.04e+03] | -70.39% | 1.907e-06 | **8.392e-05** | 1.678e-04 |
| `fast_highF_free_v0p95_pd1e-4` | `0.95, 1e-04` | `0.98 -> 0.9550` | `quality_qualified_rate` | 0.8646 | 0.4677 | +0.3969 [+0.369, +0.426] | +84.86% | 1.907e-06 | **8.392e-05** | 1.678e-04 |
| `fast_crossover95_congested_v0p95_pd1e-4` | `0.95, 1e-04` | `0.95 -> 0.9260` | `quality_qualified_rate` | 0.4062 | 0.1833 | +0.2229 [+0.196, +0.249] | +121.59% | 1.907e-06 | **8.392e-05** | 1.678e-04 |
| `fast_highF_free_v0p90_pd5e-4` | `0.90, 5e-04` | `0.98 -> 0.9282` | `quality_qualified_rate` | 0.6885 | 0.199 | +0.4896 [+0.464, +0.516] | +246.07% | 1.907e-06 | **8.392e-05** | 1.678e-04 |
| `fast_crossover95_congested_v0p90_pd5e-4` | `0.90, 5e-04` | `0.95 -> 0.9003` | `quality_qualified_rate` | 0.2302 | 0.1344 | +0.09583 [+0.0792, +0.113] | +71.32% | 1.907e-06 | **8.392e-05** | 1.678e-04 |

---

## 4. `G6-SYS-7` (P1) — Explicit-Ancilla Physical Cat-Entangler Stim 1.16.0 + PyMatching 2.4.0 MWPM (`EC-5`)

- **Noiseless Sanity (`d=3,5,7 x Z,X x 3 policies`):** `18/18` PASS (`0` logical errors, `0.0` detector error rate across every explicit-ancilla circuit).
- **Hook-Safe Physical Fault Distance (`jprt_hook_safe`):** `12/12` preserve exact **`d_phys == d`** (`d = 3, 5, 7` in both `Z` and `X` memories!).

### 4A. Headline Operating Point (`2x2`, `p_local = 0.001, 1 - F_EPR = 0.01`, `shots` = 50000)

| Basis | `d` | Policy | `d_phys` (`d_t3a`) | `LER_phys` [Wilson 95% CI] | `LER_t3a` | Ratio `phys/t3a` | Comm Qubits | EPRs/rd |
| :---: | :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `X` | `3` | `jprt_full` | `3` (`3`) | `0.00432` [0.00378, 0.00493] | `0.00402` | `1.07x` | `6` | `8.0` |
| `X` | `3` | `jprt_hook_safe` | `3` (`3`) | `0.00450` [0.00395, 0.00513] | `0.00432` | `1.04x` | `4` | `9.0` |
| `X` | `3` | `telegate_only_static` | `3` (`3`) | `0.00478` [0.00421, 0.00542] | `0.00366` | `1.31x` | `2` | `10.0` |
| `X` | `5` | `jprt_full` | `4` (`4`) | `0.00264` [0.00223, 0.00313] | `0.00274` | `0.96x` | `14` | `12.0` |
| `X` | `5` | `jprt_hook_safe` | `5` (`5`) | `0.00094` [0.00071, 0.00125] | `0.00052` | `1.81x` | `8` | `15.0` |
| `X` | `5` | `telegate_only_static` | `5` (`5`) | `0.00108` [0.00083, 0.00141] | `0.00100` | `1.08x` | `2` | `18.0` |
| `X` | `7` | `jprt_full` | `5` (`5`) | `0.00082` [0.00060, 0.00111] | `0.00052` | `1.58x` | `20` | `16.0` |
| `X` | `7` | `jprt_hook_safe` | `7` (`7`) | `0.00006` [0.00002, 0.00018] | `0.00006` | `1.00x` | `10` | `21.0` |
| `X` | `7` | `telegate_only_static` | `7` (`7`) | `0.00022` [0.00012, 0.00039] | `0.00006` | `3.67x` | `2` | `26.0` |
| `Z` | `3` | `jprt_full` | `2` (`2`) | `0.02678` [0.02540, 0.02823] | `0.01686` | `1.59x` | `6` | `8.0` |
| `Z` | `3` | `jprt_hook_safe` | `3` (`3`) | `0.00328` [0.00282, 0.00382] | `0.00258` | `1.27x` | `4` | `9.0` |
| `Z` | `3` | `telegate_only_static` | `3` (`3`) | `0.00370` [0.00320, 0.00427] | `0.00378` | `0.98x` | `2` | `10.0` |
| `Z` | `5` | `jprt_full` | `3` (`3`) | `0.00446` [0.00391, 0.00508] | `0.00292` | `1.53x` | `14` | `12.0` |
| `Z` | `5` | `jprt_hook_safe` | `5` (`5`) | `0.00062` [0.00044, 0.00088] | `0.00044` | `1.41x` | `8` | `15.0` |
| `Z` | `5` | `telegate_only_static` | `5` (`5`) | `0.00062` [0.00044, 0.00088] | `0.00072` | `0.86x` | `2` | `18.0` |
| `Z` | `7` | `jprt_full` | `4` (`4`) | `0.00158` [0.00127, 0.00197] | `0.00126` | `1.25x` | `20` | `16.0` |
| `Z` | `7` | `jprt_hook_safe` | `7` (`7`) | `0.00006` [0.00002, 0.00018] | `0.00010` | `0.60x` | `10` | `21.0` |
| `Z` | `7` | `telegate_only_static` | `7` (`7`) | `0.00012` [0.00005, 0.00026] | `0.00012` | `1.00x` | `2` | `26.0` |

### 4B. Explicit-Ancilla Physical Suppression Factors $\Lambda = p_L(d) / p_L(d+2)$ (`p_local = 0.001, 1 - F_EPR = 0.01`)

| Basis | Policy | Transition | $\Lambda_{\mathrm{phys}}$ [95% CI] | $\Lambda_{\mathrm{Track3A}}$ [95% CI] |
| :---: | :--- | :---: | :---: | :---: |
| `X` | `jprt_full` | `d3_to_d5` | `1.64` [1.32, 2.03] | `1.47` [1.18, 1.82] |
| `X` | `jprt_full` | `d5_to_d7` | `3.22` [2.27, 4.57] | `5.27` [3.47, 8.01] |
| `X` | `jprt_hook_safe` | `d3_to_d5` | `4.79` [3.50, 6.55] | `8.31` [5.53, 12.48] |
| `X` | `jprt_hook_safe` | `d5_to_d7` | `15.67` [4.88, 50.33] | `8.67` [2.62, 28.63] |
| `X` | `telegate_only_static` | `d3_to_d5` | `4.43` [3.30, 5.94] | `3.66` [2.68, 5.00] |
| `X` | `telegate_only_static` | `d5_to_d7` | `4.91` [2.57, 9.39] | `16.67` [5.20, 53.43] |
| `Z` | `jprt_full` | `d3_to_d5` | `6.00` [5.21, 6.92] | `5.77` [4.85, 6.88] |
| `Z` | `jprt_full` | `d5_to_d7` | `2.82` [2.18, 3.65] | `2.32` [1.73, 3.11] |
| `Z` | `jprt_hook_safe` | `d3_to_d5` | `5.29` [3.60, 7.76] | `5.86` [3.73, 9.21] |
| `Z` | `jprt_hook_safe` | `d5_to_d7` | `10.33` [3.16, 33.80] | `4.40` [1.67, 11.62] |
| `Z` | `telegate_only_static` | `d3_to_d5` | `5.97` [4.08, 8.73] | `5.25` [3.68, 7.50] |
| `Z` | `telegate_only_static` | `d5_to_d7` | `5.17` [2.16, 12.38] | `6.00` [2.53, 14.24] |

### 4C. Referee-1 `O-15` Stress Point (`2x2`, `p_local = 0.002, 1 - F_EPR = 0.015`, `shots` = 50000)

| Basis | `d` | Policy | `d_phys` (`d_t3a`) | `LER_phys` | `LER_t3a` | Ratio `phys/t3a` |
| :---: | :---: | :--- | :---: | :---: | :---: | :---: |
| `X` | `3` | `jprt_full` | `3` (`3`) | `0.01304` | `0.01066` | `1.22x` |
| `X` | `3` | `jprt_hook_safe` | `3` (`3`) | `0.01350` | `0.01128` | `1.20x` |
| `X` | `3` | `telegate_only_static` | `3` (`3`) | `0.01470` | `0.01084` | `1.36x` |
| `X` | `5` | `jprt_full` | `4` (`4`) | `0.01020` | `0.00836` | `1.22x` |
| `X` | `5` | `jprt_hook_safe` | `5` (`5`) | `0.00520` | `0.00380` | `1.37x` |
| `X` | `5` | `telegate_only_static` | `5` (`5`) | `0.00616` | `0.00402` | `1.53x` |
| `X` | `7` | `jprt_full` | `5` (`5`) | `0.00478` | `0.00278` | `1.72x` |
| `X` | `7` | `jprt_hook_safe` | `7` (`7`) | `0.00134` | `0.00112` | `1.20x` |
| `X` | `7` | `telegate_only_static` | `7` (`7`) | `0.00194` | `0.00118` | `1.64x` |
| `Z` | `3` | `jprt_full` | `2` (`2`) | `0.04530` | `0.02854` | `1.59x` |
| `Z` | `3` | `jprt_hook_safe` | `3` (`3`) | `0.00858` | `0.00740` | `1.16x` |
| `Z` | `3` | `telegate_only_static` | `3` (`3`) | `0.01160` | `0.00972` | `1.19x` |
| `Z` | `5` | `jprt_full` | `3` (`3`) | `0.01224` | `0.01072` | `1.14x` |
| `Z` | `5` | `jprt_hook_safe` | `5` (`5`) | `0.00350` | `0.00290` | `1.21x` |
| `Z` | `5` | `telegate_only_static` | `5` (`5`) | `0.00492` | `0.00344` | `1.43x` |
| `Z` | `7` | `jprt_full` | `4` (`4`) | `0.00606` | `0.00464` | `1.31x` |
| `Z` | `7` | `jprt_hook_safe` | `7` (`7`) | `0.00092` | `0.00066` | `1.39x` |
| `Z` | `7` | `telegate_only_static` | `7` (`7`) | `0.00162` | `0.00070` | `2.31x` |

---

## 5. `G6-SYS-8` (P1) — Exact Propagation + $\eta_{\mathrm{guard}}$ Analytical $d^*$ Verification (`EC-1` + `EC-3`)

- **Complete Grid (`mesh_side in {4,8,16} x C in {1,4,8,16} x bits in {64,128,256} x eta_guard in {1.0, 0.85, 0.70}` = `108` cells):**
  - Unit guard (`eta_guard = 1.0`): **`0 / 36`** integer shifts vs frozen `analytical_hop_threshold()`.
  - Non-unit guard (`eta_guard in {0.85, 0.70}`): **`23 / 72`** integer shifts (reproducing Referee 1's `O-20` `23/72` count to the exact cell!).
  - Analytical crossover inequalities verified: **`True` (`108/108`)**.
  - Direct SeQUeNCe 1.3.0 `NonIdealHybridClassicalFabric` DES verification: **`108 / 108` (`100.0%`)** overall, **`72 / 72` (`100.0%`)** across all 72 non-unit-guard cells!
  - Audited `r4_cryo_rf_v3/confirm/` discrete-event bundle: **`24`** non-ideal RF arms (**`72`** latency contrasts).

### Key `8x8 C=8` & `16x16 C=16` `d*` Shifts Under Guard-Band & ARQ Overhead (`b = 128` control / `256` syndrome)

| Cell | Arm | $p_{\mathrm{RF}}$ | $\eta_{\mathrm{guard}}$ | Legacy $d^*$ (128b) | Exact $d^*$ (128b, no ARQ) | Exact $d^*$ (128b, w/ ARQ) | Exact $d^*$ (256b, w/ ARQ) | R4 Quantum $\Delta$ ($\mu$s) | R4 Holm $p$ | Holm Conf.? |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | ---: | :---: | :---: |
| `m16_2mhz_bg50k` | `fdma16_p0_g100` | `0` | `1.00` | `3` | `3` | `3` | `3` | -0.0483 | 0.0059 | `True` |
| `m16_2mhz_bg50k` | `fdma16_p0_g70` | `0` | `0.70` | `3` | `4` | `4` | `3` | -0.0258 | 0.0205 | `True` |
| `m16_2mhz_bg50k` | `fdma16_p0_g85` | `0` | `0.85` | `3` | `3` | `3` | `3` | -0.0393 | 0.0059 | `True` |
| `m16_2mhz_bg50k` | `fdma16_p1e2_g100` | `0.01` | `1.00` | `3` | `3` | `3` | `3` | -0.0443 | 0.0059 | `True` |
| `m16_2mhz_bg50k` | `fdma16_p1e2_g70` | `0.01` | `0.70` | `3` | `4` | `4` | `3` | -0.0218 | 0.0483 | `True` |
| `m16_2mhz_bg50k` | `fdma16_p1e2_g85` | `0.01` | `0.85` | `3` | `3` | `4` | `3` | -0.0353 | 0.0059 | `True` |
| `m16_2mhz_bg50k` | `fdma16_p1e3_g100` | `0.001` | `1.00` | `3` | `3` | `3` | `3` | -0.0474 | 0.0059 | `True` |
| `m16_2mhz_bg50k` | `fdma16_p1e3_g70` | `0.001` | `0.70` | `3` | `4` | `4` | `3` | -0.0249 | 0.0205 | `True` |
| `m16_2mhz_bg50k` | `fdma16_p1e3_g85` | `0.001` | `0.85` | `3` | `3` | `3` | `3` | -0.0384 | 0.0059 | `True` |
| `m16_2mhz_bg50k` | `fdma16_p5e2_g100` | `0.05` | `1.00` | `3` | `3` | `4` | `3` | -0.0280 | 0.0371 | `True` |
| `m16_2mhz_bg50k` | `fdma16_p5e2_g70` | `0.05` | `0.70` | `3` | `4` | `4` | `4` | -0.0050 | 0.9097 | `False` |
| `m16_2mhz_bg50k` | `fdma16_p5e2_g85` | `0.05` | `0.85` | `3` | `3` | `4` | `3` | -0.0189 | 0.1543 | `False` |
| `m8_2mhz_bg50k` | `fdma8_p0_g100` | `0` | `1.00` | `2` | `2` | `2` | `2` | -0.0263 | 2.289e-05 | `True` |
| `m8_2mhz_bg50k` | `fdma8_p0_g70` | `0` | `0.70` | `2` | `3` | `3` | `3` | -0.0156 | 2.289e-05 | `True` |
| `m8_2mhz_bg50k` | `fdma8_p0_g85` | `0` | `0.85` | `2` | `3` | `3` | `2` | -0.0220 | 2.289e-05 | `True` |
| `m8_2mhz_bg50k` | `fdma8_p1e2_g100` | `0.01` | `1.00` | `2` | `2` | `3` | `2` | -0.0235 | 2.289e-05 | `True` |
| `m8_2mhz_bg50k` | `fdma8_p1e2_g70` | `0.01` | `0.70` | `2` | `3` | `3` | `3` | -0.0127 | 2.289e-05 | `True` |
| `m8_2mhz_bg50k` | `fdma8_p1e2_g85` | `0.01` | `0.85` | `2` | `3` | `3` | `2` | -0.0192 | 2.289e-05 | `True` |
| `m8_2mhz_bg50k` | `fdma8_p1e3_g100` | `0.001` | `1.00` | `2` | `2` | `2` | `2` | -0.0262 | 2.289e-05 | `True` |
| `m8_2mhz_bg50k` | `fdma8_p1e3_g70` | `0.001` | `0.70` | `2` | `3` | `3` | `3` | -0.0155 | 2.289e-05 | `True` |
| `m8_2mhz_bg50k` | `fdma8_p1e3_g85` | `0.001` | `0.85` | `2` | `3` | `3` | `2` | -0.0219 | 2.289e-05 | `True` |
| `m8_2mhz_bg50k` | `fdma8_p5e2_g100` | `0.05` | `1.00` | `2` | `2` | `3` | `3` | -0.0130 | 2.289e-05 | `True` |
| `m8_2mhz_bg50k` | `fdma8_p5e2_g70` | `0.05` | `0.70` | `2` | `3` | `4` | `3` | -0.0021 | 0.2611 | `False` |
| `m8_2mhz_bg50k` | `fdma8_p5e2_g85` | `0.05` | `0.85` | `2` | `3` | `3` | `3` | -0.0086 | 2.670e-05 | `True` |
---

## 6. Minor P2 Closures (`G6-SYS-9`, `G6-SYS-10`, `G6-SYS-11`)

- **`G6-SYS-9` (4-Stage Cryogenic `n_max_cores` Ceiling):** `compute_n_max_cores_all_four_stages()` checks all four dilution-refrigerator stages (`20mK`, `100mK`, `1K`, `4K`) against `STAGE_COOLING_CAPACITY_W`. Across all three presets (`tiered_hybrid`, `8x8`, `switch_stage=1K`, `rf_stage=4K`), `20mK` strictly binds first (`conservative: 200`, `nominal: 300`, `optimistic: 400`), matching frozen `h4_physical_envelope.py`, while custom elevated `100mK`/`1K` optical or wiring loads cleanly trigger `intermediate_stage_binds = True` and lower `n_max_cores`.
- **`G6-SYS-10` (Explicit Stabilizer-Ancilla Burst Guard):** `validate_hook_safe_ancilla_burst()` explicitly verifies `shared_qubit in x_anc_set` (`mode == "ctrl"`) or `shared_qubit in z_anc_set` (`mode == "tgt"`) for every multi-target burst (`len(cx_ops) >= 2`), rejecting data-qubit-centered bursts and role-mismatched ancillas alongside CSS hook-orientation checks.
- **`G6-SYS-11` (Hydrated R1 Raw Runs):** Emitted additive `v3_extensions/experiments/r6_g6_fairness_v3/confirm/r1_raw_runs_enriched.jsonl` (`640/640` rows, `sha256 = b308c7436156a50d8e2a82ca6c6c8debebf89e66a2888855e7cc421171dd81cc`), hydrating explicit top-level `emitter_base_fidelity`, `v_hom`, `p_dark`, `raw_bell_fidelity`, and `epr_attempts_total` cross-checked against frozen `r1_photon_v3/confirm/PREFLIGHT_FREEZE.json`.
