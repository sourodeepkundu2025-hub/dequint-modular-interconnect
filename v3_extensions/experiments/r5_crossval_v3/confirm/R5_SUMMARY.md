# R-NPJ-5b Summary — Independent Pure-SimPy (`EC-3`) & Native Photonic SeQUeNCe (`EC-4`) Cross-Validation

- **Phase:** `confirm` | **Schema:** `3.0` | **Kill Criterion (`KILL-NPJ-05`):** `passed = False`
- **Subprocess Zero-Import Isolation:** `ok = True`, `forbidden_loaded = []`, `simpy_loaded = True`
- **TOST Equivalence (`EC-3`):** `37/76` (`48.7%`) matched cell metrics strictly equivalent at $\alpha=0.05$
- **Headline Policy Concordance (`EC-3`):** `8/8` (`100.0%`) exact directional concordance across H1, H2, and H4
- **Native Photonic Audit (`EC-4`):** `protocol_leaks = 0`, `max_choi_trace_err = 8.88e-16`, `max_choi_hermitian_err = 0.00e+00`, `resource_leaks = 0`, `qpu_jobs_submitted = 0`

## 1. Cross-Validator A: Pure-SimPy (`simpy==4.1.1`) vs. Frozen SeQUeNCe (`EC-3`, TOST Equivalence)

