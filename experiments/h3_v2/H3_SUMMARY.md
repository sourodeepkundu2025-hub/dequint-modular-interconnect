# H3 Confirmatory Summary (`EXP-DEQ-03` — Forced-Cut Capacity-Constrained Multi-Core Compiler & QEC Scheduler)

- **Evidence Classes:** `EC-2` (exact Qiskit 2.2.3 Choi verification of Cat-entangler telegate & burst primitives) + `EC-5` (SeQUeNCe 1.3.0 capacity-constrained multi-core replay + exact Stim 1.16.0 Clifford/surface-code Pauli-frame simulation). *Evidence classes are reported separately and never pooled.*
- **Locked Dev Parameters (`DEV_SEEDS = 1001..1010`):** `lookahead_window = 4`, `min_amortized_local_gates = 2`, `max_burst_size = 4`.
- **Total Confirmatory Runs:** `1404` | **Resource Leaks:** `0` | **Capacity Violations:** `0` | **Illegal Cross-Core CX:** `0`.
- **`KILL-DEQ-03` Overall Verdict:** `FAIL / PARTIAL (see per-circuit breakdown & neg_findings)` (hard invariants=`True`, primary circuits meeting all 4 thresholds=`3/6`, `surface_d3_r3=True`, `surface_d5_r3=False`, `jprt_no_rendezvous_ties_or_beats_everywhere=False`).

## 1. Exact Quantum Primitive Choi Verification (`EC-2`)

| Primitive Check | Mutate Drop-Z | Passed | Max Choi Error | Process Fidelity | Trace |
| :--- | :---: | :---: | ---: | ---: | ---: |
| `telegate_cnot_nominal` | `False` | `True` | `2.220e-16` | `1.000000000000` | `1.000000000000` |
| `telegate_cnot_mutate_drop_z` | `True` | `False` | `1.000e+00` | `0.500000000000` | `1.000000000000` |
| `telegate_burst_k2_ctrl_nominal` | `False` | `True` | `3.331e-16` | `1.000000000000` | `1.000000000000` |
| `telegate_burst_k2_ctrl_mutate_drop_z` | `True` | `False` | `1.000e+00` | `0.500000000000` | `1.000000000000` |
| `telegate_burst_k2_tgt_nominal` | `False` | `True` | `6.661e-16` | `1.000000000000` | `1.000000000000` |
| `telegate_burst_k2_tgt_mutate_drop_z` | `True` | `False` | `5.000e-01` | `0.500000000000` | `1.000000000000` |

## 2. Per-Circuit Capacity-Constrained Multi-Core Metrics (`EC-5`)

Non-Clifford circuits (`qft_*`, `qaoa_*`) strictly retain `end_to_end_state_fidelity = None` (never fabricated from per-gate averages). Recreated baselines (`telegate_only_static`, `time_slice_repartition`) are explicitly labeled.

