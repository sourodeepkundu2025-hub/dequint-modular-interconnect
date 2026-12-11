# R6 Summary — Gate 6 Round-2 Symmetric Fairness Controls & Code-Parity Closure (`smoke`)

- **Study ID:** `EXP-NPJ-06-G6-FAIRNESS` | **Schema Version:** `3.0` | **Wall Time:** `50.17 s`
- **Symmetric H3 Runs (`EC-5`):** `96` (`0` capacity violations, `0` illegal cross-core CX, `0` resource leaks, `qpu_jobs_submitted = 0`)
- **Evidence Classes (Strictly Non-Pooled):** `EC-1` (`d*` analytical formula) | `EC-3` (R1 registered DEJMPS contrasts & SeQUeNCe `NonIdealHybridClassicalFabric` DES) | `EC-5` (Symmetric H3 compiler controls & Explicit-Ancilla Cat-Entangler Stim MWPM).

---

## 1. `G6-SYS-1` (P0) — Symmetric Initial-Partitioner Decomposition (`balanced_kl` vs `burst_hypergraph`, `all_to_all`)

Every arm within Arm Set A receives the identical `balanced_kl` initial partition; every arm within Arm Set B receives the identical `burst_hypergraph` initial partition (`W=4, B_max=4, m_loc=2`, `n=20` primary / `n=12` scale-stress).

### 1A. Mean EPR Pairs Across All 10 Symmetric-Partition Arms

| Cell (`n`) | `SH(KL)` | `TL(KL)` | `NB(KL)` | `NR(KL)` | `JF(KL)` | `SH(BH)` | `TL(BH)` | `NB(BH)` | `NR(BH)` | `JF(BH)` |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `qft_16` (`2`) | 530.0 | 256.0 | 118.0 | 120.0 | 99.0 | 532.0 | 256.0 | 101.0 | 64.0 | 64.0 |
| `surface_d3_r3` (`2`) | 60.0 | 24.0 | 24.0 | 21.0 | 21.0 | 60.0 | 24.0 | 24.0 | 21.0 | 21.0 |
| `qft_16_tight` (`2`) | 1024.0 | 256.0 | 231.0 | 120.0 | 115.5 | 1024.0 | 256.0 | 228.5 | 64.0 | 64.0 |

### 1B. Clean Three-Way Causal EPR Decomposition (20k Clustered Bootstrap 95% CI & Holm-Bonferroni)

| Cell | (i) Partitioner `JF(BH) vs JF(KL)` | Holm $p$ | (ii-KL) Runtime Burst `JF(KL) vs NB(KL)` | Holm $p$ | (ii-BH) Runtime Burst `JF(BH) vs NB(BH)` | Holm $p$ | (iii-KL) Rendezvous `JF(KL) vs NR(KL)` | Holm $p$ | (iii-BH) Rendezvous `JF(BH) vs NR(BH)` | Holm $p$ | Fair KL `JF(KL) vs TL(KL)` | Fair BH `JF(BH) vs TL(BH)` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `qft_16` | -35.35% (-35.0) | 1.0000 | -16.10% (-19.0) | 1.0000 | -36.63% (-37.0) | 1.0000 | -17.50% (-21.0) | 1.0000 | +0.00% (+0.0) | 1.0000 | -61.33% | -75.00% |
| `surface_d3_r3` | +0.00% (+0.0) | 1.0000 | -12.50% (-3.0) | 1.0000 | -12.50% (-3.0) | 1.0000 | +0.00% (+0.0) | 1.0000 | +0.00% (+0.0) | 1.0000 | -12.50% | -12.50% |
| `qft_16_tight` | -44.59% (-51.5) | 1.0000 | -50.00% (-115.5) | 1.0000 | -71.99% (-164.5) | 1.0000 | -3.75% (-4.5) | 1.0000 | +0.00% (+0.0) | 1.0000 | -54.88% | -75.00% |

### 1C. Honestly Disclosed Neutral / Negative Decomposition Cells