| Study | Cell | Arm | Metric | `n` | SimPy Mean | SeQUeNCe Mean | $\bar{\Delta}$ | 90% CI | Margin | Wilcoxon $p$ | TOST Equiv? |
| :--- | :--- | :--- | :--- | :-: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `H1` | `fast_crossover95_congested` | `always_purify` | `completion_rate` | 20 | 1 | 1 | +0 | [+0, +0] | ±0.03 | 1 | `True` |
| `H1` | `fast_crossover95_congested` | `always_purify` | `quality_qualified_rate` | 20 | 0.37083 | 0.35208 | +0.01875 | [-0.00625, +0.04271] | ±0.03 | 0.2101 | `False` |
| `H1` | `fast_crossover95_congested` | `always_purify` | `mean_completed_process_fidelity` | 20 | 0.8721 | 0.87135 | +0.0007517 | [-0.001729, +0.003008] | ±0.005 | 0.3488 | `True` |
| `H1` | `fast_crossover95_congested` | `always_purify` | `mean_completed_latency_s` | 20 | 0.00035814 | 0.00036497 | -6.835e-06 | [-3.341e-05, +2.219e-05] | ±5.0% | 0.4524 | `False` |
| `H1` | `fast_crossover95_congested` | `always_purify` | `attempts` | 20 | 1517 | 1521.2 | -4.1 | [-54.35, +50.6] | ±5.0% | 0.4091 | `True` |
| `H1` | `fast_crossover95_congested` | `always_raw` | `completion_rate` | 20 | 1 | 1 | +0 | [+0, +0] | ±0.03 | 1 | `True` |
| `H1` | `fast_crossover95_congested` | `always_raw` | `quality_qualified_rate` | 20 | 0.20208 | 0.20208 | +0 | [+0, +0] | ±0.03 | 1 | `True` |
| `H1` | `fast_crossover95_congested` | `always_raw` | `mean_completed_process_fidelity` | 20 | 0.86051 | 0.86045 | +6.638e-05 | [-0.0004697, +0.0006118] | ±0.005 | 0.7841 | `True` |
| `H1` | `fast_crossover95_congested` | `always_raw` | `mean_completed_latency_s` | 20 | 0.00012537 | 0.00012669 | -1.316e-06 | [-8.18e-06, +5.366e-06] | ±5.0% | 0.8408 | `False` |
| `H1` | `fast_crossover95_congested` | `always_raw` | `attempts` | 20 | 700 | 707.1 | -7.1 | [-31.65, +18.9] | ±5.0% | 0.6215 | `True` |
| `H1` | `fast_crossover95_congested` | `joint_gate_plus_admission` | `completion_rate` | 20 | 0.48542 | 0.48542 | +0 | [+0, +0] | ±0.03 | 1 | `True` |
| `H1` | `fast_crossover95_congested` | `joint_gate_plus_admission` | `quality_qualified_rate` | 20 | 0.43854 | 0.4375 | +0.001042 | [-0.01354, +0.01458] | ±0.03 | 0.6698 | `True` |
| `H1` | `fast_crossover95_congested` | `joint_gate_plus_admission` | `mean_completed_process_fidelity` | 20 | 0.92247 | 0.9226 | -0.0001283 | [-0.001141, +0.0009313] | ±0.005 | 0.7562 | `True` |
| `H1` | `fast_crossover95_congested` | `joint_gate_plus_admission` | `mean_completed_latency_s` | 20 | 0.00012499 | 0.00012309 | +1.904e-06 | [-8.648e-06, +1.213e-05] | ±5.0% | 0.5958 | `False` |
| `H1` | `fast_crossover95_congested` | `joint_gate_plus_admission` | `attempts` | 20 | 368.8 | 365.35 | +3.45 | [-18.3, +23.95] | ±5.0% | 0.6742 | `False` |
| `H1` | `slow_lowF` | `always_purify` | `completion_rate` | 20 | 0.575 | 0.57917 | -0.004167 | [-0.04687, +0.03958] | ±0.03 | 0.8596 | `False` |
| `H1` | `slow_lowF` | `always_purify` | `quality_qualified_rate` | 20 | 0 | 0 | +0 | [+0, +0] | ±0.03 | 1 | `True` |
| `H1` | `slow_lowF` | `always_purify` | `mean_completed_process_fidelity` | 20 | 0.37642 | 0.37645 | -2.855e-05 | [-0.009535, +0.009855] | ±0.005 | 0.9854 | `False` |
| `H1` | `slow_lowF` | `always_purify` | `mean_completed_latency_s` | 20 | 0.005322 | 0.0053451 | -2.311e-05 | [-0.0002399, +0.0002016] | ±5.0% | 0.7841 | `True` |
| `H1` | `slow_lowF` | `always_purify` | `attempts` | 20 | 1673.8 | 1677.1 | -3.35 | [-45.85, +38.9] | ±5.0% | 0.9273 | `True` |
| `H1` | `slow_lowF` | `always_raw` | `completion_rate` | 20 | 0.99896 | 1 | -0.001042 | [-0.003125, +0] | ±0.03 | 1 | `True` |
| `H1` | `slow_lowF` | `always_raw` | `quality_qualified_rate` | 20 | 0 | 0 | +0 | [+0, +0] | ±0.03 | 1 | `True` |
| `H1` | `slow_lowF` | `always_raw` | `mean_completed_process_fidelity` | 20 | 0.39097 | 0.39264 | -0.001671 | [-0.004453, +0.001158] | ±0.005 | 0.4304 | `True` |
| `H1` | `slow_lowF` | `always_raw` | `mean_completed_latency_s` | 20 | 0.0017006 | 0.0016269 | +7.366e-05 | [-4.71e-05, +0.0001914] | ±5.0% | 0.3683 | `False` |
| `H1` | `slow_lowF` | `always_raw` | `attempts` | 20 | 701 | 685.75 | +15.25 | [-11.6, +40.1] | ±5.0% | 0.2455 | `False` |
| `H1` | `slow_lowF` | `joint_gate_plus_admission` | `completion_rate` | 20 | 0 | 0 | +0 | [+0, +0] | ±0.03 | 1 | `True` |
| `H1` | `slow_lowF` | `joint_gate_plus_admission` | `quality_qualified_rate` | 20 | 0 | 0 | +0 | [+0, +0] | ±0.03 | 1 | `True` |
| `H1` | `slow_lowF` | `joint_gate_plus_admission` | `attempts` | 20 | 0 | 0 | +0 | [+0, +0] | ±5.0% | 1 | `True` |
| `H2` | `m4_2E_zipf_1.5_l0p0dB` | `pure_global_pool` | `completion_rate` | 20 | 0.99896 | 0.99792 | +0.001042 | [+0, +0.003125] | ±0.03 | 1 | `True` |
| `H2` | `m4_2E_zipf_1.5_l0p0dB` | `pure_global_pool` | `quality_qualified_rate` | 20 | 0.43333 | 0.43542 | -0.002083 | [-0.05, +0.04375] | ±0.03 | 0.9217 | `False` |
| `H2` | `m4_2E_zipf_1.5_l0p0dB` | `pure_global_pool` | `mean_completed_process_fidelity` | 20 | 0.88186 | 0.88138 | +0.0004819 | [-0.006471, +0.00681] | ±0.005 | 0.5958 | `False` |
| `H2` | `m4_2E_zipf_1.5_l0p0dB` | `pure_global_pool` | `mean_completed_latency_s` | 20 | 0.0010535 | 0.0010596 | -6.028e-06 | [-8.755e-05, +8.423e-05] | ±5.0% | 0.5958 | `False` |
| `H2` | `m4_2E_zipf_1.5_l0p0dB` | `pure_per_link` | `completion_rate` | 20 | 0.98958 | 0.9875 | +0.002083 | [-0.007292, +0.01146] | ±0.03 | 0.8203 | `True` |
| `H2` | `m4_2E_zipf_1.5_l0p0dB` | `pure_per_link` | `quality_qualified_rate` | 20 | 0.25104 | 0.25729 | -0.00625 | [-0.03854, +0.02604] | ±0.03 | 0.7019 | `False` |
| `H2` | `m4_2E_zipf_1.5_l0p0dB` | `pure_per_link` | `mean_completed_process_fidelity` | 20 | 0.84277 | 0.83873 | +0.004045 | [-0.004663, +0.01262] | ±0.005 | 0.498 | `False` |
| `H2` | `m4_2E_zipf_1.5_l0p0dB` | `pure_per_link` | `mean_completed_latency_s` | 20 | 0.0015797 | 0.001638 | -5.832e-05 | [-0.0001845, +7.017e-05] | ±5.0% | 0.5459 | `False` |
| `H2` | `m4_2E_zipf_1.5_l0p0dB` | `tiered_hybrid` | `completion_rate` | 20 | 1 | 0.99792 | +0.002083 | [+0, +0.004167] | ±0.03 | 0.5 | `True` |
| `H2` | `m4_2E_zipf_1.5_l0p0dB` | `tiered_hybrid` | `quality_qualified_rate` | 20 | 0.44896 | 0.44271 | +0.00625 | [-0.03646, +0.04896] | ±0.03 | 0.7983 | `False` |
| `H2` | `m4_2E_zipf_1.5_l0p0dB` | `tiered_hybrid` | `mean_completed_process_fidelity` | 20 | 0.88567 | 0.88157 | +0.004106 | [-0.00174, +0.009708] | ±0.005 | 0.2024 | `False` |
| `H2` | `m4_2E_zipf_1.5_l0p0dB` | `tiered_hybrid` | `mean_completed_latency_s` | 20 | 0.0010027 | 0.0010574 | -5.471e-05 | [-0.000127, +2.117e-05] | ±5.0% | 0.2162 | `False` |
| `H2` | `m4_2E_zipf_1.5_l0p25dB` | `pure_global_pool` | `completion_rate` | 20 | 0.91563 | 0.91563 | +5.551e-18 | [-0.02187, +0.01979] | ±0.03 | 0.7019 | `True` |
| `H2` | `m4_2E_zipf_1.5_l0p25dB` | `pure_global_pool` | `quality_qualified_rate` | 20 | 0.14688 | 0.14583 | +0.001042 | [-0.025, +0.02708] | ±0.03 | 1 | `True` |
| `H2` | `m4_2E_zipf_1.5_l0p25dB` | `pure_global_pool` | `mean_completed_process_fidelity` | 20 | 0.7991 | 0.79743 | +0.001668 | [-0.006619, +0.01013] | ±0.005 | 0.7841 | `False` |
| `H2` | `m4_2E_zipf_1.5_l0p25dB` | `pure_global_pool` | `mean_completed_latency_s` | 20 | 0.0022056 | 0.0022326 | -2.697e-05 | [-0.0001518, +9.504e-05] | ±5.0% | 0.6477 | `False` |
| `H2` | `m4_2E_zipf_1.5_l0p25dB` | `pure_per_link` | `completion_rate` | 20 | 0.98958 | 0.9875 | +0.002083 | [-0.007292, +0.01146] | ±0.03 | 0.8203 | `True` |
| `H2` | `m4_2E_zipf_1.5_l0p25dB` | `pure_per_link` | `quality_qualified_rate` | 20 | 0.25104 | 0.25729 | -0.00625 | [-0.03854, +0.02604] | ±0.03 | 0.7019 | `False` |
| `H2` | `m4_2E_zipf_1.5_l0p25dB` | `pure_per_link` | `mean_completed_process_fidelity` | 20 | 0.84277 | 0.83873 | +0.004045 | [-0.004663, +0.01262] | ±0.005 | 0.498 | `False` |
| `H2` | `m4_2E_zipf_1.5_l0p25dB` | `pure_per_link` | `mean_completed_latency_s` | 20 | 0.0015797 | 0.001638 | -5.832e-05 | [-0.0001845, +7.017e-05] | ±5.0% | 0.5459 | `False` |
| `H2` | `m4_2E_zipf_1.5_l0p25dB` | `tiered_hybrid` | `completion_rate` | 20 | 0.99792 | 0.99792 | +0 | [-0.002083, +0.002083] | ±0.03 | 1 | `True` |
| `H2` | `m4_2E_zipf_1.5_l0p25dB` | `tiered_hybrid` | `quality_qualified_rate` | 20 | 0.34479 | 0.31875 | +0.02604 | [-0.01771, +0.06771] | ±0.03 | 0.3692 | `False` |
| `H2` | `m4_2E_zipf_1.5_l0p25dB` | `tiered_hybrid` | `mean_completed_process_fidelity` | 20 | 0.86455 | 0.8595 | +0.005041 | [-0.001653, +0.01121] | ±0.005 | 0.114 | `False` |
| `H2` | `m4_2E_zipf_1.5_l0p25dB` | `tiered_hybrid` | `mean_completed_latency_s` | 20 | 0.0012853 | 0.0013464 | -6.11e-05 | [-0.0001476, +3.334e-05] | ±5.0% | 0.114 | `False` |
| `H2` | `m4_2E_zipf_1.5_l0p5dB` | `pure_global_pool` | `completion_rate` | 20 | 0.50938 | 0.52292 | -0.01354 | [-0.04896, +0.02188] | ±0.03 | 0.498 | `False` |
| `H2` | `m4_2E_zipf_1.5_l0p5dB` | `pure_global_pool` | `quality_qualified_rate` | 20 | 0.06875 | 0.080208 | -0.01146 | [-0.03438, +0.01146] | ±0.03 | 0.4683 | `False` |
| `H2` | `m4_2E_zipf_1.5_l0p5dB` | `pure_global_pool` | `mean_completed_process_fidelity` | 20 | 0.75922 | 0.76327 | -0.004049 | [-0.01655, +0.006506] | ±0.005 | 0.7562 | `False` |
| `H2` | `m4_2E_zipf_1.5_l0p5dB` | `pure_global_pool` | `mean_completed_latency_s` | 20 | 0.0028608 | 0.002799 | +6.174e-05 | [-8.642e-05, +0.0002362] | ±5.0% | 0.6742 | `False` |
| `H2` | `m4_2E_zipf_1.5_l0p5dB` | `pure_per_link` | `completion_rate` | 20 | 0.98958 | 0.9875 | +0.002083 | [-0.007292, +0.01146] | ±0.03 | 0.8203 | `True` |
| `H2` | `m4_2E_zipf_1.5_l0p5dB` | `pure_per_link` | `quality_qualified_rate` | 20 | 0.25104 | 0.25729 | -0.00625 | [-0.03854, +0.02604] | ±0.03 | 0.7019 | `False` |
| `H2` | `m4_2E_zipf_1.5_l0p5dB` | `pure_per_link` | `mean_completed_process_fidelity` | 20 | 0.84277 | 0.83873 | +0.004045 | [-0.004663, +0.01262] | ±0.005 | 0.498 | `False` |
| `H2` | `m4_2E_zipf_1.5_l0p5dB` | `pure_per_link` | `mean_completed_latency_s` | 20 | 0.0015797 | 0.001638 | -5.832e-05 | [-0.0001845, +7.017e-05] | ±5.0% | 0.5459 | `False` |
| `H2` | `m4_2E_zipf_1.5_l0p5dB` | `tiered_hybrid` | `completion_rate` | 20 | 0.98646 | 0.98542 | +0.001042 | [-0.00625, +0.008333] | ±0.03 | 0.7646 | `True` |
| `H2` | `m4_2E_zipf_1.5_l0p5dB` | `tiered_hybrid` | `quality_qualified_rate` | 20 | 0.24792 | 0.24688 | +0.001042 | [-0.03229, +0.03437] | ±0.03 | 1 | `False` |
| `H2` | `m4_2E_zipf_1.5_l0p5dB` | `tiered_hybrid` | `mean_completed_process_fidelity` | 20 | 0.83962 | 0.83694 | +0.00268 | [-0.005057, +0.0101] | ±0.005 | 0.4091 | `False` |
| `H2` | `m4_2E_zipf_1.5_l0p5dB` | `tiered_hybrid` | `mean_completed_latency_s` | 20 | 0.0016248 | 0.0016599 | -3.511e-05 | [-0.000141, +7.634e-05] | ±5.0% | 0.4524 | `False` |
| `H4` | `c05_4x4_2mhz_1hop` | `winoc_1ch_all` | `completion_rate` | 20 | 1 | 1 | +0 | [+0, +0] | ±0.03 | 1 | `True` |
| `H4` | `c05_4x4_2mhz_1hop` | `winoc_1ch_all` | `mean_completed_latency_s` | 20 | 1.2971e-05 | 1.2343e-05 | +6.278e-07 | [+1.213e-07, +1.184e-06] | ±5.0% | 0.09731 | `False` |
| `H4` | `c05_4x4_2mhz_1hop` | `winoc_1ch_all` | `mean_classical_msg_latency_s` | 20 | 2.6637e-08 | 2.6181e-08 | +4.563e-10 | [+8.694e-11, +8.065e-10] | ±1.5e-08 | 0.03623 | `True` |
| `H4` | `c05_4x4_2mhz_1hop` | `wired_xy` | `completion_rate` | 20 | 1 | 1 | +0 | [+0, +0] | ±0.03 | 1 | `True` |
| `H4` | `c05_4x4_2mhz_1hop` | `wired_xy` | `mean_completed_latency_s` | 20 | 1.2448e-05 | 1.1815e-05 | +6.336e-07 | [+1.359e-07, +1.14e-06] | ±5.0% | 0.05826 | `False` |
| `H4` | `c05_4x4_2mhz_1hop` | `wired_xy` | `mean_classical_msg_latency_s` | 20 | 6.3198e-09 | 6.328e-09 | -8.256e-12 | [-1.646e-11, -1.094e-13] | ±1.5e-08 | 0.1336 | `True` |
| `H4` | `m8_2mhz_bg50k` | `hybrid_plane_sep_fdma8` | `completion_rate` | 20 | 1 | 1 | +0 | [+0, +0] | ±0.03 | 1 | `True` |
| `H4` | `m8_2mhz_bg50k` | `hybrid_plane_sep_fdma8` | `mean_completed_latency_s` | 20 | 2.1829e-05 | 2.1142e-05 | +6.864e-07 | [-8.14e-08, +1.443e-06] | ±5.0% | 0.1769 | `False` |
| `H4` | `m8_2mhz_bg50k` | `hybrid_plane_sep_fdma8` | `mean_classical_msg_latency_s` | 20 | 3.129e-08 | 3.1591e-08 | -3.016e-10 | [-7.587e-10, +1.277e-10] | ±1.5e-08 | 0.5459 | `True` |
| `H4` | `m8_2mhz_bg50k` | `wired_xy` | `completion_rate` | 20 | 1 | 1 | +0 | [+0, +0] | ±0.03 | 1 | `True` |
| `H4` | `m8_2mhz_bg50k` | `wired_xy` | `mean_completed_latency_s` | 20 | 2.1463e-05 | 2.1169e-05 | +2.94e-07 | [-4.312e-07, +1.021e-06] | ±5.0% | 0.5459 | `True` |
| `H4` | `m8_2mhz_bg50k` | `wired_xy` | `mean_classical_msg_latency_s` | 20 | 8.176e-08 | 8.2688e-08 | -9.277e-10 | [-2.316e-09, +4.054e-10] | ±1.5e-08 | 0.498 | `True` |

