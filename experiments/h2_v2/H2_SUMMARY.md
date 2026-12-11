# H2 Confirmatory Study Summary (EXP-DEQ-02)

- **Evidence Classes:** `EC-1` (exact $E = 2s(s-1)$, constant-radix $2\times2$-tile switch stages, dual-arm optical loss) + `EC-3` (equal-capacity SeQUeNCe 1.3.0 Timeline simulation, non-pooled).
- **Locked Dev Parameter (tuned strictly on DEV_SEEDS 1001..1010):** `spillover_queue_threshold = 0`.
- **Kill Criterion (`KILL-DEQ-02`) Preregistered Status:** `passed = False` | `c11_0dB_reproduced = True` | `tiered_beats_global_8x8_0p5dB = True` | `regional_dominates_tiered_everywhere = False`.

> **Honest Interpretation:** At 0.0 dB/0 ns (S=E=24), pure_global_pool reproduces C11 by beating pure_per_link; at >=0.5 dB/stage, dual-arm switch loss causes pure_global_pool and pure_regional_pool to collapse on both 4x4 and 8x8, where tiered_hybrid significantly beats both pooled baselines. Against equal-budget pure_per_link (S=2E), the 2x dual-arm loss penalty at 0.5 dB/stage (3.0 dB total over 3 stages) makes pure_per_link competitive or superior unless switch stage loss falls to <=0.25 dB/stage (low-loss TFLN) or traffic is heavily skewed.

## Per-Cell Summary Means (EC-3, Confirmation Seeds)

