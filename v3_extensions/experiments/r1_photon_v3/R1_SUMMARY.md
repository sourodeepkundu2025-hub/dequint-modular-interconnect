# R-NPJ-1 Confirmatory Study Summary (EXP-NPJ-01): Microscopic HOM Visibility & Detector Dark Counts

- **Evidence Classes (Strictly Non-Pooled):** `EC-1` (exact Barrett-Kok double-heralding + $\rho^*$ boundary) + `EC-2` (4-qubit Qiskit `DensityMatrix` verification, `max_abs_err = 1.44e-15`) + `EC-3` (SeQUeNCe 1.3.0 Timeline confirm runs).
- **Kill Criterion (`KILL-NPJ-01`):** `passed = True` | `ec2_max_abs_err = 1.44e-15` | `ideal_limit_max_err = 3.71e-16`.

## EC-1 Analytical Shift Slice (`eta_arm=0.60`, `F_base=0.99`, `e_loc=0.002`, `T2=10 ms`)

| V_HOM | p_dark | F_0 (micro) | False Herald % | Mode | F_pur (rho=0) | rho* | f_ex_min (kHz) |
| ---: | ---: | ---: | ---: | :--- | ---: | ---: | ---: |
| 1.00 | 0e+00 | 0.9900 | 0.00% | `werner_twirled_bbpssw` | 0.9917 | 0.00196 | 574.8 |
| 1.00 | 0e+00 | 0.9900 | 0.00% | `raw_nonwerner_bbpssw` | 0.9917 | 0.00112 | 1021.9 |
| 1.00 | 0e+00 | 0.9900 | 0.00% | `phase_aligned_dejmps` | 0.9917 | 0.00316 | 355.2 |
| 0.98 | 1e-04 | 0.9795 | 0.09% | `werner_twirled_bbpssw` | 0.9844 | 0.00578 | 193.2 |
| 0.98 | 1e-04 | 0.9795 | 0.09% | `raw_nonwerner_bbpssw` | 0.9717 | 0.00000 | Unreachable |
| 0.98 | 1e-04 | 0.9795 | 0.09% | `phase_aligned_dejmps` | 0.9908 | 0.02006 | 55.4 |
| 0.95 | 1e-04 | 0.9647 | 0.09% | `werner_twirled_bbpssw` | 0.9740 | 0.01067 | 104.3 |
| 0.95 | 1e-04 | 0.9647 | 0.09% | `raw_nonwerner_bbpssw` | 0.9432 | 0.00000 | Unreachable |
| 0.95 | 1e-04 | 0.9647 | 0.09% | `phase_aligned_dejmps` | 0.9899 | 0.04052 | 27.4 |
| 0.92 | 5e-04 | 0.9473 | 0.46% | `werner_twirled_bbpssw` | 0.9614 | 0.01581 | 70.2 |
| 0.92 | 5e-04 | 0.9473 | 0.46% | `raw_nonwerner_bbpssw` | 0.9141 | 0.00000 | Unreachable |
| 0.92 | 5e-04 | 0.9473 | 0.46% | `phase_aligned_dejmps` | 0.9864 | 0.05766 | 19.2 |
| 0.90 | 5e-04 | 0.9375 | 0.46% | `werner_twirled_bbpssw` | 0.9540 | 0.01843 | 60.2 |
| 0.90 | 5e-04 | 0.9375 | 0.46% | `raw_nonwerner_bbpssw` | 0.8962 | 0.00000 | Unreachable |
| 0.90 | 5e-04 | 0.9375 | 0.46% | `phase_aligned_dejmps` | 0.9851 | 0.06714 | 16.5 |
| 0.85 | 1e-03 | 0.9100 | 0.91% | `werner_twirled_bbpssw` | 0.9327 | 0.02484 | 44.6 |
| 0.85 | 1e-03 | 0.9100 | 0.91% | `raw_nonwerner_bbpssw` | 0.8517 | 0.00000 | Unreachable |
| 0.85 | 1e-03 | 0.9100 | 0.91% | `phase_aligned_dejmps` | 0.9778 | 0.08675 | 12.7 |

## EC-3 Confirmatory Event-Network Means (`CONFIRM_SEEDS`, `n=20`)

