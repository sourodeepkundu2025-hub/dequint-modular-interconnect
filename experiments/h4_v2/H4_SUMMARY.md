# H4 Confirmation Summary — Multi-Channel WiNoC Crossover Phase Map (`EC-1`, `EC-3`) & Physical Feasibility Envelope (`EC-6`)

- **Study ID:** `H4_WINOC_CROSSOVER_AND_ENVELOPE`
- **Kill Criterion (`KILL-DEQ-04`):** `passed = True`
- **Resource Leaks:** `0` | **Max `16×16` Events:** `256,270` (`< 300,000` enforced)
- **QPU Jobs Submitted:** `0` (`qpu_jobs_submitted = 0`)
- **Formal Sign Reversal (Quantum Gate Latency):** `True` (Holm-confirmed: `True`)
- **Formal Sign Reversal (Classical Control + QEC Msg Latency):** `True` (Holm-confirmed: `True`)

## 1. Frozen Dev-Phase Parameter Selection (`DEV_SEEDS = 1001..1010`)
- Selected `8×8` hop threshold: `d* = 3` (best Dev arm: `hybrid_c8_d3`)
- Analytical scaling threshold law (`EC-1`): `4×4 C=8 -> d*=2`, `8×8 C=8 -> d*=2`, `16×16 C=8 -> d*=5`, `16×16 C=16 -> d*=3`

## 2. Paired Regime Crossover Phase Map (`EC-3`, Candidate minus `wired_xy`)

Negative latency delta (`< 0`) favors the WiNoC/hybrid arm; positive delta (`> 0`) favors `wired_xy`.