## 2. Headline Policy & Sign-Reversal Concordance (`EC-3`)

| Contrast | Study | Cell | Metric | Expected Sign | SimPy $\Delta$ ($p$) | SeQUeNCe $\Delta$ ($p$) | Concordant? |
| :--- | :--- | :--- | :--- | :---: | :---: | :---: | :---: |
| `H1_C10_collapse` | `H1` | `slow_lowF` | `completion_rate` | `negative` | -0.424 (1.91e-06) | -0.4208 (1.91e-06) | `True` |
| `H1_crossover95_joint_vs_raw_qual` | `H1` | `fast_crossover95_congested` | `quality_qualified_rate` | `positive` | +0.2365 (1.91e-06) | +0.2354 (1.91e-06) | `True` |
| `H1_crossover95_joint_vs_purify_qual` | `H1` | `fast_crossover95_congested` | `quality_qualified_rate` | `positive` | +0.06771 (0.000107) | +0.08542 (3.81e-06) | `True` |
| `H1_crossover95_joint_vs_purify_att` | `H1` | `fast_crossover95_congested` | `attempts` | `negative` | -1148 (1.91e-06) | -1156 (1.91e-06) | `True` |
| `H2_zipf_0dB_global_vs_link` | `H2` | `m4_2E_zipf_1.5_l0p0dB` | `completion_rate` | `positive` | +0.009375 (0.125) | +0.01042 (0.0781) | `True` |
| `H2_zipf_0p5dB_tiered_vs_global` | `H2` | `m4_2E_zipf_1.5_l0p5dB` | `completion_rate` | `positive` | +0.4771 (1.91e-06) | +0.4625 (1.91e-06) | `True` |
| `H4_c05_1ch_vs_wired_msg` | `H4` | `c05_4x4_2mhz_1hop` | `mean_classical_msg_latency_s` | `positive` | +2.032e-08 (1.91e-06) | +1.985e-08 (1.91e-06) | `True` |
| `H4_m8_fdma8_vs_wired_msg` | `H4` | `m8_2mhz_bg50k` | `mean_classical_msg_latency_s` | `negative` | -5.047e-08 (1.91e-06) | -5.11e-08 (1.91e-06) | `True` |