| Cell | Contrast (`Arm A vs Arm B`) | Mean A | Mean B | Delta EPR [95% CI] | RoM | Holm $p$ | Class |
| :--- | :--- | ---: | ---: | :---: | ---: | :---: | :--- |
| `qft_16` | `jprt_full@bh@all_to_all` vs `jprt_full@kl@all_to_all` | 64.0 | 99.0 | -35.00 [-40.00, -30.00] | -35.35% | 1.0000 | `non_significant_reduction` |
| `qft_16` | `jprt_full@kl@all_to_all` vs `jprt_no_burst@kl@all_to_all` | 99.0 | 118.0 | -19.00 [-51.00, +13.00] | -16.10% | 1.0000 | `non_significant_reduction` |
| `qft_16` | `jprt_full@bh@all_to_all` vs `jprt_no_burst@bh@all_to_all` | 64.0 | 101.0 | -37.00 [-49.00, -25.00] | -36.63% | 1.0000 | `non_significant_reduction` |
| `qft_16` | `jprt_full@kl@all_to_all` vs `jprt_no_rendezvous@kl@all_to_all` | 99.0 | 120.0 | -21.00 [-26.00, -16.00] | -17.50% | 1.0000 | `non_significant_reduction` |
| `qft_16` | `jprt_full@bh@all_to_all` vs `jprt_no_rendezvous@bh@all_to_all` | 64.0 | 64.0 | +0.00 [+0.00, +0.00] | +0.00% | 1.0000 | `exact_tie` |
| `qft_16` | `jprt_full@kl@all_to_all` vs `telegate_only_static@kl@all_to_all` | 99.0 | 256.0 | -157.00 [-162.00, -152.00] | -61.33% | 1.0000 | `non_significant_reduction` |
| `qft_16` | `jprt_full@kl@all_to_all` vs `static_hh_cap@kl@all_to_all` | 99.0 | 530.0 | -431.00 [-434.00, -428.00] | -81.32% | 1.0000 | `non_significant_reduction` |
| `qft_16` | `jprt_full@bh@all_to_all` vs `telegate_only_static@bh@all_to_all` | 64.0 | 256.0 | -192.00 [-192.00, -192.00] | -75.00% | 1.0000 | `non_significant_reduction` |
| `qft_16` | `jprt_full@bh@all_to_all` vs `static_hh_cap@bh@all_to_all` | 64.0 | 532.0 | -468.00 [-468.00, -468.00] | -87.97% | 1.0000 | `non_significant_reduction` |
| `qft_16_tight` | `jprt_full@bh@all_to_all` vs `jprt_full@kl@all_to_all` | 64.0 | 115.5 | -51.50 [-57.00, -46.00] | -44.59% | 1.0000 | `non_significant_reduction` |
| `qft_16_tight` | `jprt_full@kl@all_to_all` vs `jprt_no_burst@kl@all_to_all` | 115.5 | 231.0 | -115.50 [-122.00, -109.00] | -50.00% | 1.0000 | `non_significant_reduction` |
| `qft_16_tight` | `jprt_full@bh@all_to_all` vs `jprt_no_burst@bh@all_to_all` | 64.0 | 228.5 | -164.50 [-166.00, -163.00] | -71.99% | 1.0000 | `non_significant_reduction` |
| `qft_16_tight` | `jprt_full@kl@all_to_all` vs `jprt_no_rendezvous@kl@all_to_all` | 115.5 | 120.0 | -4.50 [-10.00, +1.00] | -3.75% | 1.0000 | `non_significant_reduction` |
| `qft_16_tight` | `jprt_full@bh@all_to_all` vs `jprt_no_rendezvous@bh@all_to_all` | 64.0 | 64.0 | +0.00 [+0.00, +0.00] | +0.00% | 1.0000 | `exact_tie` |
| `qft_16_tight` | `jprt_full@kl@all_to_all` vs `telegate_only_static@kl@all_to_all` | 115.5 | 256.0 | -140.50 [-146.00, -135.00] | -54.88% | 1.0000 | `non_significant_reduction` |
| `qft_16_tight` | `jprt_full@kl@all_to_all` vs `static_hh_cap@kl@all_to_all` | 115.5 | 1024.0 | -908.50 [-914.00, -903.00] | -88.72% | 1.0000 | `non_significant_reduction` |
| `qft_16_tight` | `jprt_full@bh@all_to_all` vs `telegate_only_static@bh@all_to_all` | 64.0 | 256.0 | -192.00 [-192.00, -192.00] | -75.00% | 1.0000 | `non_significant_reduction` |
| `qft_16_tight` | `jprt_full@bh@all_to_all` vs `static_hh_cap@bh@all_to_all` | 64.0 | 1024.0 | -960.00 [-960.00, -960.00] | -93.75% | 1.0000 | `non_significant_reduction` |
| `surface_d3_r3` | `jprt_full@bh@all_to_all` vs `jprt_full@kl@all_to_all` | 21.0 | 21.0 | +0.00 [+0.00, +0.00] | +0.00% | 1.0000 | `exact_tie` |
| `surface_d3_r3` | `jprt_full@kl@all_to_all` vs `jprt_no_burst@kl@all_to_all` | 21.0 | 24.0 | -3.00 [-3.00, -3.00] | -12.50% | 1.0000 | `non_significant_reduction` |
| `surface_d3_r3` | `jprt_full@bh@all_to_all` vs `jprt_no_burst@bh@all_to_all` | 21.0 | 24.0 | -3.00 [-3.00, -3.00] | -12.50% | 1.0000 | `non_significant_reduction` |
| `surface_d3_r3` | `jprt_full@kl@all_to_all` vs `jprt_no_rendezvous@kl@all_to_all` | 21.0 | 21.0 | +0.00 [+0.00, +0.00] | +0.00% | 1.0000 | `exact_tie` |
| `surface_d3_r3` | `jprt_full@bh@all_to_all` vs `jprt_no_rendezvous@bh@all_to_all` | 21.0 | 21.0 | +0.00 [+0.00, +0.00] | +0.00% | 1.0000 | `exact_tie` |
| `surface_d3_r3` | `jprt_full@kl@all_to_all` vs `telegate_only_static@kl@all_to_all` | 21.0 | 24.0 | -3.00 [-3.00, -3.00] | -12.50% | 1.0000 | `non_significant_reduction` |
| `surface_d3_r3` | `jprt_full@kl@all_to_all` vs `static_hh_cap@kl@all_to_all` | 21.0 | 60.0 | -39.00 [-39.00, -39.00] | -65.00% | 1.0000 | `non_significant_reduction` |
| `surface_d3_r3` | `jprt_full@bh@all_to_all` vs `telegate_only_static@bh@all_to_all` | 21.0 | 24.0 | -3.00 [-3.00, -3.00] | -12.50% | 1.0000 | `non_significant_reduction` |
| `surface_d3_r3` | `jprt_full@bh@all_to_all` vs `static_hh_cap@bh@all_to_all` | 21.0 | 60.0 | -39.00 [-39.00, -39.00] | -65.00% | 1.0000 | `non_significant_reduction` |