| Cell | Arm (`A` vs `wired_xy`) | `n` | Quantum Gate $\Delta$ (µs) [95% CI] | Holm $p$ | Classical Msg $\Delta$ (ns) [95% CI] | Holm $p$ | Quantum Regime |
| :--- | :--- | :-: | :---: | :---: | :---: | :---: | :---: |
| `c05_4x4_20khz_1hop` | `winoc_1ch_all` | 20 | +0.9376 [+0.7952, +1.0365] | 6.485e-05 | +18.12 [+17.75, +18.52] | 5.531e-05 | `wired_dominant` |
| `c05_4x4_2mhz_1hop` | `winoc_1ch_all` | 20 | +0.5280 [+0.5005, +0.5567] | 5.531e-05 | +19.85 [+19.53, +20.19] | 5.531e-05 | `wired_dominant` |
| `m4_2mhz_bg0` | `winoc_1ch_all` | 20 | +0.5910 [+0.5418, +0.6353] | 5.531e-05 | +20.69 [+20.36, +20.99] | 5.531e-05 | `wired_dominant` |
| `m4_2mhz_bg0` | `winoc_fdma_4` | 20 | +0.1717 [+0.1614, +0.1816] | 5.531e-05 | +5.47 [+5.36, +5.58] | 5.531e-05 | `wired_dominant` |
| `m4_2mhz_bg0` | `winoc_fdma_8` | 20 | +0.0816 [+0.0771, +0.0862] | 5.531e-05 | +2.51 [+2.46, +2.57] | 5.531e-05 | `wired_dominant` |
| `m4_2mhz_bg0` | `winoc_cdma_4` | 20 | +0.4637 [+0.4113, +0.5084] | 5.531e-05 | +17.37 [+17.32, +17.42] | 5.531e-05 | `wired_dominant` |
| `m4_2mhz_bg0` | `hybrid_plane_sep_fdma4` | 20 | -0.0029 [-0.0100, +0.0106] | 0.007812 | -0.42 [-0.44, -0.39] | 5.531e-05 | `inconclusive` |
| `m4_2mhz_bg0` | `hybrid_plane_sep_fdma8` | 20 | -0.0081 [-0.0153, +0.0054] | 0.007812 | -0.66 [-0.69, -0.63] | 5.531e-05 | `inconclusive` |
| `m4_2mhz_bg50k` | `winoc_1ch_all` | 20 | +0.6871 [+0.6312, +0.7406] | 5.531e-05 | +41.60 [+40.83, +42.52] | 5.531e-05 | `wired_dominant` |
| `m4_2mhz_bg50k` | `hybrid_plane_sep_fdma4` | 20 | -0.0023 [-0.0094, +0.0113] | 0.007812 | -3.41 [-3.54, -3.29] | 5.531e-05 | `inconclusive` |
| `m4_2mhz_bg50k` | `hybrid_plane_sep_fdma8` | 20 | -0.0082 [-0.0155, +0.0054] | 0.007812 | -5.78 [-6.01, -5.58] | 5.531e-05 | `inconclusive` |
| `m8_2mhz_bg50k` | `winoc_1ch_all` | 20 | +5.7100 [+5.4354, +6.0228] | 5.531e-05 | +256.35 [+250.20, +263.35] | 5.531e-05 | `wired_dominant` |
| `m8_2mhz_bg50k` | `winoc_fdma_4` | 20 | +1.1921 [+1.1180, +1.2937] | 5.531e-05 | +2.79 [+1.71, +3.77] | 0.003136 | `wired_dominant` |
| `m8_2mhz_bg50k` | `winoc_fdma_8` | 20 | +0.5775 [+0.5392, +0.6252] | 5.531e-05 | -35.87 [-38.37, -33.58] | 5.531e-05 | `wired_dominant` |
| `m8_2mhz_bg50k` | `winoc_cdma_4` | 20 | +0.8931 [+0.8228, +0.9913] | 5.531e-05 | +15.44 [+15.12, +15.75] | 5.531e-05 | `wired_dominant` |
| `m8_2mhz_bg50k` | `hybrid_plane_sep_fdma4` | 20 | +0.0062 [+0.0035, +0.0088] | 0.007812 | -31.82 [-33.54, -30.23] | 5.531e-05 | `wired_dominant` |
| `m8_2mhz_bg50k` | `hybrid_plane_sep_fdma8` | 20 | -0.0263 [-0.0286, -0.0243] | 5.531e-05 | -51.10 [-53.79, -48.62] | 5.531e-05 | `winoc_dominant` |
| `m8_2mhz_bg50k` | `hybrid_plane_sep_fdma16` | 20 | -0.0354 [-0.0380, -0.0330] | 5.531e-05 | -60.70 [-63.88, -57.77] | 5.531e-05 | `winoc_dominant` |
| `m8_2mhz_bg100k_central` | `hybrid_plane_sep_fdma8` | 12 | -0.0283 [-0.0311, -0.0259] | 0.007812 | -76.80 [-79.92, -73.50] | 0.005371 | `winoc_dominant` |
| `m8_2mhz_bg100k_central` | `hybrid_plane_sep_fdma16` | 12 | -0.0371 [-0.0402, -0.0343] | 0.007812 | -91.11 [-94.80, -87.19] | 0.005371 | `winoc_dominant` |
| `m8_2mhz_bg100k_quadrant` | `hybrid_plane_sep_fdma8` | 12 | -0.0229 [-0.0242, -0.0215] | 0.007812 | -6.74 [-7.00, -6.47] | 0.005371 | `winoc_dominant` |
| `m16_2mhz_bg0` | `winoc_1ch_all` | 12 | +35.0817 [+33.5902, +36.4867] | 0.007812 | +433.24 [+412.36, +451.04] | 0.005371 | `wired_dominant` |
| `m16_2mhz_bg0` | `hybrid_plane_sep_fdma8` | 12 | +0.0118 [+0.0079, +0.0162] | 0.007812 | -0.02 [-0.09, +0.05] | 0.3804 | `wired_dominant` |
| `m16_2mhz_bg0` | `hybrid_plane_sep_fdma16` | 12 | -0.0341 [-0.0396, -0.0281] | 0.007812 | -0.97 [-1.09, -0.84] | 0.005371 | `winoc_dominant` |
| `m16_2mhz_bg50k` | `winoc_1ch_all` | 12 | +60.3564 [+58.2691, +62.5653] | 0.007812 | +1593.17 [+1555.01, +1636.83] | 0.005371 | `wired_dominant` |
| `m16_2mhz_bg50k` | `winoc_fdma_8` | 12 | +4.8358 [+4.5584, +5.1281] | 0.007812 | -307.44 [-324.11, -290.81] | 0.005371 | `wired_dominant` |
| `m16_2mhz_bg50k` | `hybrid_plane_sep_fdma8_d2` | 12 | +0.0892 [+0.0624, +0.1091] | 0.007812 | -341.82 [-357.72, -326.14] | 0.005371 | `wired_dominant` |
| `m16_2mhz_bg50k` | `hybrid_plane_sep_fdma8` | 12 | +0.0167 [-0.0055, +0.0342] | 0.06396 | -380.24 [-397.83, -362.85] | 0.005371 | `inconclusive` |
| `m16_2mhz_bg50k` | `hybrid_plane_sep_fdma16` | 12 | -0.0483 [-0.0731, -0.0321] | 0.007812 | -441.84 [-462.16, -421.77] | 0.005371 | `winoc_dominant` |