## 3. Cross-Validator B: Native Photonic SeQUeNCe 1.3.0 (`EC-4`)

### 3.1 Single-Link `SingleAtomBSM` + `Detector(dark_count)` Audit (`EC-4`)

| $F_{\text{base}}$ | $R_{\text{dark}}$ (Hz) | Trials | $\hat{p}_{\text{gen}}$ [Wilson 95% CI] | R1 Pred. $p_{\text{gen}}$ | Native $\hat{F}_0$ | R1 Pred. $F_0$ | Photons | Detector Clicks |
| :---: | :---: | :-: | :---: | :---: | :---: | :---: | --: | --: |
| `0.99` | `0` | 250 | 0.220 [0.173, 0.275] | 0.180 | 0.99000 | 0.99000 | 740 | 197 |
| `0.99` | `1000` | 250 | 0.168 [0.127, 0.219] | 0.180 | 0.99000 | 0.98993 | 740 | 185 |
| `0.99` | `10000` | 250 | 0.192 [0.148, 0.245] | 0.180 | 0.99000 | 0.98931 | 752 | 298 |
| `0.99` | `100000` | 250 | 0.156 [0.116, 0.206] | 0.181 | 0.99000 | 0.98314 | 718 | 1156 |
| `0.95` | `0` | 250 | 0.180 [0.137, 0.232] | 0.180 | 0.95000 | 0.95000 | 734 | 186 |
| `0.95` | `1000` | 250 | 0.180 [0.137, 0.232] | 0.180 | 0.95000 | 0.94993 | 738 | 193 |
| `0.95` | `10000` | 250 | 0.216 [0.169, 0.271] | 0.180 | 0.95000 | 0.94935 | 762 | 266 |
| `0.95` | `100000` | 250 | 0.224 [0.177, 0.280] | 0.181 | 0.95000 | 0.94352 | 752 | 1188 |
| `0.90` | `0` | 250 | 0.172 [0.130, 0.224] | 0.180 | 0.90000 | 0.90000 | 722 | 174 |
| `0.90` | `1000` | 250 | 0.192 [0.148, 0.245] | 0.180 | 0.90000 | 0.89994 | 744 | 198 |
| `0.90` | `10000` | 250 | 0.172 [0.130, 0.224] | 0.180 | 0.90000 | 0.89939 | 744 | 292 |
| `0.90` | `100000` | 250 | 0.112 [0.079, 0.157] | 0.181 | 0.90000 | 0.89398 | 690 | 1106 |