| Tier | Circuit | Policy | Recreated | n | EPR Pairs | Makespan (ms) | Bursts | TD Moves (Evict) | Intra-Core SWAPs | Max Occ | Stim Fid / QEC LER | SC Round (ms, %T2) |
| :--- | :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: | :--- | :--- |
| primary | `ghz_16` | `intercore_sabre_cut` | `-` | 20 | 6.0 | 0.252 | 0.0 | 6.0 (0.0) | 23.6 | 5/6 | GHZ F=0.8594 | - |
| primary | `ghz_16` | `static_hh_cap` | `-` | 20 | 6.0 | 0.251 | 0.0 | 6.0 (0.0) | 0.0 | 5/6 | GHZ F=0.9161 | - |
| primary | `ghz_16` | `queue_rendezvous_cap` | `-` | 20 | 12.8 | 0.411 | 0.0 | 12.8 (0.2) | 0.0 | 6/6 | GHZ F=0.8570 | - |
| primary | `ghz_16` | `telegate_only_static` | `recreated_telegate_static` | 20 | 3.0 | 0.109 | 0.0 | 0.0 (0.0) | 0.0 | 4/6 | GHZ F=0.9398 | - |
| primary | `ghz_16` | `time_slice_repartition` | `recreated_timeslice` | 20 | 6.0 | 0.252 | 0.0 | 5.0 (0.0) | 0.0 | 5/6 | GHZ F=0.8978 | - |
| primary | `ghz_16` | `jprt_full` | `-` | 20 | 3.0 | 0.109 | 0.0 | 0.0 (0.0) | 0.0 | 4/6 | GHZ F=0.9398 | - |
| primary | `ghz_16` | `jprt_no_burst` | `-` | 20 | 3.0 | 0.109 | 0.0 | 0.0 (0.0) | 0.0 | 4/6 | GHZ F=0.9398 | - |
| primary | `ghz_16` | `jprt_no_rendezvous` | `-` | 20 | 3.0 | 0.109 | 0.0 | 0.0 (0.0) | 0.0 | 4/6 | GHZ F=0.9398 | - |
| primary | `ghz_16` | `jprt_naive_part` | `-` | 20 | 12.0 | 0.356 | 0.0 | 0.0 (0.0) | 0.0 | 4/6 | GHZ F=0.7745 | - |
| primary | `ghz_32` | `intercore_sabre_cut` | `-` | 20 | 40.0 | 0.912 | 0.0 | 30.0 (0.0) | 23.2 | 3/4 | GHZ F=0.5764 | - |
| primary | `ghz_32` | `static_hh_cap` | `-` | 20 | 40.0 | 0.912 | 0.0 | 30.0 (0.0) | 0.0 | 3/4 | GHZ F=0.6159 | - |
| primary | `ghz_32` | `queue_rendezvous_cap` | `-` | 20 | 51.9 | 0.952 | 0.0 | 44.1 (0.1) | 0.0 | 4/4 | GHZ F=0.5637 | - |
| primary | `ghz_32` | `telegate_only_static` | `recreated_telegate_static` | 20 | 20.0 | 0.398 | 0.0 | 0.0 (0.0) | 0.0 | 2/4 | GHZ F=0.6955 | - |
| primary | `ghz_32` | `time_slice_repartition` | `recreated_timeslice` | 20 | 36.0 | 0.875 | 0.0 | 23.0 (0.0) | 0.0 | 3/4 | GHZ F=0.6086 | - |
| primary | `ghz_32` | `jprt_full` | `-` | 20 | 20.0 | 0.398 | 0.0 | 0.0 (0.0) | 0.0 | 2/4 | GHZ F=0.6955 | - |
| primary | `ghz_32` | `jprt_no_burst` | `-` | 20 | 20.0 | 0.398 | 0.0 | 0.0 (0.0) | 0.0 | 2/4 | GHZ F=0.6955 | - |
| primary | `ghz_32` | `jprt_no_rendezvous` | `-` | 20 | 20.0 | 0.398 | 0.0 | 0.0 (0.0) | 0.0 | 2/4 | GHZ F=0.6955 | - |
| primary | `ghz_32` | `jprt_naive_part` | `-` | 20 | 50.0 | 0.679 | 0.0 | 0.0 (0.0) | 0.0 | 2/4 | GHZ F=0.4222 | - |
| primary | `qaoa_16_3reg` | `intercore_sabre_cut` | `-` | 20 | 88.4 | 2.590 | 0.0 | 83.8 (0.9) | 67.4 | 6/6 | None (non-Clifford) | - |
| primary | `qaoa_16_3reg` | `static_hh_cap` | `-` | 20 | 88.6 | 2.569 | 0.0 | 84.0 (1.0) | 0.0 | 6/6 | None (non-Clifford) | - |
| primary | `qaoa_16_3reg` | `queue_rendezvous_cap` | `-` | 20 | 46.0 | 1.301 | 0.0 | 44.9 (3.0) | 0.0 | 6/6 | None (non-Clifford) | - |
| primary | `qaoa_16_3reg` | `telegate_only_static` | `recreated_telegate_static` | 20 | 43.2 | 1.141 | 0.0 | 0.0 (0.0) | 0.0 | 4/6 | None (non-Clifford) | - |
| primary | `qaoa_16_3reg` | `time_slice_repartition` | `recreated_timeslice` | 20 | 56.1 | 3.100 | 0.0 | 49.3 (1.1) | 0.0 | 6/6 | None (non-Clifford) | - |
| primary | `qaoa_16_3reg` | `jprt_full` | `-` | 20 | 20.4 | 0.587 | 18.6 | 0.9 (0.0) | 0.0 | 6/6 | None (non-Clifford) | - |
| primary | `qaoa_16_3reg` | `jprt_no_burst` | `-` | 20 | 32.5 | 0.956 | 0.0 | 6.5 (0.2) | 0.0 | 6/6 | None (non-Clifford) | - |
| primary | `qaoa_16_3reg` | `jprt_no_rendezvous` | `-` | 20 | 21.3 | 0.607 | 20.1 | 0.0 (0.0) | 0.0 | 4/6 | None (non-Clifford) | - |
| primary | `qaoa_16_3reg` | `jprt_naive_part` | `-` | 20 | 35.5 | 0.992 | 25.4 | 5.8 (0.1) | 0.0 | 6/6 | None (non-Clifford) | - |
| primary | `qft_16` | `intercore_sabre_cut` | `-` | 20 | 527.8 | 13.268 | 0.0 | 394.8 (5.4) | 158.0 | 6/6 | None (non-Clifford) | - |
| primary | `qft_16` | `static_hh_cap` | `-` | 20 | 527.9 | 13.311 | 0.0 | 394.8 (5.4) | 0.0 | 6/6 | None (non-Clifford) | - |
| primary | `qft_16` | `queue_rendezvous_cap` | `-` | 20 | 115.7 | 3.379 | 0.0 | 114.3 (7.8) | 0.0 | 6/6 | None (non-Clifford) | - |
| primary | `qft_16` | `telegate_only_static` | `recreated_telegate_static` | 20 | 256.0 | 6.317 | 0.0 | 0.0 (0.0) | 0.0 | 4/6 | None (non-Clifford) | - |
| primary | `qft_16` | `time_slice_repartition` | `recreated_timeslice` | 20 | 156.0 | 9.052 | 0.0 | 131.0 (0.0) | 0.0 | 6/6 | None (non-Clifford) | - |
| primary | `qft_16` | `jprt_full` | `-` | 20 | 64.0 | 1.869 | 48.0 | 0.0 (0.0) | 0.0 | 4/6 | None (non-Clifford) | - |
| primary | `qft_16` | `jprt_no_burst` | `-` | 20 | 126.2 | 4.268 | 0.0 | 66.3 (16.9) | 0.0 | 6/6 | None (non-Clifford) | - |
| primary | `qft_16` | `jprt_no_rendezvous` | `-` | 20 | 64.0 | 1.869 | 48.0 | 0.0 (0.0) | 0.0 | 4/6 | None (non-Clifford) | - |
| primary | `qft_16` | `jprt_naive_part` | `-` | 20 | 80.0 | 2.405 | 48.0 | 10.7 (1.1) | 0.0 | 6/6 | None (non-Clifford) | - |
| primary | `surface_d3_r3` | `intercore_sabre_cut` | `-` | 20 | 59.8 | 1.829 | 0.0 | 53.8 (5.9) | 74.5 | 6/6 | LER=0.1012, DER=0.0883 | 0.610 ms (6.1%) |
| primary | `surface_d3_r3` | `static_hh_cap` | `-` | 20 | 59.8 | 1.822 | 0.0 | 53.8 (5.9) | 0.0 | 6/6 | LER=0.0734, DER=0.0744 | 0.607 ms (6.1%) |
| primary | `surface_d3_r3` | `queue_rendezvous_cap` | `-` | 20 | 57.2 | 1.480 | 0.0 | 56.2 (4.2) | 0.0 | 6/6 | LER=0.0721, DER=0.0691 | 0.493 ms (4.9%) |
| primary | `surface_d3_r3` | `telegate_only_static` | `recreated_telegate_static` | 20 | 24.0 | 0.690 | 0.0 | 0.0 (0.0) | 0.0 | 5/6 | LER=0.0314, DER=0.0460 | 0.230 ms (2.3%) |
| primary | `surface_d3_r3` | `time_slice_repartition` | `recreated_timeslice` | 20 | 66.0 | 2.782 | 0.0 | 57.0 (8.5) | 0.0 | 6/6 | LER=0.0580, DER=0.0956 | 0.927 ms (9.3%) |
| primary | `surface_d3_r3` | `jprt_full` | `-` | 20 | 21.0 | 0.682 | 3.0 | 0.0 (0.0) | 0.0 | 5/6 | LER=0.0318, DER=0.0424 | 0.227 ms (2.3%) |
| primary | `surface_d3_r3` | `jprt_no_burst` | `-` | 20 | 24.0 | 0.703 | 0.0 | 0.0 (0.0) | 0.0 | 5/6 | LER=0.0318, DER=0.0468 | 0.234 ms (2.3%) |
| primary | `surface_d3_r3` | `jprt_no_rendezvous` | `-` | 20 | 21.0 | 0.682 | 3.0 | 0.0 (0.0) | 0.0 | 5/6 | LER=0.0318, DER=0.0424 | 0.227 ms (2.3%) |
| primary | `surface_d3_r3` | `jprt_naive_part` | `-` | 20 | 37.5 | 0.926 | 3.2 | 1.0 (0.0) | 0.0 | 6/6 | LER=0.0491, DER=0.0663 | 0.309 ms (3.1%) |
| primary | `surface_d5_r3` | `intercore_sabre_cut` | `-` | 20 | 360.0 | 2.951 | 0.0 | 288.0 (0.0) | 186.7 | 5/5 | LER=0.2649, DER=0.1361 | 0.984 ms (9.8%) |
| primary | `surface_d5_r3` | `static_hh_cap` | `-` | 20 | 360.0 | 2.953 | 0.0 | 288.0 (0.0) | 0.0 | 5/5 | LER=0.2430, DER=0.1251 | 0.984 ms (9.8%) |
| primary | `surface_d5_r3` | `queue_rendezvous_cap` | `-` | 20 | 377.8 | 3.035 | 0.0 | 309.1 (31.1) | 0.0 | 5/5 | LER=0.2148, DER=0.1290 | 1.012 ms (10.1%) |
| primary | `surface_d5_r3` | `telegate_only_static` | `recreated_telegate_static` | 20 | 180.0 | 1.426 | 0.0 | 0.0 (0.0) | 0.0 | 4/5 | LER=0.0616, DER=0.1000 | 0.475 ms (4.8%) |
| primary | `surface_d5_r3` | `time_slice_repartition` | `recreated_timeslice` | 20 | 450.7 | 15.801 | 0.0 | 312.0 (55.5) | 0.0 | 5/5 | LER=0.2522, DER=0.2114 | 5.267 ms (52.7%) |
| primary | `surface_d5_r3` | `jprt_full` | `-` | 20 | 166.4 | 1.281 | 6.3 | 1.0 (0.0) | 0.0 | 4/5 | LER=0.0793, DER=0.0912 | 0.427 ms (4.3%) |
| primary | `surface_d5_r3` | `jprt_no_burst` | `-` | 20 | 171.0 | 1.316 | 0.0 | 4.0 (0.0) | 0.0 | 5/5 | LER=0.0614, DER=0.0944 | 0.439 ms (4.4%) |
| primary | `surface_d5_r3` | `jprt_no_rendezvous` | `-` | 20 | 167.3 | 1.269 | 6.4 | 0.0 (0.0) | 0.0 | 4/5 | LER=0.0792, DER=0.0914 | 0.423 ms (4.2%) |
| primary | `surface_d5_r3` | `jprt_naive_part` | `-` | 20 | 232.8 | 1.726 | 2.2 | 8.0 (0.0) | 0.0 | 5/5 | LER=0.1590, DER=0.1198 | 0.575 ms (5.8%) |
| scale | `qaoa_24_3reg` | `intercore_sabre_cut` | `-` | 12 | 170.0 | 2.829 | 0.0 | 122.3 (0.0) | 10.5 | 4/4 | None (non-Clifford) | - |
| scale | `qaoa_24_3reg` | `static_hh_cap` | `-` | 12 | 170.0 | 2.829 | 0.0 | 122.3 (0.0) | 0.0 | 4/4 | None (non-Clifford) | - |
| scale | `qaoa_24_3reg` | `queue_rendezvous_cap` | `-` | 12 | 57.9 | 1.078 | 0.0 | 46.5 (0.5) | 0.0 | 4/4 | None (non-Clifford) | - |
| scale | `qaoa_24_3reg` | `telegate_only_static` | `recreated_telegate_static` | 12 | 85.0 | 1.238 | 0.0 | 0.0 (0.0) | 0.0 | 2/4 | None (non-Clifford) | - |
| scale | `qaoa_24_3reg` | `time_slice_repartition` | `recreated_timeslice` | 12 | 87.3 | 4.316 | 0.0 | 54.8 (0.8) | 0.0 | 4/4 | None (non-Clifford) | - |
| scale | `qaoa_24_3reg` | `jprt_full` | `-` | 12 | 37.9 | 0.590 | 22.9 | 7.6 (0.0) | 0.0 | 4/4 | None (non-Clifford) | - |
| scale | `qaoa_24_3reg` | `jprt_no_burst` | `-` | 12 | 47.9 | 0.779 | 0.0 | 24.1 (0.5) | 0.0 | 4/4 | None (non-Clifford) | - |
| scale | `qaoa_24_3reg` | `jprt_no_rendezvous` | `-` | 12 | 40.9 | 0.662 | 30.0 | 0.0 (0.0) | 0.0 | 2/4 | None (non-Clifford) | - |
| scale | `qaoa_24_3reg` | `jprt_naive_part` | `-` | 12 | 67.4 | 0.996 | 16.4 | 23.6 (0.7) | 0.0 | 4/4 | None (non-Clifford) | - |
| scale | `qft_24` | `intercore_sabre_cut` | `-` | 12 | 2808.0 | 38.786 | 0.0 | 1096.0 (0.0) | 48.9 | 4/4 | None (non-Clifford) | - |
| scale | `qft_24` | `static_hh_cap` | `-` | 12 | 2808.0 | 38.816 | 0.0 | 1096.0 (0.0) | 0.0 | 4/4 | None (non-Clifford) | - |
| scale | `qft_24` | `queue_rendezvous_cap` | `-` | 12 | 403.1 | 7.368 | 0.0 | 338.1 (33.5) | 0.0 | 4/4 | None (non-Clifford) | - |
| scale | `qft_24` | `telegate_only_static` | `recreated_telegate_static` | 12 | 1404.0 | 14.684 | 0.0 | 0.0 (0.0) | 0.0 | 2/4 | None (non-Clifford) | - |
| scale | `qft_24` | `time_slice_repartition` | `recreated_timeslice` | 12 | 812.0 | 42.819 | 0.0 | 551.7 (144.0) | 0.0 | 4/4 | None (non-Clifford) | - |
| scale | `qft_24` | `jprt_full` | `-` | 12 | 358.9 | 5.660 | 147.5 | 56.7 (8.2) | 0.0 | 4/4 | None (non-Clifford) | - |
| scale | `qft_24` | `jprt_no_burst` | `-` | 12 | 406.2 | 7.702 | 0.0 | 239.3 (64.4) | 0.0 | 4/4 | None (non-Clifford) | - |
| scale | `qft_24` | `jprt_no_rendezvous` | `-` | 12 | 497.0 | 5.824 | 175.0 | 0.0 (0.0) | 0.0 | 2/4 | None (non-Clifford) | - |
| scale | `qft_24` | `jprt_naive_part` | `-` | 12 | 347.3 | 5.125 | 133.7 | 36.5 (3.9) | 0.0 | 4/4 | None (non-Clifford) | - |
| stress | `qft_16_tight` | `intercore_sabre_cut` | `-` | 12 | 1024.0 | 25.440 | 0.0 | 768.0 (192.0) | 112.6 | 4/4 | None (non-Clifford) | - |
| stress | `qft_16_tight` | `static_hh_cap` | `-` | 12 | 1024.0 | 25.437 | 0.0 | 768.0 (192.0) | 0.0 | 4/4 | None (non-Clifford) | - |
| stress | `qft_16_tight` | `queue_rendezvous_cap` | `-` | 12 | 272.3 | 7.397 | 0.0 | 218.5 (109.2) | 0.0 | 4/4 | None (non-Clifford) | - |
| stress | `qft_16_tight` | `telegate_only_static` | `recreated_telegate_static` | 12 | 256.0 | 6.354 | 0.0 | 0.0 (0.0) | 0.0 | 4/4 | None (non-Clifford) | - |
| stress | `qft_16_tight` | `time_slice_repartition` | `recreated_timeslice` | 12 | 188.0 | 9.755 | 0.0 | 166.0 (83.0) | 0.0 | 4/4 | None (non-Clifford) | - |
| stress | `qft_16_tight` | `jprt_full` | `-` | 12 | 64.0 | 1.867 | 48.0 | 0.0 (0.0) | 0.0 | 4/4 | None (non-Clifford) | - |
| stress | `qft_16_tight` | `jprt_no_burst` | `-` | 12 | 232.1 | 6.081 | 0.0 | 105.0 (52.5) | 0.0 | 4/4 | None (non-Clifford) | - |
| stress | `qft_16_tight` | `jprt_no_rendezvous` | `-` | 12 | 64.0 | 1.867 | 48.0 | 0.0 (0.0) | 0.0 | 4/4 | None (non-Clifford) | - |
| stress | `qft_16_tight` | `jprt_naive_part` | `-` | 12 | 97.3 | 2.554 | 52.6 | 11.0 (5.5) | 0.0 | 4/4 | None (non-Clifford) | - |