| Cell | V_HOM | p_dark | F_0 | Arm | Completed | Qualified | Shed | Mean Attempts | Pur Hops | Mean Fid (cond.) |
| :--- | ---: | ---: | ---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `fast_crossover95_congested_v0p85_pd1e-3` | 0.85 | 1e-03 | 0.8743 | `always_raw` | 100.0% | 0.0% | 0.0 | 704 | 0.0 | 0.7053 |
| `fast_crossover95_congested_v0p85_pd1e-3` | 0.85 | 1e-03 | 0.8743 | `always_purify` | 100.0% | 0.5% | 0.0 | 1667 | 127.8 | 0.7403 |
| `fast_crossover95_congested_v0p85_pd1e-3` | 0.85 | 1e-03 | 0.8743 | `joint_gate_plus_admission` | 20.2% | 0.8% | 38.3 | 128 | 9.7 | 0.8891 |
| `fast_crossover95_congested_v0p85_pd1e-3` | 0.85 | 1e-03 | 0.8743 | `joint_gate_dejmps` | 20.2% | 19.8% | 38.3 | 132 | 9.7 | 0.9293 |
| `fast_crossover95_congested_v0p90_pd5e-4` | 0.90 | 5e-04 | 0.9003 | `always_raw` | 100.0% | 0.0% | 0.0 | 706 | 0.0 | 0.7550 |
| `fast_crossover95_congested_v0p90_pd5e-4` | 0.90 | 5e-04 | 0.9003 | `always_purify` | 100.0% | 13.4% | 0.0 | 1615 | 127.8 | 0.7846 |
| `fast_crossover95_congested_v0p90_pd5e-4` | 0.90 | 5e-04 | 0.9003 | `joint_gate_plus_admission` | 20.2% | 17.7% | 38.3 | 122 | 9.7 | 0.9106 |
| `fast_crossover95_congested_v0p90_pd5e-4` | 0.90 | 5e-04 | 0.9003 | `joint_gate_dejmps` | 48.5% | 23.0% | 24.7 | 478 | 36.9 | 0.9097 |
| `fast_crossover95_congested_v0p95_pd1e-4` | 0.95 | 1e-04 | 0.9260 | `always_raw` | 100.0% | 20.1% | 0.0 | 707 | 0.0 | 0.8077 |
| `fast_crossover95_congested_v0p95_pd1e-4` | 0.95 | 1e-04 | 0.9260 | `always_purify` | 100.0% | 18.3% | 0.0 | 1576 | 127.8 | 0.8288 |
| `fast_crossover95_congested_v0p95_pd1e-4` | 0.95 | 1e-04 | 0.9260 | `joint_gate_plus_admission` | 20.2% | 20.1% | 38.3 | 49 | 0.0 | 0.9189 |
| `fast_crossover95_congested_v0p95_pd1e-4` | 0.95 | 1e-04 | 0.9260 | `joint_gate_dejmps` | 48.5% | 40.6% | 24.7 | 381 | 27.2 | 0.9102 |
| `fast_crossover95_congested_v1p00_pd0` | 1.00 | 0e+00 | 0.9500 | `always_raw` | 100.0% | 20.2% | 0.0 | 707 | 0.0 | 0.8604 |
| `fast_crossover95_congested_v1p00_pd0` | 1.00 | 0e+00 | 0.9500 | `always_purify` | 100.0% | 35.2% | 0.0 | 1521 | 127.8 | 0.8714 |
| `fast_crossover95_congested_v1p00_pd0` | 1.00 | 0e+00 | 0.9500 | `joint_gate_plus_admission` | 48.5% | 43.8% | 24.7 | 365 | 27.2 | 0.9226 |
| `fast_crossover95_congested_v1p00_pd0` | 1.00 | 0e+00 | 0.9500 | `joint_gate_dejmps` | 48.5% | 46.1% | 24.7 | 365 | 27.2 | 0.9247 |
| `fast_highF_free_v0p85_pd1e-3` | 0.85 | 1e-03 | 0.9010 | `always_raw` | 100.0% | 0.0% | 0.0 | 682 | 0.0 | 0.7594 |
| `fast_highF_free_v0p85_pd1e-3` | 0.85 | 1e-03 | 0.9010 | `always_purify` | 100.0% | 17.6% | 0.0 | 1587 | 127.8 | 0.7966 |
| `fast_highF_free_v0p85_pd1e-3` | 0.85 | 1e-03 | 0.9010 | `joint_gate_plus_admission` | 20.2% | 18.0% | 38.3 | 121 | 9.7 | 0.9116 |
| `fast_highF_free_v0p85_pd1e-3` | 0.85 | 1e-03 | 0.9010 | `joint_gate_dejmps` | 75.1% | 49.3% | 11.9 | 991 | 75.2 | 0.9175 |
| `fast_highF_free_v0p90_pd5e-4` | 0.90 | 5e-04 | 0.9282 | `always_raw` | 100.0% | 20.2% | 0.0 | 683 | 0.0 | 0.8150 |
| `fast_highF_free_v0p90_pd5e-4` | 0.90 | 5e-04 | 0.9282 | `always_purify` | 100.0% | 19.9% | 0.0 | 1543 | 127.8 | 0.8439 |
| `fast_highF_free_v0p90_pd5e-4` | 0.90 | 5e-04 | 0.9282 | `joint_gate_plus_admission` | 47.4% | 20.2% | 25.2 | 356 | 26.1 | 0.8968 |
| `fast_highF_free_v0p90_pd5e-4` | 0.90 | 5e-04 | 0.9282 | `joint_gate_dejmps` | 91.1% | 68.9% | 4.2 | 1239 | 96.2 | 0.9157 |
| `fast_highF_free_v0p95_pd1e-4` | 0.95 | 1e-04 | 0.9550 | `always_raw` | 100.0% | 40.3% | 0.0 | 683 | 0.0 | 0.8743 |
| `fast_highF_free_v0p95_pd1e-4` | 0.95 | 1e-04 | 0.9550 | `always_purify` | 100.0% | 46.8% | 0.0 | 1482 | 127.8 | 0.8913 |
| `fast_highF_free_v0p95_pd1e-4` | 0.95 | 1e-04 | 0.9550 | `joint_gate_plus_admission` | 48.5% | 46.8% | 24.7 | 366 | 27.2 | 0.9292 |
| `fast_highF_free_v0p95_pd1e-4` | 0.95 | 1e-04 | 0.9550 | `joint_gate_dejmps` | 98.6% | 86.5% | 0.7 | 1402 | 114.2 | 0.9296 |
| `fast_highF_free_v1p00_pd0` | 1.00 | 0e+00 | 0.9800 | `always_raw` | 100.0% | 87.3% | 0.0 | 684 | 0.0 | 0.9337 |
| `fast_highF_free_v1p00_pd0` | 1.00 | 0e+00 | 0.9800 | `always_purify` | 100.0% | 86.4% | 0.0 | 1442 | 127.8 | 0.9348 |
| `fast_highF_free_v1p00_pd0` | 1.00 | 0e+00 | 0.9800 | `joint_gate_plus_admission` | 98.6% | 86.7% | 0.7 | 802 | 22.6 | 0.9345 |
| `fast_highF_free_v1p00_pd0` | 1.00 | 0e+00 | 0.9800 | `joint_gate_dejmps` | 99.8% | 92.8% | 0.1 | 987 | 51.6 | 0.9368 |