---

## 2. `G6-SYS-5` (P0) — Symmetric Intra-Core Topology Controls (`all_to_all` vs `line_1d` SABRE SWAPs)

| Cell | `ISC@kl@a2a` EPR / SWAPs / ms | `ISC@kl@1d` EPR / SWAPs / ms | `JF@kl@a2a` EPR / SWAPs / ms | `JF@kl@1d` EPR / SWAPs / ms | `JF@bh@1d` EPR / SWAPs / ms | Fair `a2a` `JF vs ISC` EPR | Fair `1d` `JF vs ISC` EPR |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `qft_16` | 530.0 / 0.0 / 13.27 | 531.0 / 145.5 / 13.33 | 99.0 / 0.0 / 2.96 | 99.0 / 56.0 / 2.96 | 64.0 / 35.5 / 1.64 | -81.32% ($p=1.0000$) | -81.36% ($p=1.0000$) |
| `surface_d3_r3` | 60.0 / 0.0 / 1.70 | 60.0 / 91.5 / 1.68 | 21.0 / 0.0 / 0.55 | 21.0 / 39.5 / 0.55 | 21.0 / 39.5 / 0.55 | -65.00% ($p=1.0000$) | -65.00% ($p=1.0000$) |
| `qft_16_tight` | 1024.0 / 0.0 / 24.36 | 1024.0 / 88.5 / 24.37 | 115.5 / 0.0 / 3.21 | 115.5 / 28.5 / 3.21 | 64.0 / 35.5 / 1.64 | -88.72% ($p=1.0000$) | -88.72% ($p=1.0000$) |