## 3. Paired Contrasts (`jprt_full` vs Matched Controls & Ablations — 20,000-Resample Clustered Bootstrap, Exact Wilcoxon, Holm-Bonferroni)

| Contrast ID | Family | n | Mean A | Mean B | Delta (A-B) | 95% CI | RoM | Wilcoxon p | Holm p_adj | W/T/L |
| :--- | :--- | ---: | ---: | ---: | ---: | :--- | ---: | ---: | ---: | :--- |
| `ghz_16__epr__jprt_full_vs_static_hh_cap` | `H3_primary_epr` | 20 | 3 | 6 | -3 | [-3, -3] | -0.500 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `ghz_16__makespan__jprt_full_vs_static_hh_cap` | `H3_primary_makespan` | 20 | 0.0001091 | 0.0002508 | -0.0001417 | [-0.0001854, -9.79e-05] | -0.565 | 9.537e-06 | 0.0001812 | 2/0/18 |
| `ghz_16__ghz_fid__jprt_full_vs_static_hh_cap` | `H3_primary_clifford` | 20 | 0.9398 | 0.9161 | +0.02367 | [+0.01991, +0.0272] | +0.026 | 1.907e-06 | 3.052e-05 | 20/0/0 |
| `ghz_16__epr__jprt_full_vs_queue_rendezvous_cap` | `H3_primary_epr` | 20 | 3 | 12.8 | -9.8 | [-10.4, -9.3] | -0.766 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `ghz_16__makespan__jprt_full_vs_queue_rendezvous_cap` | `H3_primary_makespan` | 20 | 0.0001091 | 0.0004108 | -0.0003017 | [-0.0003435, -0.0002615] | -0.734 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `ghz_16__ghz_fid__jprt_full_vs_queue_rendezvous_cap` | `H3_primary_clifford` | 20 | 0.9398 | 0.857 | +0.08281 | [+0.0761, +0.08979] | +0.097 | 1.907e-06 | 3.052e-05 | 20/0/0 |
| `ghz_16__epr__jprt_full_vs_telegate_only_static` | `H3_primary_epr` | 20 | 3 | 3 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/20/0 |
| `ghz_16__makespan__jprt_full_vs_telegate_only_static` | `H3_primary_makespan` | 20 | 0.0001091 | 0.0001091 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/20/0 |
| `ghz_16__ghz_fid__jprt_full_vs_telegate_only_static` | `H3_primary_clifford` | 20 | 0.9398 | 0.9398 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/20/0 |
| `ghz_16__epr__jprt_full_vs_intercore_sabre_cut` | `H3_primary_epr` | 20 | 3 | 6 | -3 | [-3, -3] | -0.500 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `ghz_16__makespan__jprt_full_vs_intercore_sabre_cut` | `H3_primary_makespan` | 20 | 0.0001091 | 0.0002523 | -0.0001432 | [-0.000187, -9.943e-05] | -0.568 | 9.537e-06 | 0.0001812 | 2/0/18 |
| `ghz_16__ghz_fid__jprt_full_vs_intercore_sabre_cut` | `H3_primary_clifford` | 20 | 0.9398 | 0.8594 | +0.08033 | [+0.07648, +0.08408] | +0.093 | 1.907e-06 | 3.052e-05 | 20/0/0 |
| `ghz_16__epr__jprt_full_vs_time_slice_repartition` | `H3_primary_epr` | 20 | 3 | 6 | -3 | [-3, -3] | -0.500 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `ghz_16__makespan__jprt_full_vs_time_slice_repartition` | `H3_primary_makespan` | 20 | 0.0001091 | 0.0002518 | -0.0001427 | [-0.00019, -8.885e-05] | -0.567 | 0.0002098 | 0.003357 | 2/0/18 |
| `ghz_16__ghz_fid__jprt_full_vs_time_slice_repartition` | `H3_primary_clifford` | 20 | 0.9398 | 0.8978 | +0.042 | [+0.03383, +0.05071] | +0.047 | 1.907e-06 | 3.052e-05 | 20/0/0 |
| `ghz_16__epr__jprt_full_vs_jprt_no_burst` | `H3_primary_epr` | 20 | 3 | 3 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/20/0 |
| `ghz_16__makespan__jprt_full_vs_jprt_no_burst` | `H3_primary_makespan` | 20 | 0.0001091 | 0.0001091 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/20/0 |
| `ghz_16__ghz_fid__jprt_full_vs_jprt_no_burst` | `H3_primary_clifford` | 20 | 0.9398 | 0.9398 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/20/0 |
| `ghz_16__epr__jprt_full_vs_jprt_no_rendezvous` | `H3_primary_epr` | 20 | 3 | 3 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/20/0 |
| `ghz_16__makespan__jprt_full_vs_jprt_no_rendezvous` | `H3_primary_makespan` | 20 | 0.0001091 | 0.0001091 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/20/0 |
| `ghz_16__ghz_fid__jprt_full_vs_jprt_no_rendezvous` | `H3_primary_clifford` | 20 | 0.9398 | 0.9398 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/20/0 |
| `ghz_16__epr__jprt_full_vs_jprt_naive_part` | `H3_primary_epr` | 20 | 3 | 12 | -9 | [-9, -9] | -0.750 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `ghz_16__makespan__jprt_full_vs_jprt_naive_part` | `H3_primary_makespan` | 20 | 0.0001091 | 0.0003556 | -0.0002465 | [-0.0003074, -0.0001892] | -0.693 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `ghz_16__ghz_fid__jprt_full_vs_jprt_naive_part` | `H3_primary_clifford` | 20 | 0.9398 | 0.7745 | +0.1652 | [+0.1525, +0.179] | +0.213 | 1.907e-06 | 3.052e-05 | 20/0/0 |
| `ghz_32__epr__jprt_full_vs_static_hh_cap` | `H3_primary_epr` | 20 | 20 | 40 | -20 | [-20, -20] | -0.500 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `ghz_32__makespan__jprt_full_vs_static_hh_cap` | `H3_primary_makespan` | 20 | 0.0003977 | 0.0009116 | -0.0005139 | [-0.0005873, -0.0004318] | -0.564 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `ghz_32__ghz_fid__jprt_full_vs_static_hh_cap` | `H3_primary_clifford` | 20 | 0.6955 | 0.6159 | +0.07963 | [+0.07302, +0.08605] | +0.129 | 1.907e-06 | 3.052e-05 | 20/0/0 |
| `ghz_32__epr__jprt_full_vs_queue_rendezvous_cap` | `H3_primary_epr` | 20 | 20 | 51.9 | -31.9 | [-33.1, -30.4] | -0.615 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `ghz_32__makespan__jprt_full_vs_queue_rendezvous_cap` | `H3_primary_makespan` | 20 | 0.0003977 | 0.0009523 | -0.0005546 | [-0.0006613, -0.0004465] | -0.582 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `ghz_32__ghz_fid__jprt_full_vs_queue_rendezvous_cap` | `H3_primary_clifford` | 20 | 0.6955 | 0.5637 | +0.1318 | [+0.1176, +0.1453] | +0.234 | 1.907e-06 | 3.052e-05 | 20/0/0 |
| `ghz_32__epr__jprt_full_vs_telegate_only_static` | `H3_primary_epr` | 20 | 20 | 20 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/20/0 |
| `ghz_32__makespan__jprt_full_vs_telegate_only_static` | `H3_primary_makespan` | 20 | 0.0003977 | 0.0003977 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/20/0 |
| `ghz_32__ghz_fid__jprt_full_vs_telegate_only_static` | `H3_primary_clifford` | 20 | 0.6955 | 0.6955 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/20/0 |
| `ghz_32__epr__jprt_full_vs_intercore_sabre_cut` | `H3_primary_epr` | 20 | 20 | 40 | -20 | [-20, -20] | -0.500 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `ghz_32__makespan__jprt_full_vs_intercore_sabre_cut` | `H3_primary_makespan` | 20 | 0.0003977 | 0.0009123 | -0.0005145 | [-0.000588, -0.0004325] | -0.564 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `ghz_32__ghz_fid__jprt_full_vs_intercore_sabre_cut` | `H3_primary_clifford` | 20 | 0.6955 | 0.5764 | +0.1191 | [+0.1083, +0.1291] | +0.207 | 1.907e-06 | 3.052e-05 | 20/0/0 |
| `ghz_32__epr__jprt_full_vs_time_slice_repartition` | `H3_primary_epr` | 20 | 20 | 36 | -16 | [-16, -16] | -0.444 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `ghz_32__makespan__jprt_full_vs_time_slice_repartition` | `H3_primary_makespan` | 20 | 0.0003977 | 0.0008748 | -0.000477 | [-0.0005369, -0.0004106] | -0.545 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `ghz_32__ghz_fid__jprt_full_vs_time_slice_repartition` | `H3_primary_clifford` | 20 | 0.6955 | 0.6086 | +0.08693 | [+0.07882, +0.09526] | +0.143 | 1.907e-06 | 3.052e-05 | 20/0/0 |
| `ghz_32__epr__jprt_full_vs_jprt_no_burst` | `H3_primary_epr` | 20 | 20 | 20 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/20/0 |
| `ghz_32__makespan__jprt_full_vs_jprt_no_burst` | `H3_primary_makespan` | 20 | 0.0003977 | 0.0003977 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/20/0 |
| `ghz_32__ghz_fid__jprt_full_vs_jprt_no_burst` | `H3_primary_clifford` | 20 | 0.6955 | 0.6955 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/20/0 |
| `ghz_32__epr__jprt_full_vs_jprt_no_rendezvous` | `H3_primary_epr` | 20 | 20 | 20 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/20/0 |
| `ghz_32__makespan__jprt_full_vs_jprt_no_rendezvous` | `H3_primary_makespan` | 20 | 0.0003977 | 0.0003977 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/20/0 |
| `ghz_32__ghz_fid__jprt_full_vs_jprt_no_rendezvous` | `H3_primary_clifford` | 20 | 0.6955 | 0.6955 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/20/0 |
| `ghz_32__epr__jprt_full_vs_jprt_naive_part` | `H3_primary_epr` | 20 | 20 | 50 | -30 | [-30, -30] | -0.600 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `ghz_32__makespan__jprt_full_vs_jprt_naive_part` | `H3_primary_makespan` | 20 | 0.0003977 | 0.0006789 | -0.0002812 | [-0.0003426, -0.0002224] | -0.414 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `ghz_32__ghz_fid__jprt_full_vs_jprt_naive_part` | `H3_primary_clifford` | 20 | 0.6955 | 0.4222 | +0.2733 | [+0.2648, +0.2825] | +0.647 | 1.907e-06 | 3.052e-05 | 20/0/0 |
| `qaoa_16_3reg__epr__jprt_full_vs_static_hh_cap` | `H3_primary_epr` | 20 | 20.35 | 88.6 | -68.25 | [-71.95, -64.1] | -0.770 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `qaoa_16_3reg__makespan__jprt_full_vs_static_hh_cap` | `H3_primary_makespan` | 20 | 0.0005874 | 0.002569 | -0.001982 | [-0.002248, -0.001743] | -0.771 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `qaoa_16_3reg__epr__jprt_full_vs_queue_rendezvous_cap` | `H3_primary_epr` | 20 | 20.35 | 46 | -25.65 | [-28.1, -23.3] | -0.558 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `qaoa_16_3reg__makespan__jprt_full_vs_queue_rendezvous_cap` | `H3_primary_makespan` | 20 | 0.0005874 | 0.001301 | -0.0007134 | [-0.0008355, -0.0005973] | -0.548 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `qaoa_16_3reg__epr__jprt_full_vs_telegate_only_static` | `H3_primary_epr` | 20 | 20.35 | 43.2 | -22.85 | [-24.5, -21.2] | -0.529 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `qaoa_16_3reg__makespan__jprt_full_vs_telegate_only_static` | `H3_primary_makespan` | 20 | 0.0005874 | 0.001141 | -0.0005536 | [-0.0006261, -0.0004836] | -0.485 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `qaoa_16_3reg__epr__jprt_full_vs_intercore_sabre_cut` | `H3_primary_epr` | 20 | 20.35 | 88.4 | -68.05 | [-71.7, -64] | -0.770 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `qaoa_16_3reg__makespan__jprt_full_vs_intercore_sabre_cut` | `H3_primary_makespan` | 20 | 0.0005874 | 0.00259 | -0.002003 | [-0.002265, -0.001763] | -0.773 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `qaoa_16_3reg__epr__jprt_full_vs_time_slice_repartition` | `H3_primary_epr` | 20 | 20.35 | 56.15 | -35.8 | [-38.1, -33.3] | -0.638 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `qaoa_16_3reg__makespan__jprt_full_vs_time_slice_repartition` | `H3_primary_makespan` | 20 | 0.0005874 | 0.0031 | -0.002513 | [-0.002733, -0.00228] | -0.811 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `qaoa_16_3reg__epr__jprt_full_vs_jprt_no_burst` | `H3_primary_epr` | 20 | 20.35 | 32.45 | -12.1 | [-13.4, -10.65] | -0.373 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `qaoa_16_3reg__makespan__jprt_full_vs_jprt_no_burst` | `H3_primary_makespan` | 20 | 0.0005874 | 0.0009561 | -0.0003687 | [-0.0004791, -0.0002689] | -0.386 | 5.722e-06 | 0.0001202 | 1/0/19 |
| `qaoa_16_3reg__epr__jprt_full_vs_jprt_no_rendezvous` | `H3_primary_epr` | 20 | 20.35 | 21.3 | -0.95 | [-1.4, -0.55] | -0.045 | 0.0002441 | 0.002197 | 0/7/13 |
| `qaoa_16_3reg__makespan__jprt_full_vs_jprt_no_rendezvous` | `H3_primary_makespan` | 20 | 0.0005874 | 0.0006066 | -1.92e-05 | [-4.843e-05, +6.836e-06] | -0.032 | 0.4131 | 1 | 5/9/6 |
| `qaoa_16_3reg__epr__jprt_full_vs_jprt_naive_part` | `H3_primary_epr` | 20 | 20.35 | 35.45 | -15.1 | [-16.8, -13.35] | -0.426 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `qaoa_16_3reg__makespan__jprt_full_vs_jprt_naive_part` | `H3_primary_makespan` | 20 | 0.0005874 | 0.0009918 | -0.0004044 | [-0.0005109, -0.0002941] | -0.408 | 9.537e-06 | 0.0001812 | 1/0/19 |
| `qaoa_24_3reg__epr__jprt_full_vs_static_hh_cap` | `H3_scale_epr` | 12 | 37.92 | 170 | -132.1 | [-136.4, -127.6] | -0.777 | 0.0004883 | 0.007812 | 0/0/12 |
| `qaoa_24_3reg__makespan__jprt_full_vs_static_hh_cap` | `H3_scale_makespan` | 12 | 0.0005899 | 0.002829 | -0.002239 | [-0.002566, -0.00193] | -0.791 | 0.0004883 | 0.007812 | 0/0/12 |
| `qaoa_24_3reg__epr__jprt_full_vs_queue_rendezvous_cap` | `H3_scale_epr` | 12 | 37.92 | 57.92 | -20 | [-21.42, -18.5] | -0.345 | 0.0004883 | 0.007812 | 0/0/12 |
| `qaoa_24_3reg__makespan__jprt_full_vs_queue_rendezvous_cap` | `H3_scale_makespan` | 12 | 0.0005899 | 0.001078 | -0.0004882 | [-0.000626, -0.0003583] | -0.453 | 0.0004883 | 0.007812 | 0/0/12 |
| `qaoa_24_3reg__epr__jprt_full_vs_telegate_only_static` | `H3_scale_epr` | 12 | 37.92 | 85 | -47.08 | [-49, -45.08] | -0.554 | 0.0004883 | 0.007812 | 0/0/12 |
| `qaoa_24_3reg__makespan__jprt_full_vs_telegate_only_static` | `H3_scale_makespan` | 12 | 0.0005899 | 0.001238 | -0.0006482 | [-0.0007634, -0.0005239] | -0.524 | 0.0004883 | 0.007812 | 0/0/12 |
| `qaoa_24_3reg__epr__jprt_full_vs_intercore_sabre_cut` | `H3_scale_epr` | 12 | 37.92 | 170 | -132.1 | [-136.4, -127.6] | -0.777 | 0.0004883 | 0.007812 | 0/0/12 |
| `qaoa_24_3reg__makespan__jprt_full_vs_intercore_sabre_cut` | `H3_scale_makespan` | 12 | 0.0005899 | 0.002829 | -0.002239 | [-0.002566, -0.00193] | -0.791 | 0.0004883 | 0.007812 | 0/0/12 |
| `qaoa_24_3reg__epr__jprt_full_vs_time_slice_repartition` | `H3_scale_epr` | 12 | 37.92 | 87.33 | -49.42 | [-55.83, -43.42] | -0.566 | 0.0004883 | 0.007812 | 0/0/12 |
| `qaoa_24_3reg__makespan__jprt_full_vs_time_slice_repartition` | `H3_scale_makespan` | 12 | 0.0005899 | 0.004316 | -0.003727 | [-0.004123, -0.00333] | -0.863 | 0.0004883 | 0.007812 | 0/0/12 |
| `qaoa_24_3reg__epr__jprt_full_vs_jprt_no_burst` | `H3_scale_epr` | 12 | 37.92 | 47.92 | -10 | [-11.58, -8.417] | -0.209 | 0.0004883 | 0.007812 | 0/0/12 |
| `qaoa_24_3reg__makespan__jprt_full_vs_jprt_no_burst` | `H3_scale_makespan` | 12 | 0.0005899 | 0.0007791 | -0.0001892 | [-0.0003237, -7.498e-05] | -0.243 | 0.01221 | 0.03662 | 2/0/10 |
| `qaoa_24_3reg__epr__jprt_full_vs_jprt_no_rendezvous` | `H3_scale_epr` | 12 | 37.92 | 40.92 | -3 | [-3.917, -2.167] | -0.073 | 0.0004883 | 0.007812 | 0/0/12 |
| `qaoa_24_3reg__makespan__jprt_full_vs_jprt_no_rendezvous` | `H3_scale_makespan` | 12 | 0.0005899 | 0.0006624 | -7.247e-05 | [-0.0001699, +1.295e-05] | -0.109 | 0.1748 | 0.3496 | 3/1/8 |
| `qaoa_24_3reg__epr__jprt_full_vs_jprt_naive_part` | `H3_scale_epr` | 12 | 37.92 | 67.42 | -29.5 | [-32.58, -26.33] | -0.438 | 0.0004883 | 0.007812 | 0/0/12 |
| `qaoa_24_3reg__makespan__jprt_full_vs_jprt_naive_part` | `H3_scale_makespan` | 12 | 0.0005899 | 0.0009962 | -0.0004062 | [-0.0005853, -0.0002478] | -0.408 | 0.0004883 | 0.007812 | 0/0/12 |
| `qft_16__epr__jprt_full_vs_static_hh_cap` | `H3_primary_epr` | 20 | 64 | 527.9 | -463.9 | [-465.7, -462] | -0.879 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `qft_16__makespan__jprt_full_vs_static_hh_cap` | `H3_primary_makespan` | 20 | 0.001869 | 0.01331 | -0.01144 | [-0.01177, -0.01109] | -0.860 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `qft_16__epr__jprt_full_vs_queue_rendezvous_cap` | `H3_primary_epr` | 20 | 64 | 115.7 | -51.7 | [-58.05, -45.3] | -0.447 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `qft_16__makespan__jprt_full_vs_queue_rendezvous_cap` | `H3_primary_makespan` | 20 | 0.001869 | 0.003379 | -0.00151 | [-0.001764, -0.001286] | -0.447 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `qft_16__epr__jprt_full_vs_telegate_only_static` | `H3_primary_epr` | 20 | 64 | 256 | -192 | [-192, -192] | -0.750 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `qft_16__makespan__jprt_full_vs_telegate_only_static` | `H3_primary_makespan` | 20 | 0.001869 | 0.006317 | -0.004449 | [-0.004638, -0.004246] | -0.704 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `qft_16__epr__jprt_full_vs_intercore_sabre_cut` | `H3_primary_epr` | 20 | 64 | 527.8 | -463.8 | [-465.5, -462] | -0.879 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `qft_16__makespan__jprt_full_vs_intercore_sabre_cut` | `H3_primary_makespan` | 20 | 0.001869 | 0.01327 | -0.0114 | [-0.0117, -0.01107] | -0.859 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `qft_16__epr__jprt_full_vs_time_slice_repartition` | `H3_primary_epr` | 20 | 64 | 156 | -92 | [-92, -92] | -0.590 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `qft_16__makespan__jprt_full_vs_time_slice_repartition` | `H3_primary_makespan` | 20 | 0.001869 | 0.009052 | -0.007183 | [-0.007476, -0.006903] | -0.794 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `qft_16__epr__jprt_full_vs_jprt_no_burst` | `H3_primary_epr` | 20 | 64 | 126.2 | -62.15 | [-70.25, -53.7] | -0.493 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `qft_16__makespan__jprt_full_vs_jprt_no_burst` | `H3_primary_makespan` | 20 | 0.001869 | 0.004268 | -0.002399 | [-0.002687, -0.002121] | -0.562 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `qft_16__epr__jprt_full_vs_jprt_no_rendezvous` | `H3_primary_epr` | 20 | 64 | 64 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/20/0 |
| `qft_16__makespan__jprt_full_vs_jprt_no_rendezvous` | `H3_primary_makespan` | 20 | 0.001869 | 0.001869 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/20/0 |
| `qft_16__epr__jprt_full_vs_jprt_naive_part` | `H3_primary_epr` | 20 | 64 | 80 | -16 | [-16, -16] | -0.200 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `qft_16__makespan__jprt_full_vs_jprt_naive_part` | `H3_primary_makespan` | 20 | 0.001869 | 0.002405 | -0.0005358 | [-0.0006864, -0.0003999] | -0.223 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `qft_16_tight__epr__jprt_full_vs_static_hh_cap` | `H3_stress_epr` | 12 | 64 | 1024 | -960 | [-960, -960] | -0.938 | 0.0004883 | 0.003906 | 0/0/12 |
| `qft_16_tight__makespan__jprt_full_vs_static_hh_cap` | `H3_stress_makespan` | 12 | 0.001867 | 0.02544 | -0.02357 | [-0.02409, -0.02307] | -0.927 | 0.0004883 | 0.003906 | 0/0/12 |
| `qft_16_tight__epr__jprt_full_vs_queue_rendezvous_cap` | `H3_stress_epr` | 12 | 64 | 272.3 | -208.3 | [-214, -201.5] | -0.765 | 0.0004883 | 0.003906 | 0/0/12 |
| `qft_16_tight__makespan__jprt_full_vs_queue_rendezvous_cap` | `H3_stress_makespan` | 12 | 0.001867 | 0.007397 | -0.00553 | [-0.005919, -0.005141] | -0.748 | 0.0004883 | 0.003906 | 0/0/12 |
| `qft_16_tight__epr__jprt_full_vs_telegate_only_static` | `H3_stress_epr` | 12 | 64 | 256 | -192 | [-192, -192] | -0.750 | 0.0004883 | 0.003906 | 0/0/12 |
| `qft_16_tight__makespan__jprt_full_vs_telegate_only_static` | `H3_stress_makespan` | 12 | 0.001867 | 0.006354 | -0.004486 | [-0.004668, -0.004297] | -0.706 | 0.0004883 | 0.003906 | 0/0/12 |
| `qft_16_tight__epr__jprt_full_vs_intercore_sabre_cut` | `H3_stress_epr` | 12 | 64 | 1024 | -960 | [-960, -960] | -0.938 | 0.0004883 | 0.003906 | 0/0/12 |
| `qft_16_tight__makespan__jprt_full_vs_intercore_sabre_cut` | `H3_stress_makespan` | 12 | 0.001867 | 0.02544 | -0.02357 | [-0.02419, -0.02287] | -0.927 | 0.0004883 | 0.003906 | 0/0/12 |
| `qft_16_tight__epr__jprt_full_vs_time_slice_repartition` | `H3_stress_epr` | 12 | 64 | 188 | -124 | [-124, -124] | -0.660 | 0.0004883 | 0.003906 | 0/0/12 |
| `qft_16_tight__makespan__jprt_full_vs_time_slice_repartition` | `H3_stress_makespan` | 12 | 0.001867 | 0.009755 | -0.007888 | [-0.008221, -0.007541] | -0.809 | 0.0004883 | 0.003906 | 0/0/12 |
| `qft_16_tight__epr__jprt_full_vs_jprt_no_burst` | `H3_stress_epr` | 12 | 64 | 232.1 | -168.1 | [-173.6, -163.1] | -0.724 | 0.0004883 | 0.003906 | 0/0/12 |
| `qft_16_tight__makespan__jprt_full_vs_jprt_no_burst` | `H3_stress_makespan` | 12 | 0.001867 | 0.006081 | -0.004214 | [-0.004454, -0.003964] | -0.693 | 0.0004883 | 0.003906 | 0/0/12 |
| `qft_16_tight__epr__jprt_full_vs_jprt_no_rendezvous` | `H3_stress_epr` | 12 | 64 | 64 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/12/0 |
| `qft_16_tight__makespan__jprt_full_vs_jprt_no_rendezvous` | `H3_stress_makespan` | 12 | 0.001867 | 0.001867 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/12/0 |
| `qft_16_tight__epr__jprt_full_vs_jprt_naive_part` | `H3_stress_epr` | 12 | 64 | 97.33 | -33.33 | [-36.92, -30] | -0.342 | 0.0004883 | 0.003906 | 0/0/12 |
| `qft_16_tight__makespan__jprt_full_vs_jprt_naive_part` | `H3_stress_makespan` | 12 | 0.001867 | 0.002554 | -0.0006861 | [-0.0008961, -0.0004881] | -0.269 | 0.0004883 | 0.003906 | 0/0/12 |
| `qft_24__epr__jprt_full_vs_static_hh_cap` | `H3_scale_epr` | 12 | 358.9 | 2808 | -2449 | [-2454, -2444] | -0.872 | 0.0004883 | 0.007812 | 0/0/12 |
| `qft_24__makespan__jprt_full_vs_static_hh_cap` | `H3_scale_makespan` | 12 | 0.00566 | 0.03882 | -0.03316 | [-0.03361, -0.03275] | -0.854 | 0.0004883 | 0.007812 | 0/0/12 |
| `qft_24__epr__jprt_full_vs_queue_rendezvous_cap` | `H3_scale_epr` | 12 | 358.9 | 403.1 | -44.17 | [-61.92, -25.16] | -0.110 | 0.002441 | 0.007812 | 1/0/11 |
| `qft_24__makespan__jprt_full_vs_queue_rendezvous_cap` | `H3_scale_makespan` | 12 | 0.00566 | 0.007368 | -0.001708 | [-0.002177, -0.00126] | -0.232 | 0.0004883 | 0.007812 | 0/0/12 |
| `qft_24__epr__jprt_full_vs_telegate_only_static` | `H3_scale_epr` | 12 | 358.9 | 1404 | -1045 | [-1050, -1040] | -0.744 | 0.0004883 | 0.007812 | 0/0/12 |
| `qft_24__makespan__jprt_full_vs_telegate_only_static` | `H3_scale_makespan` | 12 | 0.00566 | 0.01468 | -0.009024 | [-0.009554, -0.008571] | -0.615 | 0.0004883 | 0.007812 | 0/0/12 |
| `qft_24__epr__jprt_full_vs_intercore_sabre_cut` | `H3_scale_epr` | 12 | 358.9 | 2808 | -2449 | [-2454, -2444] | -0.872 | 0.0004883 | 0.007812 | 0/0/12 |
| `qft_24__makespan__jprt_full_vs_intercore_sabre_cut` | `H3_scale_makespan` | 12 | 0.00566 | 0.03879 | -0.03313 | [-0.03361, -0.03268] | -0.854 | 0.0004883 | 0.007812 | 0/0/12 |
| `qft_24__epr__jprt_full_vs_time_slice_repartition` | `H3_scale_epr` | 12 | 358.9 | 812 | -453.1 | [-469.7, -437.8] | -0.558 | 0.0004883 | 0.007812 | 0/0/12 |
| `qft_24__makespan__jprt_full_vs_time_slice_repartition` | `H3_scale_makespan` | 12 | 0.00566 | 0.04282 | -0.03716 | [-0.03785, -0.03649] | -0.868 | 0.0004883 | 0.007812 | 0/0/12 |
| `qft_24__epr__jprt_full_vs_jprt_no_burst` | `H3_scale_epr` | 12 | 358.9 | 406.2 | -47.25 | [-62.42, -30.17] | -0.116 | 0.001465 | 0.007812 | 1/0/11 |
| `qft_24__makespan__jprt_full_vs_jprt_no_burst` | `H3_scale_makespan` | 12 | 0.00566 | 0.007702 | -0.002042 | [-0.002545, -0.001541] | -0.265 | 0.0004883 | 0.007812 | 0/0/12 |
| `qft_24__epr__jprt_full_vs_jprt_no_rendezvous` | `H3_scale_epr` | 12 | 358.9 | 497 | -138.1 | [-143.4, -132.8] | -0.278 | 0.0004883 | 0.007812 | 0/0/12 |
| `qft_24__makespan__jprt_full_vs_jprt_no_rendezvous` | `H3_scale_makespan` | 12 | 0.00566 | 0.005824 | -0.0001635 | [-0.0004571, +0.0001039] | -0.028 | 0.4238 | 0.4238 | 4/0/8 |
| `qft_24__epr__jprt_full_vs_jprt_naive_part` | `H3_scale_epr` | 12 | 358.9 | 347.3 | +11.58 | [+2.75, +20.08] | +0.033 | 0.04248 | 0.04248 | 9/0/3 |
| `qft_24__makespan__jprt_full_vs_jprt_naive_part` | `H3_scale_makespan` | 12 | 0.00566 | 0.005125 | +0.0005347 | [+0.000284, +0.0007875] | +0.104 | 0.004883 | 0.01953 | 10/0/2 |
| `surface_d3_r3__epr__jprt_full_vs_static_hh_cap` | `H3_primary_epr` | 20 | 21 | 59.8 | -38.8 | [-39, -38.5] | -0.649 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `surface_d3_r3__makespan__jprt_full_vs_static_hh_cap` | `H3_primary_makespan` | 20 | 0.0006821 | 0.001822 | -0.00114 | [-0.001293, -0.0009989] | -0.626 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `surface_d3_r3__sc_ler__jprt_full_vs_static_hh_cap` | `H3_primary_qec` | 20 | 0.03177 | 0.07341 | -0.04164 | [-0.04548, -0.03833] | -0.567 | 1.907e-06 | 6.104e-05 | 0/0/20 |
| `surface_d3_r3__sc_round_s__jprt_full_vs_static_hh_cap` | `H3_primary_qec` | 20 | 0.0002274 | 0.0006075 | -0.0003801 | [-0.0004308, -0.000333] | -0.626 | 1.907e-06 | 6.104e-05 | 0/0/20 |
| `surface_d3_r3__epr__jprt_full_vs_queue_rendezvous_cap` | `H3_primary_epr` | 20 | 21 | 57.25 | -36.25 | [-39.9, -32.45] | -0.633 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `surface_d3_r3__makespan__jprt_full_vs_queue_rendezvous_cap` | `H3_primary_makespan` | 20 | 0.0006821 | 0.00148 | -0.0007981 | [-0.0009353, -0.000669] | -0.539 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `surface_d3_r3__sc_ler__jprt_full_vs_queue_rendezvous_cap` | `H3_primary_qec` | 20 | 0.03177 | 0.07209 | -0.04032 | [-0.05033, -0.02972] | -0.559 | 9.537e-06 | 0.0001144 | 2/0/18 |
| `surface_d3_r3__sc_round_s__jprt_full_vs_queue_rendezvous_cap` | `H3_primary_qec` | 20 | 0.0002274 | 0.0004934 | -0.000266 | [-0.0003118, -0.000223] | -0.539 | 1.907e-06 | 6.104e-05 | 0/0/20 |
| `surface_d3_r3__epr__jprt_full_vs_telegate_only_static` | `H3_primary_epr` | 20 | 21 | 24 | -3 | [-3, -3] | -0.125 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `surface_d3_r3__makespan__jprt_full_vs_telegate_only_static` | `H3_primary_makespan` | 20 | 0.0006821 | 0.0006903 | -8.193e-06 | [-8.027e-05, +6.643e-05] | -0.012 | 0.9854 | 1 | 9/0/11 |
| `surface_d3_r3__sc_ler__jprt_full_vs_telegate_only_static` | `H3_primary_qec` | 20 | 0.03177 | 0.03145 | +0.0003296 | [-0.001563, +0.002173] | +0.010 | 0.6397 | 1 | 10/2/8 |
| `surface_d3_r3__sc_round_s__jprt_full_vs_telegate_only_static` | `H3_primary_qec` | 20 | 0.0002274 | 0.0002301 | -2.731e-06 | [-2.676e-05, +2.214e-05] | -0.012 | 0.9854 | 1 | 9/0/11 |
| `surface_d3_r3__epr__jprt_full_vs_intercore_sabre_cut` | `H3_primary_epr` | 20 | 21 | 59.8 | -38.8 | [-39, -38.5] | -0.649 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `surface_d3_r3__makespan__jprt_full_vs_intercore_sabre_cut` | `H3_primary_makespan` | 20 | 0.0006821 | 0.001829 | -0.001147 | [-0.001296, -0.001011] | -0.627 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `surface_d3_r3__sc_ler__jprt_full_vs_intercore_sabre_cut` | `H3_primary_qec` | 20 | 0.03177 | 0.1012 | -0.06946 | [-0.07376, -0.06501] | -0.686 | 1.907e-06 | 6.104e-05 | 0/0/20 |
| `surface_d3_r3__sc_round_s__jprt_full_vs_intercore_sabre_cut` | `H3_primary_qec` | 20 | 0.0002274 | 0.0006097 | -0.0003823 | [-0.0004321, -0.0003369] | -0.627 | 1.907e-06 | 6.104e-05 | 0/0/20 |
| `surface_d3_r3__epr__jprt_full_vs_time_slice_repartition` | `H3_primary_epr` | 20 | 21 | 66 | -45 | [-47, -43] | -0.682 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `surface_d3_r3__makespan__jprt_full_vs_time_slice_repartition` | `H3_primary_makespan` | 20 | 0.0006821 | 0.002782 | -0.0021 | [-0.002251, -0.001937] | -0.755 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `surface_d3_r3__sc_ler__jprt_full_vs_time_slice_repartition` | `H3_primary_qec` | 20 | 0.03177 | 0.05802 | -0.02625 | [-0.02822, -0.02419] | -0.452 | 1.907e-06 | 6.104e-05 | 0/0/20 |
| `surface_d3_r3__sc_round_s__jprt_full_vs_time_slice_repartition` | `H3_primary_qec` | 20 | 0.0002274 | 0.0009273 | -0.0006999 | [-0.0007504, -0.0006455] | -0.755 | 1.907e-06 | 6.104e-05 | 0/0/20 |
| `surface_d3_r3__epr__jprt_full_vs_jprt_no_burst` | `H3_primary_epr` | 20 | 21 | 24 | -3 | [-3, -3] | -0.125 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `surface_d3_r3__makespan__jprt_full_vs_jprt_no_burst` | `H3_primary_makespan` | 20 | 0.0006821 | 0.000703 | -2.086e-05 | [-5.613e-05, +1.078e-05] | -0.030 | 0.6742 | 1 | 12/0/8 |
| `surface_d3_r3__sc_ler__jprt_full_vs_jprt_no_burst` | `H3_primary_qec` | 20 | 0.03177 | 0.03181 | -3.662e-05 | [-0.001855, +0.001831] | -0.001 | 0.7841 | 1 | 7/0/13 |
| `surface_d3_r3__sc_round_s__jprt_full_vs_jprt_no_burst` | `H3_primary_qec` | 20 | 0.0002274 | 0.0002343 | -6.952e-06 | [-1.871e-05, +3.592e-06] | -0.030 | 0.6742 | 1 | 12/0/8 |
| `surface_d3_r3__epr__jprt_full_vs_jprt_no_rendezvous` | `H3_primary_epr` | 20 | 21 | 21 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/20/0 |
| `surface_d3_r3__makespan__jprt_full_vs_jprt_no_rendezvous` | `H3_primary_makespan` | 20 | 0.0006821 | 0.0006821 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/20/0 |
| `surface_d3_r3__sc_ler__jprt_full_vs_jprt_no_rendezvous` | `H3_primary_qec` | 20 | 0.03177 | 0.03177 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/20/0 |
| `surface_d3_r3__sc_round_s__jprt_full_vs_jprt_no_rendezvous` | `H3_primary_qec` | 20 | 0.0002274 | 0.0002274 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/20/0 |
| `surface_d3_r3__epr__jprt_full_vs_jprt_naive_part` | `H3_primary_epr` | 20 | 21 | 37.45 | -16.45 | [-16.7, -16.2] | -0.439 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `surface_d3_r3__makespan__jprt_full_vs_jprt_naive_part` | `H3_primary_makespan` | 20 | 0.0006821 | 0.0009261 | -0.000244 | [-0.0003264, -0.0001544] | -0.263 | 0.0002098 | 0.003357 | 4/0/16 |
| `surface_d3_r3__sc_ler__jprt_full_vs_jprt_naive_part` | `H3_primary_qec` | 20 | 0.03177 | 0.04906 | -0.01729 | [-0.01996, -0.0145] | -0.352 | 1.907e-06 | 6.104e-05 | 0/0/20 |
| `surface_d3_r3__sc_round_s__jprt_full_vs_jprt_naive_part` | `H3_primary_qec` | 20 | 0.0002274 | 0.0003087 | -8.133e-05 | [-0.0001088, -5.147e-05] | -0.263 | 0.0002098 | 0.002308 | 4/0/16 |
| `surface_d5_r3__epr__jprt_full_vs_static_hh_cap` | `H3_primary_epr` | 20 | 166.4 | 360 | -193.6 | [-194.8, -192.5] | -0.538 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `surface_d5_r3__makespan__jprt_full_vs_static_hh_cap` | `H3_primary_makespan` | 20 | 0.001281 | 0.002953 | -0.001673 | [-0.001761, -0.001574] | -0.566 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `surface_d5_r3__sc_ler__jprt_full_vs_static_hh_cap` | `H3_primary_qec` | 20 | 0.0793 | 0.243 | -0.1637 | [-0.1675, -0.1598] | -0.674 | 1.907e-06 | 6.104e-05 | 0/0/20 |
| `surface_d5_r3__sc_round_s__jprt_full_vs_static_hh_cap` | `H3_primary_qec` | 20 | 0.0004268 | 0.0009844 | -0.0005576 | [-0.0005869, -0.0005248] | -0.566 | 1.907e-06 | 6.104e-05 | 0/0/20 |
| `surface_d5_r3__epr__jprt_full_vs_queue_rendezvous_cap` | `H3_primary_epr` | 20 | 166.4 | 377.8 | -211.4 | [-221.6, -201.1] | -0.560 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `surface_d5_r3__makespan__jprt_full_vs_queue_rendezvous_cap` | `H3_primary_makespan` | 20 | 0.001281 | 0.003035 | -0.001754 | [-0.001866, -0.001639] | -0.578 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `surface_d5_r3__sc_ler__jprt_full_vs_queue_rendezvous_cap` | `H3_primary_qec` | 20 | 0.0793 | 0.2148 | -0.1355 | [-0.1495, -0.1224] | -0.631 | 1.907e-06 | 6.104e-05 | 0/0/20 |
| `surface_d5_r3__sc_round_s__jprt_full_vs_queue_rendezvous_cap` | `H3_primary_qec` | 20 | 0.0004268 | 0.001012 | -0.0005847 | [-0.000622, -0.0005462] | -0.578 | 1.907e-06 | 6.104e-05 | 0/0/20 |
| `surface_d5_r3__epr__jprt_full_vs_telegate_only_static` | `H3_primary_epr` | 20 | 166.4 | 180 | -13.6 | [-14.8, -12.5] | -0.076 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `surface_d5_r3__makespan__jprt_full_vs_telegate_only_static` | `H3_primary_makespan` | 20 | 0.001281 | 0.001426 | -0.000146 | [-0.0002178, -6.988e-05] | -0.102 | 0.002325 | 0.03255 | 3/0/17 |
| `surface_d5_r3__sc_ler__jprt_full_vs_telegate_only_static` | `H3_primary_qec` | 20 | 0.0793 | 0.06162 | +0.01768 | [+0.01487, +0.02031] | +0.287 | 1.907e-06 | 6.104e-05 | 20/0/0 |
| `surface_d5_r3__sc_round_s__jprt_full_vs_telegate_only_static` | `H3_primary_qec` | 20 | 0.0004268 | 0.0004755 | -4.866e-05 | [-7.261e-05, -2.329e-05] | -0.102 | 0.002325 | 0.02325 | 3/0/17 |
| `surface_d5_r3__epr__jprt_full_vs_intercore_sabre_cut` | `H3_primary_epr` | 20 | 166.4 | 360 | -193.6 | [-194.8, -192.5] | -0.538 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `surface_d5_r3__makespan__jprt_full_vs_intercore_sabre_cut` | `H3_primary_makespan` | 20 | 0.001281 | 0.002951 | -0.001671 | [-0.001761, -0.001571] | -0.566 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `surface_d5_r3__sc_ler__jprt_full_vs_intercore_sabre_cut` | `H3_primary_qec` | 20 | 0.0793 | 0.2649 | -0.1856 | [-0.1899, -0.1814] | -0.701 | 1.907e-06 | 6.104e-05 | 0/0/20 |
| `surface_d5_r3__sc_round_s__jprt_full_vs_intercore_sabre_cut` | `H3_primary_qec` | 20 | 0.0004268 | 0.0009838 | -0.0005569 | [-0.000587, -0.0005235] | -0.566 | 1.907e-06 | 6.104e-05 | 0/0/20 |
| `surface_d5_r3__epr__jprt_full_vs_time_slice_repartition` | `H3_primary_epr` | 20 | 166.4 | 450.7 | -284.3 | [-293.6, -274.9] | -0.631 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `surface_d5_r3__makespan__jprt_full_vs_time_slice_repartition` | `H3_primary_makespan` | 20 | 0.001281 | 0.0158 | -0.01452 | [-0.01501, -0.01398] | -0.919 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `surface_d5_r3__sc_ler__jprt_full_vs_time_slice_repartition` | `H3_primary_qec` | 20 | 0.0793 | 0.2522 | -0.1729 | [-0.1828, -0.1638] | -0.686 | 1.907e-06 | 6.104e-05 | 0/0/20 |
| `surface_d5_r3__sc_round_s__jprt_full_vs_time_slice_repartition` | `H3_primary_qec` | 20 | 0.0004268 | 0.005267 | -0.00484 | [-0.005003, -0.004661] | -0.919 | 1.907e-06 | 6.104e-05 | 0/0/20 |
| `surface_d5_r3__epr__jprt_full_vs_jprt_no_burst` | `H3_primary_epr` | 20 | 166.4 | 171 | -4.6 | [-5.8, -3.5] | -0.027 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `surface_d5_r3__makespan__jprt_full_vs_jprt_no_burst` | `H3_primary_makespan` | 20 | 0.001281 | 0.001316 | -3.52e-05 | [-0.0001332, +6.849e-05] | -0.027 | 0.3683 | 1 | 7/0/13 |
| `surface_d5_r3__sc_ler__jprt_full_vs_jprt_no_burst` | `H3_primary_qec` | 20 | 0.0793 | 0.06139 | +0.01791 | [+0.01555, +0.02023] | +0.292 | 1.907e-06 | 6.104e-05 | 20/0/0 |
| `surface_d5_r3__sc_round_s__jprt_full_vs_jprt_no_burst` | `H3_primary_qec` | 20 | 0.0004268 | 0.0004386 | -1.173e-05 | [-4.441e-05, +2.283e-05] | -0.027 | 0.3683 | 1 | 7/0/13 |
| `surface_d5_r3__epr__jprt_full_vs_jprt_no_rendezvous` | `H3_primary_epr` | 20 | 166.4 | 167.3 | -0.9 | [-1, -0.75] | -0.005 | 7.629e-06 | 9.155e-05 | 0/2/18 |
| `surface_d5_r3__makespan__jprt_full_vs_jprt_no_rendezvous` | `H3_primary_makespan` | 20 | 0.001281 | 0.001269 | +1.107e-05 | [-8.231e-06, +3.134e-05] | +0.009 | 0.2783 | 1 | 7/9/4 |
| `surface_d5_r3__sc_ler__jprt_full_vs_jprt_no_rendezvous` | `H3_primary_qec` | 20 | 0.0793 | 0.07925 | +4.883e-05 | [-0.0005371, +0.0005981] | +0.001 | 0.7337 | 1 | 10/2/8 |
| `surface_d5_r3__sc_round_s__jprt_full_vs_jprt_no_rendezvous` | `H3_primary_qec` | 20 | 0.0004268 | 0.0004231 | +3.689e-06 | [-2.744e-06, +1.045e-05] | +0.009 | 0.2783 | 1 | 7/9/4 |
| `surface_d5_r3__epr__jprt_full_vs_jprt_naive_part` | `H3_primary_epr` | 20 | 166.4 | 232.8 | -66.45 | [-67.9, -65.15] | -0.285 | 1.907e-06 | 9.155e-05 | 0/0/20 |
| `surface_d5_r3__makespan__jprt_full_vs_jprt_naive_part` | `H3_primary_makespan` | 20 | 0.001281 | 0.001726 | -0.0004451 | [-0.0005317, -0.0003494] | -0.258 | 5.722e-06 | 0.0001202 | 1/0/19 |
| `surface_d5_r3__sc_ler__jprt_full_vs_jprt_naive_part` | `H3_primary_qec` | 20 | 0.0793 | 0.159 | -0.07974 | [-0.08269, -0.07659] | -0.501 | 1.907e-06 | 6.104e-05 | 0/0/20 |
| `surface_d5_r3__sc_round_s__jprt_full_vs_jprt_naive_part` | `H3_primary_qec` | 20 | 0.0004268 | 0.0005752 | -0.0001484 | [-0.0001772, -0.0001165] | -0.258 | 5.722e-06 | 7.439e-05 | 1/0/19 |