### 3.2 Native Photonic Multi-Core Mesh (`EC-4`) vs. Event-Network Engine (`EC-3`)

| Mesh Cell | $n$ | EC-4 Comp. | EC-3 Comp. | EC-4 Fid. | EC-3 Fid. | Obs. $\Delta F$ | Pred. Budget $\Delta F$ (SWAP+Deph.) | Residual $\Delta F$ | SWAP CNOTs | Native Photons | Max Choi Tr Err |
| :--- | :-: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | --: | --: | :---: |
| `m2_f99` | 10 | 100.0% | 100.0% | 0.97229 | 0.97657 | -0.00428 | -0.00641 | +0.00214 | 618 | 3150 | `6.66e-16` |
| `m2_f95` | 10 | 100.0% | 100.0% | 0.92244 | 0.92641 | -0.00398 | -0.00641 | +0.00244 | 618 | 3150 | `5.55e-16` |
| `m4_f99` | 6 | 100.0% | 100.0% | 0.94934 | 0.95737 | -0.00803 | -0.01167 | +0.00364 | 594 | 2916 | `4.44e-16` |
| `m4_f95` | 6 | 100.0% | 100.0% | 0.85126 | 0.85801 | -0.00675 | -0.01154 | +0.00479 | 594 | 2926 | `8.88e-16` |

## 4. Preserved Limitations & Negative Findings