- **Exact `all_to_all` Collapse Check:** Across all 3 cells, `max |EPR(intercore_sabre_cut@kl@all_to_all) - EPR(static_hh_cap@kl@all_to_all)| = 0.0000` (confirming `intercore_sabre_cut` under `all_to_all` is identical to `static_hh_cap`, whereas under symmetric `line_1d`, BOTH `jprt_full` and `intercore_sabre_cut` incur Qiskit 1D-line SABRE SWAPs while JPRT retains identical inter-core EPR savings).

---

## 3. `G6-SYS-6` / `G6-STAT-2` (P1) — Registered R1 `DEJMPS vs always_purify` Attempts & Quality-Rate Holm Contrasts (`EC-3`)

Audited `640` frozen R1 confirmation runs (`n=20` seeds/cell, `2,000` bootstrap resamples, exact Wilcoxon + Holm-Bonferroni in extended `m=44`/regime family AND global `m=88` family).

| Cell | $V_{\mathrm{HOM}}, p_d$ | $F_{\mathrm{base}} \to F_0$ | Metric | Mean DEJMPS | Mean Uncond. | $\Delta$ [95% CI] | RoM | Raw $p$ | Holm $p_{44}$ | Global $p_{88}$ |
| :--- | :---: | :---: | :--- | ---: | ---: | :---: | ---: | :---: | :---: | :---: |
| `fast_highF_free_v0p95_pd1e-4` | `0.95, 1e-04` | `0.98 -> 0.9550` | `epr_attempts_total` | 1402 | 1482 | -79.5 [-113, -48.3] | -5.37% | 8.202e-05 | **7.381e-04** | 0.0014 |
| `fast_crossover95_congested_v0p95_pd1e-4` | `0.95, 1e-04` | `0.95 -> 0.9260` | `epr_attempts_total` | 381.3 | 1576 | -1195 [-1.28e+03, -1.11e+03] | -75.81% | 1.907e-06 | **8.392e-05** | 1.678e-04 |
| `fast_highF_free_v0p90_pd5e-4` | `0.90, 5e-04` | `0.98 -> 0.9282` | `epr_attempts_total` | 1239 | 1543 | -303.6 [-373, -245] | -19.68% | 1.907e-06 | **8.392e-05** | 1.678e-04 |
| `fast_crossover95_congested_v0p90_pd5e-4` | `0.90, 5e-04` | `0.95 -> 0.9003` | `epr_attempts_total` | 478.2 | 1615 | -1137 [-1.23e+03, -1.05e+03] | -70.39% | 1.907e-06 | **8.392e-05** | 1.678e-04 |
| `fast_highF_free_v0p95_pd1e-4` | `0.95, 1e-04` | `0.98 -> 0.9550` | `quality_qualified_rate` | 0.8646 | 0.4677 | +0.3969 [+0.369, +0.425] | +84.86% | 1.907e-06 | **8.392e-05** | 1.678e-04 |
| `fast_crossover95_congested_v0p95_pd1e-4` | `0.95, 1e-04` | `0.95 -> 0.9260` | `quality_qualified_rate` | 0.4062 | 0.1833 | +0.2229 [+0.195, +0.249] | +121.59% | 1.907e-06 | **8.392e-05** | 1.678e-04 |
| `fast_highF_free_v0p90_pd5e-4` | `0.90, 5e-04` | `0.98 -> 0.9282` | `quality_qualified_rate` | 0.6885 | 0.199 | +0.4896 [+0.462, +0.516] | +246.07% | 1.907e-06 | **8.392e-05** | 1.678e-04 |
| `fast_crossover95_congested_v0p90_pd5e-4` | `0.90, 5e-04` | `0.95 -> 0.9003` | `quality_qualified_rate` | 0.2302 | 0.1344 | +0.09583 [+0.0792, +0.113] | +71.32% | 1.907e-06 | **8.392e-05** | 1.678e-04 |

---

## 4. `G6-SYS-7` (P1) — Explicit-Ancilla Physical Cat-Entangler Stim 1.16.0 + PyMatching 2.4.0 MWPM (`EC-5`)

- **Noiseless Sanity (`d=3,5,7 x Z,X x 3 policies`):** `18/18` PASS (`0` logical errors, `0.0` detector error rate across every explicit-ancilla circuit).
- **Hook-Safe Physical Fault Distance (`jprt_hook_safe`):** `12/12` preserve exact **`d_phys == d`** (`d = 3, 5, 7` in both `Z` and `X` memories!).

