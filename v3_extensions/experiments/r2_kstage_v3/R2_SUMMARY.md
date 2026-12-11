# R-NPJ-2 Confirmatory Study Summary (EXP-NPJ-02): Equal-Capacity k-Stage & Tile-Size Crossover Scaling

- **Evidence Classes (Strictly Non-Pooled):** `EC-1` (exact rectangular-tile radix staircase & dual-arm loss bounds) + `EC-3` (equal-capacity $S_{\text{total}}=2E$ SeQUeNCe 1.3.0 Timeline sweep).
- **Kill Criterion (`KILL-NPJ-02`):** `passed = True` | `bsm_conservation_100pct = True` | `zero_resource_leaks = True`.

## EC-1 Exact Rectangular-Tile Radix Staircase (`S_total = 2E`)

| Mesh | Geometry | Architecture | Clusters K | max M_c | max S_c | Exact k_stages | Dual-Arm Coeff (2k) |
| :---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| `4x4` | `per_link` | `pure_per_link` | 24 | 1 | 0 | **0** | 0 |
| `4x4` | `1x2` | `tiered_hybrid` | 8 | 4 | 4 | **2** | 4 |
| `4x4` | `2x2` | `tiered_hybrid` | 4 | 8 | 8 | **3** | 6 |
| `4x4` | `2x4` | `tiered_hybrid` | 2 | 14 | 14 | **4** | 8 |
| `4x4` | `4x4_global_tiered` | `tiered_hybrid` | 1 | 24 | 24 | **5** | 10 |
| `4x4` | `pure_global_pool` | `pure_global_pool` | 1 | 24 | 48 | **6** | 12 |
| `8x8` | `per_link` | `pure_per_link` | 112 | 1 | 0 | **0** | 0 |
| `8x8` | `1x2` | `tiered_hybrid` | 32 | 4 | 4 | **2** | 4 |
| `8x8` | `2x2` | `tiered_hybrid` | 16 | 8 | 8 | **3** | 6 |
| `8x8` | `2x4` | `tiered_hybrid` | 8 | 16 | 16 | **4** | 8 |
| `8x8` | `4x4` | `tiered_hybrid` | 4 | 32 | 32 | **5** | 10 |
| `8x8` | `4x8` | `tiered_hybrid` | 2 | 60 | 60 | **6** | 12 |
| `8x8` | `global_tiered` | `tiered_hybrid` | 1 | 112 | 112 | **7** | 14 |
| `8x8` | `pure_global_pool` | `pure_global_pool` | 1 | 112 | 224 | **8** | 16 |

## EC-3 Empirical Crossover Curves vs `per_link` (`quality_qualified_rate` & `mean_completed_latency_s`)

