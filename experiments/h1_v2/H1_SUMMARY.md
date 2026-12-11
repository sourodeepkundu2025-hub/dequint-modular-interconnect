# H1 Confirmatory Study Summary (EXP-DEQ-01)

- **Evidence Classes:** `EC-1` (exact $\rho^*(F_0; e_{\text{loc}})$ boundary) + `EC-2` (exact 4-qubit Qiskit density-matrix `bbpssw_noisy`, `max_err < 1e-12`) + `EC-3` (SeQUeNCe 1.3.0 Timeline simulation, non-pooled).
- **Locked Dev Parameters (tuned strictly on DEV_SEEDS 1001..1010):** `kappa=1.1`, `fidelity_shed_tol=0.02`, `deadline_shed_gamma=0.95`.
- **Kill Criterion (`KILL-DEQ-01`) Preregistered Status:** `passed = False` | `c10_collapse_reproduced = True` | `non_inferiority_passed = True`.

> **Honest Interpretation:** Preregistered KILL-DEQ-01 evaluated strictly on fast_midF_free (F0=0.88) and fast_borderF_free (F0=0.92). At F_min=0.90, 2-hop purified fidelity for F0<=0.92 remains <0.90, so joint_gate_plus_admission achieves major EPR attempt reduction (-53% to -95%) and C10 collapse avoidance without >=+3pp quality-qualified gain over both baselines at F0<=0.92; supplementary F0 in {0.94, 0.95} cells map the exact positive crossover band.

## Per-Cell Summary Means (EC-3, Confirmation Seeds)

