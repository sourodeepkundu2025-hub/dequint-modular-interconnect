# R-NPJ-5b Summary — Independent Pure-SimPy (`EC-3`) & Native Photonic SeQUeNCe (`EC-4`) Cross-Validation

- **Phase:** `smoke` | **Schema:** `3.0` | **Kill Criterion (`KILL-NPJ-05`):** `passed = True`
- **Subprocess Zero-Import Isolation:** `ok = True`, `forbidden_loaded = []`, `simpy_loaded = True`
- **TOST Equivalence (`EC-3`):** `24/64` (`37.5%`) matched cell metrics strictly equivalent at $\alpha=0.05$
- **Headline Policy Concordance (`EC-3`):** `8/8` (`100.0%`) exact directional concordance across H1, H2, and H4
- **Native Photonic Audit (`EC-4`):** `protocol_leaks = 0`, `max_choi_trace_err = 4.44e-16`, `max_choi_hermitian_err = 0.00e+00`, `resource_leaks = 0`, `qpu_jobs_submitted = 0`

## 1. Cross-Validator A: Pure-SimPy (`simpy==4.1.1`) vs. Frozen SeQUeNCe (`EC-3`, TOST Equivalence)

| Study | Cell | Arm | Metric | `n` | SimPy Mean | SeQUeNCe Mean | $\bar{\Delta}$ | 90% CI | Margin | Wilcoxon $p$ | TOST Equiv? |
| :--- | :--- | :--- | :--- | :-: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `H1` | `fast_crossover95_congested` | `always_purify` | `completion_rate` | 2 | 1 | 1 | +0 | [+0, +0] | ±0.03 | 1 | `True` |
| `H1` | `fast_crossover95_congested` | `always_purify` | `quality_qualified_rate` | 2 | 0.44792 | 0.47917 | -0.03125 | [-0.04167, -0.02083] | ±0.03 | 0.5 | `False` |
| `H1` | `fast_crossover95_congested` | `always_purify` | `mean_completed_process_fidelity` | 2 | 0.88228 | 0.87806 | +0.004224 | [+0.003898, +0.00455] | ±0.005 | 0.5 | `True` |
| `H1` | `fast_crossover95_congested` | `always_purify` | `mean_completed_latency_s` | 2 | 0.00027328 | 0.0003258 | -5.252e-05 | [-5.785e-05, -4.72e-05] | ±5.0% | 0.5 | `False` |
| `H1` | `fast_crossover95_congested` | `always_purify` | `attempts` | 2 | 1392.5 | 1462 | -69.5 | [-104, -35] | ±5.0% | 0.5 | `False` |
| `H1` | `fast_crossover95_congested` | `always_raw` | `completion_rate` | 2 | 1 | 1 | +0 | [+0, +0] | ±0.03 | 1 | `True` |
| `H1` | `fast_crossover95_congested` | `always_raw` | `quality_qualified_rate` | 2 | 0.21875 | 0.21875 | +0 | [+0, +0] | ±0.03 | 1 | `True` |
| `H1` | `fast_crossover95_congested` | `always_raw` | `mean_completed_process_fidelity` | 2 | 0.86542 | 0.86543 | -1.767e-05 | [-0.0007454, +0.00071] | ±0.005 | 1 | `True` |
| `H1` | `fast_crossover95_congested` | `always_raw` | `mean_completed_latency_s` | 2 | 0.00011512 | 0.00011469 | +4.283e-07 | [-8.766e-06, +9.623e-06] | ±5.0% | 1 | `False` |
| `H1` | `fast_crossover95_congested` | `always_raw` | `attempts` | 2 | 652 | 640 | +12 | [-33, +57] | ±5.0% | 1 | `False` |
| `H1` | `fast_crossover95_congested` | `joint_gate_plus_admission` | `completion_rate` | 2 | 0.54167 | 0.54167 | +0 | [+0, +0] | ±0.03 | 1 | `True` |
| `H1` | `fast_crossover95_congested` | `joint_gate_plus_admission` | `quality_qualified_rate` | 2 | 0.51042 | 0.5 | +0.01042 | [-0.02083, +0.04167] | ±0.03 | 1 | `False` |
| `H1` | `fast_crossover95_congested` | `joint_gate_plus_admission` | `mean_completed_process_fidelity` | 2 | 0.92309 | 0.92268 | +0.0004048 | [-0.001403, +0.002213] | ±0.005 | 1 | `True` |
| `H1` | `fast_crossover95_congested` | `joint_gate_plus_admission` | `mean_completed_latency_s` | 2 | 0.00011733 | 0.00012271 | -5.372e-06 | [-2.596e-05, +1.521e-05] | ±5.0% | 1 | `False` |
| `H1` | `fast_crossover95_congested` | `joint_gate_plus_admission` | `attempts` | 2 | 397.5 | 395.5 | +2 | [-21, +25] | ±5.0% | 1 | `False` |
| `H1` | `slow_lowF` | `always_purify` | `completion_rate` | 2 | 0.65625 | 0.76042 | -0.1042 | [-0.125, -0.08333] | ±0.03 | 0.5 | `False` |
| `H1` | `slow_lowF` | `always_purify` | `quality_qualified_rate` | 2 | 0 | 0 | +0 | [+0, +0] | ±0.03 | 1 | `True` |
| `H1` | `slow_lowF` | `always_purify` | `mean_completed_process_fidelity` | 2 | 0.39434 | 0.36763 | +0.02671 | [+0.004708, +0.04871] | ±0.005 | 0.5 | `False` |
| `H1` | `slow_lowF` | `always_purify` | `mean_completed_latency_s` | 2 | 0.0048216 | 0.0051238 | -0.0003022 | [-0.0007995, +0.0001951] | ±5.0% | 1 | `False` |
| `H1` | `slow_lowF` | `always_purify` | `attempts` | 2 | 1753 | 1843.5 | -90.5 | [-224, +43] | ±5.0% | 1 | `False` |
| `H1` | `slow_lowF` | `always_raw` | `completion_rate` | 2 | 1 | 1 | +0 | [+0, +0] | ±0.03 | 1 | `True` |
| `H1` | `slow_lowF` | `always_raw` | `quality_qualified_rate` | 2 | 0 | 0 | +0 | [+0, +0] | ±0.03 | 1 | `True` |
| `H1` | `slow_lowF` | `always_raw` | `mean_completed_process_fidelity` | 2 | 0.40773 | 0.40786 | -0.0001298 | [-0.008808, +0.008549] | ±0.005 | 1 | `False` |
| `H1` | `slow_lowF` | `always_raw` | `mean_completed_latency_s` | 2 | 0.001461 | 0.0013982 | +6.283e-05 | [-0.0002875, +0.0004131] | ±5.0% | 1 | `False` |
| `H1` | `slow_lowF` | `always_raw` | `attempts` | 2 | 669 | 626.5 | +42.5 | [-25, +110] | ±5.0% | 1 | `False` |
| `H1` | `slow_lowF` | `joint_gate_plus_admission` | `completion_rate` | 2 | 0 | 0 | +0 | [+0, +0] | ±0.03 | 1 | `True` |
| `H1` | `slow_lowF` | `joint_gate_plus_admission` | `quality_qualified_rate` | 2 | 0 | 0 | +0 | [+0, +0] | ±0.03 | 1 | `True` |
| `H1` | `slow_lowF` | `joint_gate_plus_admission` | `attempts` | 2 | 0 | 0 | +0 | [+0, +0] | ±5.0% | 1 | `True` |
| `H2` | `m4_2E_zipf_1.5_l0p0dB` | `pure_global_pool` | `completion_rate` | 2 | 1 | 1 | +0 | [+0, +0] | ±0.03 | 1 | `True` |
| `H2` | `m4_2E_zipf_1.5_l0p0dB` | `pure_global_pool` | `quality_qualified_rate` | 2 | 0.41667 | 0.39583 | +0.02083 | [-0.0625, +0.1042] | ±0.03 | 1 | `False` |
| `H2` | `m4_2E_zipf_1.5_l0p0dB` | `pure_global_pool` | `mean_completed_process_fidelity` | 2 | 0.87298 | 0.87893 | -0.00595 | [-0.01036, -0.001537] | ±0.005 | 0.5 | `False` |
| `H2` | `m4_2E_zipf_1.5_l0p0dB` | `pure_global_pool` | `mean_completed_latency_s` | 2 | 0.0011672 | 0.0010868 | +8.044e-05 | [+3.1e-05, +0.0001299] | ±5.0% | 0.5 | `False` |
| `H2` | `m4_2E_zipf_1.5_l0p0dB` | `pure_per_link` | `completion_rate` | 2 | 0.95833 | 0.98958 | -0.03125 | [-0.0625, +0] | ±0.03 | 1 | `False` |
| `H2` | `m4_2E_zipf_1.5_l0p0dB` | `pure_per_link` | `quality_qualified_rate` | 2 | 0.19792 | 0.26042 | -0.0625 | [-0.125, +0] | ±0.03 | 1 | `False` |
| `H2` | `m4_2E_zipf_1.5_l0p0dB` | `pure_per_link` | `mean_completed_process_fidelity` | 2 | 0.81404 | 0.83823 | -0.02419 | [-0.03714, -0.01124] | ±0.005 | 0.5 | `False` |
| `H2` | `m4_2E_zipf_1.5_l0p0dB` | `pure_per_link` | `mean_completed_latency_s` | 2 | 0.00201 | 0.0016413 | +0.0003687 | [+0.0001258, +0.0006117] | ±5.0% | 0.5 | `False` |
| `H2` | `m4_2E_zipf_1.5_l0p0dB` | `tiered_hybrid` | `completion_rate` | 2 | 1 | 1 | +0 | [+0, +0] | ±0.03 | 1 | `True` |
| `H2` | `m4_2E_zipf_1.5_l0p0dB` | `tiered_hybrid` | `quality_qualified_rate` | 2 | 0.39583 | 0.35417 | +0.04167 | [-0.08333, +0.1667] | ±0.03 | 1 | `False` |
| `H2` | `m4_2E_zipf_1.5_l0p0dB` | `tiered_hybrid` | `mean_completed_process_fidelity` | 2 | 0.88341 | 0.8778 | +0.005606 | [-0.007897, +0.01911] | ±0.005 | 1 | `False` |
| `H2` | `m4_2E_zipf_1.5_l0p0dB` | `tiered_hybrid` | `mean_completed_latency_s` | 2 | 0.0010264 | 0.0010997 | -7.323e-05 | [-0.0002392, +9.269e-05] | ±5.0% | 1 | `False` |
| `H2` | `m4_2E_zipf_1.5_l0p5dB` | `pure_global_pool` | `completion_rate` | 2 | 0.52083 | 0.4375 | +0.08333 | [+0.02083, +0.1458] | ±0.03 | 0.5 | `False` |
| `H2` | `m4_2E_zipf_1.5_l0p5dB` | `pure_global_pool` | `quality_qualified_rate` | 2 | 0.10417 | 0.041667 | +0.0625 | [+0.04167, +0.08333] | ±0.03 | 0.5 | `False` |
| `H2` | `m4_2E_zipf_1.5_l0p5dB` | `pure_global_pool` | `mean_completed_process_fidelity` | 2 | 0.75973 | 0.73596 | +0.02377 | [+0.007262, +0.04028] | ±0.005 | 0.5 | `False` |
| `H2` | `m4_2E_zipf_1.5_l0p5dB` | `pure_global_pool` | `mean_completed_latency_s` | 2 | 0.0028868 | 0.0032217 | -0.0003348 | [-0.0005718, -9.786e-05] | ±5.0% | 0.5 | `False` |
| `H2` | `m4_2E_zipf_1.5_l0p5dB` | `pure_per_link` | `completion_rate` | 2 | 0.95833 | 0.98958 | -0.03125 | [-0.0625, +0] | ±0.03 | 1 | `False` |
| `H2` | `m4_2E_zipf_1.5_l0p5dB` | `pure_per_link` | `quality_qualified_rate` | 2 | 0.19792 | 0.26042 | -0.0625 | [-0.125, +0] | ±0.03 | 1 | `False` |
| `H2` | `m4_2E_zipf_1.5_l0p5dB` | `pure_per_link` | `mean_completed_process_fidelity` | 2 | 0.81404 | 0.83823 | -0.02419 | [-0.03714, -0.01124] | ±0.005 | 0.5 | `False` |
| `H2` | `m4_2E_zipf_1.5_l0p5dB` | `pure_per_link` | `mean_completed_latency_s` | 2 | 0.00201 | 0.0016413 | +0.0003687 | [+0.0001258, +0.0006117] | ±5.0% | 0.5 | `False` |
| `H2` | `m4_2E_zipf_1.5_l0p5dB` | `tiered_hybrid` | `completion_rate` | 2 | 0.98958 | 0.96875 | +0.02083 | [+0.02083, +0.02083] | ±0.03 | 0.5 | `True` |
| `H2` | `m4_2E_zipf_1.5_l0p5dB` | `tiered_hybrid` | `quality_qualified_rate` | 2 | 0.29167 | 0.25 | +0.04167 | [-0.02083, +0.1042] | ±0.03 | 1 | `False` |
| `H2` | `m4_2E_zipf_1.5_l0p5dB` | `tiered_hybrid` | `mean_completed_process_fidelity` | 2 | 0.84474 | 0.83592 | +0.008824 | [+0.008526, +0.009121] | ±0.005 | 0.5 | `False` |
| `H2` | `m4_2E_zipf_1.5_l0p5dB` | `tiered_hybrid` | `mean_completed_latency_s` | 2 | 0.0015518 | 0.0016665 | -0.0001147 | [-0.0001151, -0.0001143] | ±5.0% | 0.5 | `False` |
| `H4` | `c05_4x4_2mhz_1hop` | `winoc_1ch_all` | `completion_rate` | 2 | 1 | 1 | +0 | [+0, +0] | ±0.03 | 1 | `True` |
| `H4` | `c05_4x4_2mhz_1hop` | `winoc_1ch_all` | `mean_completed_latency_s` | 2 | 1.3005e-05 | 1.2025e-05 | +9.802e-07 | [+3.012e-07, +1.659e-06] | ±5.0% | 0.5 | `False` |
| `H4` | `c05_4x4_2mhz_1hop` | `winoc_1ch_all` | `mean_classical_msg_latency_s` | 2 | 2.6503e-08 | 2.6598e-08 | -9.472e-11 | [-6.471e-10, +4.576e-10] | ±1.5e-08 | 1 | `True` |
| `H4` | `c05_4x4_2mhz_1hop` | `wired_xy` | `completion_rate` | 2 | 1 | 1 | +0 | [+0, +0] | ±0.03 | 1 | `True` |
| `H4` | `c05_4x4_2mhz_1hop` | `wired_xy` | `mean_completed_latency_s` | 2 | 1.3376e-05 | 1.152e-05 | +1.857e-06 | [+9.104e-07, +2.803e-06] | ±5.0% | 0.5 | `False` |
| `H4` | `c05_4x4_2mhz_1hop` | `wired_xy` | `mean_classical_msg_latency_s` | 2 | 6.3006e-09 | 6.3216e-09 | -2.105e-11 | [-3.333e-11, -8.773e-12] | ±1.5e-08 | 0.5 | `True` |
| `H4` | `m8_2mhz_bg50k` | `hybrid_plane_sep_fdma8` | `completion_rate` | 2 | 1 | 1 | +0 | [+0, +0] | ±0.03 | 1 | `True` |
| `H4` | `m8_2mhz_bg50k` | `hybrid_plane_sep_fdma8` | `mean_completed_latency_s` | 2 | 2.121e-05 | 2.0809e-05 | +4.009e-07 | [-5.626e-07, +1.364e-06] | ±5.0% | 1 | `False` |
| `H4` | `m8_2mhz_bg50k` | `hybrid_plane_sep_fdma8` | `mean_classical_msg_latency_s` | 2 | 3.0711e-08 | 3.073e-08 | -1.975e-11 | [-5.278e-10, +4.883e-10] | ±1.5e-08 | 1 | `True` |
| `H4` | `m8_2mhz_bg50k` | `wired_xy` | `completion_rate` | 2 | 1 | 1 | +0 | [+0, +0] | ±0.03 | 1 | `True` |
| `H4` | `m8_2mhz_bg50k` | `wired_xy` | `mean_completed_latency_s` | 2 | 2.0622e-05 | 2.0832e-05 | -2.099e-07 | [-1.289e-06, +8.689e-07] | ±5.0% | 1 | `False` |
| `H4` | `m8_2mhz_bg50k` | `wired_xy` | `mean_classical_msg_latency_s` | 2 | 8.1647e-08 | 8.0191e-08 | +1.456e-09 | [-1.645e-09, +4.558e-09] | ±1.5e-08 | 1 | `True` |

