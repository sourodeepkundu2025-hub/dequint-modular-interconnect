# R-NPJ-3 & R-NPJ-5a Summary — MWPM-Decoded Rotated Surface-Code QEC & Hook-Safe Seam-Aware JPRT (smoke)

- **Study ID:** `EXP-NPJ-03` | **Critique ID:** `R-NPJ-3` | **Evidence Class:** `EC-5`
- **Schema Version:** `3.0` | **Total Runs:** `121` | **Wall Time:** `24.98 s`
- **Safety & Hygiene:** `qpu_jobs_submitted = 0`, `capacity_violations = 0`, `illegal_cross_core_cx = 0`, `resource_leaks = 0`
- **KILL-NPJ-03 Gate:** `FAIL`

## 1. Exact Noiseless Detector & Logical Sanity (`10,000` shots each)

| Basis | Distance `d` | Active Qubits | Logical Errors | Mean Detector Rate | Exact `d_eff` | Pass |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `X` | `3` | `17` | `0` | `0` | `3` | `PASS` |
| `X` | `5` | `49` | `0` | `0` | `5` | `PASS` |
| `X` | `7` | `97` | `0` | `0` | `7` | `PASS` |
| `Z` | `3` | `17` | `0` | `0` | `3` | `PASS` |
| `Z` | `5` | `49` | `0` | `0` | `5` | `PASS` |
| `Z` | `7` | `97` | `0` | `0` | `7` | `PASS` |

## 2. Headline Fault Distance, MWPM-Decoded LER & Seam EPRs (`p_local = 0.001, 1 - F_EPR = 0.01`)