| Tier | Cell | Arm | n | Completed | Qualified (%) | Shed | Mean Attempts | Mean Pur Hops | Mean Fid (cond.) |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| primary | `fast_borderF_free` | `always_raw` | 20 | 100.0% | 19.9% | 0.0 | 684 | 0.0 | 0.7955 |
| primary | `fast_borderF_free` | `always_purify` | 20 | 100.0% | 19.4% | 0.0 | 1559 | 127.8 | 0.8293 |
| primary | `fast_borderF_free` | `coherence_gate_only` | 20 | 100.0% | 19.4% | 0.0 | 1494 | 119.5 | 0.8270 |
| primary | `fast_borderF_free` | `admission_only` | 20 | 20.2% | 20.0% | 38.3 | 49 | 0.0 | 0.9129 |
| primary | `fast_borderF_free` | `joint_gate_plus_admission` | 20 | 20.2% | 20.0% | 38.3 | 50 | 0.1 | 0.9131 |
| primary | `fast_highF_free` | `always_raw` | 20 | 100.0% | 87.3% | 0.0 | 684 | 0.0 | 0.9337 |
| primary | `fast_highF_free` | `always_purify` | 20 | 100.0% | 86.4% | 0.0 | 1442 | 127.8 | 0.9348 |
| primary | `fast_highF_free` | `coherence_gate_only` | 20 | 100.0% | 86.7% | 0.0 | 822 | 22.6 | 0.9334 |
| primary | `fast_highF_free` | `admission_only` | 20 | 98.6% | 87.3% | 0.7 | 663 | 0.0 | 0.9347 |
| primary | `fast_highF_free` | `joint_gate_plus_admission` | 20 | 98.6% | 86.7% | 0.7 | 802 | 22.6 | 0.9345 |
| primary | `fast_midF_free` | `always_raw` | 20 | 100.0% | 0.0% | 0.0 | 684 | 0.0 | 0.7143 |
| primary | `fast_midF_free` | `always_purify` | 20 | 100.0% | 6.1% | 0.0 | 1649 | 127.8 | 0.7596 |
| primary | `fast_midF_free` | `coherence_gate_only` | 20 | 100.0% | 6.1% | 0.0 | 1640 | 127.8 | 0.7596 |
| primary | `fast_midF_free` | `admission_only` | 20 | 0.0% | 0.0% | 48.0 | 0 | 0.0 | None |
| primary | `fast_midF_free` | `joint_gate_plus_admission` | 20 | 20.2% | 6.8% | 38.3 | 125 | 9.7 | 0.8943 |
| primary | `fast_midF_restored` | `always_raw` | 20 | 100.0% | 0.0% | 0.0 | 1419 | 0.0 | 0.6423 |
| primary | `fast_midF_restored` | `always_purify` | 20 | 100.0% | 0.0% | 0.0 | 3208 | 255.5 | 0.6890 |
| primary | `fast_midF_restored` | `coherence_gate_only` | 20 | 100.0% | 0.0% | 0.0 | 3206 | 255.5 | 0.6891 |
| primary | `fast_midF_restored` | `admission_only` | 20 | 0.0% | 0.0% | 48.0 | 0 | 0.0 | None |
| primary | `fast_midF_restored` | `joint_gate_plus_admission` | 20 | 0.0% | 0.0% | 48.0 | 0 | 0.0 | None |
| primary | `slow_lowF` | `always_raw` | 20 | 100.0% | 0.0% | 0.0 | 686 | 0.0 | 0.3926 |
| primary | `slow_lowF` | `always_purify` | 20 | 57.9% | 0.0% | 0.0 | 1677 | 122.3 | 0.3764 |
| primary | `slow_lowF` | `coherence_gate_only` | 20 | 100.0% | 0.0% | 0.0 | 686 | 0.0 | 0.3926 |
| primary | `slow_lowF` | `admission_only` | 20 | 0.0% | 0.0% | 48.0 | 0 | 0.0 | None |
| primary | `slow_lowF` | `joint_gate_plus_admission` | 20 | 0.0% | 0.0% | 48.0 | 0 | 0.0 | None |
| primary | `slow_midF` | `always_raw` | 20 | 100.0% | 0.0% | 0.0 | 686 | 0.0 | 0.6604 |
| primary | `slow_midF` | `always_purify` | 20 | 73.8% | 0.0% | 0.0 | 1486 | 125.5 | 0.5543 |
| primary | `slow_midF` | `coherence_gate_only` | 20 | 100.0% | 0.0% | 0.0 | 686 | 0.0 | 0.6604 |
| primary | `slow_midF` | `admission_only` | 20 | 0.0% | 0.0% | 48.0 | 0 | 0.0 | None |
| primary | `slow_midF` | `joint_gate_plus_admission` | 20 | 0.0% | 0.0% | 48.0 | 0 | 0.0 | None |
| supplementary_crossover | `fast_crossover94_free` | `always_raw` | 20 | 100.0% | 20.2% | 0.0 | 684 | 0.0 | 0.8393 |
| supplementary_crossover | `fast_crossover94_free` | `always_purify` | 20 | 100.0% | 29.4% | 0.0 | 1517 | 127.8 | 0.8647 |
| supplementary_crossover | `fast_crossover94_free` | `coherence_gate_only` | 20 | 100.0% | 29.3% | 0.0 | 1446 | 118.0 | 0.8631 |
| supplementary_crossover | `fast_crossover94_free` | `admission_only` | 20 | 20.2% | 20.2% | 38.3 | 49 | 0.0 | 0.9328 |
| supplementary_crossover | `fast_crossover94_free` | `joint_gate_plus_admission` | 20 | 48.5% | 29.5% | 24.7 | 372 | 27.2 | 0.9106 |
| supplementary_crossover | `fast_crossover95_congested` | `always_raw` | 20 | 100.0% | 20.2% | 0.0 | 707 | 0.0 | 0.8604 |
| supplementary_crossover | `fast_crossover95_congested` | `always_purify` | 20 | 100.0% | 35.2% | 0.0 | 1521 | 127.8 | 0.8714 |
| supplementary_crossover | `fast_crossover95_congested` | `coherence_gate_only` | 20 | 100.0% | 37.2% | 0.0 | 1448 | 116.7 | 0.8717 |
| supplementary_crossover | `fast_crossover95_congested` | `admission_only` | 20 | 48.5% | 20.2% | 24.7 | 196 | 0.0 | 0.9127 |
| supplementary_crossover | `fast_crossover95_congested` | `joint_gate_plus_admission` | 20 | 48.5% | 43.8% | 24.7 | 365 | 27.2 | 0.9226 |
| supplementary_crossover | `fast_crossover95_free` | `always_raw` | 20 | 100.0% | 20.2% | 0.0 | 684 | 0.0 | 0.8621 |
| supplementary_crossover | `fast_crossover95_free` | `always_purify` | 20 | 100.0% | 43.6% | 0.0 | 1494 | 127.8 | 0.8823 |
| supplementary_crossover | `fast_crossover95_free` | `coherence_gate_only` | 20 | 100.0% | 43.4% | 0.0 | 1428 | 118.0 | 0.8811 |
| supplementary_crossover | `fast_crossover95_free` | `admission_only` | 20 | 48.5% | 20.2% | 24.7 | 196 | 0.0 | 0.9129 |
| supplementary_crossover | `fast_crossover95_free` | `joint_gate_plus_admission` | 20 | 48.5% | 43.9% | 24.7 | 368 | 27.2 | 0.9230 |
| robustness | `robust_borderF_eloc_002` | `always_raw` | 12 | 100.0% | 19.6% | 0.0 | 685 | 0.0 | 0.7966 |
| robustness | `robust_borderF_eloc_002` | `always_purify` | 12 | 100.0% | 19.3% | 0.0 | 1562 | 126.9 | 0.8268 |
| robustness | `robust_borderF_eloc_002` | `coherence_gate_only` | 12 | 100.0% | 19.4% | 0.0 | 1483 | 118.7 | 0.8250 |
| robustness | `robust_borderF_eloc_002` | `admission_only` | 12 | 20.1% | 19.8% | 38.3 | 54 | 0.0 | 0.9125 |
| robustness | `robust_borderF_eloc_002` | `joint_gate_plus_admission` | 12 | 20.1% | 19.8% | 38.3 | 54 | 0.1 | 0.9126 |
| robustness | `robust_borderF_eloc_005` | `always_raw` | 12 | 100.0% | 19.6% | 0.0 | 685 | 0.0 | 0.7966 |
| robustness | `robust_borderF_eloc_005` | `always_purify` | 12 | 100.0% | 19.1% | 0.0 | 1566 | 126.9 | 0.8213 |
| robustness | `robust_borderF_eloc_005` | `coherence_gate_only` | 12 | 100.0% | 19.3% | 0.0 | 1487 | 118.6 | 0.8199 |
| robustness | `robust_borderF_eloc_005` | `admission_only` | 12 | 20.1% | 19.8% | 38.3 | 54 | 0.0 | 0.9125 |
| robustness | `robust_borderF_eloc_005` | `joint_gate_plus_admission` | 12 | 20.1% | 19.8% | 38.3 | 54 | 0.1 | 0.9125 |
| robustness | `robust_cross95_eloc_002` | `always_raw` | 12 | 100.0% | 20.1% | 0.0 | 685 | 0.0 | 0.8627 |
| robustness | `robust_cross95_eloc_002` | `always_purify` | 12 | 100.0% | 43.1% | 0.0 | 1512 | 126.9 | 0.8789 |
| robustness | `robust_cross95_eloc_002` | `coherence_gate_only` | 12 | 100.0% | 43.1% | 0.0 | 1429 | 116.8 | 0.8782 |
| robustness | `robust_cross95_eloc_002` | `admission_only` | 12 | 49.5% | 20.1% | 24.2 | 196 | 0.0 | 0.9125 |
| robustness | `robust_cross95_eloc_002` | `joint_gate_plus_admission` | 12 | 49.5% | 43.8% | 24.2 | 370 | 28.2 | 0.9211 |
| robustness | `robust_cross95_eloc_005` | `always_raw` | 12 | 100.0% | 20.1% | 0.0 | 685 | 0.0 | 0.8627 |
| robustness | `robust_cross95_eloc_005` | `always_purify` | 12 | 100.0% | 38.2% | 0.0 | 1516 | 126.9 | 0.8731 |
| robustness | `robust_cross95_eloc_005` | `coherence_gate_only` | 12 | 100.0% | 38.2% | 0.0 | 1432 | 116.8 | 0.8730 |
| robustness | `robust_cross95_eloc_005` | `admission_only` | 12 | 49.5% | 20.1% | 24.2 | 196 | 0.0 | 0.9125 |
| robustness | `robust_cross95_eloc_005` | `joint_gate_plus_admission` | 12 | 49.5% | 38.9% | 24.2 | 372 | 28.2 | 0.9183 |
| robustness | `robust_cross95_t2_085` | `always_raw` | 12 | 100.0% | 20.1% | 0.0 | 685 | 0.0 | 0.8627 |
| robustness | `robust_cross95_t2_085` | `always_purify` | 12 | 100.0% | 44.8% | 0.0 | 1508 | 126.9 | 0.8827 |
| robustness | `robust_cross95_t2_085` | `coherence_gate_only` | 12 | 100.0% | 44.8% | 0.0 | 1427 | 116.8 | 0.8817 |
| robustness | `robust_cross95_t2_085` | `admission_only` | 12 | 49.5% | 20.1% | 24.2 | 196 | 0.0 | 0.9125 |
| robustness | `robust_cross95_t2_085` | `joint_gate_plus_admission` | 12 | 49.5% | 45.3% | 24.2 | 370 | 28.2 | 0.9230 |
| robustness | `robust_cross95_t2_115` | `always_raw` | 12 | 100.0% | 20.1% | 0.0 | 685 | 0.0 | 0.8627 |
| robustness | `robust_cross95_t2_115` | `always_purify` | 12 | 100.0% | 44.8% | 0.0 | 1508 | 126.9 | 0.8827 |
| robustness | `robust_cross95_t2_115` | `coherence_gate_only` | 12 | 100.0% | 44.6% | 0.0 | 1427 | 117.2 | 0.8818 |
| robustness | `robust_cross95_t2_115` | `admission_only` | 12 | 49.5% | 20.1% | 24.2 | 196 | 0.0 | 0.9125 |
| robustness | `robust_cross95_t2_115` | `joint_gate_plus_admission` | 12 | 49.5% | 45.3% | 24.2 | 370 | 28.2 | 0.9230 |
| robustness | `scale_8x8_fast_borderF` | `always_raw` | 12 | 100.0% | 5.7% | 0.0 | 1393 | 0.0 | 0.6543 |
| robustness | `scale_8x8_fast_borderF` | `always_purify` | 12 | 100.0% | 5.7% | 0.0 | 3105 | 251.1 | 0.7054 |
| robustness | `scale_8x8_fast_borderF` | `coherence_gate_only` | 12 | 100.0% | 5.6% | 0.0 | 3099 | 248.8 | 0.7046 |
| robustness | `scale_8x8_fast_borderF` | `admission_only` | 12 | 5.9% | 5.7% | 45.2 | 18 | 0.0 | 0.9115 |
| robustness | `scale_8x8_fast_borderF` | `joint_gate_plus_admission` | 12 | 5.9% | 5.7% | 45.2 | 18 | 0.0 | 0.9115 |
| robustness | `scale_8x8_fast_cross95` | `always_raw` | 12 | 100.0% | 5.9% | 0.0 | 1393 | 0.0 | 0.7556 |
| robustness | `scale_8x8_fast_cross95` | `always_purify` | 12 | 100.0% | 14.2% | 0.0 | 2982 | 251.1 | 0.7888 |
| robustness | `scale_8x8_fast_cross95` | `coherence_gate_only` | 12 | 100.0% | 14.1% | 0.0 | 2982 | 248.2 | 0.7885 |
| robustness | `scale_8x8_fast_cross95` | `admission_only` | 12 | 15.8% | 5.9% | 40.4 | 69 | 0.0 | 0.9098 |
| robustness | `scale_8x8_fast_cross95` | `joint_gate_plus_admission` | 12 | 15.8% | 14.4% | 40.4 | 133 | 9.5 | 0.9208 |