| Metric | Mesh | Skew | Geometry | k_stages | Status | Delta @ 0 dB | l_stage* (dB/stage) | L_sw,arm* (dB/arm) | L_sw,2arm* (dB dual) |
| :--- | :---: | :--- | :--- | ---: | :--- | ---: | ---: | ---: | ---: |
| `quality_qualified_rate` | `4x4` | `uniform` | `1x2` | 2 | `crossed` | +0.04063 | 0.2717 | 0.5435 | 1.0870 |
| `quality_qualified_rate` | `4x4` | `uniform` | `2x2` | 3 | `crossed` | +0.05104 | 0.1887 | 0.5661 | 1.1323 |
| `quality_qualified_rate` | `4x4` | `uniform` | `2x4` | 4 | `crossed` | +0.04792 | 0.1536 | 0.6143 | 1.2286 |
| `quality_qualified_rate` | `4x4` | `uniform` | `4x4_global_tiered` | 5 | `crossed` | +0.06146 | 0.1618 | 0.8088 | 1.6176 |
| `quality_qualified_rate` | `4x4` | `uniform` | `pure_global_pool` | 6 | `crossed` | +0.07083 | 0.0761 | 0.4567 | 0.9134 |
| `quality_qualified_rate` | `4x4` | `zipf_1.5` | `1x2` | 2 | `crossed` | +0.1417 | 0.4755 | 0.9510 | 1.9020 |
| `quality_qualified_rate` | `4x4` | `zipf_1.5` | `2x2` | 3 | `crossed` | +0.1854 | 0.4571 | 1.3714 | 2.7429 |
| `quality_qualified_rate` | `4x4` | `zipf_1.5` | `2x4` | 4 | `crossed` | +0.175 | 0.3237 | 1.2947 | 2.5895 |
| `quality_qualified_rate` | `4x4` | `zipf_1.5` | `4x4_global_tiered` | 5 | `crossed` | +0.1615 | 0.2357 | 1.1786 | 2.3571 |
| `quality_qualified_rate` | `4x4` | `zipf_1.5` | `pure_global_pool` | 6 | `crossed` | +0.1781 | 0.1204 | 0.7225 | 1.4451 |
| `quality_qualified_rate` | `8x8` | `uniform` | `1x2` | 2 | `crossed` | +0.01042 | 0.3000 | 0.6000 | 1.2000 |
| `quality_qualified_rate` | `8x8` | `uniform` | `2x2` | 3 | `crossed` | +0.01042 | 0.1833 | 0.5500 | 1.1000 |
| `quality_qualified_rate` | `8x8` | `uniform` | `2x4` | 4 | `crossed` | +0.01736 | 0.1364 | 0.5455 | 1.0909 |
| `quality_qualified_rate` | `8x8` | `uniform` | `4x4` | 5 | `crossed` | +0.01562 | 0.1227 | 0.6136 | 1.2273 |
| `quality_qualified_rate` | `8x8` | `uniform` | `4x8` | 6 | `crossed` | +0.01389 | 0.1000 | 0.6000 | 1.2000 |
| `quality_qualified_rate` | `8x8` | `uniform` | `global_tiered` | 7 | `crossed` | +0.008681 | 0.0937 | 0.6562 | 1.3125 |
| `quality_qualified_rate` | `8x8` | `uniform` | `pure_global_pool` | 8 | `crossed` | +0.006944 | 0.0158 | 0.1263 | 0.2526 |
| `quality_qualified_rate` | `8x8` | `zipf_1.5` | `1x2` | 2 | `crossed` | +0.08333 | 0.6250 | 1.2500 | 2.5000 |
| `quality_qualified_rate` | `8x8` | `zipf_1.5` | `2x2` | 3 | `crossed` | +0.1007 | 0.4571 | 1.3714 | 2.7429 |
| `quality_qualified_rate` | `8x8` | `zipf_1.5` | `2x4` | 4 | `crossed` | +0.1042 | 0.3400 | 1.3600 | 2.7200 |
| `quality_qualified_rate` | `8x8` | `zipf_1.5` | `4x4` | 5 | `crossed` | +0.1059 | 0.2763 | 1.3816 | 2.7632 |
| `quality_qualified_rate` | `8x8` | `zipf_1.5` | `4x8` | 6 | `crossed` | +0.1181 | 0.2118 | 1.2706 | 2.5412 |
| `quality_qualified_rate` | `8x8` | `zipf_1.5` | `global_tiered` | 7 | `crossed` | +0.1111 | 0.1936 | 1.3551 | 2.7103 |
| `quality_qualified_rate` | `8x8` | `zipf_1.5` | `pure_global_pool` | 8 | `crossed` | +0.08854 | 0.0715 | 0.5720 | 1.1439 |
| `mean_completed_latency_s` | `4x4` | `uniform` | `1x2` | 2 | `crossed` | +0.0001445 | 0.2543 | 0.5086 | 1.0173 |
| `mean_completed_latency_s` | `4x4` | `uniform` | `2x2` | 3 | `crossed` | +0.0001908 | 0.2192 | 0.6577 | 1.3154 |
| `mean_completed_latency_s` | `4x4` | `uniform` | `2x4` | 4 | `crossed` | +0.0002047 | 0.1559 | 0.6237 | 1.2474 |
| `mean_completed_latency_s` | `4x4` | `uniform` | `4x4_global_tiered` | 5 | `crossed` | +0.0002172 | 0.1321 | 0.6604 | 1.3209 |
| `mean_completed_latency_s` | `4x4` | `uniform` | `pure_global_pool` | 6 | `crossed` | +0.0002537 | 0.0648 | 0.3889 | 0.7778 |
| `mean_completed_latency_s` | `4x4` | `zipf_1.5` | `1x2` | 2 | `crossed` | +0.0005022 | 0.4979 | 0.9958 | 1.9915 |
| `mean_completed_latency_s` | `4x4` | `zipf_1.5` | `2x2` | 3 | `crossed` | +0.0005806 | 0.4807 | 1.4420 | 2.8840 |
| `mean_completed_latency_s` | `4x4` | `zipf_1.5` | `2x4` | 4 | `crossed` | +0.0005825 | 0.3596 | 1.4385 | 2.8771 |
| `mean_completed_latency_s` | `4x4` | `zipf_1.5` | `4x4_global_tiered` | 5 | `crossed` | +0.000573 | 0.2625 | 1.3123 | 2.6246 |
| `mean_completed_latency_s` | `4x4` | `zipf_1.5` | `pure_global_pool` | 6 | `crossed` | +0.0005785 | 0.1209 | 0.7256 | 1.4512 |
| `mean_completed_latency_s` | `8x8` | `uniform` | `1x2` | 2 | `crossed` | +1.232e-05 | 0.0324 | 0.0648 | 0.1296 |
| `mean_completed_latency_s` | `8x8` | `uniform` | `2x2` | 3 | `crossed` | +1.737e-05 | 0.0391 | 0.1172 | 0.2345 |
| `mean_completed_latency_s` | `8x8` | `uniform` | `2x4` | 4 | `crossed` | +2.797e-05 | 0.0357 | 0.1426 | 0.2852 |
| `mean_completed_latency_s` | `8x8` | `uniform` | `4x4` | 5 | `crossed` | +3.517e-05 | 0.0414 | 0.2069 | 0.4137 |
| `mean_completed_latency_s` | `8x8` | `uniform` | `4x8` | 6 | `crossed` | +3.73e-05 | 0.0337 | 0.2019 | 0.4039 |
| `mean_completed_latency_s` | `8x8` | `uniform` | `global_tiered` | 7 | `crossed` | +3.798e-05 | 0.0288 | 0.2016 | 0.4032 |
| `mean_completed_latency_s` | `8x8` | `uniform` | `pure_global_pool` | 8 | `never_beats_per_link` | -1.314e-05 | None | None | None |
| `mean_completed_latency_s` | `8x8` | `zipf_1.5` | `1x2` | 2 | `crossed` | +0.0003426 | 0.4603 | 0.9206 | 1.8413 |
| `mean_completed_latency_s` | `8x8` | `zipf_1.5` | `2x2` | 3 | `crossed` | +0.0004042 | 0.3820 | 1.1461 | 2.2922 |
| `mean_completed_latency_s` | `8x8` | `zipf_1.5` | `2x4` | 4 | `crossed` | +0.0004108 | 0.2898 | 1.1590 | 2.3181 |
| `mean_completed_latency_s` | `8x8` | `zipf_1.5` | `4x4` | 5 | `crossed` | +0.0004126 | 0.2225 | 1.1126 | 2.2252 |
| `mean_completed_latency_s` | `8x8` | `zipf_1.5` | `4x8` | 6 | `crossed` | +0.0004324 | 0.1961 | 1.1769 | 2.3538 |
| `mean_completed_latency_s` | `8x8` | `zipf_1.5` | `global_tiered` | 7 | `crossed` | +0.0004211 | 0.1763 | 1.2342 | 2.4684 |
| `mean_completed_latency_s` | `8x8` | `zipf_1.5` | `pure_global_pool` | 8 | `crossed` | +0.0003873 | 0.0600 | 0.4798 | 0.9597 |