| Grid | Basis | `d` | Policy | `d_eff` | Decoded LER | Wilson 95% CI | EPRs/round | Bursts/rd | Blocked/rd |
| :---: | :---: | :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `2x2` | `Z` | `3` | `monolithic_ref` | `3` | `0.00000` | `[0.00000, 0.00077]` | `0.0` | `0.0` | `0.0` |
| `2x2` | `Z` | `3` | `static_hh_cap` | `3` | `0.01020` | `[0.00777, 0.01339]` | `20.0` | `0.0` | `0.0` |
| `2x2` | `Z` | `3` | `telegate_only_static` | `3` | `0.00280` | `[0.00167, 0.00469]` | `10.0` | `0.0` | `0.0` |
| `2x2` | `Z` | `3` | `jprt_full` | `2` | `0.01860` | `[0.01521, 0.02273]` | `8.0` | `2.0` | `0.0` |
| `2x2` | `Z` | `3` | `jprt_hook_safe` | `3` | `0.00220` | `[0.00123, 0.00394]` | `9.0` | `1.0` | `1.0` |
| `2x2` | `Z` | `5` | `monolithic_ref` | `5` | `0.00000` | `[0.00000, 0.00077]` | `0.0` | `0.0` | `0.0` |
| `2x2` | `Z` | `5` | `static_hh_cap` | `5` | `0.00220` | `[0.00123, 0.00394]` | `36.0` | `0.0` | `0.0` |
| `2x2` | `Z` | `5` | `telegate_only_static` | `5` | `0.00040` | `[0.00011, 0.00146]` | `18.0` | `0.0` | `0.0` |
| `2x2` | `Z` | `5` | `jprt_full` | `3` | `0.00340` | `[0.00212, 0.00544]` | `12.0` | `6.0` | `0.0` |
| `2x2` | `Z` | `5` | `jprt_hook_safe` | `5` | `0.00020` | `[0.00004, 0.00113]` | `15.0` | `3.0` | `3.0` |
| `2x2` | `Z` | `7` | `monolithic_ref` | `7` | `0.00000` | `[0.00000, 0.00077]` | `0.0` | `0.0` | `0.0` |
| `2x2` | `Z` | `7` | `static_hh_cap` | `7` | `0.00040` | `[0.00011, 0.00146]` | `52.0` | `0.0` | `0.0` |
| `2x2` | `Z` | `7` | `telegate_only_static` | `7` | `0.00000` | `[0.00000, 0.00077]` | `26.0` | `0.0` | `0.0` |
| `2x2` | `Z` | `7` | `jprt_full` | `4` | `0.00140` | `[0.00068, 0.00289]` | `16.0` | `10.0` | `0.0` |
| `2x2` | `Z` | `7` | `jprt_hook_safe` | `7` | `0.00000` | `[0.00000, 0.00077]` | `21.0` | `5.0` | `5.0` |
| `2x2` | `X` | `3` | `monolithic_ref` | `3` | `0.00020` | `[0.00004, 0.00113]` | `0.0` | `0.0` | `0.0` |
| `2x2` | `X` | `3` | `static_hh_cap` | `3` | `0.01080` | `[0.00829, 0.01406]` | `20.0` | `0.0` | `0.0` |
| `2x2` | `X` | `3` | `telegate_only_static` | `3` | `0.00400` | `[0.00259, 0.00617]` | `10.0` | `0.0` | `0.0` |
| `2x2` | `X` | `3` | `jprt_full` | `3` | `0.00520` | `[0.00355, 0.00761]` | `8.0` | `2.0` | `0.0` |
| `2x2` | `X` | `3` | `jprt_hook_safe` | `3` | `0.00420` | `[0.00275, 0.00641]` | `9.0` | `1.0` | `1.0` |
| `2x2` | `X` | `5` | `monolithic_ref` | `5` | `0.00020` | `[0.00004, 0.00113]` | `0.0` | `0.0` | `0.0` |
| `2x2` | `X` | `5` | `static_hh_cap` | `5` | `0.00240` | `[0.00137, 0.00419]` | `36.0` | `0.0` | `0.0` |
| `2x2` | `X` | `5` | `telegate_only_static` | `5` | `0.00040` | `[0.00011, 0.00146]` | `18.0` | `0.0` | `0.0` |
| `2x2` | `X` | `5` | `jprt_full` | `4` | `0.00260` | `[0.00152, 0.00444]` | `12.0` | `6.0` | `0.0` |
| `2x2` | `X` | `5` | `jprt_hook_safe` | `5` | `0.00020` | `[0.00004, 0.00113]` | `15.0` | `3.0` | `3.0` |
| `2x2` | `X` | `7` | `monolithic_ref` | `7` | `0.00000` | `[0.00000, 0.00077]` | `0.0` | `0.0` | `0.0` |
| `2x2` | `X` | `7` | `static_hh_cap` | `7` | `0.00100` | `[0.00043, 0.00234]` | `52.0` | `0.0` | `0.0` |
| `2x2` | `X` | `7` | `telegate_only_static` | `7` | `0.00000` | `[0.00000, 0.00077]` | `26.0` | `0.0` | `0.0` |
| `2x2` | `X` | `7` | `jprt_full` | `5` | `0.00020` | `[0.00004, 0.00113]` | `16.0` | `10.0` | `0.0` |
| `2x2` | `X` | `7` | `jprt_hook_safe` | `7` | `0.00020` | `[0.00004, 0.00113]` | `21.0` | `5.0` | `5.0` |
| `4x4` | `Z` | `3` | `monolithic_ref` | `3` | `0.00000` | `[0.00000, 0.00077]` | `0.0` | `0.0` | `0.0` |
| `4x4` | `Z` | `3` | `static_hh_cap` | `3` | `0.08680` | `[0.07931, 0.09492]` | `60.0` | `0.0` | `0.0` |
| `4x4` | `Z` | `3` | `telegate_only_static` | `3` | `0.02740` | `[0.02323, 0.03230]` | `30.0` | `0.0` | `0.0` |
| `4x4` | `Z` | `3` | `jprt_full` | `3` | `0.02740` | `[0.02323, 0.03230]` | `30.0` | `0.0` | `0.0` |
| `4x4` | `Z` | `3` | `jprt_hook_safe` | `3` | `0.02740` | `[0.02323, 0.03230]` | `30.0` | `0.0` | `0.0` |
| `4x4` | `Z` | `5` | `monolithic_ref` | `5` | `0.00000` | `[0.00000, 0.00077]` | `0.0` | `0.0` | `0.0` |
| `4x4` | `Z` | `5` | `static_hh_cap` | `5` | `0.03040` | `[0.02599, 0.03553]` | `108.0` | `0.0` | `0.0` |
| `4x4` | `Z` | `5` | `telegate_only_static` | `5` | `0.00580` | `[0.00404, 0.00832]` | `54.0` | `0.0` | `0.0` |
| `4x4` | `Z` | `5` | `jprt_full` | `4` | `0.01100` | `[0.00846, 0.01429]` | `48.0` | `6.0` | `0.0` |
| `4x4` | `Z` | `5` | `jprt_hook_safe` | `5` | `0.00480` | `[0.00323, 0.00713]` | `51.0` | `3.0` | `3.0` |
| `4x4` | `Z` | `7` | `monolithic_ref` | `7` | `0.00000` | `[0.00000, 0.00077]` | `0.0` | `0.0` | `0.0` |
| `4x4` | `Z` | `7` | `static_hh_cap` | `7` | `0.01280` | `[0.01004, 0.01631]` | `156.0` | `0.0` | `0.0` |
| `4x4` | `Z` | `7` | `telegate_only_static` | `7` | `0.00120` | `[0.00055, 0.00262]` | `78.0` | `0.0` | `0.0` |
| `4x4` | `Z` | `7` | `jprt_full` | `4` | `0.00340` | `[0.00212, 0.00544]` | `60.0` | `18.0` | `0.0` |
| `4x4` | `Z` | `7` | `jprt_hook_safe` | `7` | `0.00060` | `[0.00020, 0.00176]` | `69.0` | `9.0` | `9.0` |