## 2. Headline Policy & Sign-Reversal Concordance (`EC-3`)

| Contrast | Study | Cell | Metric | Expected Sign | SimPy $\Delta$ ($p$) | SeQUeNCe $\Delta$ ($p$) | Concordant? |
| :--- | :--- | :--- | :--- | :---: | :---: | :---: | :---: |
| `H1_C10_collapse` | `H1` | `slow_lowF` | `completion_rate` | `negative` | -0.3438 (0.5) | -0.2396 (0.5) | `True` |
| `H1_crossover95_joint_vs_raw_qual` | `H1` | `fast_crossover95_congested` | `quality_qualified_rate` | `positive` | +0.2917 (0.5) | +0.2813 (0.5) | `True` |
| `H1_crossover95_joint_vs_purify_qual` | `H1` | `fast_crossover95_congested` | `quality_qualified_rate` | `positive` | +0.0625 (0.5) | +0.02083 (1) | `True` |
| `H1_crossover95_joint_vs_purify_att` | `H1` | `fast_crossover95_congested` | `attempts` | `negative` | -995 (0.5) | -1066 (0.5) | `True` |
| `H2_zipf_0dB_global_vs_link` | `H2` | `m4_2E_zipf_1.5_l0p0dB` | `completion_rate` | `positive` | +0.04167 (1) | +0.01042 (1) | `True` |
| `H2_zipf_0p5dB_tiered_vs_global` | `H2` | `m4_2E_zipf_1.5_l0p5dB` | `completion_rate` | `positive` | +0.4688 (0.5) | +0.5312 (0.5) | `True` |
| `H4_c05_1ch_vs_wired_msg` | `H4` | `c05_4x4_2mhz_1hop` | `mean_classical_msg_latency_s` | `positive` | +2.02e-08 (0.5) | +2.028e-08 (0.5) | `True` |
| `H4_m8_fdma8_vs_wired_msg` | `H4` | `m8_2mhz_bg50k` | `mean_classical_msg_latency_s` | `negative` | -5.094e-08 (0.5) | -4.946e-08 (0.5) | `True` |