## 3. First-Principles Physical Feasibility Envelope (`EC-6`, `TRL <= 4`)

- Exact unit conversion enforced: `UM2_PER_MM2 = 1,000,000.0` (`24 × 600 µm² = 0.0144 mm²`).
- Exact superconducting Al Cooper-pair breaking threshold: `2 Δ_Al / h = 87.05 GHz`.

### 3.1 Silicon-Photonic BSM & Optical-Switch Routed Die Area (Nominal, `S_total = E` and `S_total = 2E`)

| Mesh (`N`, `E`) | Budget `S` | `pure_per_link` (mm²) | `tiered_hybrid` (mm², `k_max`) | `pure_regional_pool` (mm², `k_max`) | `pure_global_pool` (mm², `k_max`, Reticle?) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `4×4` (`N=16`, `E=24`) | `1E=24` | 0.122 | 3.482 (`k=3`) | 3.482 (`k=3`) | 6.602 (`k=5`, `True`) |
| `4×4` (`N=16`, `E=24`) | `2E=48` | 0.245 | 3.605 (`k=3`) | 9.845 (`k=4`) | 16.085 (`k=6`, `True`) |
| `8×8` (`N=64`, `E=112`) | `1E=112` | 0.571 | 17.131 (`k=3`) | 17.131 (`k=3`) | 44.251 (`k=7`, `True`) |
| `8×8` (`N=64`, `E=112`) | `2E=224` | 1.142 | 17.702 (`k=3`) | 47.702 (`k=4`) | 101.942 (`k=8`, `True`) |
| `16×16` (`N=256`, `E=480`) | `1E=480` | 2.448 | 74.208 (`k=3`) | 74.208 (`k=3`) | 247.248 (`k=9`, `True`) |
| `16×16` (`N=256`, `E=480`) | `2E=960` | 4.896 | 76.656 (`k=3`) | 206.016 (`k=4`) | 552.096 (`k=10`, `True`) |
| `32×32` (`N=1024`, `E=1984`) | `1E=1984` | 10.118 | 307.478 (`k=3`) | 307.478 (`k=3`) | 1260.038 (`k=11`, `False`) |
| `32×32` (`N=1024`, `E=1984`) | `2E=3968` | 20.237 | 317.597 (`k=3`) | 853.037 (`k=4`) | 2758.157 (`k=12`, `False`) |

### 3.2 Multi-Stage Cryogenic Thermal Power Budget (`krinner2019epjqt`, Nominal, `tiered_hybrid S=2E`, `C=8`)