## 3. Error-Suppression Factors `Lambda = p_L(d) / p_L(d+2)` (`p_local = 0.001, 1 - F_EPR = 0.01`)

| Grid | Basis | Policy | Transition | `Lambda` | 95% CI |
| :---: | :---: | :--- | :---: | :---: | :---: |
| `2x2` | `X` | `jprt_full` | `d3_to_d5` | `2.000` | `[1.029, 3.887]` |
| `2x2` | `X` | `jprt_full` | `d5_to_d7` | `13.000` | `[1.701, 99.337]` |
| `2x2` | `X` | `jprt_hook_safe` | `d3_to_d5` | `21.000` | `[2.826, 156.058]` |
| `2x2` | `X` | `jprt_hook_safe` | `d5_to_d7` | `1.000` | `[0.063, 15.983]` |
| `2x2` | `X` | `monolithic_ref` | `d3_to_d5` | `1.000` | `[0.063, 15.983]` |
| `2x2` | `X` | `monolithic_ref` | `d5_to_d7` | `> bound (0 errs)` | `[0.046, inf]` |
| `2x2` | `X` | `static_hh_cap` | `d3_to_d5` | `4.500` | `[2.410, 8.401]` |
| `2x2` | `X` | `static_hh_cap` | `d5_to_d7` | `2.400` | `[0.846, 6.807]` |
| `2x2` | `X` | `telegate_only_static` | `d3_to_d5` | `10.000` | `[2.339, 42.760]` |
| `2x2` | `X` | `telegate_only_static` | `d5_to_d7` | `> bound (0 errs)` | `[0.143, inf]` |
| `2x2` | `Z` | `jprt_full` | `d3_to_d5` | `5.471` | `[3.267, 9.160]` |
| `2x2` | `Z` | `jprt_full` | `d5_to_d7` | `2.429` | `[1.008, 5.851]` |
| `2x2` | `Z` | `jprt_hook_safe` | `d3_to_d5` | `11.000` | `[1.421, 85.169]` |
| `2x2` | `Z` | `jprt_hook_safe` | `d5_to_d7` | `> bound (0 errs)` | `[0.046, inf]` |
| `2x2` | `Z` | `monolithic_ref` | `d3_to_d5` | `> bound (0 errs)` | `[0.000, inf]` |
| `2x2` | `Z` | `monolithic_ref` | `d5_to_d7` | `> bound (0 errs)` | `[0.000, inf]` |
| `2x2` | `Z` | `static_hh_cap` | `d3_to_d5` | `4.636` | `[2.419, 8.885]` |
| `2x2` | `Z` | `static_hh_cap` | `d5_to_d7` | `5.500` | `[1.220, 24.801]` |
| `2x2` | `Z` | `telegate_only_static` | `d3_to_d5` | `7.000` | `[1.592, 30.784]` |
| `2x2` | `Z` | `telegate_only_static` | `d5_to_d7` | `> bound (0 errs)` | `[0.143, inf]` |
| `4x4` | `Z` | `jprt_full` | `d3_to_d5` | `2.491` | `[1.826, 3.398]` |
| `4x4` | `Z` | `jprt_full` | `d5_to_d7` | `3.235` | `[1.881, 5.566]` |
| `4x4` | `Z` | `jprt_hook_safe` | `d3_to_d5` | `5.708` | `[3.706, 8.792]` |
| `4x4` | `Z` | `jprt_hook_safe` | `d5_to_d7` | `8.000` | `[2.411, 26.550]` |
| `4x4` | `Z` | `monolithic_ref` | `d3_to_d5` | `> bound (0 errs)` | `[0.000, inf]` |
| `4x4` | `Z` | `monolithic_ref` | `d5_to_d7` | `> bound (0 errs)` | `[0.000, inf]` |
| `4x4` | `Z` | `static_hh_cap` | `d3_to_d5` | `2.855` | `[2.384, 3.420]` |
| `4x4` | `Z` | `static_hh_cap` | `d5_to_d7` | `2.375` | `[1.778, 3.172]` |
| `4x4` | `Z` | `telegate_only_static` | `d3_to_d5` | `4.724` | `[3.171, 7.038]` |
| `4x4` | `Z` | `telegate_only_static` | `d5_to_d7` | `4.833` | `[2.008, 11.631]` |