| Tier | Cell | Architecture | n | S_tot | k_max | Completed | Qualified | Mean Lat (ms) | T0 Hops | T1 Hops |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| c11_parity | `m4_1E_c11_uniform_l0p0dB` | `pure_per_link` | 20 | 24 | 0 | 56.0% | 16.1% | 1.138 | 118.8 | 0.0 |
| c11_parity | `m4_1E_c11_uniform_l0p0dB` | `pure_global_pool` | 20 | 24 | 5 | 79.4% | 28.6% | 0.985 | 0.0 | 125.3 |
| c11_parity | `m4_1E_c11_uniform_l0p0dB` | `pure_regional_pool` | 20 | 24 | 3 | 75.5% | 25.3% | 1.038 | 0.0 | 124.3 |
| c11_parity | `m4_1E_c11_uniform_l0p0dB` | `tiered_hybrid` | 20 | 24 | 3 | 60.8% | 17.9% | 1.097 | 37.0 | 83.2 |
| c11_parity | `m4_1E_c11_uniform_l0p5dB` | `pure_per_link` | 20 | 24 | 0 | 56.0% | 16.1% | 1.138 | 118.8 | 0.0 |
| c11_parity | `m4_1E_c11_uniform_l0p5dB` | `pure_global_pool` | 20 | 24 | 5 | 18.1% | 5.6% | 1.198 | 0.0 | 101.1 |
| c11_parity | `m4_1E_c11_uniform_l0p5dB` | `pure_regional_pool` | 20 | 24 | 3 | 32.8% | 9.2% | 1.180 | 0.0 | 110.7 |
| c11_parity | `m4_1E_c11_uniform_l0p5dB` | `tiered_hybrid` | 20 | 24 | 3 | 32.7% | 10.4% | 1.135 | 35.1 | 73.9 |
| primary_4x4 | `m4_2E_hotspot_4core_l0p0dB` | `pure_per_link` | 20 | 48 | 0 | 99.7% | 32.2% | 1.277 | 102.8 | 0.0 |
| primary_4x4 | `m4_2E_hotspot_4core_l0p0dB` | `pure_global_pool` | 20 | 48 | 6 | 100.0% | 42.9% | 1.020 | 0.0 | 102.8 |
| primary_4x4 | `m4_2E_hotspot_4core_l0p0dB` | `pure_regional_pool` | 20 | 48 | 4 | 99.8% | 44.9% | 1.002 | 0.0 | 102.8 |
| primary_4x4 | `m4_2E_hotspot_4core_l0p0dB` | `tiered_hybrid` | 20 | 48 | 3 | 99.8% | 44.2% | 1.014 | 53.3 | 49.5 |
| primary_4x4 | `m4_2E_hotspot_4core_l0p5dB` | `pure_per_link` | 20 | 48 | 0 | 99.7% | 32.2% | 1.277 | 102.8 | 0.0 |
| primary_4x4 | `m4_2E_hotspot_4core_l0p5dB` | `pure_global_pool` | 20 | 48 | 6 | 58.3% | 6.9% | 2.761 | 0.0 | 98.0 |
| primary_4x4 | `m4_2E_hotspot_4core_l0p5dB` | `pure_regional_pool` | 20 | 48 | 4 | 83.3% | 10.2% | 2.424 | 0.0 | 101.8 |
| primary_4x4 | `m4_2E_hotspot_4core_l0p5dB` | `tiered_hybrid` | 20 | 48 | 3 | 97.6% | 27.4% | 1.483 | 58.1 | 44.6 |
| primary_4x4 | `m4_2E_hotspot_4core_l1p0dB` | `pure_per_link` | 20 | 48 | 0 | 99.7% | 32.2% | 1.277 | 102.8 | 0.0 |
| primary_4x4 | `m4_2E_hotspot_4core_l1p0dB` | `pure_global_pool` | 20 | 48 | 6 | 11.8% | 1.6% | 2.945 | 0.0 | 83.5 |
| primary_4x4 | `m4_2E_hotspot_4core_l1p0dB` | `pure_regional_pool` | 20 | 48 | 4 | 35.1% | 4.1% | 2.811 | 0.0 | 91.8 |
| primary_4x4 | `m4_2E_hotspot_4core_l1p0dB` | `tiered_hybrid` | 20 | 48 | 3 | 88.2% | 21.3% | 1.899 | 60.5 | 41.5 |
| primary_4x4 | `m4_2E_uniform_l0p0dB` | `pure_per_link` | 20 | 48 | 0 | 99.6% | 29.0% | 1.335 | 127.7 | 0.0 |
| primary_4x4 | `m4_2E_uniform_l0p0dB` | `pure_global_pool` | 20 | 48 | 6 | 99.9% | 36.0% | 1.081 | 0.0 | 127.7 |
| primary_4x4 | `m4_2E_uniform_l0p0dB` | `pure_regional_pool` | 20 | 48 | 4 | 99.9% | 35.2% | 1.108 | 0.0 | 127.8 |
| primary_4x4 | `m4_2E_uniform_l0p0dB` | `tiered_hybrid` | 20 | 48 | 3 | 99.8% | 34.1% | 1.144 | 62.4 | 65.3 |
| primary_4x4 | `m4_2E_uniform_l0p5dB` | `pure_per_link` | 20 | 48 | 0 | 99.6% | 29.0% | 1.335 | 127.7 | 0.0 |
| primary_4x4 | `m4_2E_uniform_l0p5dB` | `pure_global_pool` | 20 | 48 | 6 | 54.3% | 7.5% | 2.555 | 0.0 | 119.9 |
| primary_4x4 | `m4_2E_uniform_l0p5dB` | `pure_regional_pool` | 20 | 48 | 4 | 83.9% | 12.4% | 2.363 | 0.0 | 125.8 |
| primary_4x4 | `m4_2E_uniform_l0p5dB` | `tiered_hybrid` | 20 | 48 | 3 | 96.5% | 22.9% | 1.680 | 68.0 | 59.1 |
| primary_4x4 | `m4_2E_uniform_l1p0dB` | `pure_per_link` | 20 | 48 | 0 | 99.6% | 29.0% | 1.335 | 127.7 | 0.0 |
| primary_4x4 | `m4_2E_uniform_l1p0dB` | `pure_global_pool` | 20 | 48 | 6 | 10.8% | 1.9% | 2.744 | 0.0 | 95.0 |
| primary_4x4 | `m4_2E_uniform_l1p0dB` | `pure_regional_pool` | 20 | 48 | 4 | 35.5% | 4.2% | 2.819 | 0.0 | 111.7 |
| primary_4x4 | `m4_2E_uniform_l1p0dB` | `tiered_hybrid` | 20 | 48 | 3 | 78.8% | 17.9% | 1.949 | 72.2 | 52.5 |
| primary_4x4 | `m4_2E_zipf_1.5_l0p0dB` | `pure_per_link` | 20 | 48 | 0 | 98.8% | 25.7% | 1.638 | 79.7 | 0.0 |
| primary_4x4 | `m4_2E_zipf_1.5_l0p0dB` | `pure_global_pool` | 20 | 48 | 6 | 99.8% | 43.5% | 1.060 | 0.0 | 79.7 |
| primary_4x4 | `m4_2E_zipf_1.5_l0p0dB` | `pure_regional_pool` | 20 | 48 | 4 | 99.8% | 45.3% | 1.046 | 0.0 | 79.7 |
| primary_4x4 | `m4_2E_zipf_1.5_l0p0dB` | `tiered_hybrid` | 20 | 48 | 3 | 99.8% | 44.3% | 1.057 | 39.5 | 40.1 |
| primary_4x4 | `m4_2E_zipf_1.5_l0p5dB` | `pure_per_link` | 20 | 48 | 0 | 98.8% | 25.7% | 1.638 | 79.7 | 0.0 |
| primary_4x4 | `m4_2E_zipf_1.5_l0p5dB` | `pure_global_pool` | 20 | 48 | 6 | 52.3% | 8.0% | 2.799 | 0.0 | 77.5 |
| primary_4x4 | `m4_2E_zipf_1.5_l0p5dB` | `pure_regional_pool` | 20 | 48 | 4 | 83.6% | 11.9% | 2.542 | 0.0 | 79.2 |
| primary_4x4 | `m4_2E_zipf_1.5_l0p5dB` | `tiered_hybrid` | 20 | 48 | 3 | 98.5% | 24.7% | 1.660 | 43.9 | 35.8 |
| primary_4x4 | `m4_2E_zipf_1.5_l1p0dB` | `pure_per_link` | 20 | 48 | 0 | 98.8% | 25.7% | 1.638 | 79.7 | 0.0 |
| primary_4x4 | `m4_2E_zipf_1.5_l1p0dB` | `pure_global_pool` | 20 | 48 | 6 | 11.4% | 1.5% | 2.902 | 0.0 | 69.5 |
| primary_4x4 | `m4_2E_zipf_1.5_l1p0dB` | `pure_regional_pool` | 20 | 48 | 4 | 30.0% | 4.8% | 2.777 | 0.0 | 75.0 |
| primary_4x4 | `m4_2E_zipf_1.5_l1p0dB` | `tiered_hybrid` | 20 | 48 | 3 | 86.5% | 18.3% | 2.202 | 46.8 | 32.4 |
| loss_sweep | `m4_2E_hotspot_4core_l0p25dB` | `pure_per_link` | 20 | 48 | 0 | 99.7% | 32.2% | 1.277 | 102.8 | 0.0 |
| loss_sweep | `m4_2E_hotspot_4core_l0p25dB` | `pure_global_pool` | 20 | 48 | 6 | 92.7% | 14.7% | 2.050 | 0.0 | 102.4 |
| loss_sweep | `m4_2E_hotspot_4core_l0p25dB` | `pure_regional_pool` | 20 | 48 | 4 | 98.2% | 22.7% | 1.668 | 0.0 | 102.8 |
| loss_sweep | `m4_2E_hotspot_4core_l0p25dB` | `tiered_hybrid` | 20 | 48 | 3 | 99.5% | 35.4% | 1.217 | 55.6 | 47.2 |
| loss_sweep | `m4_2E_hotspot_4core_l1p5dB` | `pure_per_link` | 12 | 48 | 0 | 99.7% | 32.8% | 1.269 | 105.3 | 0.0 |
| loss_sweep | `m4_2E_hotspot_4core_l1p5dB` | `pure_global_pool` | 12 | 48 | 6 | 3.0% | 0.5% | 3.096 | 0.0 | 79.9 |
| loss_sweep | `m4_2E_hotspot_4core_l1p5dB` | `pure_regional_pool` | 12 | 48 | 4 | 12.5% | 1.7% | 2.745 | 0.0 | 85.8 |
| loss_sweep | `m4_2E_hotspot_4core_l1p5dB` | `tiered_hybrid` | 12 | 48 | 3 | 70.1% | 15.1% | 2.094 | 63.8 | 38.7 |
| loss_sweep | `m4_2E_uniform_l1p5dB` | `pure_per_link` | 12 | 48 | 0 | 99.3% | 29.9% | 1.344 | 126.8 | 0.0 |
| loss_sweep | `m4_2E_uniform_l1p5dB` | `pure_global_pool` | 12 | 48 | 6 | 2.6% | 0.5% | 2.757 | 0.0 | 88.0 |
| loss_sweep | `m4_2E_uniform_l1p5dB` | `pure_regional_pool` | 12 | 48 | 4 | 12.7% | 2.4% | 2.574 | 0.0 | 96.8 |
| loss_sweep | `m4_2E_uniform_l1p5dB` | `tiered_hybrid` | 12 | 48 | 3 | 62.3% | 16.8% | 1.997 | 73.2 | 47.7 |
| loss_sweep | `m4_2E_zipf_1.5_l0p25dB` | `pure_per_link` | 20 | 48 | 0 | 98.8% | 25.7% | 1.638 | 79.7 | 0.0 |
| loss_sweep | `m4_2E_zipf_1.5_l0p25dB` | `pure_global_pool` | 20 | 48 | 6 | 91.6% | 14.6% | 2.233 | 0.0 | 79.3 |
| loss_sweep | `m4_2E_zipf_1.5_l0p25dB` | `pure_regional_pool` | 20 | 48 | 4 | 98.6% | 21.0% | 1.803 | 0.0 | 79.5 |
| loss_sweep | `m4_2E_zipf_1.5_l0p25dB` | `tiered_hybrid` | 20 | 48 | 3 | 99.8% | 31.9% | 1.346 | 42.4 | 37.2 |
| loss_sweep | `m4_2E_zipf_1.5_l1p5dB` | `pure_per_link` | 12 | 48 | 0 | 98.6% | 26.4% | 1.647 | 80.2 | 0.0 |
| loss_sweep | `m4_2E_zipf_1.5_l1p5dB` | `pure_global_pool` | 12 | 48 | 6 | 2.1% | 0.5% | 2.526 | 0.0 | 65.9 |
| loss_sweep | `m4_2E_zipf_1.5_l1p5dB` | `pure_regional_pool` | 12 | 48 | 4 | 11.3% | 1.7% | 2.937 | 0.0 | 70.5 |
| loss_sweep | `m4_2E_zipf_1.5_l1p5dB` | `tiered_hybrid` | 12 | 48 | 3 | 66.1% | 15.1% | 2.321 | 49.4 | 29.7 |
| delay_sensitivity | `m4_2E_hotspot_4core_l0p5dB_mems_2us` | `pure_per_link` | 20 | 48 | 0 | 99.7% | 32.2% | 1.277 | 102.8 | 0.0 |
| delay_sensitivity | `m4_2E_hotspot_4core_l0p5dB_mems_2us` | `pure_global_pool` | 20 | 48 | 6 | 58.2% | 6.9% | 2.759 | 0.0 | 98.0 |
| delay_sensitivity | `m4_2E_hotspot_4core_l0p5dB_mems_2us` | `pure_regional_pool` | 20 | 48 | 4 | 83.3% | 10.2% | 2.428 | 0.0 | 101.8 |
| delay_sensitivity | `m4_2E_hotspot_4core_l0p5dB_mems_2us` | `tiered_hybrid` | 20 | 48 | 3 | 97.6% | 27.3% | 1.490 | 58.4 | 44.4 |
| delay_sensitivity | `m4_2E_hotspot_4core_l0p5dB_to_20us` | `pure_per_link` | 20 | 48 | 0 | 99.7% | 32.2% | 1.277 | 102.8 | 0.0 |
| delay_sensitivity | `m4_2E_hotspot_4core_l0p5dB_to_20us` | `pure_global_pool` | 20 | 48 | 6 | 57.3% | 6.1% | 2.772 | 0.0 | 97.9 |
| delay_sensitivity | `m4_2E_hotspot_4core_l0p5dB_to_20us` | `pure_regional_pool` | 20 | 48 | 4 | 82.5% | 9.8% | 2.440 | 0.0 | 101.8 |
| delay_sensitivity | `m4_2E_hotspot_4core_l0p5dB_to_20us` | `tiered_hybrid` | 20 | 48 | 3 | 97.9% | 27.0% | 1.482 | 59.1 | 43.6 |
| scale_8x8 | `m8_2E_hotspot_4core_l0p5dB` | `pure_per_link` | 12 | 224 | 0 | 98.4% | 22.6% | 1.530 | 177.5 | 0.0 |
| scale_8x8 | `m8_2E_hotspot_4core_l0p5dB` | `pure_global_pool` | 12 | 224 | 8 | 26.2% | 3.3% | 2.990 | 0.0 | 130.1 |
| scale_8x8 | `m8_2E_hotspot_4core_l0p5dB` | `pure_regional_pool` | 12 | 224 | 4 | 74.8% | 9.0% | 2.520 | 0.0 | 168.8 |
| scale_8x8 | `m8_2E_hotspot_4core_l0p5dB` | `tiered_hybrid` | 12 | 224 | 3 | 97.2% | 19.3% | 1.770 | 130.4 | 46.4 |
| scale_8x8 | `m8_2E_hotspot_4core_l1p0dB` | `pure_per_link` | 12 | 224 | 0 | 98.4% | 22.6% | 1.530 | 177.5 | 0.0 |
| scale_8x8 | `m8_2E_hotspot_4core_l1p0dB` | `pure_global_pool` | 12 | 224 | 8 | 4.0% | 0.7% | 2.826 | 0.0 | 92.9 |
| scale_8x8 | `m8_2E_hotspot_4core_l1p0dB` | `pure_regional_pool` | 12 | 224 | 4 | 24.5% | 3.3% | 2.876 | 0.0 | 132.8 |
| scale_8x8 | `m8_2E_hotspot_4core_l1p0dB` | `tiered_hybrid` | 12 | 224 | 3 | 85.8% | 13.9% | 2.019 | 131.5 | 42.2 |
| scale_8x8 | `m8_2E_uniform_l0p5dB` | `pure_per_link` | 12 | 224 | 0 | 98.4% | 13.9% | 1.839 | 250.7 | 0.0 |
| scale_8x8 | `m8_2E_uniform_l0p5dB` | `pure_global_pool` | 12 | 224 | 8 | 17.5% | 0.9% | 2.852 | 0.0 | 173.8 |
| scale_8x8 | `m8_2E_uniform_l0p5dB` | `pure_regional_pool` | 12 | 224 | 4 | 56.1% | 5.7% | 2.637 | 0.0 | 229.4 |
| scale_8x8 | `m8_2E_uniform_l0p5dB` | `tiered_hybrid` | 12 | 224 | 3 | 93.2% | 12.8% | 2.086 | 185.4 | 63.7 |
| scale_8x8 | `m8_2E_uniform_l1p0dB` | `pure_per_link` | 12 | 224 | 0 | 98.4% | 13.9% | 1.839 | 250.7 | 0.0 |
| scale_8x8 | `m8_2E_uniform_l1p0dB` | `pure_global_pool` | 12 | 224 | 8 | 1.6% | 0.2% | 3.277 | 0.0 | 110.4 |
| scale_8x8 | `m8_2E_uniform_l1p0dB` | `pure_regional_pool` | 12 | 224 | 4 | 17.4% | 0.9% | 2.772 | 0.0 | 174.8 |
| scale_8x8 | `m8_2E_uniform_l1p0dB` | `tiered_hybrid` | 12 | 224 | 3 | 77.8% | 11.3% | 2.170 | 184.6 | 56.4 |

## Key Paired Contrasts (20,000-Resample Clustered Bootstrap 95% CI, Exact Wilcoxon, Holm-Bonferroni)