| Mesh | Staging Configuration | `20 mK` Load (`cap=15 µW`) | `1 K` Load (`cap=30 mW`) | `4 K` Load (`cap=1.5 W`) | Feasible? | `N_max (4 K / 20 mK)` |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| `4×4` | `4K_piezo` | 6.40 µW (0.43×) | 0.90 mW (0.03×) | 0.038 W (0.03×) | `True` | `1233 / 37` |
| `4×4` | `4K_piezo_1K_photonic_plane` | 0.80 µW (0.05×) | 0.90 mW (0.03×) | 0.038 W (0.03×) | `True` | `1233 / 300` |
| `4×4` | `20mK_rf_rejected` | 28006.40 µW (1867.09×) | 0.90 mW (0.03×) | 0.010 W (0.01×) | `False` | `2142 / 0` |
| `4×4` | `20mK_thermo_optic_rejected` | 560000.80 µW (37333.39×) | 0.90 mW (0.03×) | 0.038 W (0.03×) | `False` | `1233 / 0` |
| `8×8` | `4K_piezo` | 30.80 µW (2.05×) | 3.65 mW (0.12×) | 0.143 W (0.10×) | `False` | `1193 / 31` |
| `8×8` | `4K_piezo_1K_photonic_plane` | 3.20 µW (0.21×) | 3.68 mW (0.12×) | 0.143 W (0.10×) | `True` | `1193 / 300` |
| `8×8` | `20mK_rf_rejected` | 100030.80 µW (6668.72×) | 3.65 mW (0.12×) | 0.043 W (0.03×) | `False` | `2142 / 0` |
| `8×8` | `20mK_thermo_optic_rejected` | 2760003.20 µW (184000.21×) | 3.65 mW (0.12×) | 0.143 W (0.10×) | `False` | `1193 / 0` |
| `16×16` | `4K_piezo` | 132.40 µW (8.83×) | 14.72 mW (0.49×) | 0.564 W (0.38×) | `False` | `1033 / 29` |
| `16×16` | `4K_piezo_1K_photonic_plane` | 12.80 µW (0.85×) | 14.84 mW (0.49×) | 0.564 W (0.38×) | `True` | `1033 / 300` |
| `16×16` | `20mK_rf_rejected` | 388132.40 µW (25875.49×) | 14.72 mW (0.49×) | 0.176 W (0.12×) | `False` | `2142 / 0` |
| `16×16` | `20mK_thermo_optic_rejected` | 11960012.80 µW (797334.19×) | 14.72 mW (0.49×) | 0.564 W (0.38×) | `False` | `1033 / 0` |
| `32×32` | `4K_piezo` | 546.80 µW (36.45×) | 59.14 mW (1.97×) | 2.250 W (1.50×) | `False` | `393 / 28` |
| `32×32` | `4K_piezo_1K_photonic_plane` | 51.20 µW (3.41×) | 59.63 mW (1.99×) | 2.250 W (1.50×) | `False` | `393 / 300` |
| `32×32` | `20mK_rf_rejected` | 1540546.80 µW (102703.12×) | 59.14 mW (1.97×) | 0.710 W (0.47×) | `False` | `2142 / 0` |
| `32×32` | `20mK_thermo_optic_rejected` | 49560051.20 µW (3304003.41×) | 59.14 mW (1.97×) | 2.250 W (1.50×) | `False` | `393 / 0` |

### 3.3 Cryogenic RF / EMI Isolation Margin (`separation = 10 mm`, Nominal `75 dB` Shielding)

| Band | Carrier (GHz) | Sub-Gap (`< 87.05 GHz`)? | Effective Path Loss (dB) | Leaked at `20 mK` (dBm) | AC Stark Upper Bound (Hz) | Shielding Compliant? |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `60GHz_subgap` | 60.0 | `True` | 22.01 | -107.01 | 0.529 | `True` |
| `140GHz_supergap` | 140.0 | `False` | 29.37 | -114.37 | 0.040 | `False` |

## 4. Preserved Negative Findings (`NEG-H4-*`)

- **`NEG-H4-01` (`EC-3`):** *Single-channel all-traffic token radio loses across all mesh scales* — Routing 1-hop Barrett-Kok heralds through a single shared token ring (winoc_1ch_all) degrades quantum gate latency across 4x4, 8x8, and 16x16 meshes.
- **`NEG-H4-02` (`EC-3`):** *Multi-channel FDMA/CDMA without local-wired herald plane separation loses on quantum latency* — Without keeping 1-hop heralds on local edge wires (winoc_fdma / winoc_cdma), radio MAC and startup overhead on frequent d=1 heralds outweighs multi-hop savings on quantum gate latency.
- **`NEG-H4-03` (`EC-3`):** *Unscaled hop threshold d*=2 at 16x16 with C=8 underperforms wired XY on quantum latency* — At N=256 and C=8 (ring size M_ch=32), fixed d*=2 routes short d=2..4 hops onto radio (delta=+0.0892 us vs wired_xy); raising d* to the analytical threshold d*=5 or increasing C to 16 is required to achieve negative quantum latency delta.
- **`NEG-H4-04` (`EC-6`):** *20 mK active cryo-RF, 20 mK thermo-optic switches, and 32x32 single-cryostat scaling are thermally infeasible* — Active WiNoC transceivers at 20 mK exceed the 15 uW nominal mixing-chamber cooling budget by >1,800x; thermo-optic heaters (5 mW/cell) exceed 20 mK by >37,000x; scaling beyond 4x4 requires thermally staging photonic BSMs and piezo/EO switches at the 1 K still stage, and 32x32 (N=1024) exceeds single-cryostat limits.