## Key Paired Contrasts (20,000-Resample Clustered Bootstrap 95% CI, Exact Wilcoxon, Holm-Bonferroni)

| Contrast ID | Family | n | Mean A | Mean B | Delta (A-B) | 95% CI | RoM | Wilcoxon p | Holm p_adj | W/T/L |
| :--- | :--- | ---: | ---: | ---: | ---: | :--- | ---: | ---: | ---: | :--- |
| `fast_borderF_free:joint_gate_plus_admission_vs_always_raw:quality_qualified_rate` | `H1_primary` | 20 | 0.2 | 0.199 | +0.001042 | [+0, +0.003125] | +0.005 | 1 | 1 | 1/19/0 |
| `fast_borderF_free:joint_gate_plus_admission_vs_always_purify:quality_qualified_rate` | `H1_primary` | 20 | 0.2 | 0.1938 | +0.00625 | [-0.001042, +0.01354] | +0.032 | 0.1953 | 1 | 7/12/1 |
| `fast_borderF_free:coherence_gate_only_vs_always_raw:quality_qualified_rate` | `H1_primary` | 20 | 0.1938 | 0.199 | -0.005208 | [-0.01146, +0] | -0.026 | 0.09375 | 1 | 1/14/5 |
| `fast_borderF_free:coherence_gate_only_vs_always_purify:quality_qualified_rate` | `H1_primary` | 20 | 0.1938 | 0.1938 | -6.939e-19 | [-0.00625, +0.00625] | +0.000 | 1 | 1 | 2/16/2 |
| `fast_borderF_free:joint_gate_plus_admission_vs_always_raw:attempts` | `H1_primary` | 20 | 49.8 | 683.5 | -633.8 | [-671.5, -594.4] | -0.927 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `fast_borderF_free:joint_gate_plus_admission_vs_always_purify:attempts` | `H1_primary` | 20 | 49.8 | 1559 | -1509 | [-1588, -1433] | -0.968 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `fast_borderF_free:coherence_gate_only_vs_always_purify:completion_rate` | `H1_primary` | 20 | 1 | 1 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/20/0 |
| `fast_borderF_free:always_purify_vs_always_raw:completion_rate` | `H1_primary` | 20 | 1 | 1 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/20/0 |
| `fast_crossover94_free:joint_gate_plus_admission_vs_always_raw:quality_qualified_rate` | `H1_supplementary_crossover` | 20 | 0.2948 | 0.2021 | +0.09271 | [+0.075, +0.1125] | +0.459 | 1.907e-06 | 4.578e-05 | 20/0/0 |
| `fast_crossover94_free:joint_gate_plus_admission_vs_always_purify:quality_qualified_rate` | `H1_supplementary_crossover` | 20 | 0.2948 | 0.2938 | +0.001042 | [-0.00625, +0.008333] | +0.004 | 0.7695 | 1 | 5/10/5 |
| `fast_crossover94_free:coherence_gate_only_vs_always_raw:quality_qualified_rate` | `H1_supplementary_crossover` | 20 | 0.2927 | 0.2021 | +0.09063 | [+0.07396, +0.1094] | +0.448 | 1.907e-06 | 4.578e-05 | 20/0/0 |
| `fast_crossover94_free:coherence_gate_only_vs_always_purify:quality_qualified_rate` | `H1_supplementary_crossover` | 20 | 0.2927 | 0.2938 | -0.001042 | [-0.004167, +0.002083] | -0.004 | 0.75 | 1 | 1/17/2 |
| `fast_crossover94_free:joint_gate_plus_admission_vs_always_raw:attempts` | `H1_supplementary_crossover` | 20 | 371.6 | 683.5 | -312 | [-360.2, -263.1] | -0.456 | 1.907e-06 | 4.578e-05 | 0/0/20 |
| `fast_crossover94_free:joint_gate_plus_admission_vs_always_purify:attempts` | `H1_supplementary_crossover` | 20 | 371.6 | 1517 | -1146 | [-1221, -1069] | -0.755 | 1.907e-06 | 4.578e-05 | 0/0/20 |
| `fast_crossover94_free:coherence_gate_only_vs_always_purify:completion_rate` | `H1_supplementary_crossover` | 20 | 1 | 1 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/20/0 |
| `fast_crossover94_free:always_purify_vs_always_raw:completion_rate` | `H1_supplementary_crossover` | 20 | 1 | 1 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/20/0 |
| `fast_crossover95_congested:joint_gate_plus_admission_vs_always_raw:quality_qualified_rate` | `H1_supplementary_crossover` | 20 | 0.4375 | 0.2021 | +0.2354 | [+0.2135, +0.2583] | +1.165 | 1.907e-06 | 4.578e-05 | 20/0/0 |
| `fast_crossover95_congested:joint_gate_plus_admission_vs_always_purify:quality_qualified_rate` | `H1_supplementary_crossover` | 20 | 0.4375 | 0.3521 | +0.08542 | [+0.0625, +0.1083] | +0.243 | 3.815e-06 | 4.578e-05 | 19/1/0 |
| `fast_crossover95_congested:coherence_gate_only_vs_always_raw:quality_qualified_rate` | `H1_supplementary_crossover` | 20 | 0.3719 | 0.2021 | +0.1698 | [+0.1385, +0.201] | +0.840 | 1.907e-06 | 4.578e-05 | 20/0/0 |
| `fast_crossover95_congested:coherence_gate_only_vs_always_purify:quality_qualified_rate` | `H1_supplementary_crossover` | 20 | 0.3719 | 0.3521 | +0.01979 | [+0.008333, +0.03438] | +0.056 | 0.008545 | 0.09399 | 12/6/2 |
| `fast_crossover95_congested:joint_gate_plus_admission_vs_always_raw:attempts` | `H1_supplementary_crossover` | 20 | 365.4 | 707.1 | -341.8 | [-389.4, -290.3] | -0.483 | 1.907e-06 | 4.578e-05 | 0/0/20 |
| `fast_crossover95_congested:joint_gate_plus_admission_vs_always_purify:attempts` | `H1_supplementary_crossover` | 20 | 365.4 | 1521 | -1156 | [-1231, -1080] | -0.760 | 1.907e-06 | 4.578e-05 | 0/0/20 |
| `fast_crossover95_congested:coherence_gate_only_vs_always_purify:completion_rate` | `H1_supplementary_crossover` | 20 | 1 | 1 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/20/0 |
| `fast_crossover95_congested:always_purify_vs_always_raw:completion_rate` | `H1_supplementary_crossover` | 20 | 1 | 1 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/20/0 |
| `fast_crossover95_free:joint_gate_plus_admission_vs_always_raw:quality_qualified_rate` | `H1_supplementary_crossover` | 20 | 0.4385 | 0.2021 | +0.2365 | [+0.2156, +0.2573] | +1.170 | 1.907e-06 | 4.578e-05 | 20/0/0 |
| `fast_crossover95_free:joint_gate_plus_admission_vs_always_purify:quality_qualified_rate` | `H1_supplementary_crossover` | 20 | 0.4385 | 0.4365 | +0.002083 | [-0.003125, +0.007292] | +0.005 | 0.4375 | 1 | 4/14/2 |
| `fast_crossover95_free:coherence_gate_only_vs_always_raw:quality_qualified_rate` | `H1_supplementary_crossover` | 20 | 0.4344 | 0.2021 | +0.2323 | [+0.2125, +0.2531] | +1.149 | 1.907e-06 | 4.578e-05 | 20/0/0 |
| `fast_crossover95_free:coherence_gate_only_vs_always_purify:quality_qualified_rate` | `H1_supplementary_crossover` | 20 | 0.4344 | 0.4365 | -0.002083 | [-0.00625, +0.002083] | -0.005 | 0.875 | 1 | 1/16/3 |
| `fast_crossover95_free:joint_gate_plus_admission_vs_always_raw:attempts` | `H1_supplementary_crossover` | 20 | 367.9 | 683.5 | -315.7 | [-363.2, -267] | -0.462 | 1.907e-06 | 4.578e-05 | 0/0/20 |
| `fast_crossover95_free:joint_gate_plus_admission_vs_always_purify:attempts` | `H1_supplementary_crossover` | 20 | 367.9 | 1494 | -1127 | [-1200, -1052] | -0.754 | 1.907e-06 | 4.578e-05 | 0/0/20 |
| `fast_crossover95_free:coherence_gate_only_vs_always_purify:completion_rate` | `H1_supplementary_crossover` | 20 | 1 | 1 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/20/0 |
| `fast_crossover95_free:always_purify_vs_always_raw:completion_rate` | `H1_supplementary_crossover` | 20 | 1 | 1 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/20/0 |
| `fast_highF_free:joint_gate_plus_admission_vs_always_raw:quality_qualified_rate` | `H1_primary` | 20 | 0.8667 | 0.8729 | -0.00625 | [-0.01979, +0.008333] | -0.007 | 0.4548 | 1 | 4/7/9 |
| `fast_highF_free:joint_gate_plus_admission_vs_always_purify:quality_qualified_rate` | `H1_primary` | 20 | 0.8667 | 0.8635 | +0.003125 | [-0.009375, +0.01562] | +0.004 | 0.7334 | 1 | 7/8/5 |
| `fast_highF_free:coherence_gate_only_vs_always_raw:quality_qualified_rate` | `H1_primary` | 20 | 0.8667 | 0.8729 | -0.00625 | [-0.01979, +0.008333] | -0.007 | 0.4548 | 1 | 4/7/9 |
| `fast_highF_free:coherence_gate_only_vs_always_purify:quality_qualified_rate` | `H1_primary` | 20 | 0.8667 | 0.8635 | +0.003125 | [-0.009375, +0.01562] | +0.004 | 0.7334 | 1 | 7/8/5 |
| `fast_highF_free:joint_gate_plus_admission_vs_always_raw:attempts` | `H1_primary` | 20 | 802.2 | 683.5 | +118.7 | [+80.2, +154.5] | +0.174 | 3.624e-05 | 0.001123 | 18/0/2 |
| `fast_highF_free:joint_gate_plus_admission_vs_always_purify:attempts` | `H1_primary` | 20 | 802.2 | 1442 | -639.4 | [-697.7, -589.8] | -0.444 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `fast_highF_free:coherence_gate_only_vs_always_purify:completion_rate` | `H1_primary` | 20 | 1 | 1 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/20/0 |
| `fast_highF_free:always_purify_vs_always_raw:completion_rate` | `H1_primary` | 20 | 1 | 1 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/20/0 |
| `fast_midF_free:joint_gate_plus_admission_vs_always_raw:quality_qualified_rate` | `H1_primary` | 20 | 0.06771 | 0 | +0.06771 | [+0.05208, +0.08333] | None | 3.815e-06 | 0.0001259 | 19/1/0 |
| `fast_midF_free:joint_gate_plus_admission_vs_always_purify:quality_qualified_rate` | `H1_primary` | 20 | 0.06771 | 0.06146 | +0.00625 | [+0.001042, +0.0125] | +0.102 | 0.125 | 1 | 4/16/0 |
| `fast_midF_free:coherence_gate_only_vs_always_raw:quality_qualified_rate` | `H1_primary` | 20 | 0.06146 | 0 | +0.06146 | [+0.04583, +0.07812] | None | 3.815e-06 | 0.0001259 | 19/1/0 |
| `fast_midF_free:coherence_gate_only_vs_always_purify:quality_qualified_rate` | `H1_primary` | 20 | 0.06146 | 0.06146 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/20/0 |
| `fast_midF_free:joint_gate_plus_admission_vs_always_raw:attempts` | `H1_primary` | 20 | 124.8 | 683.5 | -558.8 | [-608.2, -506.8] | -0.817 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `fast_midF_free:joint_gate_plus_admission_vs_always_purify:attempts` | `H1_primary` | 20 | 124.8 | 1649 | -1524 | [-1611, -1438] | -0.924 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `fast_midF_free:coherence_gate_only_vs_always_purify:completion_rate` | `H1_primary` | 20 | 1 | 1 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/20/0 |
| `fast_midF_free:always_purify_vs_always_raw:completion_rate` | `H1_primary` | 20 | 1 | 1 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/20/0 |
| `fast_midF_restored:joint_gate_plus_admission_vs_always_raw:quality_qualified_rate` | `H1_primary` | 20 | 0 | 0 | +0 | [+0, +0] | None | 1 | 1 | 0/20/0 |
| `fast_midF_restored:joint_gate_plus_admission_vs_always_purify:quality_qualified_rate` | `H1_primary` | 20 | 0 | 0 | +0 | [+0, +0] | None | 1 | 1 | 0/20/0 |
| `fast_midF_restored:coherence_gate_only_vs_always_raw:quality_qualified_rate` | `H1_primary` | 20 | 0 | 0 | +0 | [+0, +0] | None | 1 | 1 | 0/20/0 |
| `fast_midF_restored:coherence_gate_only_vs_always_purify:quality_qualified_rate` | `H1_primary` | 20 | 0 | 0 | +0 | [+0, +0] | None | 1 | 1 | 0/20/0 |
| `fast_midF_restored:joint_gate_plus_admission_vs_always_raw:attempts` | `H1_primary` | 20 | 0 | 1419 | -1419 | [-1483, -1352] | -1.000 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `fast_midF_restored:joint_gate_plus_admission_vs_always_purify:attempts` | `H1_primary` | 20 | 0 | 3208 | -3208 | [-3308, -3105] | -1.000 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `fast_midF_restored:coherence_gate_only_vs_always_purify:completion_rate` | `H1_primary` | 20 | 1 | 1 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/20/0 |
| `fast_midF_restored:always_purify_vs_always_raw:completion_rate` | `H1_primary` | 20 | 1 | 1 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/20/0 |
| `robust_borderF_eloc_002:joint_gate_plus_admission_vs_always_raw:quality_qualified_rate` | `H1_robustness` | 12 | 0.1979 | 0.1962 | +0.001736 | [+0, +0.005208] | +0.009 | 1 | 1 | 1/11/0 |
| `robust_borderF_eloc_002:joint_gate_plus_admission_vs_always_purify:quality_qualified_rate` | `H1_robustness` | 12 | 0.1979 | 0.1927 | +0.005208 | [-0.005208, +0.01562] | +0.027 | 0.625 | 1 | 4/7/1 |
| `robust_borderF_eloc_002:coherence_gate_only_vs_always_raw:quality_qualified_rate` | `H1_robustness` | 12 | 0.1944 | 0.1962 | -0.001736 | [-0.006944, +0.003472] | -0.009 | 0.75 | 1 | 1/9/2 |
| `robust_borderF_eloc_002:coherence_gate_only_vs_always_purify:quality_qualified_rate` | `H1_robustness` | 12 | 0.1944 | 0.1927 | +0.001736 | [-0.008681, +0.01215] | +0.009 | 1 | 1 | 2/9/1 |
| `robust_borderF_eloc_002:joint_gate_plus_admission_vs_always_raw:attempts` | `H1_robustness` | 12 | 54.17 | 684.7 | -630.5 | [-683.7, -575.4] | -0.921 | 0.0004883 | 0.03125 | 0/0/12 |
| `robust_borderF_eloc_002:joint_gate_plus_admission_vs_always_purify:attempts` | `H1_robustness` | 12 | 54.17 | 1562 | -1508 | [-1599, -1409] | -0.965 | 0.0004883 | 0.03125 | 0/0/12 |
| `robust_borderF_eloc_002:coherence_gate_only_vs_always_purify:completion_rate` | `H1_robustness` | 12 | 1 | 1 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/12/0 |
| `robust_borderF_eloc_002:always_purify_vs_always_raw:completion_rate` | `H1_robustness` | 12 | 1 | 1 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/12/0 |
| `robust_borderF_eloc_005:joint_gate_plus_admission_vs_always_raw:quality_qualified_rate` | `H1_robustness` | 12 | 0.1979 | 0.1962 | +0.001736 | [+0, +0.005208] | +0.009 | 1 | 1 | 1/11/0 |
| `robust_borderF_eloc_005:joint_gate_plus_admission_vs_always_purify:quality_qualified_rate` | `H1_robustness` | 12 | 0.1979 | 0.191 | +0.006944 | [-0.005208, +0.0191] | +0.036 | 0.4375 | 1 | 4/7/1 |
| `robust_borderF_eloc_005:coherence_gate_only_vs_always_raw:quality_qualified_rate` | `H1_robustness` | 12 | 0.1927 | 0.1962 | -0.003472 | [-0.01215, +0.003472] | -0.018 | 0.5 | 1 | 1/9/2 |
| `robust_borderF_eloc_005:coherence_gate_only_vs_always_purify:quality_qualified_rate` | `H1_robustness` | 12 | 0.1927 | 0.191 | +0.001736 | [-0.008681, +0.01215] | +0.009 | 1 | 1 | 2/9/1 |
| `robust_borderF_eloc_005:joint_gate_plus_admission_vs_always_raw:attempts` | `H1_robustness` | 12 | 54.17 | 684.7 | -630.5 | [-683.7, -575.4] | -0.921 | 0.0004883 | 0.03125 | 0/0/12 |
| `robust_borderF_eloc_005:joint_gate_plus_admission_vs_always_purify:attempts` | `H1_robustness` | 12 | 54.17 | 1566 | -1512 | [-1604, -1412] | -0.965 | 0.0004883 | 0.03125 | 0/0/12 |
| `robust_borderF_eloc_005:coherence_gate_only_vs_always_purify:completion_rate` | `H1_robustness` | 12 | 1 | 1 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/12/0 |
| `robust_borderF_eloc_005:always_purify_vs_always_raw:completion_rate` | `H1_robustness` | 12 | 1 | 1 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/12/0 |
| `robust_cross95_eloc_002:joint_gate_plus_admission_vs_always_raw:quality_qualified_rate` | `H1_robustness` | 12 | 0.4375 | 0.2014 | +0.2361 | [+0.2153, +0.2587] | +1.172 | 0.0004883 | 0.03125 | 12/0/0 |
| `robust_cross95_eloc_002:joint_gate_plus_admission_vs_always_purify:quality_qualified_rate` | `H1_robustness` | 12 | 0.4375 | 0.4306 | +0.006944 | [+0.001736, +0.01215] | +0.016 | 0.125 | 1 | 4/8/0 |
| `robust_cross95_eloc_002:coherence_gate_only_vs_always_raw:quality_qualified_rate` | `H1_robustness` | 12 | 0.4306 | 0.2014 | +0.2292 | [+0.2066, +0.2535] | +1.138 | 0.0004883 | 0.03125 | 12/0/0 |
| `robust_cross95_eloc_002:coherence_gate_only_vs_always_purify:quality_qualified_rate` | `H1_robustness` | 12 | 0.4306 | 0.4306 | -4.626e-18 | [-0.005208, +0.005208] | +0.000 | 1 | 1 | 1/10/1 |
| `robust_cross95_eloc_002:joint_gate_plus_admission_vs_always_raw:attempts` | `H1_robustness` | 12 | 369.8 | 684.7 | -314.9 | [-386.5, -242.8] | -0.460 | 0.0004883 | 0.03125 | 0/0/12 |
| `robust_cross95_eloc_002:joint_gate_plus_admission_vs_always_purify:attempts` | `H1_robustness` | 12 | 369.8 | 1512 | -1142 | [-1247, -1032] | -0.755 | 0.0004883 | 0.03125 | 0/0/12 |
| `robust_cross95_eloc_002:coherence_gate_only_vs_always_purify:completion_rate` | `H1_robustness` | 12 | 1 | 1 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/12/0 |
| `robust_cross95_eloc_002:always_purify_vs_always_raw:completion_rate` | `H1_robustness` | 12 | 1 | 1 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/12/0 |
| `robust_cross95_eloc_005:joint_gate_plus_admission_vs_always_raw:quality_qualified_rate` | `H1_robustness` | 12 | 0.3889 | 0.2014 | +0.1875 | [+0.1649, +0.2101] | +0.931 | 0.0004883 | 0.03125 | 12/0/0 |
| `robust_cross95_eloc_005:joint_gate_plus_admission_vs_always_purify:quality_qualified_rate` | `H1_robustness` | 12 | 0.3889 | 0.3819 | +0.006944 | [-0.003472, +0.01562] | +0.018 | 0.2969 | 1 | 6/5/1 |
| `robust_cross95_eloc_005:coherence_gate_only_vs_always_raw:quality_qualified_rate` | `H1_robustness` | 12 | 0.3819 | 0.2014 | +0.1806 | [+0.1615, +0.1997] | +0.897 | 0.0004883 | 0.03125 | 12/0/0 |
| `robust_cross95_eloc_005:coherence_gate_only_vs_always_purify:quality_qualified_rate` | `H1_robustness` | 12 | 0.3819 | 0.3819 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/12/0 |
| `robust_cross95_eloc_005:joint_gate_plus_admission_vs_always_raw:attempts` | `H1_robustness` | 12 | 371.9 | 684.7 | -312.8 | [-385.2, -239.6] | -0.457 | 0.0004883 | 0.03125 | 0/0/12 |
| `robust_cross95_eloc_005:joint_gate_plus_admission_vs_always_purify:attempts` | `H1_robustness` | 12 | 371.9 | 1516 | -1144 | [-1248, -1035] | -0.755 | 0.0004883 | 0.03125 | 0/0/12 |
| `robust_cross95_eloc_005:coherence_gate_only_vs_always_purify:completion_rate` | `H1_robustness` | 12 | 1 | 1 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/12/0 |
| `robust_cross95_eloc_005:always_purify_vs_always_raw:completion_rate` | `H1_robustness` | 12 | 1 | 1 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/12/0 |
| `robust_cross95_t2_085:joint_gate_plus_admission_vs_always_raw:quality_qualified_rate` | `H1_robustness` | 12 | 0.4531 | 0.2014 | +0.2517 | [+0.2274, +0.276] | +1.250 | 0.0004883 | 0.03125 | 12/0/0 |
| `robust_cross95_t2_085:joint_gate_plus_admission_vs_always_purify:quality_qualified_rate` | `H1_robustness` | 12 | 0.4531 | 0.4479 | +0.005208 | [+0, +0.01042] | +0.012 | 0.25 | 1 | 3/9/0 |
| `robust_cross95_t2_085:coherence_gate_only_vs_always_raw:quality_qualified_rate` | `H1_robustness` | 12 | 0.4479 | 0.2014 | +0.2465 | [+0.2205, +0.2726] | +1.224 | 0.0004883 | 0.03125 | 12/0/0 |
| `robust_cross95_t2_085:coherence_gate_only_vs_always_purify:quality_qualified_rate` | `H1_robustness` | 12 | 0.4479 | 0.4479 | +4.626e-18 | [-0.005208, +0.005208] | +0.000 | 1 | 1 | 1/10/1 |
| `robust_cross95_t2_085:joint_gate_plus_admission_vs_always_raw:attempts` | `H1_robustness` | 12 | 369.5 | 684.7 | -315.2 | [-386.8, -242.8] | -0.460 | 0.0004883 | 0.03125 | 0/0/12 |
| `robust_cross95_t2_085:joint_gate_plus_admission_vs_always_purify:attempts` | `H1_robustness` | 12 | 369.5 | 1508 | -1139 | [-1244, -1029] | -0.755 | 0.0004883 | 0.03125 | 0/0/12 |
| `robust_cross95_t2_085:coherence_gate_only_vs_always_purify:completion_rate` | `H1_robustness` | 12 | 1 | 1 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/12/0 |
| `robust_cross95_t2_085:always_purify_vs_always_raw:completion_rate` | `H1_robustness` | 12 | 1 | 1 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/12/0 |
| `robust_cross95_t2_115:joint_gate_plus_admission_vs_always_raw:quality_qualified_rate` | `H1_robustness` | 12 | 0.4531 | 0.2014 | +0.2517 | [+0.2274, +0.276] | +1.250 | 0.0004883 | 0.03125 | 12/0/0 |
| `robust_cross95_t2_115:joint_gate_plus_admission_vs_always_purify:quality_qualified_rate` | `H1_robustness` | 12 | 0.4531 | 0.4479 | +0.005208 | [+0, +0.01042] | +0.012 | 0.25 | 1 | 3/9/0 |
| `robust_cross95_t2_115:coherence_gate_only_vs_always_raw:quality_qualified_rate` | `H1_robustness` | 12 | 0.4462 | 0.2014 | +0.2448 | [+0.2205, +0.2691] | +1.216 | 0.0004883 | 0.03125 | 12/0/0 |
| `robust_cross95_t2_115:coherence_gate_only_vs_always_purify:quality_qualified_rate` | `H1_robustness` | 12 | 0.4462 | 0.4479 | -0.001736 | [-0.006944, +0.003472] | -0.004 | 1 | 1 | 1/9/2 |
| `robust_cross95_t2_115:joint_gate_plus_admission_vs_always_raw:attempts` | `H1_robustness` | 12 | 369.5 | 684.7 | -315.2 | [-386.8, -242.8] | -0.460 | 0.0004883 | 0.03125 | 0/0/12 |
| `robust_cross95_t2_115:joint_gate_plus_admission_vs_always_purify:attempts` | `H1_robustness` | 12 | 369.5 | 1508 | -1139 | [-1244, -1029] | -0.755 | 0.0004883 | 0.03125 | 0/0/12 |
| `robust_cross95_t2_115:coherence_gate_only_vs_always_purify:completion_rate` | `H1_robustness` | 12 | 1 | 1 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/12/0 |
| `robust_cross95_t2_115:always_purify_vs_always_raw:completion_rate` | `H1_robustness` | 12 | 1 | 1 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/12/0 |
| `scale_8x8_fast_borderF:joint_gate_plus_admission_vs_always_raw:quality_qualified_rate` | `H1_robustness` | 12 | 0.05729 | 0.05729 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/12/0 |
| `scale_8x8_fast_borderF:joint_gate_plus_admission_vs_always_purify:quality_qualified_rate` | `H1_robustness` | 12 | 0.05729 | 0.05729 | +5.782e-19 | [-0.005208, +0.005208] | +0.000 | 1 | 1 | 1/10/1 |
| `scale_8x8_fast_borderF:coherence_gate_only_vs_always_raw:quality_qualified_rate` | `H1_robustness` | 12 | 0.05556 | 0.05729 | -0.001736 | [-0.005208, +0] | -0.030 | 1 | 1 | 0/11/1 |
| `scale_8x8_fast_borderF:coherence_gate_only_vs_always_purify:quality_qualified_rate` | `H1_robustness` | 12 | 0.05556 | 0.05729 | -0.001736 | [-0.005208, +0] | -0.030 | 1 | 1 | 0/11/1 |
| `scale_8x8_fast_borderF:joint_gate_plus_admission_vs_always_raw:attempts` | `H1_robustness` | 12 | 18.17 | 1393 | -1375 | [-1439, -1313] | -0.987 | 0.0004883 | 0.03125 | 0/0/12 |
| `scale_8x8_fast_borderF:joint_gate_plus_admission_vs_always_purify:attempts` | `H1_robustness` | 12 | 18.17 | 3105 | -3087 | [-3210, -2977] | -0.994 | 0.0004883 | 0.03125 | 0/0/12 |
| `scale_8x8_fast_borderF:coherence_gate_only_vs_always_purify:completion_rate` | `H1_robustness` | 12 | 1 | 1 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/12/0 |
| `scale_8x8_fast_borderF:always_purify_vs_always_raw:completion_rate` | `H1_robustness` | 12 | 1 | 1 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/12/0 |
| `scale_8x8_fast_cross95:joint_gate_plus_admission_vs_always_raw:quality_qualified_rate` | `H1_robustness` | 12 | 0.1441 | 0.05903 | +0.08507 | [+0.07118, +0.1007] | +1.441 | 0.0004883 | 0.03125 | 12/0/0 |
| `scale_8x8_fast_cross95:joint_gate_plus_admission_vs_always_purify:quality_qualified_rate` | `H1_robustness` | 12 | 0.1441 | 0.1424 | +0.001736 | [-0.003472, +0.006944] | +0.012 | 1 | 1 | 2/9/1 |
| `scale_8x8_fast_cross95:coherence_gate_only_vs_always_raw:quality_qualified_rate` | `H1_robustness` | 12 | 0.1406 | 0.05903 | +0.0816 | [+0.06771, +0.09722] | +1.382 | 0.0004883 | 0.03125 | 12/0/0 |
| `scale_8x8_fast_cross95:coherence_gate_only_vs_always_purify:quality_qualified_rate` | `H1_robustness` | 12 | 0.1406 | 0.1424 | -0.001736 | [-0.005208, +0] | -0.012 | 1 | 1 | 0/11/1 |
| `scale_8x8_fast_cross95:joint_gate_plus_admission_vs_always_raw:attempts` | `H1_robustness` | 12 | 132.9 | 1393 | -1260 | [-1337, -1186] | -0.905 | 0.0004883 | 0.03125 | 0/0/12 |
| `scale_8x8_fast_cross95:joint_gate_plus_admission_vs_always_purify:attempts` | `H1_robustness` | 12 | 132.9 | 2982 | -2849 | [-2989, -2727] | -0.955 | 0.0004883 | 0.03125 | 0/0/12 |
| `scale_8x8_fast_cross95:coherence_gate_only_vs_always_purify:completion_rate` | `H1_robustness` | 12 | 1 | 1 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/12/0 |
| `scale_8x8_fast_cross95:always_purify_vs_always_raw:completion_rate` | `H1_robustness` | 12 | 1 | 1 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/12/0 |
| `slow_lowF:joint_gate_plus_admission_vs_always_raw:quality_qualified_rate` | `H1_primary` | 20 | 0 | 0 | +0 | [+0, +0] | None | 1 | 1 | 0/20/0 |
| `slow_lowF:joint_gate_plus_admission_vs_always_purify:quality_qualified_rate` | `H1_primary` | 20 | 0 | 0 | +0 | [+0, +0] | None | 1 | 1 | 0/20/0 |
| `slow_lowF:coherence_gate_only_vs_always_raw:quality_qualified_rate` | `H1_primary` | 20 | 0 | 0 | +0 | [+0, +0] | None | 1 | 1 | 0/20/0 |
| `slow_lowF:coherence_gate_only_vs_always_purify:quality_qualified_rate` | `H1_primary` | 20 | 0 | 0 | +0 | [+0, +0] | None | 1 | 1 | 0/20/0 |
| `slow_lowF:joint_gate_plus_admission_vs_always_raw:attempts` | `H1_primary` | 20 | 0 | 685.8 | -685.8 | [-722.6, -649.8] | -1.000 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `slow_lowF:joint_gate_plus_admission_vs_always_purify:attempts` | `H1_primary` | 20 | 0 | 1677 | -1677 | [-1737, -1617] | -1.000 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `slow_lowF:coherence_gate_only_vs_always_purify:completion_rate` | `H1_primary` | 20 | 1 | 0.5792 | +0.4208 | [+0.3708, +0.4688] | +0.727 | 1.907e-06 | 9.155e-05 | 20/0/0 |
| `slow_lowF:always_purify_vs_always_raw:completion_rate` | `H1_primary` | 20 | 0.5792 | 1 | -0.4208 | [-0.4688, -0.3708] | -0.421 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `slow_midF:joint_gate_plus_admission_vs_always_raw:quality_qualified_rate` | `H1_primary` | 20 | 0 | 0 | +0 | [+0, +0] | None | 1 | 1 | 0/20/0 |
| `slow_midF:joint_gate_plus_admission_vs_always_purify:quality_qualified_rate` | `H1_primary` | 20 | 0 | 0 | +0 | [+0, +0] | None | 1 | 1 | 0/20/0 |
| `slow_midF:coherence_gate_only_vs_always_raw:quality_qualified_rate` | `H1_primary` | 20 | 0 | 0 | +0 | [+0, +0] | None | 1 | 1 | 0/20/0 |
| `slow_midF:coherence_gate_only_vs_always_purify:quality_qualified_rate` | `H1_primary` | 20 | 0 | 0 | +0 | [+0, +0] | None | 1 | 1 | 0/20/0 |
| `slow_midF:joint_gate_plus_admission_vs_always_raw:attempts` | `H1_primary` | 20 | 0 | 685.8 | -685.8 | [-722.6, -649.8] | -1.000 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `slow_midF:joint_gate_plus_admission_vs_always_purify:attempts` | `H1_primary` | 20 | 0 | 1486 | -1486 | [-1538, -1434] | -1.000 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `slow_midF:coherence_gate_only_vs_always_purify:completion_rate` | `H1_primary` | 20 | 1 | 0.7375 | +0.2625 | [+0.2052, +0.3208] | +0.356 | 1.907e-06 | 9.155e-05 | 20/0/0 |
| `slow_midF:always_purify_vs_always_raw:completion_rate` | `H1_primary` | 20 | 0.7375 | 1 | -0.2625 | [-0.3208, -0.2052] | -0.262 | 1.907e-06 | 9.155e-05 | 0/0/20 |

## Logged Neutral / Negative Contrasts (49 total)

Every neutral, null, or negative contrast for `joint_gate_plus_admission` and `coherence_gate_only` on `quality_qualified_rate` is explicitly preserved in `contrasts.json` (`neg_findings`) without post-hoc omission.