## 4. Honest Accounting of Null, Neutral, and Adverse Contrasts (44 logged)

Every contrast where `jprt_full` did not achieve a statistically significant favorable separation (or lost to a simpler ablation/baseline) is preserved in `contrasts.json` (`neg_findings`):

- `ghz_16__epr__jprt_full_vs_telegate_only_static` (`null_or_neutral`): delta=`+0`, RoM=`+0.000`, Holm p=`1`
- `ghz_16__makespan__jprt_full_vs_telegate_only_static` (`null_or_neutral`): delta=`+0`, RoM=`+0.000`, Holm p=`1`
- `ghz_16__ghz_fid__jprt_full_vs_telegate_only_static` (`null_or_neutral`): delta=`+0`, RoM=`+0.000`, Holm p=`1`
- `ghz_16__epr__jprt_full_vs_jprt_no_burst` (`null_or_neutral`): delta=`+0`, RoM=`+0.000`, Holm p=`1`
- `ghz_16__makespan__jprt_full_vs_jprt_no_burst` (`null_or_neutral`): delta=`+0`, RoM=`+0.000`, Holm p=`1`
- `ghz_16__ghz_fid__jprt_full_vs_jprt_no_burst` (`null_or_neutral`): delta=`+0`, RoM=`+0.000`, Holm p=`1`
- `ghz_16__epr__jprt_full_vs_jprt_no_rendezvous` (`null_or_neutral`): delta=`+0`, RoM=`+0.000`, Holm p=`1`
- `ghz_16__makespan__jprt_full_vs_jprt_no_rendezvous` (`null_or_neutral`): delta=`+0`, RoM=`+0.000`, Holm p=`1`
- `ghz_16__ghz_fid__jprt_full_vs_jprt_no_rendezvous` (`null_or_neutral`): delta=`+0`, RoM=`+0.000`, Holm p=`1`
- `ghz_32__epr__jprt_full_vs_telegate_only_static` (`null_or_neutral`): delta=`+0`, RoM=`+0.000`, Holm p=`1`
- `ghz_32__makespan__jprt_full_vs_telegate_only_static` (`null_or_neutral`): delta=`+0`, RoM=`+0.000`, Holm p=`1`
- `ghz_32__ghz_fid__jprt_full_vs_telegate_only_static` (`null_or_neutral`): delta=`+0`, RoM=`+0.000`, Holm p=`1`
- `ghz_32__epr__jprt_full_vs_jprt_no_burst` (`null_or_neutral`): delta=`+0`, RoM=`+0.000`, Holm p=`1`
- `ghz_32__makespan__jprt_full_vs_jprt_no_burst` (`null_or_neutral`): delta=`+0`, RoM=`+0.000`, Holm p=`1`
- `ghz_32__ghz_fid__jprt_full_vs_jprt_no_burst` (`null_or_neutral`): delta=`+0`, RoM=`+0.000`, Holm p=`1`
- `ghz_32__epr__jprt_full_vs_jprt_no_rendezvous` (`null_or_neutral`): delta=`+0`, RoM=`+0.000`, Holm p=`1`
- `ghz_32__makespan__jprt_full_vs_jprt_no_rendezvous` (`null_or_neutral`): delta=`+0`, RoM=`+0.000`, Holm p=`1`
- `ghz_32__ghz_fid__jprt_full_vs_jprt_no_rendezvous` (`null_or_neutral`): delta=`+0`, RoM=`+0.000`, Holm p=`1`
- `qaoa_16_3reg__makespan__jprt_full_vs_jprt_no_rendezvous` (`null_or_neutral`): delta=`-1.92e-05`, RoM=`-0.032`, Holm p=`1`
- `qaoa_24_3reg__makespan__jprt_full_vs_jprt_no_rendezvous` (`null_or_neutral`): delta=`-7.247e-05`, RoM=`-0.109`, Holm p=`0.3496`
- `qft_16__epr__jprt_full_vs_jprt_no_rendezvous` (`null_or_neutral`): delta=`+0`, RoM=`+0.000`, Holm p=`1`
- `qft_16__makespan__jprt_full_vs_jprt_no_rendezvous` (`null_or_neutral`): delta=`+0`, RoM=`+0.000`, Holm p=`1`
- `qft_16_tight__epr__jprt_full_vs_jprt_no_rendezvous` (`null_or_neutral`): delta=`+0`, RoM=`+0.000`, Holm p=`1`
- `qft_16_tight__makespan__jprt_full_vs_jprt_no_rendezvous` (`null_or_neutral`): delta=`+0`, RoM=`+0.000`, Holm p=`1`
- `qft_24__makespan__jprt_full_vs_jprt_no_rendezvous` (`null_or_neutral`): delta=`-0.0001635`, RoM=`-0.028`, Holm p=`0.4238`
- `qft_24__epr__jprt_full_vs_jprt_naive_part` (`adverse`): delta=`+11.58`, RoM=`+0.033`, Holm p=`0.04248`
- `qft_24__makespan__jprt_full_vs_jprt_naive_part` (`adverse`): delta=`+0.0005347`, RoM=`+0.104`, Holm p=`0.01953`
- `surface_d3_r3__makespan__jprt_full_vs_telegate_only_static` (`null_or_neutral`): delta=`-8.193e-06`, RoM=`-0.012`, Holm p=`1`
- `surface_d3_r3__sc_ler__jprt_full_vs_telegate_only_static` (`null_or_neutral`): delta=`+0.0003296`, RoM=`+0.010`, Holm p=`1`
- `surface_d3_r3__sc_round_s__jprt_full_vs_telegate_only_static` (`null_or_neutral`): delta=`-2.731e-06`, RoM=`-0.012`, Holm p=`1`
- ... and `14` additional null/neutral/adverse entries preserved in `contrasts.json`.