### 4A. Headline Operating Point (`2x2`, `p_local = 0.001, 1 - F_EPR = 0.01`, `shots` = 5000)

| Basis | `d` | Policy | `d_phys` (`d_t3a`) | `LER_phys` [Wilson 95% CI] | `LER_t3a` | Ratio `phys/t3a` | Comm Qubits | EPRs/rd |
| :---: | :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `X` | `3` | `jprt_full` | `3` (`3`) | `0.00220` [0.00123, 0.00394] | `0.00520` | `0.42x` | `6` | `8.0` |
| `X` | `3` | `jprt_hook_safe` | `3` (`3`) | `0.00500` [0.00339, 0.00737] | `0.00420` | `1.19x` | `4` | `9.0` |
| `X` | `3` | `telegate_only_static` | `3` (`3`) | `0.00320` [0.00197, 0.00519] | `0.00400` | `0.80x` | `2` | `10.0` |
| `X` | `5` | `jprt_full` | `4` (`4`) | `0.00160` [0.00081, 0.00315] | `0.00260` | `0.62x` | `14` | `12.0` |
| `X` | `5` | `jprt_hook_safe` | `5` (`5`) | `0.00040` [0.00011, 0.00146] | `0.00020` | `2.00x` | `8` | `15.0` |
| `X` | `5` | `telegate_only_static` | `5` (`5`) | `0.00080` [0.00031, 0.00206] | `0.00040` | `2.00x` | `2` | `18.0` |
| `X` | `7` | `jprt_full` | `5` (`5`) | `0.00000` [0.00000, 0.00077] | `0.00020` | `0.00x` | `20` | `16.0` |
| `X` | `7` | `jprt_hook_safe` | `7` (`7`) | `0.00020` [0.00004, 0.00113] | `0.00020` | `1.00x` | `10` | `21.0` |
| `X` | `7` | `telegate_only_static` | `7` (`7`) | `0.00040` [0.00011, 0.00146] | `0.00000` | `N/A` | `2` | `26.0` |
| `Z` | `3` | `jprt_full` | `2` (`2`) | `0.02340` [0.01956, 0.02797] | `0.01860` | `1.26x` | `6` | `8.0` |
| `Z` | `3` | `jprt_hook_safe` | `3` (`3`) | `0.00240` [0.00137, 0.00419] | `0.00220` | `1.09x` | `4` | `9.0` |
| `Z` | `3` | `telegate_only_static` | `3` (`3`) | `0.00260` [0.00152, 0.00444] | `0.00280` | `0.93x` | `2` | `10.0` |
| `Z` | `5` | `jprt_full` | `3` (`3`) | `0.00600` [0.00421, 0.00855] | `0.00340` | `1.76x` | `14` | `12.0` |
| `Z` | `5` | `jprt_hook_safe` | `5` (`5`) | `0.00040` [0.00011, 0.00146] | `0.00020` | `2.00x` | `8` | `15.0` |
| `Z` | `5` | `telegate_only_static` | `5` (`5`) | `0.00060` [0.00020, 0.00176] | `0.00040` | `1.50x` | `2` | `18.0` |
| `Z` | `7` | `jprt_full` | `4` (`4`) | `0.00340` [0.00212, 0.00544] | `0.00140` | `2.43x` | `20` | `16.0` |
| `Z` | `7` | `jprt_hook_safe` | `7` (`7`) | `0.00000` [0.00000, 0.00077] | `0.00000` | `N/A` | `10` | `21.0` |
| `Z` | `7` | `telegate_only_static` | `7` (`7`) | `0.00020` [0.00004, 0.00113] | `0.00000` | `N/A` | `2` | `26.0` |

### 4B. Explicit-Ancilla Physical Suppression Factors $\Lambda = p_L(d) / p_L(d+2)$ (`p_local = 0.001, 1 - F_EPR = 0.01`)