| Contrast ID | Family | n | Mean A | Mean B | Delta (A-B) | 95% CI | RoM | Wilcoxon p | Holm p_adj | W/T/L |
| :--- | :--- | ---: | ---: | ---: | ---: | :--- | ---: | ---: | ---: | :--- |
| `m4_1E_c11_uniform_l0p0dB:tiered_hybrid_vs_pure_per_link:completion_rate` | `H2_c11_parity` | 20 | 0.6083 | 0.5604 | +0.04792 | [+0.01042, +0.08854] | +0.086 | 0.05386 | 0.377 | 12/2/6 |
| `m4_1E_c11_uniform_l0p0dB:tiered_hybrid_vs_pure_global_pool:completion_rate` | `H2_c11_parity` | 20 | 0.6083 | 0.7938 | -0.1854 | [-0.2135, -0.1573] | -0.234 | 1.907e-06 | 3.433e-05 | 0/0/20 |
| `m4_1E_c11_uniform_l0p0dB:tiered_hybrid_vs_pure_regional_pool:completion_rate` | `H2_c11_parity` | 20 | 0.6083 | 0.7552 | -0.1469 | [-0.1844, -0.1073] | -0.194 | 9.537e-06 | 0.0001144 | 1/0/19 |
| `m4_1E_c11_uniform_l0p0dB:tiered_hybrid_vs_pure_per_link:quality_qualified_rate` | `H2_c11_parity` | 20 | 0.1792 | 0.1615 | +0.01771 | [-0.001042, +0.0375] | +0.110 | 0.1046 | 0.6275 | 10/4/6 |
| `m4_1E_c11_uniform_l0p0dB:tiered_hybrid_vs_pure_global_pool:quality_qualified_rate` | `H2_c11_parity` | 20 | 0.1792 | 0.2865 | -0.1073 | [-0.1344, -0.08229] | -0.375 | 1.907e-06 | 3.433e-05 | 0/0/20 |
| `m4_1E_c11_uniform_l0p0dB:tiered_hybrid_vs_pure_regional_pool:quality_qualified_rate` | `H2_c11_parity` | 20 | 0.1792 | 0.2531 | -0.07396 | [-0.09896, -0.04896] | -0.292 | 6.104e-05 | 0.0006104 | 0/5/15 |
| `m4_1E_c11_uniform_l0p0dB:tiered_hybrid_vs_pure_per_link:mean_completed_latency_s` | `H2_c11_parity` | 20 | 0.001097 | 0.001138 | -4.089e-05 | [-8.843e-05, +7.028e-06] | -0.036 | 0.114 | 0.6275 | 7/0/13 |
| `m4_1E_c11_uniform_l0p0dB:pure_global_pool_vs_pure_per_link:completion_rate` | `H2_c11_parity` | 20 | 0.7938 | 0.5604 | +0.2333 | [+0.199, +0.2708] | +0.416 | 1.907e-06 | 3.433e-05 | 20/0/0 |
| `m4_1E_c11_uniform_l0p0dB:pure_regional_pool_vs_tiered_hybrid:completion_rate` | `H2_c11_parity` | 20 | 0.7552 | 0.6083 | +0.1469 | [+0.1073, +0.1844] | +0.241 | 9.537e-06 | 0.0001144 | 19/0/1 |
| `m4_1E_c11_uniform_l0p5dB:tiered_hybrid_vs_pure_per_link:completion_rate` | `H2_c11_parity` | 20 | 0.3271 | 0.5604 | -0.2333 | [-0.2677, -0.1979] | -0.416 | 1.907e-06 | 3.433e-05 | 0/0/20 |
| `m4_1E_c11_uniform_l0p5dB:tiered_hybrid_vs_pure_global_pool:completion_rate` | `H2_c11_parity` | 20 | 0.3271 | 0.1813 | +0.1458 | [+0.1156, +0.1771] | +0.805 | 3.815e-06 | 4.959e-05 | 19/1/0 |
| `m4_1E_c11_uniform_l0p5dB:tiered_hybrid_vs_pure_regional_pool:completion_rate` | `H2_c11_parity` | 20 | 0.3271 | 0.3281 | -0.001042 | [-0.03437, +0.03333] | -0.003 | 0.7987 | 1 | 9/2/9 |
| `m4_1E_c11_uniform_l0p5dB:tiered_hybrid_vs_pure_per_link:quality_qualified_rate` | `H2_c11_parity` | 20 | 0.1042 | 0.1615 | -0.05729 | [-0.08021, -0.03438] | -0.355 | 0.000145 | 0.001305 | 2/2/16 |
| `m4_1E_c11_uniform_l0p5dB:tiered_hybrid_vs_pure_global_pool:quality_qualified_rate` | `H2_c11_parity` | 20 | 0.1042 | 0.05625 | +0.04792 | [+0.02604, +0.06979] | +0.852 | 0.001007 | 0.008057 | 14/4/2 |
| `m4_1E_c11_uniform_l0p5dB:tiered_hybrid_vs_pure_regional_pool:quality_qualified_rate` | `H2_c11_parity` | 20 | 0.1042 | 0.09167 | +0.0125 | [-0.003125, +0.02812] | +0.136 | 0.3247 | 1 | 12/2/6 |
| `m4_1E_c11_uniform_l0p5dB:tiered_hybrid_vs_pure_per_link:mean_completed_latency_s` | `H2_c11_parity` | 20 | 0.001135 | 0.001138 | -2.662e-06 | [-6.783e-05, +6.691e-05] | -0.002 | 0.7841 | 1 | 8/0/12 |
| `m4_1E_c11_uniform_l0p5dB:pure_global_pool_vs_pure_per_link:completion_rate` | `H2_c11_parity` | 20 | 0.1813 | 0.5604 | -0.3792 | [-0.425, -0.3312] | -0.677 | 1.907e-06 | 3.433e-05 | 0/0/20 |
| `m4_1E_c11_uniform_l0p5dB:pure_regional_pool_vs_tiered_hybrid:completion_rate` | `H2_c11_parity` | 20 | 0.3281 | 0.3271 | +0.001042 | [-0.03333, +0.03437] | +0.003 | 0.7987 | 1 | 9/2/9 |
| `m4_2E_hotspot_4core_l0p0dB:tiered_hybrid_vs_pure_per_link:completion_rate` | `H2_primary_4x4` | 20 | 0.9979 | 0.9969 | +0.001042 | [+0, +0.003125] | +0.001 | 1 | 1 | 1/19/0 |
| `m4_2E_hotspot_4core_l0p0dB:tiered_hybrid_vs_pure_global_pool:completion_rate` | `H2_primary_4x4` | 20 | 0.9979 | 1 | -0.002083 | [-0.005208, +0] | -0.002 | 0.5 | 1 | 0/18/2 |
| `m4_2E_hotspot_4core_l0p0dB:tiered_hybrid_vs_pure_regional_pool:completion_rate` | `H2_primary_4x4` | 20 | 0.9979 | 0.9979 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/20/0 |
| `m4_2E_hotspot_4core_l0p0dB:tiered_hybrid_vs_pure_per_link:quality_qualified_rate` | `H2_primary_4x4` | 20 | 0.4417 | 0.3219 | +0.1198 | [+0.08958, +0.1521] | +0.372 | 3.815e-06 | 0.0001545 | 19/1/0 |
| `m4_2E_hotspot_4core_l0p0dB:tiered_hybrid_vs_pure_global_pool:quality_qualified_rate` | `H2_primary_4x4` | 20 | 0.4417 | 0.4292 | +0.0125 | [-0.008333, +0.0375] | +0.029 | 0.782 | 1 | 9/4/7 |
| `m4_2E_hotspot_4core_l0p0dB:tiered_hybrid_vs_pure_regional_pool:quality_qualified_rate` | `H2_primary_4x4` | 20 | 0.4417 | 0.449 | -0.007292 | [-0.02813, +0.01354] | -0.016 | 0.5949 | 1 | 8/1/11 |
| `m4_2E_hotspot_4core_l0p0dB:tiered_hybrid_vs_pure_per_link:mean_completed_latency_s` | `H2_primary_4x4` | 20 | 0.001014 | 0.001277 | -0.0002623 | [-0.0003366, -0.0001934] | -0.205 | 1.907e-06 | 0.0001545 | 0/0/20 |
| `m4_2E_hotspot_4core_l0p0dB:pure_global_pool_vs_pure_per_link:completion_rate` | `H2_primary_4x4` | 20 | 1 | 0.9969 | +0.003125 | [+0, +0.00625] | +0.003 | 0.25 | 1 | 3/17/0 |
| `m4_2E_hotspot_4core_l0p0dB:pure_regional_pool_vs_tiered_hybrid:completion_rate` | `H2_primary_4x4` | 20 | 0.9979 | 0.9979 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/20/0 |
| `m4_2E_hotspot_4core_l0p25dB:tiered_hybrid_vs_pure_per_link:completion_rate` | `H2_loss_sweep` | 20 | 0.9948 | 0.9969 | -0.002083 | [-0.005208, +0] | -0.002 | 0.5 | 0.5 | 0/18/2 |
| `m4_2E_hotspot_4core_l0p25dB:tiered_hybrid_vs_pure_global_pool:completion_rate` | `H2_loss_sweep` | 20 | 0.9948 | 0.9271 | +0.06771 | [+0.04688, +0.08958] | +0.073 | 1.907e-05 | 0.0007439 | 18/1/1 |
| `m4_2E_hotspot_4core_l0p25dB:tiered_hybrid_vs_pure_regional_pool:completion_rate` | `H2_loss_sweep` | 20 | 0.9948 | 0.9823 | +0.0125 | [+0.00625, +0.01875] | +0.013 | 0.001953 | 0.01709 | 10/10/0 |
| `m4_2E_hotspot_4core_l0p25dB:tiered_hybrid_vs_pure_per_link:quality_qualified_rate` | `H2_loss_sweep` | 20 | 0.3542 | 0.3219 | +0.03229 | [-0.002083, +0.06562] | +0.100 | 0.08743 | 0.3125 | 13/1/6 |
| `m4_2E_hotspot_4core_l0p25dB:tiered_hybrid_vs_pure_global_pool:quality_qualified_rate` | `H2_loss_sweep` | 20 | 0.3542 | 0.1469 | +0.2073 | [+0.1687, +0.2469] | +1.411 | 1.907e-06 | 8.583e-05 | 20/0/0 |
| `m4_2E_hotspot_4core_l0p25dB:tiered_hybrid_vs_pure_regional_pool:quality_qualified_rate` | `H2_loss_sweep` | 20 | 0.3542 | 0.2271 | +0.1271 | [+0.1, +0.1542] | +0.560 | 3.815e-06 | 0.000164 | 19/1/0 |
| `m4_2E_hotspot_4core_l0p25dB:tiered_hybrid_vs_pure_per_link:mean_completed_latency_s` | `H2_loss_sweep` | 20 | 0.001217 | 0.001277 | -5.975e-05 | [-0.0001336, +1.626e-05] | -0.047 | 0.1231 | 0.3125 | 8/0/12 |
| `m4_2E_hotspot_4core_l0p25dB:pure_global_pool_vs_pure_per_link:completion_rate` | `H2_loss_sweep` | 20 | 0.9271 | 0.9969 | -0.06979 | [-0.09375, -0.04792] | -0.070 | 1.907e-05 | 0.0007439 | 1/1/18 |
| `m4_2E_hotspot_4core_l0p25dB:pure_regional_pool_vs_tiered_hybrid:completion_rate` | `H2_loss_sweep` | 20 | 0.9823 | 0.9948 | -0.0125 | [-0.01875, -0.00625] | -0.013 | 0.001953 | 0.01709 | 0/10/10 |
| `m4_2E_hotspot_4core_l0p5dB:tiered_hybrid_vs_pure_per_link:completion_rate` | `H2_primary_4x4` | 20 | 0.976 | 0.9969 | -0.02083 | [-0.03125, -0.01146] | -0.021 | 0.0004883 | 0.01367 | 0/8/12 |
| `m4_2E_hotspot_4core_l0p5dB:tiered_hybrid_vs_pure_global_pool:completion_rate` | `H2_primary_4x4` | 20 | 0.976 | 0.5833 | +0.3927 | [+0.3531, +0.4281] | +0.673 | 1.907e-06 | 0.0001545 | 20/0/0 |
| `m4_2E_hotspot_4core_l0p5dB:tiered_hybrid_vs_pure_regional_pool:completion_rate` | `H2_primary_4x4` | 20 | 0.976 | 0.8333 | +0.1427 | [+0.1177, +0.1688] | +0.171 | 1.907e-06 | 0.0001545 | 20/0/0 |
| `m4_2E_hotspot_4core_l0p5dB:tiered_hybrid_vs_pure_per_link:quality_qualified_rate` | `H2_primary_4x4` | 20 | 0.274 | 0.3219 | -0.04792 | [-0.08542, -0.01146] | -0.149 | 0.01597 | 0.3833 | 4/1/15 |
| `m4_2E_hotspot_4core_l0p5dB:tiered_hybrid_vs_pure_global_pool:quality_qualified_rate` | `H2_primary_4x4` | 20 | 0.274 | 0.06875 | +0.2052 | [+0.1719, +0.2438] | +2.985 | 1.907e-06 | 0.0001545 | 20/0/0 |
| `m4_2E_hotspot_4core_l0p5dB:tiered_hybrid_vs_pure_regional_pool:quality_qualified_rate` | `H2_primary_4x4` | 20 | 0.274 | 0.1021 | +0.1719 | [+0.1427, +0.2094] | +1.684 | 1.907e-06 | 0.0001545 | 20/0/0 |
| `m4_2E_hotspot_4core_l0p5dB:tiered_hybrid_vs_pure_per_link:mean_completed_latency_s` | `H2_primary_4x4` | 20 | 0.001483 | 0.001277 | +0.0002064 | [+0.0001035, +0.0003069] | +0.162 | 0.001986 | 0.05162 | 16/0/4 |
| `m4_2E_hotspot_4core_l0p5dB:pure_global_pool_vs_pure_per_link:completion_rate` | `H2_primary_4x4` | 20 | 0.5833 | 0.9969 | -0.4135 | [-0.4521, -0.3719] | -0.415 | 1.907e-06 | 0.0001545 | 0/0/20 |
| `m4_2E_hotspot_4core_l0p5dB:pure_regional_pool_vs_tiered_hybrid:completion_rate` | `H2_primary_4x4` | 20 | 0.8333 | 0.976 | -0.1427 | [-0.1688, -0.1177] | -0.146 | 1.907e-06 | 0.0001545 | 0/0/20 |
| `m4_2E_hotspot_4core_l0p5dB_mems_2us:tiered_hybrid_vs_pure_per_link:completion_rate` | `H2_delay_sensitivity` | 20 | 0.976 | 0.9969 | -0.02083 | [-0.03125, -0.01146] | -0.021 | 0.0004883 | 0.00293 | 0/8/12 |
| `m4_2E_hotspot_4core_l0p5dB_mems_2us:tiered_hybrid_vs_pure_global_pool:completion_rate` | `H2_delay_sensitivity` | 20 | 0.976 | 0.5823 | +0.3937 | [+0.3542, +0.4292] | +0.676 | 1.907e-06 | 3.433e-05 | 20/0/0 |
| `m4_2E_hotspot_4core_l0p5dB_mems_2us:tiered_hybrid_vs_pure_regional_pool:completion_rate` | `H2_delay_sensitivity` | 20 | 0.976 | 0.8333 | +0.1427 | [+0.1177, +0.1688] | +0.171 | 1.907e-06 | 3.433e-05 | 20/0/0 |
| `m4_2E_hotspot_4core_l0p5dB_mems_2us:tiered_hybrid_vs_pure_per_link:quality_qualified_rate` | `H2_delay_sensitivity` | 20 | 0.2729 | 0.3219 | -0.04896 | [-0.08646, -0.01146] | -0.152 | 0.01597 | 0.03194 | 4/1/15 |
| `m4_2E_hotspot_4core_l0p5dB_mems_2us:tiered_hybrid_vs_pure_global_pool:quality_qualified_rate` | `H2_delay_sensitivity` | 20 | 0.2729 | 0.06875 | +0.2042 | [+0.1698, +0.2427] | +2.970 | 1.907e-06 | 3.433e-05 | 20/0/0 |
| `m4_2E_hotspot_4core_l0p5dB_mems_2us:tiered_hybrid_vs_pure_regional_pool:quality_qualified_rate` | `H2_delay_sensitivity` | 20 | 0.2729 | 0.1021 | +0.1708 | [+0.1406, +0.2083] | +1.673 | 1.907e-06 | 3.433e-05 | 20/0/0 |
| `m4_2E_hotspot_4core_l0p5dB_mems_2us:tiered_hybrid_vs_pure_per_link:mean_completed_latency_s` | `H2_delay_sensitivity` | 20 | 0.00149 | 0.001277 | +0.0002131 | [+0.0001126, +0.0003104] | +0.167 | 0.001432 | 0.00573 | 17/0/3 |
| `m4_2E_hotspot_4core_l0p5dB_mems_2us:pure_global_pool_vs_pure_per_link:completion_rate` | `H2_delay_sensitivity` | 20 | 0.5823 | 0.9969 | -0.4146 | [-0.4531, -0.3729] | -0.416 | 1.907e-06 | 3.433e-05 | 0/0/20 |
| `m4_2E_hotspot_4core_l0p5dB_mems_2us:pure_regional_pool_vs_tiered_hybrid:completion_rate` | `H2_delay_sensitivity` | 20 | 0.8333 | 0.976 | -0.1427 | [-0.1688, -0.1177] | -0.146 | 1.907e-06 | 3.433e-05 | 0/0/20 |
| `m4_2E_hotspot_4core_l0p5dB_to_20us:tiered_hybrid_vs_pure_per_link:completion_rate` | `H2_delay_sensitivity` | 20 | 0.9792 | 0.9969 | -0.01771 | [-0.02708, -0.009375] | -0.018 | 0.001953 | 0.005859 | 0/10/10 |
| `m4_2E_hotspot_4core_l0p5dB_to_20us:tiered_hybrid_vs_pure_global_pool:completion_rate` | `H2_delay_sensitivity` | 20 | 0.9792 | 0.5729 | +0.4062 | [+0.3635, +0.4448] | +0.709 | 1.907e-06 | 3.433e-05 | 20/0/0 |
| `m4_2E_hotspot_4core_l0p5dB_to_20us:tiered_hybrid_vs_pure_regional_pool:completion_rate` | `H2_delay_sensitivity` | 20 | 0.9792 | 0.825 | +0.1542 | [+0.126, +0.1833] | +0.187 | 1.907e-06 | 3.433e-05 | 20/0/0 |
| `m4_2E_hotspot_4core_l0p5dB_to_20us:tiered_hybrid_vs_pure_per_link:quality_qualified_rate` | `H2_delay_sensitivity` | 20 | 0.2698 | 0.3219 | -0.05208 | [-0.09271, -0.0125] | -0.162 | 0.01808 | 0.03194 | 4/1/15 |
| `m4_2E_hotspot_4core_l0p5dB_to_20us:tiered_hybrid_vs_pure_global_pool:quality_qualified_rate` | `H2_delay_sensitivity` | 20 | 0.2698 | 0.06146 | +0.2083 | [+0.174, +0.2458] | +3.390 | 1.907e-06 | 3.433e-05 | 20/0/0 |
| `m4_2E_hotspot_4core_l0p5dB_to_20us:tiered_hybrid_vs_pure_regional_pool:quality_qualified_rate` | `H2_delay_sensitivity` | 20 | 0.2698 | 0.09792 | +0.1719 | [+0.1427, +0.2083] | +1.755 | 1.907e-06 | 3.433e-05 | 20/0/0 |
| `m4_2E_hotspot_4core_l0p5dB_to_20us:tiered_hybrid_vs_pure_per_link:mean_completed_latency_s` | `H2_delay_sensitivity` | 20 | 0.001482 | 0.001277 | +0.0002049 | [+0.0001084, +0.0002989] | +0.160 | 0.0008507 | 0.004253 | 16/0/4 |
| `m4_2E_hotspot_4core_l0p5dB_to_20us:pure_global_pool_vs_pure_per_link:completion_rate` | `H2_delay_sensitivity` | 20 | 0.5729 | 0.9969 | -0.424 | [-0.4635, -0.3812] | -0.425 | 1.907e-06 | 3.433e-05 | 0/0/20 |
| `m4_2E_hotspot_4core_l0p5dB_to_20us:pure_regional_pool_vs_tiered_hybrid:completion_rate` | `H2_delay_sensitivity` | 20 | 0.825 | 0.9792 | -0.1542 | [-0.1833, -0.126] | -0.157 | 1.907e-06 | 3.433e-05 | 0/0/20 |
| `m4_2E_hotspot_4core_l1p0dB:tiered_hybrid_vs_pure_per_link:completion_rate` | `H2_primary_4x4` | 20 | 0.8823 | 0.9969 | -0.1146 | [-0.1323, -0.09687] | -0.115 | 1.907e-06 | 0.0001545 | 0/0/20 |
| `m4_2E_hotspot_4core_l1p0dB:tiered_hybrid_vs_pure_global_pool:completion_rate` | `H2_primary_4x4` | 20 | 0.8823 | 0.1177 | +0.7646 | [+0.7427, +0.7875] | +6.496 | 1.907e-06 | 0.0001545 | 20/0/0 |
| `m4_2E_hotspot_4core_l1p0dB:tiered_hybrid_vs_pure_regional_pool:completion_rate` | `H2_primary_4x4` | 20 | 0.8823 | 0.351 | +0.5312 | [+0.4969, +0.5635] | +1.513 | 1.907e-06 | 0.0001545 | 20/0/0 |
| `m4_2E_hotspot_4core_l1p0dB:tiered_hybrid_vs_pure_per_link:quality_qualified_rate` | `H2_primary_4x4` | 20 | 0.2125 | 0.3219 | -0.1094 | [-0.1438, -0.07604] | -0.340 | 1.907e-05 | 0.0006294 | 1/1/18 |
| `m4_2E_hotspot_4core_l1p0dB:tiered_hybrid_vs_pure_global_pool:quality_qualified_rate` | `H2_primary_4x4` | 20 | 0.2125 | 0.01562 | +0.1969 | [+0.1729, +0.2219] | +12.600 | 1.907e-06 | 0.0001545 | 20/0/0 |
| `m4_2E_hotspot_4core_l1p0dB:tiered_hybrid_vs_pure_regional_pool:quality_qualified_rate` | `H2_primary_4x4` | 20 | 0.2125 | 0.04063 | +0.1719 | [+0.149, +0.1958] | +4.231 | 1.907e-06 | 0.0001545 | 20/0/0 |
| `m4_2E_hotspot_4core_l1p0dB:tiered_hybrid_vs_pure_per_link:mean_completed_latency_s` | `H2_primary_4x4` | 20 | 0.001899 | 0.001277 | +0.000622 | [+0.0005295, +0.0007111] | +0.487 | 1.907e-06 | 0.0001545 | 20/0/0 |
| `m4_2E_hotspot_4core_l1p0dB:pure_global_pool_vs_pure_per_link:completion_rate` | `H2_primary_4x4` | 20 | 0.1177 | 0.9969 | -0.8792 | [-0.899, -0.8594] | -0.882 | 1.907e-06 | 0.0001545 | 0/0/20 |
| `m4_2E_hotspot_4core_l1p0dB:pure_regional_pool_vs_tiered_hybrid:completion_rate` | `H2_primary_4x4` | 20 | 0.351 | 0.8823 | -0.5312 | [-0.5635, -0.4969] | -0.602 | 1.907e-06 | 0.0001545 | 0/0/20 |
| `m4_2E_hotspot_4core_l1p5dB:tiered_hybrid_vs_pure_per_link:completion_rate` | `H2_loss_sweep` | 12 | 0.7014 | 0.9965 | -0.2951 | [-0.3351, -0.2552] | -0.296 | 0.0004883 | 0.01709 | 0/0/12 |
| `m4_2E_hotspot_4core_l1p5dB:tiered_hybrid_vs_pure_global_pool:completion_rate` | `H2_loss_sweep` | 12 | 0.7014 | 0.02951 | +0.6719 | [+0.6233, +0.7187] | +22.765 | 0.0004883 | 0.01709 | 12/0/0 |
| `m4_2E_hotspot_4core_l1p5dB:tiered_hybrid_vs_pure_regional_pool:completion_rate` | `H2_loss_sweep` | 12 | 0.7014 | 0.125 | +0.5764 | [+0.5243, +0.6302] | +4.611 | 0.0004883 | 0.01709 | 12/0/0 |
| `m4_2E_hotspot_4core_l1p5dB:tiered_hybrid_vs_pure_per_link:quality_qualified_rate` | `H2_loss_sweep` | 12 | 0.151 | 0.3281 | -0.1771 | [-0.2205, -0.1389] | -0.540 | 0.0004883 | 0.01709 | 0/0/12 |
| `m4_2E_hotspot_4core_l1p5dB:tiered_hybrid_vs_pure_global_pool:quality_qualified_rate` | `H2_loss_sweep` | 12 | 0.151 | 0.005208 | +0.1458 | [+0.125, +0.1684] | +28.000 | 0.0004883 | 0.01709 | 12/0/0 |
| `m4_2E_hotspot_4core_l1p5dB:tiered_hybrid_vs_pure_regional_pool:quality_qualified_rate` | `H2_loss_sweep` | 12 | 0.151 | 0.01736 | +0.1337 | [+0.1094, +0.1615] | +7.700 | 0.0004883 | 0.01709 | 12/0/0 |
| `m4_2E_hotspot_4core_l1p5dB:tiered_hybrid_vs_pure_per_link:mean_completed_latency_s` | `H2_loss_sweep` | 12 | 0.002094 | 0.001269 | +0.0008252 | [+0.0006731, +0.0009678] | +0.650 | 0.0004883 | 0.01709 | 12/0/0 |
| `m4_2E_hotspot_4core_l1p5dB:pure_global_pool_vs_pure_per_link:completion_rate` | `H2_loss_sweep` | 12 | 0.02951 | 0.9965 | -0.967 | [-0.9809, -0.9514] | -0.970 | 0.0004883 | 0.01709 | 0/0/12 |
| `m4_2E_hotspot_4core_l1p5dB:pure_regional_pool_vs_tiered_hybrid:completion_rate` | `H2_loss_sweep` | 12 | 0.125 | 0.7014 | -0.5764 | [-0.6302, -0.5243] | -0.822 | 0.0004883 | 0.01709 | 0/0/12 |
| `m4_2E_uniform_l0p0dB:tiered_hybrid_vs_pure_per_link:completion_rate` | `H2_primary_4x4` | 20 | 0.9979 | 0.9958 | +0.002083 | [-0.002083, +0.00625] | +0.002 | 0.625 | 1 | 3/16/1 |
| `m4_2E_uniform_l0p0dB:tiered_hybrid_vs_pure_global_pool:completion_rate` | `H2_primary_4x4` | 20 | 0.9979 | 0.999 | -0.001042 | [-0.003125, +0] | -0.001 | 1 | 1 | 0/19/1 |
| `m4_2E_uniform_l0p0dB:tiered_hybrid_vs_pure_regional_pool:completion_rate` | `H2_primary_4x4` | 20 | 0.9979 | 0.999 | -0.001042 | [-0.003125, +0] | -0.001 | 1 | 1 | 0/19/1 |
| `m4_2E_uniform_l0p0dB:tiered_hybrid_vs_pure_per_link:quality_qualified_rate` | `H2_primary_4x4` | 20 | 0.3406 | 0.2896 | +0.05104 | [+0.03229, +0.07083] | +0.176 | 0.0002098 | 0.006294 | 16/1/3 |
| `m4_2E_uniform_l0p0dB:tiered_hybrid_vs_pure_global_pool:quality_qualified_rate` | `H2_primary_4x4` | 20 | 0.3406 | 0.3604 | -0.01979 | [-0.03438, -0.007292] | -0.055 | 0.01343 | 0.3357 | 1/7/12 |
| `m4_2E_uniform_l0p0dB:tiered_hybrid_vs_pure_regional_pool:quality_qualified_rate` | `H2_primary_4x4` | 20 | 0.3406 | 0.3521 | -0.01146 | [-0.02917, +0.00625] | -0.033 | 0.2676 | 1 | 5/6/9 |
| `m4_2E_uniform_l0p0dB:tiered_hybrid_vs_pure_per_link:mean_completed_latency_s` | `H2_primary_4x4` | 20 | 0.001144 | 0.001335 | -0.0001908 | [-0.0002653, -0.0001381] | -0.143 | 1.907e-06 | 0.0001545 | 0/0/20 |
| `m4_2E_uniform_l0p0dB:pure_global_pool_vs_pure_per_link:completion_rate` | `H2_primary_4x4` | 20 | 0.999 | 0.9958 | +0.003125 | [+0, +0.00625] | +0.003 | 0.25 | 1 | 3/17/0 |
| `m4_2E_uniform_l0p0dB:pure_regional_pool_vs_tiered_hybrid:completion_rate` | `H2_primary_4x4` | 20 | 0.999 | 0.9979 | +0.001042 | [+0, +0.003125] | +0.001 | 1 | 1 | 1/19/0 |
| `m4_2E_uniform_l0p5dB:tiered_hybrid_vs_pure_per_link:completion_rate` | `H2_primary_4x4` | 20 | 0.9646 | 0.9958 | -0.03125 | [-0.04687, -0.01771] | -0.031 | 0.0002441 | 0.00708 | 0/7/13 |
| `m4_2E_uniform_l0p5dB:tiered_hybrid_vs_pure_global_pool:completion_rate` | `H2_primary_4x4` | 20 | 0.9646 | 0.5427 | +0.4219 | [+0.3844, +0.4563] | +0.777 | 1.907e-06 | 0.0001545 | 20/0/0 |
| `m4_2E_uniform_l0p5dB:tiered_hybrid_vs_pure_regional_pool:completion_rate` | `H2_primary_4x4` | 20 | 0.9646 | 0.8385 | +0.126 | [+0.1021, +0.1479] | +0.150 | 1.907e-06 | 0.0001545 | 20/0/0 |
| `m4_2E_uniform_l0p5dB:tiered_hybrid_vs_pure_per_link:quality_qualified_rate` | `H2_primary_4x4` | 20 | 0.2292 | 0.2896 | -0.06042 | [-0.08021, -0.03958] | -0.209 | 9.537e-05 | 0.002956 | 2/1/17 |
| `m4_2E_uniform_l0p5dB:tiered_hybrid_vs_pure_global_pool:quality_qualified_rate` | `H2_primary_4x4` | 20 | 0.2292 | 0.075 | +0.1542 | [+0.1229, +0.1854] | +2.056 | 1.907e-06 | 0.0001545 | 20/0/0 |
| `m4_2E_uniform_l0p5dB:tiered_hybrid_vs_pure_regional_pool:quality_qualified_rate` | `H2_primary_4x4` | 20 | 0.2292 | 0.124 | +0.1052 | [+0.07917, +0.1323] | +0.849 | 1.907e-06 | 0.0001545 | 20/0/0 |
| `m4_2E_uniform_l0p5dB:tiered_hybrid_vs_pure_per_link:mean_completed_latency_s` | `H2_primary_4x4` | 20 | 0.00168 | 0.001335 | +0.0003456 | [+0.0002621, +0.0004281] | +0.259 | 3.815e-06 | 0.0001545 | 19/0/1 |
| `m4_2E_uniform_l0p5dB:pure_global_pool_vs_pure_per_link:completion_rate` | `H2_primary_4x4` | 20 | 0.5427 | 0.9958 | -0.4531 | [-0.4917, -0.4104] | -0.455 | 1.907e-06 | 0.0001545 | 0/0/20 |
| `m4_2E_uniform_l0p5dB:pure_regional_pool_vs_tiered_hybrid:completion_rate` | `H2_primary_4x4` | 20 | 0.8385 | 0.9646 | -0.126 | [-0.1479, -0.1021] | -0.131 | 1.907e-06 | 0.0001545 | 0/0/20 |
| `m4_2E_uniform_l1p0dB:tiered_hybrid_vs_pure_per_link:completion_rate` | `H2_primary_4x4` | 20 | 0.7875 | 0.9958 | -0.2083 | [-0.2469, -0.1708] | -0.209 | 1.907e-06 | 0.0001545 | 0/0/20 |
| `m4_2E_uniform_l1p0dB:tiered_hybrid_vs_pure_global_pool:completion_rate` | `H2_primary_4x4` | 20 | 0.7875 | 0.1083 | +0.6792 | [+0.6365, +0.7208] | +6.269 | 1.907e-06 | 0.0001545 | 20/0/0 |
| `m4_2E_uniform_l1p0dB:tiered_hybrid_vs_pure_regional_pool:completion_rate` | `H2_primary_4x4` | 20 | 0.7875 | 0.3552 | +0.4323 | [+0.4021, +0.4615] | +1.217 | 1.907e-06 | 0.0001545 | 20/0/0 |
| `m4_2E_uniform_l1p0dB:tiered_hybrid_vs_pure_per_link:quality_qualified_rate` | `H2_primary_4x4` | 20 | 0.1792 | 0.2896 | -0.1104 | [-0.1313, -0.0875] | -0.381 | 7.629e-06 | 0.0002594 | 1/1/18 |
| `m4_2E_uniform_l1p0dB:tiered_hybrid_vs_pure_global_pool:quality_qualified_rate` | `H2_primary_4x4` | 20 | 0.1792 | 0.01875 | +0.1604 | [+0.1292, +0.1917] | +8.556 | 1.907e-06 | 0.0001545 | 20/0/0 |
| `m4_2E_uniform_l1p0dB:tiered_hybrid_vs_pure_regional_pool:quality_qualified_rate` | `H2_primary_4x4` | 20 | 0.1792 | 0.04167 | +0.1375 | [+0.1063, +0.1677] | +3.300 | 1.907e-06 | 0.0001545 | 20/0/0 |
| `m4_2E_uniform_l1p0dB:tiered_hybrid_vs_pure_per_link:mean_completed_latency_s` | `H2_primary_4x4` | 20 | 0.001949 | 0.001335 | +0.0006142 | [+0.0005028, +0.0007181] | +0.460 | 3.815e-06 | 0.0001545 | 19/0/1 |
| `m4_2E_uniform_l1p0dB:pure_global_pool_vs_pure_per_link:completion_rate` | `H2_primary_4x4` | 20 | 0.1083 | 0.9958 | -0.8875 | [-0.9083, -0.8656] | -0.891 | 1.907e-06 | 0.0001545 | 0/0/20 |
| `m4_2E_uniform_l1p0dB:pure_regional_pool_vs_tiered_hybrid:completion_rate` | `H2_primary_4x4` | 20 | 0.3552 | 0.7875 | -0.4323 | [-0.4615, -0.4021] | -0.549 | 1.907e-06 | 0.0001545 | 0/0/20 |
| `m4_2E_uniform_l1p5dB:tiered_hybrid_vs_pure_per_link:completion_rate` | `H2_loss_sweep` | 12 | 0.6233 | 0.9931 | -0.3698 | [-0.4184, -0.3229] | -0.372 | 0.0004883 | 0.01709 | 0/0/12 |
| `m4_2E_uniform_l1p5dB:tiered_hybrid_vs_pure_global_pool:completion_rate` | `H2_loss_sweep` | 12 | 0.6233 | 0.02604 | +0.5972 | [+0.5469, +0.6493] | +22.933 | 0.0004883 | 0.01709 | 12/0/0 |
| `m4_2E_uniform_l1p5dB:tiered_hybrid_vs_pure_regional_pool:completion_rate` | `H2_loss_sweep` | 12 | 0.6233 | 0.1267 | +0.4965 | [+0.4462, +0.5486] | +3.918 | 0.0004883 | 0.01709 | 12/0/0 |
| `m4_2E_uniform_l1p5dB:tiered_hybrid_vs_pure_per_link:quality_qualified_rate` | `H2_loss_sweep` | 12 | 0.1684 | 0.2986 | -0.1302 | [-0.151, -0.1076] | -0.436 | 0.0004883 | 0.01709 | 0/0/12 |
| `m4_2E_uniform_l1p5dB:tiered_hybrid_vs_pure_global_pool:quality_qualified_rate` | `H2_loss_sweep` | 12 | 0.1684 | 0.005208 | +0.1632 | [+0.1198, +0.2066] | +31.333 | 0.0004883 | 0.01709 | 12/0/0 |
| `m4_2E_uniform_l1p5dB:tiered_hybrid_vs_pure_regional_pool:quality_qualified_rate` | `H2_loss_sweep` | 12 | 0.1684 | 0.02431 | +0.1441 | [+0.1059, +0.1806] | +5.929 | 0.0004883 | 0.01709 | 12/0/0 |
| `m4_2E_uniform_l1p5dB:tiered_hybrid_vs_pure_per_link:mean_completed_latency_s` | `H2_loss_sweep` | 12 | 0.001997 | 0.001344 | +0.0006528 | [+0.0004805, +0.0008319] | +0.486 | 0.0004883 | 0.01709 | 12/0/0 |
| `m4_2E_uniform_l1p5dB:pure_global_pool_vs_pure_per_link:completion_rate` | `H2_loss_sweep` | 12 | 0.02604 | 0.9931 | -0.967 | [-0.9792, -0.9549] | -0.974 | 0.0004883 | 0.01709 | 0/0/12 |
| `m4_2E_uniform_l1p5dB:pure_regional_pool_vs_tiered_hybrid:completion_rate` | `H2_loss_sweep` | 12 | 0.1267 | 0.6233 | -0.4965 | [-0.5486, -0.4462] | -0.797 | 0.0004883 | 0.01709 | 0/0/12 |
| `m4_2E_zipf_1.5_l0p0dB:tiered_hybrid_vs_pure_per_link:completion_rate` | `H2_primary_4x4` | 20 | 0.9979 | 0.9875 | +0.01042 | [+0.002083, +0.02083] | +0.011 | 0.07812 | 1 | 6/13/1 |
| `m4_2E_zipf_1.5_l0p0dB:tiered_hybrid_vs_pure_global_pool:completion_rate` | `H2_primary_4x4` | 20 | 0.9979 | 0.9979 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/20/0 |
| `m4_2E_zipf_1.5_l0p0dB:tiered_hybrid_vs_pure_regional_pool:completion_rate` | `H2_primary_4x4` | 20 | 0.9979 | 0.9979 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/20/0 |
| `m4_2E_zipf_1.5_l0p0dB:tiered_hybrid_vs_pure_per_link:quality_qualified_rate` | `H2_primary_4x4` | 20 | 0.4427 | 0.2573 | +0.1854 | [+0.1406, +0.2354] | +0.721 | 1.907e-06 | 0.0001545 | 20/0/0 |
| `m4_2E_zipf_1.5_l0p0dB:tiered_hybrid_vs_pure_global_pool:quality_qualified_rate` | `H2_primary_4x4` | 20 | 0.4427 | 0.4354 | +0.007292 | [-0.01979, +0.03438] | +0.017 | 0.8077 | 1 | 8/6/6 |
| `m4_2E_zipf_1.5_l0p0dB:tiered_hybrid_vs_pure_regional_pool:quality_qualified_rate` | `H2_primary_4x4` | 20 | 0.4427 | 0.4531 | -0.01042 | [-0.03021, +0.009375] | -0.023 | 0.3013 | 1 | 5/8/7 |
| `m4_2E_zipf_1.5_l0p0dB:tiered_hybrid_vs_pure_per_link:mean_completed_latency_s` | `H2_primary_4x4` | 20 | 0.001057 | 0.001638 | -0.0005806 | [-0.0006531, -0.0005128] | -0.354 | 1.907e-06 | 0.0001545 | 0/0/20 |
| `m4_2E_zipf_1.5_l0p0dB:pure_global_pool_vs_pure_per_link:completion_rate` | `H2_primary_4x4` | 20 | 0.9979 | 0.9875 | +0.01042 | [+0.002083, +0.02083] | +0.011 | 0.07812 | 1 | 6/13/1 |
| `m4_2E_zipf_1.5_l0p0dB:pure_regional_pool_vs_tiered_hybrid:completion_rate` | `H2_primary_4x4` | 20 | 0.9979 | 0.9979 | +0 | [+0, +0] | +0.000 | 1 | 1 | 0/20/0 |
| `m4_2E_zipf_1.5_l0p25dB:tiered_hybrid_vs_pure_per_link:completion_rate` | `H2_loss_sweep` | 20 | 0.9979 | 0.9875 | +0.01042 | [+0.002083, +0.02083] | +0.011 | 0.07812 | 0.3125 | 6/13/1 |
| `m4_2E_zipf_1.5_l0p25dB:tiered_hybrid_vs_pure_global_pool:completion_rate` | `H2_loss_sweep` | 20 | 0.9979 | 0.9156 | +0.08229 | [+0.05625, +0.1135] | +0.090 | 3.815e-06 | 0.000164 | 19/1/0 |
| `m4_2E_zipf_1.5_l0p25dB:tiered_hybrid_vs_pure_regional_pool:completion_rate` | `H2_loss_sweep` | 20 | 0.9979 | 0.9865 | +0.01146 | [+0.005208, +0.01771] | +0.012 | 0.003906 | 0.02344 | 9/11/0 |
| `m4_2E_zipf_1.5_l0p25dB:tiered_hybrid_vs_pure_per_link:quality_qualified_rate` | `H2_loss_sweep` | 20 | 0.3187 | 0.2573 | +0.06146 | [+0.03229, +0.09375] | +0.239 | 0.000267 | 0.009613 | 16/1/3 |
| `m4_2E_zipf_1.5_l0p25dB:tiered_hybrid_vs_pure_global_pool:quality_qualified_rate` | `H2_loss_sweep` | 20 | 0.3187 | 0.1458 | +0.1729 | [+0.1385, +0.2094] | +1.186 | 1.907e-06 | 8.583e-05 | 20/0/0 |
| `m4_2E_zipf_1.5_l0p25dB:tiered_hybrid_vs_pure_regional_pool:quality_qualified_rate` | `H2_loss_sweep` | 20 | 0.3187 | 0.2104 | +0.1083 | [+0.075, +0.1427] | +0.515 | 2.67e-05 | 0.000988 | 18/1/1 |
| `m4_2E_zipf_1.5_l0p25dB:tiered_hybrid_vs_pure_per_link:mean_completed_latency_s` | `H2_loss_sweep` | 20 | 0.001346 | 0.001638 | -0.0002916 | [-0.0003762, -0.0002066] | -0.178 | 1.335e-05 | 0.0005341 | 1/0/19 |
| `m4_2E_zipf_1.5_l0p25dB:pure_global_pool_vs_pure_per_link:completion_rate` | `H2_loss_sweep` | 20 | 0.9156 | 0.9875 | -0.07187 | [-0.09792, -0.04896] | -0.073 | 7.629e-06 | 0.0003128 | 0/2/18 |
| `m4_2E_zipf_1.5_l0p25dB:pure_regional_pool_vs_tiered_hybrid:completion_rate` | `H2_loss_sweep` | 20 | 0.9865 | 0.9979 | -0.01146 | [-0.01771, -0.005208] | -0.011 | 0.003906 | 0.02344 | 0/11/9 |
| `m4_2E_zipf_1.5_l0p5dB:tiered_hybrid_vs_pure_per_link:completion_rate` | `H2_primary_4x4` | 20 | 0.9854 | 0.9875 | -0.002083 | [-0.01146, +0.007292] | -0.002 | 0.7869 | 1 | 5/7/8 |
| `m4_2E_zipf_1.5_l0p5dB:tiered_hybrid_vs_pure_global_pool:completion_rate` | `H2_primary_4x4` | 20 | 0.9854 | 0.5229 | +0.4625 | [+0.4208, +0.5083] | +0.884 | 1.907e-06 | 0.0001545 | 20/0/0 |
| `m4_2E_zipf_1.5_l0p5dB:tiered_hybrid_vs_pure_regional_pool:completion_rate` | `H2_primary_4x4` | 20 | 0.9854 | 0.8365 | +0.149 | [+0.1052, +0.2] | +0.178 | 1.907e-06 | 0.0001545 | 20/0/0 |
| `m4_2E_zipf_1.5_l0p5dB:tiered_hybrid_vs_pure_per_link:quality_qualified_rate` | `H2_primary_4x4` | 20 | 0.2469 | 0.2573 | -0.01042 | [-0.04169, +0.02292] | -0.040 | 0.5509 | 1 | 6/2/12 |
| `m4_2E_zipf_1.5_l0p5dB:tiered_hybrid_vs_pure_global_pool:quality_qualified_rate` | `H2_primary_4x4` | 20 | 0.2469 | 0.08021 | +0.1667 | [+0.1375, +0.1979] | +2.078 | 1.907e-06 | 0.0001545 | 20/0/0 |
| `m4_2E_zipf_1.5_l0p5dB:tiered_hybrid_vs_pure_regional_pool:quality_qualified_rate` | `H2_primary_4x4` | 20 | 0.2469 | 0.1187 | +0.1281 | [+0.09792, +0.1615] | +1.079 | 1.907e-06 | 0.0001545 | 20/0/0 |
| `m4_2E_zipf_1.5_l0p5dB:tiered_hybrid_vs_pure_per_link:mean_completed_latency_s` | `H2_primary_4x4` | 20 | 0.00166 | 0.001638 | +2.186e-05 | [-8.727e-05, +0.0001273] | +0.013 | 0.6477 | 1 | 12/0/8 |
| `m4_2E_zipf_1.5_l0p5dB:pure_global_pool_vs_pure_per_link:completion_rate` | `H2_primary_4x4` | 20 | 0.5229 | 0.9875 | -0.4646 | [-0.5156, -0.4177] | -0.470 | 1.907e-06 | 0.0001545 | 0/0/20 |
| `m4_2E_zipf_1.5_l0p5dB:pure_regional_pool_vs_tiered_hybrid:completion_rate` | `H2_primary_4x4` | 20 | 0.8365 | 0.9854 | -0.149 | [-0.2, -0.1052] | -0.151 | 1.907e-06 | 0.0001545 | 0/0/20 |
| `m4_2E_zipf_1.5_l1p0dB:tiered_hybrid_vs_pure_per_link:completion_rate` | `H2_primary_4x4` | 20 | 0.8646 | 0.9875 | -0.1229 | [-0.1708, -0.08333] | -0.124 | 3.815e-06 | 0.0001545 | 0/1/19 |
| `m4_2E_zipf_1.5_l1p0dB:tiered_hybrid_vs_pure_global_pool:completion_rate` | `H2_primary_4x4` | 20 | 0.8646 | 0.1135 | +0.751 | [+0.7021, +0.7938] | +6.615 | 1.907e-06 | 0.0001545 | 20/0/0 |
| `m4_2E_zipf_1.5_l1p0dB:tiered_hybrid_vs_pure_regional_pool:completion_rate` | `H2_primary_4x4` | 20 | 0.8646 | 0.3 | +0.5646 | [+0.5312, +0.5958] | +1.882 | 1.907e-06 | 0.0001545 | 20/0/0 |
| `m4_2E_zipf_1.5_l1p0dB:tiered_hybrid_vs_pure_per_link:quality_qualified_rate` | `H2_primary_4x4` | 20 | 0.1833 | 0.2573 | -0.07396 | [-0.1063, -0.04062] | -0.287 | 0.0008507 | 0.02297 | 3/0/17 |
| `m4_2E_zipf_1.5_l1p0dB:tiered_hybrid_vs_pure_global_pool:quality_qualified_rate` | `H2_primary_4x4` | 20 | 0.1833 | 0.01458 | +0.1688 | [+0.1438, +0.1948] | +11.571 | 1.907e-06 | 0.0001545 | 20/0/0 |
| `m4_2E_zipf_1.5_l1p0dB:tiered_hybrid_vs_pure_regional_pool:quality_qualified_rate` | `H2_primary_4x4` | 20 | 0.1833 | 0.04792 | +0.1354 | [+0.1135, +0.1594] | +2.826 | 1.907e-06 | 0.0001545 | 20/0/0 |
| `m4_2E_zipf_1.5_l1p0dB:tiered_hybrid_vs_pure_per_link:mean_completed_latency_s` | `H2_primary_4x4` | 20 | 0.002202 | 0.001638 | +0.0005636 | [+0.0004218, +0.0007033] | +0.344 | 1.907e-05 | 0.0006294 | 18/0/2 |
| `m4_2E_zipf_1.5_l1p0dB:pure_global_pool_vs_pure_per_link:completion_rate` | `H2_primary_4x4` | 20 | 0.1135 | 0.9875 | -0.874 | [-0.8948, -0.8521] | -0.885 | 1.907e-06 | 0.0001545 | 0/0/20 |
| `m4_2E_zipf_1.5_l1p0dB:pure_regional_pool_vs_tiered_hybrid:completion_rate` | `H2_primary_4x4` | 20 | 0.3 | 0.8646 | -0.5646 | [-0.5958, -0.5312] | -0.653 | 1.907e-06 | 0.0001545 | 0/0/20 |
| `m4_2E_zipf_1.5_l1p5dB:tiered_hybrid_vs_pure_per_link:completion_rate` | `H2_loss_sweep` | 12 | 0.6615 | 0.9861 | -0.3247 | [-0.3819, -0.2708] | -0.329 | 0.0004883 | 0.01709 | 0/0/12 |
| `m4_2E_zipf_1.5_l1p5dB:tiered_hybrid_vs_pure_global_pool:completion_rate` | `H2_loss_sweep` | 12 | 0.6615 | 0.02083 | +0.6406 | [+0.5816, +0.6979] | +30.750 | 0.0004883 | 0.01709 | 12/0/0 |
| `m4_2E_zipf_1.5_l1p5dB:tiered_hybrid_vs_pure_regional_pool:completion_rate` | `H2_loss_sweep` | 12 | 0.6615 | 0.1128 | +0.5486 | [+0.4965, +0.599] | +4.862 | 0.0004883 | 0.01709 | 12/0/0 |
| `m4_2E_zipf_1.5_l1p5dB:tiered_hybrid_vs_pure_per_link:quality_qualified_rate` | `H2_loss_sweep` | 12 | 0.151 | 0.2639 | -0.1128 | [-0.1476, -0.07813] | -0.428 | 0.0004883 | 0.01709 | 0/0/12 |
| `m4_2E_zipf_1.5_l1p5dB:tiered_hybrid_vs_pure_global_pool:quality_qualified_rate` | `H2_loss_sweep` | 12 | 0.151 | 0.005208 | +0.1458 | [+0.1267, +0.1649] | +28.000 | 0.0004883 | 0.01709 | 12/0/0 |
| `m4_2E_zipf_1.5_l1p5dB:tiered_hybrid_vs_pure_regional_pool:quality_qualified_rate` | `H2_loss_sweep` | 12 | 0.151 | 0.01736 | +0.1337 | [+0.1111, +0.1562] | +7.700 | 0.0004883 | 0.01709 | 12/0/0 |
| `m4_2E_zipf_1.5_l1p5dB:tiered_hybrid_vs_pure_per_link:mean_completed_latency_s` | `H2_loss_sweep` | 12 | 0.002321 | 0.001647 | +0.0006735 | [+0.0004581, +0.0008822] | +0.409 | 0.0004883 | 0.01709 | 12/0/0 |
| `m4_2E_zipf_1.5_l1p5dB:pure_global_pool_vs_pure_per_link:completion_rate` | `H2_loss_sweep` | 12 | 0.02083 | 0.9861 | -0.9653 | [-0.9861, -0.941] | -0.979 | 0.0004883 | 0.01709 | 0/0/12 |
| `m4_2E_zipf_1.5_l1p5dB:pure_regional_pool_vs_tiered_hybrid:completion_rate` | `H2_loss_sweep` | 12 | 0.1128 | 0.6615 | -0.5486 | [-0.599, -0.4965] | -0.829 | 0.0004883 | 0.01709 | 0/0/12 |
| `m8_2E_hotspot_4core_l0p5dB:tiered_hybrid_vs_pure_per_link:completion_rate` | `H2_scale_8x8` | 12 | 0.9722 | 0.9844 | -0.01215 | [-0.02431, -0.001736] | -0.012 | 0.0625 | 0.1875 | 1/6/5 |
| `m8_2E_hotspot_4core_l0p5dB:tiered_hybrid_vs_pure_global_pool:completion_rate` | `H2_scale_8x8` | 12 | 0.9722 | 0.2622 | +0.7101 | [+0.6719, +0.7483] | +2.709 | 0.0004883 | 0.01758 | 12/0/0 |
| `m8_2E_hotspot_4core_l0p5dB:tiered_hybrid_vs_pure_regional_pool:completion_rate` | `H2_scale_8x8` | 12 | 0.9722 | 0.7483 | +0.224 | [+0.1962, +0.2569] | +0.299 | 0.0004883 | 0.01758 | 12/0/0 |
| `m8_2E_hotspot_4core_l0p5dB:tiered_hybrid_vs_pure_per_link:quality_qualified_rate` | `H2_scale_8x8` | 12 | 0.1927 | 0.2257 | -0.03299 | [-0.05556, -0.006944] | -0.146 | 0.06396 | 0.1875 | 2/0/10 |
| `m8_2E_hotspot_4core_l0p5dB:tiered_hybrid_vs_pure_global_pool:quality_qualified_rate` | `H2_scale_8x8` | 12 | 0.1927 | 0.03299 | +0.1597 | [+0.1267, +0.191] | +4.842 | 0.0004883 | 0.01758 | 12/0/0 |
| `m8_2E_hotspot_4core_l0p5dB:tiered_hybrid_vs_pure_regional_pool:quality_qualified_rate` | `H2_scale_8x8` | 12 | 0.1927 | 0.09028 | +0.1024 | [+0.07639, +0.1302] | +1.135 | 0.0004883 | 0.01758 | 12/0/0 |
| `m8_2E_hotspot_4core_l0p5dB:tiered_hybrid_vs_pure_per_link:mean_completed_latency_s` | `H2_scale_8x8` | 12 | 0.00177 | 0.00153 | +0.0002398 | [+0.0001581, +0.0003204] | +0.157 | 0.001465 | 0.01758 | 11/0/1 |
| `m8_2E_hotspot_4core_l0p5dB:pure_global_pool_vs_pure_per_link:completion_rate` | `H2_scale_8x8` | 12 | 0.2622 | 0.9844 | -0.7222 | [-0.7622, -0.6806] | -0.734 | 0.0004883 | 0.01758 | 0/0/12 |
| `m8_2E_hotspot_4core_l0p5dB:pure_regional_pool_vs_tiered_hybrid:completion_rate` | `H2_scale_8x8` | 12 | 0.7483 | 0.9722 | -0.224 | [-0.2569, -0.1962] | -0.230 | 0.0004883 | 0.01758 | 0/0/12 |
| `m8_2E_hotspot_4core_l1p0dB:tiered_hybrid_vs_pure_per_link:completion_rate` | `H2_scale_8x8` | 12 | 0.8576 | 0.9844 | -0.1267 | [-0.1597, -0.09375] | -0.129 | 0.0004883 | 0.01758 | 0/0/12 |
| `m8_2E_hotspot_4core_l1p0dB:tiered_hybrid_vs_pure_global_pool:completion_rate` | `H2_scale_8x8` | 12 | 0.8576 | 0.03993 | +0.8177 | [+0.776, +0.8576] | +20.478 | 0.0004883 | 0.01758 | 12/0/0 |
| `m8_2E_hotspot_4core_l1p0dB:tiered_hybrid_vs_pure_regional_pool:completion_rate` | `H2_scale_8x8` | 12 | 0.8576 | 0.2448 | +0.6128 | [+0.5694, +0.6562] | +2.504 | 0.0004883 | 0.01758 | 12/0/0 |
| `m8_2E_hotspot_4core_l1p0dB:tiered_hybrid_vs_pure_per_link:quality_qualified_rate` | `H2_scale_8x8` | 12 | 0.1389 | 0.2257 | -0.08681 | [-0.1233, -0.05382] | -0.385 | 0.0009766 | 0.01758 | 0/1/11 |
| `m8_2E_hotspot_4core_l1p0dB:tiered_hybrid_vs_pure_global_pool:quality_qualified_rate` | `H2_scale_8x8` | 12 | 0.1389 | 0.006944 | +0.1319 | [+0.1076, +0.1562] | +19.000 | 0.0004883 | 0.01758 | 12/0/0 |
| `m8_2E_hotspot_4core_l1p0dB:tiered_hybrid_vs_pure_regional_pool:quality_qualified_rate` | `H2_scale_8x8` | 12 | 0.1389 | 0.03299 | +0.1059 | [+0.07465, +0.1372] | +3.211 | 0.0004883 | 0.01758 | 12/0/0 |
| `m8_2E_hotspot_4core_l1p0dB:tiered_hybrid_vs_pure_per_link:mean_completed_latency_s` | `H2_scale_8x8` | 12 | 0.002019 | 0.00153 | +0.0004889 | [+0.0003648, +0.0006163] | +0.319 | 0.0004883 | 0.01758 | 12/0/0 |
| `m8_2E_hotspot_4core_l1p0dB:pure_global_pool_vs_pure_per_link:completion_rate` | `H2_scale_8x8` | 12 | 0.03993 | 0.9844 | -0.9444 | [-0.9705, -0.9149] | -0.959 | 0.0004883 | 0.01758 | 0/0/12 |
| `m8_2E_hotspot_4core_l1p0dB:pure_regional_pool_vs_tiered_hybrid:completion_rate` | `H2_scale_8x8` | 12 | 0.2448 | 0.8576 | -0.6128 | [-0.6562, -0.5694] | -0.715 | 0.0004883 | 0.01758 | 0/0/12 |
| `m8_2E_uniform_l0p5dB:tiered_hybrid_vs_pure_per_link:completion_rate` | `H2_scale_8x8` | 12 | 0.9323 | 0.9844 | -0.05208 | [-0.06771, -0.03646] | -0.053 | 0.0009766 | 0.01758 | 0/1/11 |
| `m8_2E_uniform_l0p5dB:tiered_hybrid_vs_pure_global_pool:completion_rate` | `H2_scale_8x8` | 12 | 0.9323 | 0.1753 | +0.7569 | [+0.7188, +0.7917] | +4.317 | 0.0004883 | 0.01758 | 12/0/0 |
| `m8_2E_uniform_l0p5dB:tiered_hybrid_vs_pure_regional_pool:completion_rate` | `H2_scale_8x8` | 12 | 0.9323 | 0.5608 | +0.3715 | [+0.3247, +0.4184] | +0.663 | 0.0004883 | 0.01758 | 12/0/0 |
| `m8_2E_uniform_l0p5dB:tiered_hybrid_vs_pure_per_link:quality_qualified_rate` | `H2_scale_8x8` | 12 | 0.1285 | 0.1389 | -0.01042 | [-0.02604, +0.005208] | -0.075 | 0.1602 | 0.1875 | 4/2/6 |
| `m8_2E_uniform_l0p5dB:tiered_hybrid_vs_pure_global_pool:quality_qualified_rate` | `H2_scale_8x8` | 12 | 0.1285 | 0.008681 | +0.1198 | [+0.09028, +0.1493] | +13.800 | 0.0004883 | 0.01758 | 12/0/0 |
| `m8_2E_uniform_l0p5dB:tiered_hybrid_vs_pure_regional_pool:quality_qualified_rate` | `H2_scale_8x8` | 12 | 0.1285 | 0.05729 | +0.07118 | [+0.04688, +0.09549] | +1.242 | 0.001953 | 0.01758 | 10/2/0 |
| `m8_2E_uniform_l0p5dB:tiered_hybrid_vs_pure_per_link:mean_completed_latency_s` | `H2_scale_8x8` | 12 | 0.002086 | 0.001839 | +0.0002472 | [+0.000175, +0.0003212] | +0.134 | 0.0004883 | 0.01758 | 12/0/0 |
| `m8_2E_uniform_l0p5dB:pure_global_pool_vs_pure_per_link:completion_rate` | `H2_scale_8x8` | 12 | 0.1753 | 0.9844 | -0.809 | [-0.8368, -0.7778] | -0.822 | 0.0004883 | 0.01758 | 0/0/12 |
| `m8_2E_uniform_l0p5dB:pure_regional_pool_vs_tiered_hybrid:completion_rate` | `H2_scale_8x8` | 12 | 0.5608 | 0.9323 | -0.3715 | [-0.4184, -0.3247] | -0.399 | 0.0004883 | 0.01758 | 0/0/12 |
| `m8_2E_uniform_l1p0dB:tiered_hybrid_vs_pure_per_link:completion_rate` | `H2_scale_8x8` | 12 | 0.7778 | 0.9844 | -0.2066 | [-0.2413, -0.1701] | -0.210 | 0.0004883 | 0.01758 | 0/0/12 |
| `m8_2E_uniform_l1p0dB:tiered_hybrid_vs_pure_global_pool:completion_rate` | `H2_scale_8x8` | 12 | 0.7778 | 0.01562 | +0.7622 | [+0.7292, +0.7969] | +48.778 | 0.0004883 | 0.01758 | 12/0/0 |
| `m8_2E_uniform_l1p0dB:tiered_hybrid_vs_pure_regional_pool:completion_rate` | `H2_scale_8x8` | 12 | 0.7778 | 0.1736 | +0.6042 | [+0.5573, +0.6493] | +3.480 | 0.0004883 | 0.01758 | 12/0/0 |
| `m8_2E_uniform_l1p0dB:tiered_hybrid_vs_pure_per_link:quality_qualified_rate` | `H2_scale_8x8` | 12 | 0.1128 | 0.1389 | -0.02604 | [-0.0434, -0.01042] | -0.188 | 0.007812 | 0.03125 | 1/3/8 |
| `m8_2E_uniform_l1p0dB:tiered_hybrid_vs_pure_global_pool:quality_qualified_rate` | `H2_scale_8x8` | 12 | 0.1128 | 0.001736 | +0.1111 | [+0.07986, +0.1406] | +64.000 | 0.0004883 | 0.01758 | 12/0/0 |
| `m8_2E_uniform_l1p0dB:tiered_hybrid_vs_pure_regional_pool:quality_qualified_rate` | `H2_scale_8x8` | 12 | 0.1128 | 0.008681 | +0.1042 | [+0.07465, +0.1337] | +12.000 | 0.0004883 | 0.01758 | 12/0/0 |
| `m8_2E_uniform_l1p0dB:tiered_hybrid_vs_pure_per_link:mean_completed_latency_s` | `H2_scale_8x8` | 12 | 0.00217 | 0.001839 | +0.0003308 | [+0.000222, +0.0004292] | +0.180 | 0.0009766 | 0.01758 | 11/0/1 |
| `m8_2E_uniform_l1p0dB:pure_global_pool_vs_pure_per_link:completion_rate` | `H2_scale_8x8` | 12 | 0.01562 | 0.9844 | -0.9688 | [-0.9826, -0.9549] | -0.984 | 0.0004883 | 0.01758 | 0/0/12 |
| `m8_2E_uniform_l1p0dB:pure_regional_pool_vs_tiered_hybrid:completion_rate` | `H2_scale_8x8` | 12 | 0.1736 | 0.7778 | -0.6042 | [-0.6493, -0.5573] | -0.777 | 0.0004883 | 0.01758 | 0/0/12 |

## Logged Neutral / Negative Contrasts (61 total)

Every neutral, inconclusive, or negative contrast for `tiered_hybrid` (and any cell where `pure_regional_pool` or `pure_per_link` exceeds `tiered_hybrid`) is preserved explicitly in `contrasts.json` (`neg_findings`).