- **`NEG-NPJ-05-TOST-H1-fast_crossover95_congested-always_purify-quality_qualified_rate` (`EC-3`):** *TOST margin not cleared on H1/fast_crossover95_congested/always_purify/quality_qualified_rate* — SimPy mean=0.370833 vs SeQUeNCe mean=0.352083 (delta=+0.01875, 90% CI=[-0.00625, +0.04271], margin=+/-0.03).
- **`NEG-NPJ-05-TOST-H1-fast_crossover95_congested-always_purify-mean_completed_latency_s` (`EC-3`):** *TOST margin not cleared on H1/fast_crossover95_congested/always_purify/mean_completed_latency_s* — SimPy mean=0.000358139 vs SeQUeNCe mean=0.000364974 (delta=-6.835e-06, 90% CI=[-3.341e-05, +2.219e-05], margin=+/-1.825e-05).
- **`NEG-NPJ-05-TOST-H1-fast_crossover95_congested-always_raw-mean_completed_latency_s` (`EC-3`):** *TOST margin not cleared on H1/fast_crossover95_congested/always_raw/mean_completed_latency_s* — SimPy mean=0.000125371 vs SeQUeNCe mean=0.000126687 (delta=-1.316e-06, 90% CI=[-8.18e-06, +5.366e-06], margin=+/-6.334e-06).
- **`NEG-NPJ-05-TOST-H1-fast_crossover95_congested-joint_gate_plus_admission-mean_completed_latency_s` (`EC-3`):** *TOST margin not cleared on H1/fast_crossover95_congested/joint_gate_plus_admission/mean_completed_latency_s* — SimPy mean=0.000124994 vs SeQUeNCe mean=0.00012309 (delta=+1.904e-06, 90% CI=[-8.648e-06, +1.213e-05], margin=+/-6.154e-06).
- **`NEG-NPJ-05-TOST-H1-fast_crossover95_congested-joint_gate_plus_admission-attempts` (`EC-3`):** *TOST margin not cleared on H1/fast_crossover95_congested/joint_gate_plus_admission/attempts* — SimPy mean=368.8 vs SeQUeNCe mean=365.35 (delta=+3.45, 90% CI=[-18.3, +23.95], margin=+/-18.27).
- **`NEG-NPJ-05-TOST-H1-slow_lowF-always_purify-completion_rate` (`EC-3`):** *TOST margin not cleared on H1/slow_lowF/always_purify/completion_rate* — SimPy mean=0.575 vs SeQUeNCe mean=0.579167 (delta=-0.004167, 90% CI=[-0.04687, +0.03958], margin=+/-0.03).
- **`NEG-NPJ-05-TOST-H1-slow_lowF-always_purify-mean_completed_process_fidelity` (`EC-3`):** *TOST margin not cleared on H1/slow_lowF/always_purify/mean_completed_process_fidelity* — SimPy mean=0.376419 vs SeQUeNCe mean=0.376448 (delta=-2.855e-05, 90% CI=[-0.009535, +0.009855], margin=+/-0.005).
- **`NEG-NPJ-05-TOST-H1-slow_lowF-always_raw-mean_completed_latency_s` (`EC-3`):** *TOST margin not cleared on H1/slow_lowF/always_raw/mean_completed_latency_s* — SimPy mean=0.00170057 vs SeQUeNCe mean=0.00162692 (delta=+7.366e-05, 90% CI=[-4.71e-05, +0.0001914], margin=+/-8.135e-05).
- **`NEG-NPJ-05-TOST-H1-slow_lowF-always_raw-attempts` (`EC-3`):** *TOST margin not cleared on H1/slow_lowF/always_raw/attempts* — SimPy mean=701 vs SeQUeNCe mean=685.75 (delta=+15.25, 90% CI=[-11.6, +40.1], margin=+/-34.29).
- **`NEG-NPJ-05-TOST-H2-m4_2E_zipf_1.5_l0p0dB-pure_global_pool-quality_qualified_rate` (`EC-3`):** *TOST margin not cleared on H2/m4_2E_zipf_1.5_l0p0dB/pure_global_pool/quality_qualified_rate* — SimPy mean=0.433333 vs SeQUeNCe mean=0.435417 (delta=-0.002083, 90% CI=[-0.05, +0.04375], margin=+/-0.03).
- **`NEG-NPJ-05-TOST-H2-m4_2E_zipf_1.5_l0p0dB-pure_global_pool-mean_completed_process_fidelity` (`EC-3`):** *TOST margin not cleared on H2/m4_2E_zipf_1.5_l0p0dB/pure_global_pool/mean_completed_process_fidelity* — SimPy mean=0.881862 vs SeQUeNCe mean=0.88138 (delta=+0.0004819, 90% CI=[-0.006471, +0.00681], margin=+/-0.005).
- **`NEG-NPJ-05-TOST-H2-m4_2E_zipf_1.5_l0p0dB-pure_global_pool-mean_completed_latency_s` (`EC-3`):** *TOST margin not cleared on H2/m4_2E_zipf_1.5_l0p0dB/pure_global_pool/mean_completed_latency_s* — SimPy mean=0.00105353 vs SeQUeNCe mean=0.00105955 (delta=-6.028e-06, 90% CI=[-8.755e-05, +8.423e-05], margin=+/-5.298e-05).
- **`NEG-NPJ-05-TOST-H2-m4_2E_zipf_1.5_l0p0dB-pure_per_link-quality_qualified_rate` (`EC-3`):** *TOST margin not cleared on H2/m4_2E_zipf_1.5_l0p0dB/pure_per_link/quality_qualified_rate* — SimPy mean=0.251042 vs SeQUeNCe mean=0.257292 (delta=-0.00625, 90% CI=[-0.03854, +0.02604], margin=+/-0.03).
- **`NEG-NPJ-05-TOST-H2-m4_2E_zipf_1.5_l0p0dB-pure_per_link-mean_completed_process_fidelity` (`EC-3`):** *TOST margin not cleared on H2/m4_2E_zipf_1.5_l0p0dB/pure_per_link/mean_completed_process_fidelity* — SimPy mean=0.842771 vs SeQUeNCe mean=0.838726 (delta=+0.004045, 90% CI=[-0.004663, +0.01262], margin=+/-0.005).
- **`NEG-NPJ-05-TOST-H2-m4_2E_zipf_1.5_l0p0dB-pure_per_link-mean_completed_latency_s` (`EC-3`):** *TOST margin not cleared on H2/m4_2E_zipf_1.5_l0p0dB/pure_per_link/mean_completed_latency_s* — SimPy mean=0.0015797 vs SeQUeNCe mean=0.00163802 (delta=-5.832e-05, 90% CI=[-0.0001845, +7.017e-05], margin=+/-8.19e-05).
- **`NEG-NPJ-05-TOST-H2-m4_2E_zipf_1.5_l0p0dB-tiered_hybrid-quality_qualified_rate` (`EC-3`):** *TOST margin not cleared on H2/m4_2E_zipf_1.5_l0p0dB/tiered_hybrid/quality_qualified_rate* — SimPy mean=0.448958 vs SeQUeNCe mean=0.442708 (delta=+0.00625, 90% CI=[-0.03646, +0.04896], margin=+/-0.03).
- **`NEG-NPJ-05-TOST-H2-m4_2E_zipf_1.5_l0p0dB-tiered_hybrid-mean_completed_process_fidelity` (`EC-3`):** *TOST margin not cleared on H2/m4_2E_zipf_1.5_l0p0dB/tiered_hybrid/mean_completed_process_fidelity* — SimPy mean=0.885675 vs SeQUeNCe mean=0.881569 (delta=+0.004106, 90% CI=[-0.00174, +0.009708], margin=+/-0.005).
- **`NEG-NPJ-05-TOST-H2-m4_2E_zipf_1.5_l0p0dB-tiered_hybrid-mean_completed_latency_s` (`EC-3`):** *TOST margin not cleared on H2/m4_2E_zipf_1.5_l0p0dB/tiered_hybrid/mean_completed_latency_s* — SimPy mean=0.00100269 vs SeQUeNCe mean=0.00105739 (delta=-5.471e-05, 90% CI=[-0.000127, +2.117e-05], margin=+/-5.287e-05).
- **`NEG-NPJ-05-TOST-H2-m4_2E_zipf_1.5_l0p25dB-pure_global_pool-mean_completed_process_fidelity` (`EC-3`):** *TOST margin not cleared on H2/m4_2E_zipf_1.5_l0p25dB/pure_global_pool/mean_completed_process_fidelity* — SimPy mean=0.799101 vs SeQUeNCe mean=0.797433 (delta=+0.001668, 90% CI=[-0.006619, +0.01013], margin=+/-0.005).
- **`NEG-NPJ-05-TOST-H2-m4_2E_zipf_1.5_l0p25dB-pure_global_pool-mean_completed_latency_s` (`EC-3`):** *TOST margin not cleared on H2/m4_2E_zipf_1.5_l0p25dB/pure_global_pool/mean_completed_latency_s* — SimPy mean=0.0022056 vs SeQUeNCe mean=0.00223257 (delta=-2.697e-05, 90% CI=[-0.0001518, +9.504e-05], margin=+/-0.0001116).
- **`NEG-NPJ-05-TOST-H2-m4_2E_zipf_1.5_l0p25dB-pure_per_link-quality_qualified_rate` (`EC-3`):** *TOST margin not cleared on H2/m4_2E_zipf_1.5_l0p25dB/pure_per_link/quality_qualified_rate* — SimPy mean=0.251042 vs SeQUeNCe mean=0.257292 (delta=-0.00625, 90% CI=[-0.03854, +0.02604], margin=+/-0.03).
- **`NEG-NPJ-05-TOST-H2-m4_2E_zipf_1.5_l0p25dB-pure_per_link-mean_completed_process_fidelity` (`EC-3`):** *TOST margin not cleared on H2/m4_2E_zipf_1.5_l0p25dB/pure_per_link/mean_completed_process_fidelity* — SimPy mean=0.842771 vs SeQUeNCe mean=0.838726 (delta=+0.004045, 90% CI=[-0.004663, +0.01262], margin=+/-0.005).
- **`NEG-NPJ-05-TOST-H2-m4_2E_zipf_1.5_l0p25dB-pure_per_link-mean_completed_latency_s` (`EC-3`):** *TOST margin not cleared on H2/m4_2E_zipf_1.5_l0p25dB/pure_per_link/mean_completed_latency_s* — SimPy mean=0.0015797 vs SeQUeNCe mean=0.00163802 (delta=-5.832e-05, 90% CI=[-0.0001845, +7.017e-05], margin=+/-8.19e-05).
- **`NEG-NPJ-05-TOST-H2-m4_2E_zipf_1.5_l0p25dB-tiered_hybrid-quality_qualified_rate` (`EC-3`):** *TOST margin not cleared on H2/m4_2E_zipf_1.5_l0p25dB/tiered_hybrid/quality_qualified_rate* — SimPy mean=0.344792 vs SeQUeNCe mean=0.31875 (delta=+0.02604, 90% CI=[-0.01771, +0.06771], margin=+/-0.03).
- **`NEG-NPJ-05-TOST-H2-m4_2E_zipf_1.5_l0p25dB-tiered_hybrid-mean_completed_process_fidelity` (`EC-3`):** *TOST margin not cleared on H2/m4_2E_zipf_1.5_l0p25dB/tiered_hybrid/mean_completed_process_fidelity* — SimPy mean=0.864546 vs SeQUeNCe mean=0.859505 (delta=+0.005041, 90% CI=[-0.001653, +0.01121], margin=+/-0.005).
- **`NEG-NPJ-05-TOST-H2-m4_2E_zipf_1.5_l0p25dB-tiered_hybrid-mean_completed_latency_s` (`EC-3`):** *TOST margin not cleared on H2/m4_2E_zipf_1.5_l0p25dB/tiered_hybrid/mean_completed_latency_s* — SimPy mean=0.00128534 vs SeQUeNCe mean=0.00134644 (delta=-6.11e-05, 90% CI=[-0.0001476, +3.334e-05], margin=+/-6.732e-05).
- **`NEG-NPJ-05-TOST-H2-m4_2E_zipf_1.5_l0p5dB-pure_global_pool-completion_rate` (`EC-3`):** *TOST margin not cleared on H2/m4_2E_zipf_1.5_l0p5dB/pure_global_pool/completion_rate* — SimPy mean=0.509375 vs SeQUeNCe mean=0.522917 (delta=-0.01354, 90% CI=[-0.04896, +0.02188], margin=+/-0.03).
- **`NEG-NPJ-05-TOST-H2-m4_2E_zipf_1.5_l0p5dB-pure_global_pool-quality_qualified_rate` (`EC-3`):** *TOST margin not cleared on H2/m4_2E_zipf_1.5_l0p5dB/pure_global_pool/quality_qualified_rate* — SimPy mean=0.06875 vs SeQUeNCe mean=0.0802083 (delta=-0.01146, 90% CI=[-0.03438, +0.01146], margin=+/-0.03).
- **`NEG-NPJ-05-TOST-H2-m4_2E_zipf_1.5_l0p5dB-pure_global_pool-mean_completed_process_fidelity` (`EC-3`):** *TOST margin not cleared on H2/m4_2E_zipf_1.5_l0p5dB/pure_global_pool/mean_completed_process_fidelity* — SimPy mean=0.759223 vs SeQUeNCe mean=0.763272 (delta=-0.004049, 90% CI=[-0.01655, +0.006506], margin=+/-0.005).
- **`NEG-NPJ-05-TOST-H2-m4_2E_zipf_1.5_l0p5dB-pure_global_pool-mean_completed_latency_s` (`EC-3`):** *TOST margin not cleared on H2/m4_2E_zipf_1.5_l0p5dB/pure_global_pool/mean_completed_latency_s* — SimPy mean=0.00286076 vs SeQUeNCe mean=0.00279902 (delta=+6.174e-05, 90% CI=[-8.642e-05, +0.0002362], margin=+/-0.00014).
- **`NEG-NPJ-05-TOST-H2-m4_2E_zipf_1.5_l0p5dB-pure_per_link-quality_qualified_rate` (`EC-3`):** *TOST margin not cleared on H2/m4_2E_zipf_1.5_l0p5dB/pure_per_link/quality_qualified_rate* — SimPy mean=0.251042 vs SeQUeNCe mean=0.257292 (delta=-0.00625, 90% CI=[-0.03854, +0.02604], margin=+/-0.03).
- **`NEG-NPJ-05-TOST-H2-m4_2E_zipf_1.5_l0p5dB-pure_per_link-mean_completed_process_fidelity` (`EC-3`):** *TOST margin not cleared on H2/m4_2E_zipf_1.5_l0p5dB/pure_per_link/mean_completed_process_fidelity* — SimPy mean=0.842771 vs SeQUeNCe mean=0.838726 (delta=+0.004045, 90% CI=[-0.004663, +0.01262], margin=+/-0.005).
- **`NEG-NPJ-05-TOST-H2-m4_2E_zipf_1.5_l0p5dB-pure_per_link-mean_completed_latency_s` (`EC-3`):** *TOST margin not cleared on H2/m4_2E_zipf_1.5_l0p5dB/pure_per_link/mean_completed_latency_s* — SimPy mean=0.0015797 vs SeQUeNCe mean=0.00163802 (delta=-5.832e-05, 90% CI=[-0.0001845, +7.017e-05], margin=+/-8.19e-05).
- **`NEG-NPJ-05-TOST-H2-m4_2E_zipf_1.5_l0p5dB-tiered_hybrid-quality_qualified_rate` (`EC-3`):** *TOST margin not cleared on H2/m4_2E_zipf_1.5_l0p5dB/tiered_hybrid/quality_qualified_rate* — SimPy mean=0.247917 vs SeQUeNCe mean=0.246875 (delta=+0.001042, 90% CI=[-0.03229, +0.03437], margin=+/-0.03).
- **`NEG-NPJ-05-TOST-H2-m4_2E_zipf_1.5_l0p5dB-tiered_hybrid-mean_completed_process_fidelity` (`EC-3`):** *TOST margin not cleared on H2/m4_2E_zipf_1.5_l0p5dB/tiered_hybrid/mean_completed_process_fidelity* — SimPy mean=0.839621 vs SeQUeNCe mean=0.836941 (delta=+0.00268, 90% CI=[-0.005057, +0.0101], margin=+/-0.005).
- **`NEG-NPJ-05-TOST-H2-m4_2E_zipf_1.5_l0p5dB-tiered_hybrid-mean_completed_latency_s` (`EC-3`):** *TOST margin not cleared on H2/m4_2E_zipf_1.5_l0p5dB/tiered_hybrid/mean_completed_latency_s* — SimPy mean=0.00162477 vs SeQUeNCe mean=0.00165988 (delta=-3.511e-05, 90% CI=[-0.000141, +7.634e-05], margin=+/-8.299e-05).
- **`NEG-NPJ-05-TOST-H4-c05_4x4_2mhz_1hop-winoc_1ch_all-mean_completed_latency_s` (`EC-3`):** *TOST margin not cleared on H4/c05_4x4_2mhz_1hop/winoc_1ch_all/mean_completed_latency_s* — SimPy mean=1.29706e-05 vs SeQUeNCe mean=1.23427e-05 (delta=+6.278e-07, 90% CI=[+1.213e-07, +1.184e-06], margin=+/-6.171e-07).
- **`NEG-NPJ-05-TOST-H4-c05_4x4_2mhz_1hop-wired_xy-mean_completed_latency_s` (`EC-3`):** *TOST margin not cleared on H4/c05_4x4_2mhz_1hop/wired_xy/mean_completed_latency_s* — SimPy mean=1.24484e-05 vs SeQUeNCe mean=1.18148e-05 (delta=+6.336e-07, 90% CI=[+1.359e-07, +1.14e-06], margin=+/-5.907e-07).
- **`NEG-NPJ-05-TOST-H4-m8_2mhz_bg50k-hybrid_plane_sep_fdma8-mean_completed_latency_s` (`EC-3`):** *TOST margin not cleared on H4/m8_2mhz_bg50k/hybrid_plane_sep_fdma8/mean_completed_latency_s* — SimPy mean=2.18288e-05 vs SeQUeNCe mean=2.11424e-05 (delta=+6.864e-07, 90% CI=[-8.14e-08, +1.443e-06], margin=+/-1.057e-06).
- **`NEG-NPJ-05-UPSTREAM-HOM` (`EC-4`):** *Pinned SeQUeNCe 1.3.0 SingleAtomBSM omits partial two-photon HOM distinguishability* — Pinned SeQUeNCe 1.3.0 SingleAtomBSM.get() models photon loss, threshold detection, Poisson detector dark counts via Detector.add_dark_count(), and scalar Werner raw_fidelity, but does not model partial two-photon Hong-Ou-Mandel distinguishability V_HOM < 1 (which Wave 8 R-NPJ-1 supplies analytically and via 4-qubit Qiskit density matrices).
- **`NEG-NPJ-05-EC4-SWAP-OVERHEAD` (`EC-4`):** *Native photonic mesh incurs explicit 3-CNOT per-hop storage-SWAP + native BK cadence overhead vs EC-3* — Across 2x2 and 4x4 meshes, native_mesh.py systematically exhibits lower CNOT process fidelity and longer latency than EC-3 due to 3 explicit noisy storage-SWAP CNOTs per hop (0.003/hop) plus longer native BarretKokA reset/drain attempt cadence, both accounted for quantitatively in the microscopic deviation budget.