| Basis | Policy | Transition | $\Lambda_{\mathrm{phys}}$ [95% CI] | $\Lambda_{\mathrm{Track3A}}$ [95% CI] |
| :---: | :--- | :---: | :---: | :---: |
| `X` | `jprt_full` | `d3_to_d5` | `1.38` [0.55, 3.42] | `2.00` [1.03, 3.89] |
| `X` | `jprt_full` | `d5_to_d7` | `inf (0 err)` [>=1.06] | `13.00` [1.70, 99.34] |
| `X` | `jprt_hook_safe` | `d3_to_d5` | `12.50` [2.96, 52.74] | `21.00` [2.83, 156.06] |
| `X` | `jprt_hook_safe` | `d5_to_d7` | `2.00` [0.18, 22.05] | `1.00` [0.06, 15.98] |
| `X` | `telegate_only_static` | `d3_to_d5` | `4.00` [1.34, 11.96] | `10.00` [2.34, 42.76] |
| `X` | `telegate_only_static` | `d5_to_d7` | `2.00` [0.37, 10.91] | `inf (0 err)` [>=0.14] |
| `Z` | `jprt_full` | `d3_to_d5` | `3.90` [2.62, 5.81] | `5.47` [3.27, 9.16] |
| `Z` | `jprt_full` | `d5_to_d7` | `1.76` [0.97, 3.20] | `2.43` [1.01, 5.85] |
| `Z` | `jprt_hook_safe` | `d3_to_d5` | `6.00` [1.34, 26.79] | `11.00` [1.42, 85.17] |
| `Z` | `jprt_hook_safe` | `d5_to_d7` | `inf (0 err)` [>=0.14] | `inf (0 err)` [>=0.05] |
| `Z` | `telegate_only_static` | `d3_to_d5` | `4.33` [1.24, 15.20] | `7.00` [1.59, 30.78] |
| `Z` | `telegate_only_static` | `d5_to_d7` | `3.00` [0.31, 28.83] | `inf (0 err)` [>=0.14] |

### 4C. Referee-1 `O-15` Stress Point (`2x2`, `p_local = 0.002, 1 - F_EPR = 0.015`, `shots` = 5000)

| Basis | `d` | Policy | `d_phys` (`d_t3a`) | `LER_phys` | `LER_t3a` | Ratio `phys/t3a` |
| :---: | :---: | :--- | :---: | :---: | :---: | :---: |
| `X` | `3` | `jprt_full` | `3` (`3`) | `0.01120` | `0.01120` | `1.00x` |
| `X` | `3` | `jprt_hook_safe` | `3` (`3`) | `0.01180` | `0.00860` | `1.37x` |
| `X` | `3` | `telegate_only_static` | `3` (`3`) | `0.01560` | `0.00840` | `1.86x` |
| `X` | `5` | `jprt_full` | `4` (`4`) | `0.01120` | `0.00840` | `1.33x` |
| `X` | `5` | `jprt_hook_safe` | `5` (`5`) | `0.00440` | `0.00200` | `2.20x` |
| `X` | `5` | `telegate_only_static` | `5` (`5`) | `0.00540` | `0.00540` | `1.00x` |
| `X` | `7` | `jprt_full` | `5` (`5`) | `0.00380` | `0.00400` | `0.95x` |
| `X` | `7` | `jprt_hook_safe` | `7` (`7`) | `0.00220` | `0.00140` | `1.57x` |
| `X` | `7` | `telegate_only_static` | `7` (`7`) | `0.00200` | `0.00100` | `2.00x` |
| `Z` | `3` | `jprt_full` | `2` (`2`) | `0.04000` | `0.03040` | `1.32x` |
| `Z` | `3` | `jprt_hook_safe` | `3` (`3`) | `0.00900` | `0.00800` | `1.12x` |
| `Z` | `3` | `telegate_only_static` | `3` (`3`) | `0.01240` | `0.01160` | `1.07x` |
| `Z` | `5` | `jprt_full` | `3` (`3`) | `0.01180` | `0.01120` | `1.05x` |
| `Z` | `5` | `jprt_hook_safe` | `5` (`5`) | `0.00300` | `0.00280` | `1.07x` |
| `Z` | `5` | `telegate_only_static` | `5` (`5`) | `0.00540` | `0.00440` | `1.23x` |
| `Z` | `7` | `jprt_full` | `4` (`4`) | `0.00920` | `0.00380` | `2.42x` |
| `Z` | `7` | `jprt_hook_safe` | `7` (`7`) | `0.00120` | `0.00140` | `0.86x` |
| `Z` | `7` | `telegate_only_static` | `7` (`7`) | `0.00120` | `0.00080` | `1.50x` |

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