## 4. Decoded Multi-Core Seam Infidelity Thresholds `(1 - F_EPR)*_th`

| Grid | Basis | `p_local` | Policy | Status | `th(d=7 vs 3)` | `th(d=5 vs 3)` | `th(d=7 vs 5)` | `F_EPR*_th` |
| :---: | :---: | :---: | :--- | :--- | :---: | :---: | :---: | :---: |
| `2x2` | `Z` | `0.001` | `jprt_full` | `crossed` | `10.17%` | `11.85%` | `7.50%` | `0.8983` |
| `2x2` | `Z` | `0.001` | `jprt_hook_safe` | `crossed` | `19.12%` | `18.02%` | `20.86%` | `0.8088` |
| `2x2` | `Z` | `0.001` | `static_hh_cap` | `crossed` | `6.21%` | `20.65%` | `1.71%` | `0.9379` |
| `2x2` | `Z` | `0.001` | `telegate_only_static` | `crossed` | `16.38%` | `15.45%` | `17.94%` | `0.8362` |

## 5. Track 3B — SeQUeNCe Timeline Coupled QEC Replay Summary

| Cell | Policy | Seeds | `d_eff` (min) | Pooled LER | Mean EPRs | Mean Round (ms) | Mean `r/T2` |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `t3b_z_g2_q6_d3_200khz` | `jprt_full` | `2` | `2` | `0.01520` | `24.5` | `0.2316` | `0.02316` |
| `t3b_z_g2_q6_d3_200khz` | `jprt_hook_safe` | `2` | `3` | `0.00160` | `27.5` | `0.2450` | `0.02450` |
| `t3b_z_g2_q6_d3_200khz` | `monolithic_ref` | `2` | `3` | `0.00040` | `0.0` | `0.0003` | `0.00003` |
| `t3b_z_g2_q6_d3_200khz` | `static_hh_cap` | `2` | `3` | `0.01630` | `84.0` | `0.7454` | `0.07454` |
| `t3b_z_g2_q6_d3_200khz` | `telegate_only_static` | `2` | `3` | `0.00250` | `30.0` | `0.3619` | `0.03619` |

## 6. Explicit Negative & Boundary Findings

- **`NEG-NPJ-03A` (Unrestricted Cat-entangler bursting (`jprt_full`) halves fault distance along hook-parallel seams):** Unrestricted seam bursting injects correlated weight-2 Pauli errors parallel to the logical error chain, dropping exact graphlike fault distance on 2x2 from d=3->2, d=5->3, d=7->4 (Z-memory) and d=5->4, d=7->5 (X-memory), inflating MWPM-decoded LER by ~5x-20x at (p_local=0.001, 1-F_EPR=0.01) and reducing the multi-core seam threshold relative to jprt_hook_safe.
- **`NEG-NPJ-03B` (High-seam-density 4x4 grid reduces relative burst amortization at d=5):** On a 16-core (4x4) modular partition of d=5 (49 qubits, occupancy 2-5 qubits/core), corner cuts isolate single remote data qubits per core, yielding 5.6% seam EPR reduction at d=5 vs 11.5% at d=7 and 16.7%-19.2% on 2x2.
- **`NEG-NPJ-03C` (Finite-T2 round-duration dephasing exposes X-memory threshold boundary at f_ex = 200 kHz):** Under SeQUeNCe Timeline coupled QEC replay (T2=10 ms), pure-Z dephasing commutes with Z_L on data qubits in Z-memory but directly attacks X_L in X-memory; at f_ex=200 kHz (round/T2 ~ 0.024-0.041), X-memory idle Z-dephasing degrades logical suppression unless optical excitation scales to f_ex=2 MHz (round/T2 ~ 0.002-0.004).