## EC-3 Summary Grid (`zipf_1.5`, Mean Quality-Qualified Rate % & Mean Latency ms)

| Mesh | Geometry | k | 0.00 dB | 0.15 dB | 0.25 dB | 0.35 dB | 0.50 dB | 0.75 dB | 1.00 dB |
| :---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `4x4` | `per_link` | 0 | 25.7% (1.64ms) | 25.7% (1.64ms) | 25.7% (1.64ms) | 25.7% (1.64ms) | 25.7% (1.64ms) | 25.7% (1.64ms) | 25.7% (1.64ms) |
| `4x4` | `1x2` | 2 | 39.9% (1.14ms) | 33.6% (1.29ms) | 31.5% (1.38ms) | 30.0% (1.46ms) | 24.9% (1.64ms) | 22.9% (1.82ms) | 19.3% (2.07ms) |
| `4x4` | `2x2` | 3 | 44.3% (1.06ms) | 34.4% (1.22ms) | 31.9% (1.35ms) | 28.3% (1.49ms) | 24.7% (1.66ms) | 20.8% (1.97ms) | 18.3% (2.20ms) |
| `4x4` | `2x4` | 4 | 43.2% (1.06ms) | 33.5% (1.29ms) | 27.2% (1.49ms) | 25.2% (1.62ms) | 20.9% (1.93ms) | 18.4% (2.22ms) | 16.5% (2.25ms) |
| `4x4` | `4x4_global_tiered` | 5 | 41.9% (1.07ms) | 30.1% (1.37ms) | 25.0% (1.61ms) | 22.9% (1.84ms) | 19.5% (2.10ms) | 16.5% (2.27ms) | 14.9% (2.32ms) |
| `4x4` | `pure_global_pool` | 6 | 43.5% (1.06ms) | 21.4% (1.78ms) | 14.6% (2.23ms) | 11.4% (2.65ms) | 8.0% (2.80ms) | 3.3% (2.77ms) | 1.5% (2.90ms) |
| `8x8` | `per_link` | 0 | 22.7% (1.64ms) | 22.7% (1.64ms) | 22.7% (1.64ms) | 22.7% (1.64ms) | 22.7% (1.64ms) | 22.7% (1.64ms) | 22.7% (1.64ms) |
| `8x8` | `1x2` | 2 | 31.1% (1.29ms) | 29.9% (1.41ms) | 27.6% (1.49ms) | 27.4% (1.55ms) | 24.3% (1.67ms) | 21.2% (1.90ms) | 18.1% (2.08ms) |
| `8x8` | `2x2` | 3 | 32.8% (1.23ms) | 29.3% (1.38ms) | 27.8% (1.48ms) | 25.3% (1.59ms) | 21.7% (1.79ms) | 17.2% (2.02ms) | 15.8% (2.12ms) |
| `8x8` | `2x4` | 4 | 33.2% (1.23ms) | 28.5% (1.44ms) | 25.9% (1.57ms) | 22.4% (1.74ms) | 18.6% (1.95ms) | 15.8% (2.13ms) | 13.4% (2.31ms) |
| `8x8` | `4x4` | 5 | 33.3% (1.22ms) | 27.6% (1.48ms) | 23.6% (1.70ms) | 20.3% (1.83ms) | 16.8% (2.07ms) | 13.7% (2.28ms) | 12.5% (2.30ms) |
| `8x8` | `4x8` | 6 | 34.5% (1.20ms) | 26.4% (1.53ms) | 20.5% (1.76ms) | 17.5% (1.96ms) | 15.1% (2.13ms) | 12.0% (2.35ms) | 11.6% (2.23ms) |
| `8x8` | `global_tiered` | 7 | 33.9% (1.22ms) | 25.7% (1.56ms) | 18.9% (1.85ms) | 16.0% (2.08ms) | 14.1% (2.22ms) | 12.2% (2.29ms) | 10.8% (2.30ms) |
| `8x8` | `pure_global_pool` | 8 | 31.6% (1.25ms) | 13.0% (2.22ms) | 7.6% (2.77ms) | 5.4% (2.93ms) | 3.5% (2.79ms) | 1.9% (2.97ms) | 0.0% (2.75ms) |

## Logged Neutral / Negative Contrasts (154 total)

Every stage-loss / uniform-traffic regime where fixed `per_link` BSMs tie or outperform tiled/global pooling is preserved explicitly in `contrasts.json` (`neg_findings`).