## Key EC-3 Paired Contrasts (20,000-Resample Clustered Bootstrap, Exact Wilcoxon, Holm-Bonferroni)

| Contrast ID | n | Mean A | Mean B | Delta (A-B) | 95% CI | RoM | Wilcoxon p | Holm p_adj | W/T/L |
| :--- | ---: | ---: | ---: | ---: | :--- | ---: | ---: | ---: | :--- |
| `fast_crossover95_congested_v0p85_pd1e-3:joint_gate_plus_admission_vs_always_raw:quality_qualified_rate` | 20 | 0.008333 | 0 | +0.008333 | [+0.003125, +0.01354] | None | 0.01562 | 0.09375 | 7/13/0 |
| `fast_crossover95_congested_v0p85_pd1e-3:joint_gate_plus_admission_vs_always_purify:quality_qualified_rate` | 20 | 0.008333 | 0.005208 | +0.003125 | [+0, +0.00625] | +0.600 | 0.25 | 0.75 | 3/17/0 |
| `fast_crossover95_congested_v0p85_pd1e-3:joint_gate_plus_admission_vs_always_raw:attempts` | 20 | 128 | 704 | -576 | [-628.2, -519.5] | -0.818 | 1.907e-06 | 6.866e-05 | 0/0/20 |
| `fast_crossover95_congested_v0p85_pd1e-3:joint_gate_plus_admission_vs_always_purify:attempts` | 20 | 128 | 1667 | -1540 | [-1628, -1452] | -0.923 | 1.907e-06 | 6.866e-05 | 0/0/20 |
| `fast_crossover95_congested_v0p85_pd1e-3:joint_gate_dejmps_vs_always_raw:quality_qualified_rate` | 20 | 0.1979 | 0 | +0.1979 | [+0.1719, +0.224] | None | 1.907e-06 | 6.866e-05 | 20/0/0 |
| `fast_crossover95_congested_v0p85_pd1e-3:joint_gate_dejmps_vs_always_purify:quality_qualified_rate` | 20 | 0.1979 | 0.005208 | +0.1927 | [+0.1677, +0.2167] | +37.000 | 1.907e-06 | 6.866e-05 | 20/0/0 |
| `fast_crossover95_congested_v0p85_pd1e-3:joint_gate_dejmps_vs_joint_gate_plus_admission:quality_qualified_rate` | 20 | 0.1979 | 0.008333 | +0.1896 | [+0.1656, +0.2125] | +22.750 | 1.907e-06 | 6.866e-05 | 20/0/0 |
| `fast_crossover95_congested_v0p85_pd1e-3:joint_gate_dejmps_vs_joint_gate_plus_admission:attempts` | 20 | 131.9 | 128 | +3.95 | [+1.25, +7.35] | +0.031 | 0.01562 | 0.09375 | 7/13/0 |
| `fast_crossover95_congested_v0p85_pd1e-3:always_purify_vs_always_raw:quality_qualified_rate` | 20 | 0.005208 | 0 | +0.005208 | [+0.002083, +0.009375] | None | 0.0625 | 0.25 | 5/15/0 |
| `fast_crossover95_congested_v0p90_pd5e-4:joint_gate_plus_admission_vs_always_raw:quality_qualified_rate` | 20 | 0.1771 | 0 | +0.1771 | [+0.1542, +0.2] | None | 1.907e-06 | 6.866e-05 | 20/0/0 |
| `fast_crossover95_congested_v0p90_pd5e-4:joint_gate_plus_admission_vs_always_purify:quality_qualified_rate` | 20 | 0.1771 | 0.1344 | +0.04271 | [+0.02917, +0.05729] | +0.318 | 7.629e-06 | 7.629e-05 | 18/2/0 |
| `fast_crossover95_congested_v0p90_pd5e-4:joint_gate_plus_admission_vs_always_raw:attempts` | 20 | 121.7 | 706.4 | -584.7 | [-634.2, -532.2] | -0.828 | 1.907e-06 | 6.866e-05 | 0/0/20 |
| `fast_crossover95_congested_v0p90_pd5e-4:joint_gate_plus_admission_vs_always_purify:attempts` | 20 | 121.7 | 1615 | -1494 | [-1580, -1409] | -0.925 | 1.907e-06 | 6.866e-05 | 0/0/20 |
| `fast_crossover95_congested_v0p90_pd5e-4:joint_gate_dejmps_vs_always_raw:quality_qualified_rate` | 20 | 0.2302 | 0 | +0.2302 | [+0.2, +0.2583] | None | 1.907e-06 | 6.866e-05 | 20/0/0 |
| `fast_crossover95_congested_v0p90_pd5e-4:joint_gate_dejmps_vs_always_purify:quality_qualified_rate` | 20 | 0.2302 | 0.1344 | +0.09583 | [+0.07917, +0.1125] | +0.713 | 1.907e-06 | 6.866e-05 | 20/0/0 |
| `fast_crossover95_congested_v0p90_pd5e-4:joint_gate_dejmps_vs_joint_gate_plus_admission:quality_qualified_rate` | 20 | 0.2302 | 0.1771 | +0.05312 | [+0.03958, +0.06667] | +0.300 | 3.815e-06 | 6.866e-05 | 19/1/0 |
| `fast_crossover95_congested_v0p90_pd5e-4:joint_gate_dejmps_vs_joint_gate_plus_admission:attempts` | 20 | 478.2 | 121.7 | +356.6 | [+326.1, +386.5] | +2.931 | 1.907e-06 | 6.866e-05 | 20/0/0 |
| `fast_crossover95_congested_v0p90_pd5e-4:always_purify_vs_always_raw:quality_qualified_rate` | 20 | 0.1344 | 0 | +0.1344 | [+0.1083, +0.1604] | None | 1.907e-06 | 6.866e-05 | 20/0/0 |
| `fast_crossover95_congested_v0p95_pd1e-4:joint_gate_plus_admission_vs_always_raw:quality_qualified_rate` | 20 | 0.201 | 0.201 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/20/0 |
| `fast_crossover95_congested_v0p95_pd1e-4:joint_gate_plus_admission_vs_always_purify:quality_qualified_rate` | 20 | 0.201 | 0.1833 | +0.01771 | [+0.009375, +0.02708] | +0.097 | 0.004639 | 0.03711 | 12/7/1 |
| `fast_crossover95_congested_v0p95_pd1e-4:joint_gate_plus_admission_vs_always_raw:attempts` | 20 | 48.85 | 707 | -658.1 | [-697.4, -616] | -0.931 | 1.907e-06 | 6.866e-05 | 0/0/20 |
| `fast_crossover95_congested_v0p95_pd1e-4:joint_gate_plus_admission_vs_always_purify:attempts` | 20 | 48.85 | 1576 | -1528 | [-1611, -1449] | -0.969 | 1.907e-06 | 6.866e-05 | 0/0/20 |
| `fast_crossover95_congested_v0p95_pd1e-4:joint_gate_dejmps_vs_always_raw:quality_qualified_rate` | 20 | 0.4062 | 0.201 | +0.2052 | [+0.1813, +0.2281] | +1.021 | 1.907e-06 | 6.866e-05 | 20/0/0 |
| `fast_crossover95_congested_v0p95_pd1e-4:joint_gate_dejmps_vs_always_purify:quality_qualified_rate` | 20 | 0.4062 | 0.1833 | +0.2229 | [+0.1958, +0.249] | +1.216 | 1.907e-06 | 6.866e-05 | 20/0/0 |
| `fast_crossover95_congested_v0p95_pd1e-4:joint_gate_dejmps_vs_joint_gate_plus_admission:quality_qualified_rate` | 20 | 0.4062 | 0.201 | +0.2052 | [+0.1813, +0.2281] | +1.021 | 1.907e-06 | 6.866e-05 | 20/0/0 |
| `fast_crossover95_congested_v0p95_pd1e-4:joint_gate_dejmps_vs_joint_gate_plus_admission:attempts` | 20 | 381.3 | 48.85 | +332.4 | [+303.6, +360.2] | +6.806 | 1.907e-06 | 6.866e-05 | 20/0/0 |
| `fast_crossover95_congested_v0p95_pd1e-4:always_purify_vs_always_raw:quality_qualified_rate` | 20 | 0.1833 | 0.201 | -0.01771 | [-0.02708, -0.009375] | -0.088 | 0.004639 | 0.03711 | 1/7/12 |
| `fast_crossover95_congested_v1p00_pd0:joint_gate_plus_admission_vs_always_raw:quality_qualified_rate` | 20 | 0.4375 | 0.2021 | +0.2354 | [+0.2125, +0.2573] | +1.165 | 1.907e-06 | 6.866e-05 | 20/0/0 |
| `fast_crossover95_congested_v1p00_pd0:joint_gate_plus_admission_vs_always_purify:quality_qualified_rate` | 20 | 0.4375 | 0.3521 | +0.08542 | [+0.06354, +0.1084] | +0.243 | 3.815e-06 | 6.866e-05 | 19/1/0 |
| `fast_crossover95_congested_v1p00_pd0:joint_gate_plus_admission_vs_always_raw:attempts` | 20 | 365.4 | 707.1 | -341.8 | [-389.8, -291.5] | -0.483 | 1.907e-06 | 6.866e-05 | 0/0/20 |
| `fast_crossover95_congested_v1p00_pd0:joint_gate_plus_admission_vs_always_purify:attempts` | 20 | 365.4 | 1521 | -1156 | [-1232, -1080] | -0.760 | 1.907e-06 | 6.866e-05 | 0/0/20 |
| `fast_crossover95_congested_v1p00_pd0:joint_gate_dejmps_vs_always_raw:quality_qualified_rate` | 20 | 0.4615 | 0.2021 | +0.2594 | [+0.2365, +0.2812] | +1.284 | 1.907e-06 | 6.866e-05 | 20/0/0 |
| `fast_crossover95_congested_v1p00_pd0:joint_gate_dejmps_vs_always_purify:quality_qualified_rate` | 20 | 0.4615 | 0.3521 | +0.1094 | [+0.08438, +0.1344] | +0.311 | 1.907e-06 | 6.866e-05 | 20/0/0 |
| `fast_crossover95_congested_v1p00_pd0:joint_gate_dejmps_vs_joint_gate_plus_admission:quality_qualified_rate` | 20 | 0.4615 | 0.4375 | +0.02396 | [+0.01771, +0.03125] | +0.055 | 1.526e-05 | 0.0001373 | 17/3/0 |
| `fast_crossover95_congested_v1p00_pd0:joint_gate_dejmps_vs_joint_gate_plus_admission:attempts` | 20 | 365.4 | 365.4 | +0.1 | [+0, +0.3] | +0.000 | 1 | 1 | 1/19/0 |
| `fast_crossover95_congested_v1p00_pd0:always_purify_vs_always_raw:quality_qualified_rate` | 20 | 0.3521 | 0.2021 | +0.15 | [+0.1177, +0.1823] | +0.742 | 1.907e-06 | 6.866e-05 | 20/0/0 |
| `fast_highF_free_v0p85_pd1e-3:joint_gate_plus_admission_vs_always_raw:quality_qualified_rate` | 20 | 0.1802 | 0 | +0.1802 | [+0.1573, +0.2021] | None | 1.907e-06 | 6.866e-05 | 20/0/0 |
| `fast_highF_free_v0p85_pd1e-3:joint_gate_plus_admission_vs_always_purify:quality_qualified_rate` | 20 | 0.1802 | 0.176 | +0.004167 | [+0.001042, +0.008333] | +0.024 | 0.125 | 1 | 4/16/0 |
| `fast_highF_free_v0p85_pd1e-3:joint_gate_plus_admission_vs_always_raw:attempts` | 20 | 121.2 | 681.8 | -560.5 | [-607.9, -511.5] | -0.822 | 1.907e-06 | 6.866e-05 | 0/0/20 |
| `fast_highF_free_v0p85_pd1e-3:joint_gate_plus_admission_vs_always_purify:attempts` | 20 | 121.2 | 1587 | -1466 | [-1553, -1382] | -0.924 | 1.907e-06 | 6.866e-05 | 0/0/20 |
| `fast_highF_free_v0p85_pd1e-3:joint_gate_dejmps_vs_always_raw:quality_qualified_rate` | 20 | 0.4927 | 0 | +0.4927 | [+0.4615, +0.524] | None | 1.907e-06 | 6.866e-05 | 20/0/0 |
| `fast_highF_free_v0p85_pd1e-3:joint_gate_dejmps_vs_always_purify:quality_qualified_rate` | 20 | 0.4927 | 0.176 | +0.3167 | [+0.2937, +0.3406] | +1.799 | 1.907e-06 | 6.866e-05 | 20/0/0 |
| `fast_highF_free_v0p85_pd1e-3:joint_gate_dejmps_vs_joint_gate_plus_admission:quality_qualified_rate` | 20 | 0.4927 | 0.1802 | +0.3125 | [+0.2896, +0.3365] | +1.734 | 1.907e-06 | 6.866e-05 | 20/0/0 |
| `fast_highF_free_v0p85_pd1e-3:joint_gate_dejmps_vs_joint_gate_plus_admission:attempts` | 20 | 991 | 121.2 | +869.8 | [+814.5, +926.7] | +7.173 | 1.907e-06 | 6.866e-05 | 20/0/0 |
| `fast_highF_free_v0p85_pd1e-3:always_purify_vs_always_raw:quality_qualified_rate` | 20 | 0.176 | 0 | +0.176 | [+0.1542, +0.1979] | None | 1.907e-06 | 6.866e-05 | 20/0/0 |
| `fast_highF_free_v0p90_pd5e-4:joint_gate_plus_admission_vs_always_raw:quality_qualified_rate` | 20 | 0.2021 | 0.2021 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/20/0 |
| `fast_highF_free_v0p90_pd5e-4:joint_gate_plus_admission_vs_always_purify:quality_qualified_rate` | 20 | 0.2021 | 0.199 | +0.003125 | [+0, +0.00625] | +0.016 | 0.25 | 1 | 3/17/0 |
| `fast_highF_free_v0p90_pd5e-4:joint_gate_plus_admission_vs_always_raw:attempts` | 20 | 355.9 | 683.1 | -327.2 | [-374.3, -280.8] | -0.479 | 1.907e-06 | 6.866e-05 | 0/0/20 |
| `fast_highF_free_v0p90_pd5e-4:joint_gate_plus_admission_vs_always_purify:attempts` | 20 | 355.9 | 1543 | -1187 | [-1268, -1107] | -0.769 | 1.907e-06 | 6.866e-05 | 0/0/20 |
| `fast_highF_free_v0p90_pd5e-4:joint_gate_dejmps_vs_always_raw:quality_qualified_rate` | 20 | 0.6885 | 0.2021 | +0.4865 | [+0.4604, +0.5125] | +2.407 | 1.907e-06 | 6.866e-05 | 20/0/0 |
| `fast_highF_free_v0p90_pd5e-4:joint_gate_dejmps_vs_always_purify:quality_qualified_rate` | 20 | 0.6885 | 0.199 | +0.4896 | [+0.4635, +0.5156] | +2.461 | 1.907e-06 | 6.866e-05 | 20/0/0 |
| `fast_highF_free_v0p90_pd5e-4:joint_gate_dejmps_vs_joint_gate_plus_admission:quality_qualified_rate` | 20 | 0.6885 | 0.2021 | +0.4865 | [+0.4604, +0.5125] | +2.407 | 1.907e-06 | 6.866e-05 | 20/0/0 |
| `fast_highF_free_v0p90_pd5e-4:joint_gate_dejmps_vs_joint_gate_plus_admission:attempts` | 20 | 1239 | 355.9 | +883 | [+809.3, +961] | +2.481 | 1.907e-06 | 6.866e-05 | 20/0/0 |
| `fast_highF_free_v0p90_pd5e-4:always_purify_vs_always_raw:quality_qualified_rate` | 20 | 0.199 | 0.2021 | -0.003125 | [-0.00625, +0] | -0.015 | 0.25 | 1 | 0/17/3 |
| `fast_highF_free_v0p95_pd1e-4:joint_gate_plus_admission_vs_always_raw:quality_qualified_rate` | 20 | 0.4677 | 0.4031 | +0.06458 | [+0.04896, +0.08021] | +0.160 | 3.815e-06 | 6.866e-05 | 19/1/0 |
| `fast_highF_free_v0p95_pd1e-4:joint_gate_plus_admission_vs_always_purify:quality_qualified_rate` | 20 | 0.4677 | 0.4677 | -2.776e-18 | [-0.004167, +0.004167] | +0.000 | 1 | 1 | 2/16/2 |
| `fast_highF_free_v0p95_pd1e-4:joint_gate_plus_admission_vs_always_raw:attempts` | 20 | 365.9 | 683.5 | -317.5 | [-365.4, -269.8] | -0.465 | 1.907e-06 | 6.866e-05 | 0/0/20 |
| `fast_highF_free_v0p95_pd1e-4:joint_gate_plus_admission_vs_always_purify:attempts` | 20 | 365.9 | 1482 | -1116 | [-1190, -1041] | -0.753 | 1.907e-06 | 6.866e-05 | 0/0/20 |
| `fast_highF_free_v0p95_pd1e-4:joint_gate_dejmps_vs_always_raw:quality_qualified_rate` | 20 | 0.8646 | 0.4031 | +0.4615 | [+0.4281, +0.4948] | +1.145 | 1.907e-06 | 6.866e-05 | 20/0/0 |
| `fast_highF_free_v0p95_pd1e-4:joint_gate_dejmps_vs_always_purify:quality_qualified_rate` | 20 | 0.8646 | 0.4677 | +0.3969 | [+0.3688, +0.426] | +0.849 | 1.907e-06 | 6.866e-05 | 20/0/0 |
| `fast_highF_free_v0p95_pd1e-4:joint_gate_dejmps_vs_joint_gate_plus_admission:quality_qualified_rate` | 20 | 0.8646 | 0.4677 | +0.3969 | [+0.3698, +0.426] | +0.849 | 1.907e-06 | 6.866e-05 | 20/0/0 |
| `fast_highF_free_v0p95_pd1e-4:joint_gate_dejmps_vs_joint_gate_plus_admission:attempts` | 20 | 1402 | 365.9 | +1036 | [+956, +1115] | +2.832 | 1.907e-06 | 6.866e-05 | 20/0/0 |
| `fast_highF_free_v0p95_pd1e-4:always_purify_vs_always_raw:quality_qualified_rate` | 20 | 0.4677 | 0.4031 | +0.06458 | [+0.05, +0.07917] | +0.160 | 3.815e-06 | 6.866e-05 | 19/1/0 |
| `fast_highF_free_v1p00_pd0:joint_gate_plus_admission_vs_always_raw:quality_qualified_rate` | 20 | 0.8667 | 0.8729 | -0.00625 | [-0.02083, +0.008333] | -0.007 | 0.4548 | 1 | 4/7/9 |
| `fast_highF_free_v1p00_pd0:joint_gate_plus_admission_vs_always_purify:quality_qualified_rate` | 20 | 0.8667 | 0.8635 | +0.003125 | [-0.009375, +0.01562] | +0.004 | 0.7334 | 1 | 7/8/5 |
| `fast_highF_free_v1p00_pd0:joint_gate_plus_admission_vs_always_raw:attempts` | 20 | 802.2 | 683.5 | +118.7 | [+80.25, +153.6] | +0.174 | 3.624e-05 | 0.0003262 | 18/0/2 |
| `fast_highF_free_v1p00_pd0:joint_gate_plus_admission_vs_always_purify:attempts` | 20 | 802.2 | 1442 | -639.4 | [-698.8, -590.1] | -0.444 | 1.907e-06 | 6.866e-05 | 0/0/20 |
| `fast_highF_free_v1p00_pd0:joint_gate_dejmps_vs_always_raw:quality_qualified_rate` | 20 | 0.9281 | 0.8729 | +0.05521 | [+0.04167, +0.06875] | +0.063 | 3.815e-06 | 6.866e-05 | 19/1/0 |
| `fast_highF_free_v1p00_pd0:joint_gate_dejmps_vs_always_purify:quality_qualified_rate` | 20 | 0.9281 | 0.8635 | +0.06458 | [+0.05104, +0.07917] | +0.075 | 1.907e-06 | 6.866e-05 | 20/0/0 |
| `fast_highF_free_v1p00_pd0:joint_gate_dejmps_vs_joint_gate_plus_admission:quality_qualified_rate` | 20 | 0.9281 | 0.8667 | +0.06146 | [+0.04688, +0.07604] | +0.071 | 3.815e-06 | 6.866e-05 | 19/1/0 |
| `fast_highF_free_v1p00_pd0:joint_gate_dejmps_vs_joint_gate_plus_admission:attempts` | 20 | 987.4 | 802.2 | +185.2 | [+146.2, +231.2] | +0.231 | 1.907e-06 | 6.866e-05 | 20/0/0 |
| `fast_highF_free_v1p00_pd0:always_purify_vs_always_raw:quality_qualified_rate` | 20 | 0.8635 | 0.8729 | -0.009375 | [-0.02292, +0.004167] | -0.011 | 0.3529 | 1 | 5/3/12 |

## Logged Boundary / Neutral / Negative Findings (9 total)

All boundary regimes (untwirled Z-BBPSSW collapse, high-loss dark-count fidelity drop, and non-positive EC-3 contrasts) are preserved honestly in `contrasts.json` (`neg_findings`).