## 3. Cross-Validator B: Native Photonic SeQUeNCe 1.3.0 (`EC-4`)

### 3.1 Single-Link `SingleAtomBSM` + `Detector(dark_count)` Audit (`EC-4`)

| $F_{\text{base}}$ | $R_{\text{dark}}$ (Hz) | Trials | $\hat{p}_{\text{gen}}$ [Wilson 95% CI] | R1 Pred. $p_{\text{gen}}$ | Native $\hat{F}_0$ | R1 Pred. $F_0$ | Photons | Detector Clicks |
| :---: | :---: | :-: | :---: | :---: | :---: | :---: | --: | --: |
| `0.95` | `0` | 50 | 0.240 [0.143, 0.374] | 0.180 | 0.95000 | 0.95000 | 148 | 38 |
| `0.95` | `100000` | 50 | 0.260 [0.159, 0.396] | 0.181 | 0.95000 | 0.94352 | 152 | 216 |

### 3.2 Native Photonic Multi-Core Mesh (`EC-4`) vs. Event-Network Engine (`EC-3`)

| Mesh Cell | $n$ | EC-4 Comp. | EC-3 Comp. | EC-4 Fid. | EC-3 Fid. | Obs. $\Delta F$ | Pred. Budget $\Delta F$ (SWAP+Deph.) | Residual $\Delta F$ | SWAP CNOTs | Native Photons | Max Choi Tr Err |
| :--- | :-: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | --: | --: | :---: |
| `m2_f99` | 2 | 100.0% | 100.0% | 0.96993 | 0.97833 | -0.00840 | -0.01004 | +0.00163 | 57 | 370 | `4.44e-16` |

## 4. Preserved Limitations & Negative Findings

- **`NEG-NPJ-05-TOST-H1-fast_crossover95_congested-always_purify-quality_qualified_rate` (`EC-3`):** *TOST margin not cleared on H1/fast_crossover95_congested/always_purify/quality_qualified_rate* — SimPy mean=0.447917 vs SeQUeNCe mean=0.479167 (delta=-0.03125, 90% CI=[-0.04167, -0.02083], margin=+/-0.03).
- **`NEG-NPJ-05-TOST-H1-fast_crossover95_congested-always_purify-mean_completed_latency_s` (`EC-3`):** *TOST margin not cleared on H1/fast_crossover95_congested/always_purify/mean_completed_latency_s* — SimPy mean=0.000273278 vs SeQUeNCe mean=0.0003258 (delta=-5.252e-05, 90% CI=[-5.785e-05, -4.72e-05], margin=+/-1.629e-05).
- **`NEG-NPJ-05-TOST-H1-fast_crossover95_congested-always_purify-attempts` (`EC-3`):** *TOST margin not cleared on H1/fast_crossover95_congested/always_purify/attempts* — SimPy mean=1392.5 vs SeQUeNCe mean=1462 (delta=-69.5, 90% CI=[-104, -35], margin=+/-73.1).
- **`NEG-NPJ-05-TOST-H1-fast_crossover95_congested-always_raw-mean_completed_latency_s` (`EC-3`):** *TOST margin not cleared on H1/fast_crossover95_congested/always_raw/mean_completed_latency_s* — SimPy mean=0.000115117 vs SeQUeNCe mean=0.000114689 (delta=+4.283e-07, 90% CI=[-8.766e-06, +9.623e-06], margin=+/-5.734e-06).
- **`NEG-NPJ-05-TOST-H1-fast_crossover95_congested-always_raw-attempts` (`EC-3`):** *TOST margin not cleared on H1/fast_crossover95_congested/always_raw/attempts* — SimPy mean=652 vs SeQUeNCe mean=640 (delta=+12, 90% CI=[-33, +57], margin=+/-32).
- **`NEG-NPJ-05-TOST-H1-fast_crossover95_congested-joint_gate_plus_admission-quality_qualified_rate` (`EC-3`):** *TOST margin not cleared on H1/fast_crossover95_congested/joint_gate_plus_admission/quality_qualified_rate* — SimPy mean=0.510417 vs SeQUeNCe mean=0.5 (delta=+0.01042, 90% CI=[-0.02083, +0.04167], margin=+/-0.03).
- **`NEG-NPJ-05-TOST-H1-fast_crossover95_congested-joint_gate_plus_admission-mean_completed_latency_s` (`EC-3`):** *TOST margin not cleared on H1/fast_crossover95_congested/joint_gate_plus_admission/mean_completed_latency_s* — SimPy mean=0.000117335 vs SeQUeNCe mean=0.000122707 (delta=-5.372e-06, 90% CI=[-2.596e-05, +1.521e-05], margin=+/-6.135e-06).
- **`NEG-NPJ-05-TOST-H1-fast_crossover95_congested-joint_gate_plus_admission-attempts` (`EC-3`):** *TOST margin not cleared on H1/fast_crossover95_congested/joint_gate_plus_admission/attempts* — SimPy mean=397.5 vs SeQUeNCe mean=395.5 (delta=+2, 90% CI=[-21, +25], margin=+/-19.78).
- **`NEG-NPJ-05-TOST-H1-slow_lowF-always_purify-completion_rate` (`EC-3`):** *TOST margin not cleared on H1/slow_lowF/always_purify/completion_rate* — SimPy mean=0.65625 vs SeQUeNCe mean=0.760417 (delta=-0.1042, 90% CI=[-0.125, -0.08333], margin=+/-0.03).
- **`NEG-NPJ-05-TOST-H1-slow_lowF-always_purify-mean_completed_process_fidelity` (`EC-3`):** *TOST margin not cleared on H1/slow_lowF/always_purify/mean_completed_process_fidelity* — SimPy mean=0.394337 vs SeQUeNCe mean=0.367627 (delta=+0.02671, 90% CI=[+0.004708, +0.04871], margin=+/-0.005).
- **`NEG-NPJ-05-TOST-H1-slow_lowF-always_purify-mean_completed_latency_s` (`EC-3`):** *TOST margin not cleared on H1/slow_lowF/always_purify/mean_completed_latency_s* — SimPy mean=0.00482159 vs SeQUeNCe mean=0.00512382 (delta=-0.0003022, 90% CI=[-0.0007995, +0.0001951], margin=+/-0.0002562).
- **`NEG-NPJ-05-TOST-H1-slow_lowF-always_purify-attempts` (`EC-3`):** *TOST margin not cleared on H1/slow_lowF/always_purify/attempts* — SimPy mean=1753 vs SeQUeNCe mean=1843.5 (delta=-90.5, 90% CI=[-224, +43], margin=+/-92.18).
- **`NEG-NPJ-05-TOST-H1-slow_lowF-always_raw-mean_completed_process_fidelity` (`EC-3`):** *TOST margin not cleared on H1/slow_lowF/always_raw/mean_completed_process_fidelity* — SimPy mean=0.407731 vs SeQUeNCe mean=0.407861 (delta=-0.0001298, 90% CI=[-0.008808, +0.008549], margin=+/-0.005).
- **`NEG-NPJ-05-TOST-H1-slow_lowF-always_raw-mean_completed_latency_s` (`EC-3`):** *TOST margin not cleared on H1/slow_lowF/always_raw/mean_completed_latency_s* — SimPy mean=0.00146102 vs SeQUeNCe mean=0.00139819 (delta=+6.283e-05, 90% CI=[-0.0002875, +0.0004131], margin=+/-6.991e-05).
- **`NEG-NPJ-05-TOST-H1-slow_lowF-always_raw-attempts` (`EC-3`):** *TOST margin not cleared on H1/slow_lowF/always_raw/attempts* — SimPy mean=669 vs SeQUeNCe mean=626.5 (delta=+42.5, 90% CI=[-25, +110], margin=+/-31.33).
- **`NEG-NPJ-05-TOST-H2-m4_2E_zipf_1.5_l0p0dB-pure_global_pool-quality_qualified_rate` (`EC-3`):** *TOST margin not cleared on H2/m4_2E_zipf_1.5_l0p0dB/pure_global_pool/quality_qualified_rate* — SimPy mean=0.416667 vs SeQUeNCe mean=0.395833 (delta=+0.02083, 90% CI=[-0.0625, +0.1042], margin=+/-0.03).
- **`NEG-NPJ-05-TOST-H2-m4_2E_zipf_1.5_l0p0dB-pure_global_pool-mean_completed_process_fidelity` (`EC-3`):** *TOST margin not cleared on H2/m4_2E_zipf_1.5_l0p0dB/pure_global_pool/mean_completed_process_fidelity* — SimPy mean=0.87298 vs SeQUeNCe mean=0.878931 (delta=-0.00595, 90% CI=[-0.01036, -0.001537], margin=+/-0.005).
- **`NEG-NPJ-05-TOST-H2-m4_2E_zipf_1.5_l0p0dB-pure_global_pool-mean_completed_latency_s` (`EC-3`):** *TOST margin not cleared on H2/m4_2E_zipf_1.5_l0p0dB/pure_global_pool/mean_completed_latency_s* — SimPy mean=0.00116721 vs SeQUeNCe mean=0.00108677 (delta=+8.044e-05, 90% CI=[+3.1e-05, +0.0001299], margin=+/-5.434e-05).
- **`NEG-NPJ-05-TOST-H2-m4_2E_zipf_1.5_l0p0dB-pure_per_link-completion_rate` (`EC-3`):** *TOST margin not cleared on H2/m4_2E_zipf_1.5_l0p0dB/pure_per_link/completion_rate* — SimPy mean=0.958333 vs SeQUeNCe mean=0.989583 (delta=-0.03125, 90% CI=[-0.0625, +0], margin=+/-0.03).
- **`NEG-NPJ-05-TOST-H2-m4_2E_zipf_1.5_l0p0dB-pure_per_link-quality_qualified_rate` (`EC-3`):** *TOST margin not cleared on H2/m4_2E_zipf_1.5_l0p0dB/pure_per_link/quality_qualified_rate* — SimPy mean=0.197917 vs SeQUeNCe mean=0.260417 (delta=-0.0625, 90% CI=[-0.125, +0], margin=+/-0.03).
- **`NEG-NPJ-05-TOST-H2-m4_2E_zipf_1.5_l0p0dB-pure_per_link-mean_completed_process_fidelity` (`EC-3`):** *TOST margin not cleared on H2/m4_2E_zipf_1.5_l0p0dB/pure_per_link/mean_completed_process_fidelity* — SimPy mean=0.814041 vs SeQUeNCe mean=0.838231 (delta=-0.02419, 90% CI=[-0.03714, -0.01124], margin=+/-0.005).
- **`NEG-NPJ-05-TOST-H2-m4_2E_zipf_1.5_l0p0dB-pure_per_link-mean_completed_latency_s` (`EC-3`):** *TOST margin not cleared on H2/m4_2E_zipf_1.5_l0p0dB/pure_per_link/mean_completed_latency_s* — SimPy mean=0.00201002 vs SeQUeNCe mean=0.00164129 (delta=+0.0003687, 90% CI=[+0.0001258, +0.0006117], margin=+/-8.206e-05).
- **`NEG-NPJ-05-TOST-H2-m4_2E_zipf_1.5_l0p0dB-tiered_hybrid-quality_qualified_rate` (`EC-3`):** *TOST margin not cleared on H2/m4_2E_zipf_1.5_l0p0dB/tiered_hybrid/quality_qualified_rate* — SimPy mean=0.395833 vs SeQUeNCe mean=0.354167 (delta=+0.04167, 90% CI=[-0.08333, +0.1667], margin=+/-0.03).
- **`NEG-NPJ-05-TOST-H2-m4_2E_zipf_1.5_l0p0dB-tiered_hybrid-mean_completed_process_fidelity` (`EC-3`):** *TOST margin not cleared on H2/m4_2E_zipf_1.5_l0p0dB/tiered_hybrid/mean_completed_process_fidelity* — SimPy mean=0.883408 vs SeQUeNCe mean=0.877802 (delta=+0.005606, 90% CI=[-0.007897, +0.01911], margin=+/-0.005).
- **`NEG-NPJ-05-TOST-H2-m4_2E_zipf_1.5_l0p0dB-tiered_hybrid-mean_completed_latency_s` (`EC-3`):** *TOST margin not cleared on H2/m4_2E_zipf_1.5_l0p0dB/tiered_hybrid/mean_completed_latency_s* — SimPy mean=0.00102643 vs SeQUeNCe mean=0.00109966 (delta=-7.323e-05, 90% CI=[-0.0002392, +9.269e-05], margin=+/-5.498e-05).
- **`NEG-NPJ-05-TOST-H2-m4_2E_zipf_1.5_l0p5dB-pure_global_pool-completion_rate` (`EC-3`):** *TOST margin not cleared on H2/m4_2E_zipf_1.5_l0p5dB/pure_global_pool/completion_rate* — SimPy mean=0.520833 vs SeQUeNCe mean=0.4375 (delta=+0.08333, 90% CI=[+0.02083, +0.1458], margin=+/-0.03).
- **`NEG-NPJ-05-TOST-H2-m4_2E_zipf_1.5_l0p5dB-pure_global_pool-quality_qualified_rate` (`EC-3`):** *TOST margin not cleared on H2/m4_2E_zipf_1.5_l0p5dB/pure_global_pool/quality_qualified_rate* — SimPy mean=0.104167 vs SeQUeNCe mean=0.0416667 (delta=+0.0625, 90% CI=[+0.04167, +0.08333], margin=+/-0.03).
- **`NEG-NPJ-05-TOST-H2-m4_2E_zipf_1.5_l0p5dB-pure_global_pool-mean_completed_process_fidelity` (`EC-3`):** *TOST margin not cleared on H2/m4_2E_zipf_1.5_l0p5dB/pure_global_pool/mean_completed_process_fidelity* — SimPy mean=0.759728 vs SeQUeNCe mean=0.735957 (delta=+0.02377, 90% CI=[+0.007262, +0.04028], margin=+/-0.005).
- **`NEG-NPJ-05-TOST-H2-m4_2E_zipf_1.5_l0p5dB-pure_global_pool-mean_completed_latency_s` (`EC-3`):** *TOST margin not cleared on H2/m4_2E_zipf_1.5_l0p5dB/pure_global_pool/mean_completed_latency_s* — SimPy mean=0.00288682 vs SeQUeNCe mean=0.00322165 (delta=-0.0003348, 90% CI=[-0.0005718, -9.786e-05], margin=+/-0.0001611).
- **`NEG-NPJ-05-TOST-H2-m4_2E_zipf_1.5_l0p5dB-pure_per_link-completion_rate` (`EC-3`):** *TOST margin not cleared on H2/m4_2E_zipf_1.5_l0p5dB/pure_per_link/completion_rate* — SimPy mean=0.958333 vs SeQUeNCe mean=0.989583 (delta=-0.03125, 90% CI=[-0.0625, +0], margin=+/-0.03).
- **`NEG-NPJ-05-TOST-H2-m4_2E_zipf_1.5_l0p5dB-pure_per_link-quality_qualified_rate` (`EC-3`):** *TOST margin not cleared on H2/m4_2E_zipf_1.5_l0p5dB/pure_per_link/quality_qualified_rate* — SimPy mean=0.197917 vs SeQUeNCe mean=0.260417 (delta=-0.0625, 90% CI=[-0.125, +0], margin=+/-0.03).
- **`NEG-NPJ-05-TOST-H2-m4_2E_zipf_1.5_l0p5dB-pure_per_link-mean_completed_process_fidelity` (`EC-3`):** *TOST margin not cleared on H2/m4_2E_zipf_1.5_l0p5dB/pure_per_link/mean_completed_process_fidelity* — SimPy mean=0.814041 vs SeQUeNCe mean=0.838231 (delta=-0.02419, 90% CI=[-0.03714, -0.01124], margin=+/-0.005).
- **`NEG-NPJ-05-TOST-H2-m4_2E_zipf_1.5_l0p5dB-pure_per_link-mean_completed_latency_s` (`EC-3`):** *TOST margin not cleared on H2/m4_2E_zipf_1.5_l0p5dB/pure_per_link/mean_completed_latency_s* — SimPy mean=0.00201002 vs SeQUeNCe mean=0.00164129 (delta=+0.0003687, 90% CI=[+0.0001258, +0.0006117], margin=+/-8.206e-05).
- **`NEG-NPJ-05-TOST-H2-m4_2E_zipf_1.5_l0p5dB-tiered_hybrid-quality_qualified_rate` (`EC-3`):** *TOST margin not cleared on H2/m4_2E_zipf_1.5_l0p5dB/tiered_hybrid/quality_qualified_rate* — SimPy mean=0.291667 vs SeQUeNCe mean=0.25 (delta=+0.04167, 90% CI=[-0.02083, +0.1042], margin=+/-0.03).
- **`NEG-NPJ-05-TOST-H2-m4_2E_zipf_1.5_l0p5dB-tiered_hybrid-mean_completed_process_fidelity` (`EC-3`):** *TOST margin not cleared on H2/m4_2E_zipf_1.5_l0p5dB/tiered_hybrid/mean_completed_process_fidelity* — SimPy mean=0.844742 vs SeQUeNCe mean=0.835918 (delta=+0.008824, 90% CI=[+0.008526, +0.009121], margin=+/-0.005).
- **`NEG-NPJ-05-TOST-H2-m4_2E_zipf_1.5_l0p5dB-tiered_hybrid-mean_completed_latency_s` (`EC-3`):** *TOST margin not cleared on H2/m4_2E_zipf_1.5_l0p5dB/tiered_hybrid/mean_completed_latency_s* — SimPy mean=0.00155185 vs SeQUeNCe mean=0.00166653 (delta=-0.0001147, 90% CI=[-0.0001151, -0.0001143], margin=+/-8.333e-05).
- **`NEG-NPJ-05-TOST-H4-c05_4x4_2mhz_1hop-winoc_1ch_all-mean_completed_latency_s` (`EC-3`):** *TOST margin not cleared on H4/c05_4x4_2mhz_1hop/winoc_1ch_all/mean_completed_latency_s* — SimPy mean=1.3005e-05 vs SeQUeNCe mean=1.20248e-05 (delta=+9.802e-07, 90% CI=[+3.012e-07, +1.659e-06], margin=+/-6.012e-07).
- **`NEG-NPJ-05-TOST-H4-c05_4x4_2mhz_1hop-wired_xy-mean_completed_latency_s` (`EC-3`):** *TOST margin not cleared on H4/c05_4x4_2mhz_1hop/wired_xy/mean_completed_latency_s* — SimPy mean=1.33764e-05 vs SeQUeNCe mean=1.15198e-05 (delta=+1.857e-06, 90% CI=[+9.104e-07, +2.803e-06], margin=+/-5.76e-07).
- **`NEG-NPJ-05-TOST-H4-m8_2mhz_bg50k-hybrid_plane_sep_fdma8-mean_completed_latency_s` (`EC-3`):** *TOST margin not cleared on H4/m8_2mhz_bg50k/hybrid_plane_sep_fdma8/mean_completed_latency_s* — SimPy mean=2.12104e-05 vs SeQUeNCe mean=2.08095e-05 (delta=+4.009e-07, 90% CI=[-5.626e-07, +1.364e-06], margin=+/-1.04e-06).
- **`NEG-NPJ-05-TOST-H4-m8_2mhz_bg50k-wired_xy-mean_completed_latency_s` (`EC-3`):** *TOST margin not cleared on H4/m8_2mhz_bg50k/wired_xy/mean_completed_latency_s* — SimPy mean=2.06221e-05 vs SeQUeNCe mean=2.0832e-05 (delta=-2.099e-07, 90% CI=[-1.289e-06, +8.689e-07], margin=+/-1.042e-06).
- **`NEG-NPJ-05-UPSTREAM-HOM` (`EC-4`):** *Pinned SeQUeNCe 1.3.0 SingleAtomBSM omits partial two-photon HOM distinguishability* — Pinned SeQUeNCe 1.3.0 SingleAtomBSM.get() models photon loss, threshold detection, Poisson detector dark counts via Detector.add_dark_count(), and scalar Werner raw_fidelity, but does not model partial two-photon Hong-Ou-Mandel distinguishability V_HOM < 1 (which Wave 8 R-NPJ-1 supplies analytically and via 4-qubit Qiskit density matrices).
- **`NEG-NPJ-05-EC4-SWAP-OVERHEAD` (`EC-4`):** *Native photonic mesh incurs explicit 3-CNOT per-hop storage-SWAP + native BK cadence overhead vs EC-3* — Across 2x2 and 4x4 meshes, native_mesh.py systematically exhibits lower CNOT process fidelity and longer latency than EC-3 due to 3 explicit noisy storage-SWAP CNOTs per hop (0.003/hop) plus longer native BarretKokA reset/drain attempt cadence, both accounted for quantitatively in the microscopic deviation budget.
