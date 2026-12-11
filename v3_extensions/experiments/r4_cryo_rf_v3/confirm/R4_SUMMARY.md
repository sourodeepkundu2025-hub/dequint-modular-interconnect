# R-NPJ-4 Summary — 4 K 60 GHz Cryo-RF Link Budget (`EC-6`) & Non-Ideal FDMA Sensitivity (`EC-3`)

- **Phase:** `confirm` | **Schema:** `3.0` | **Kill Criterion (`KILL-NPJ-04`):** `passed = True`
- **Evidence Classes (non-pooled):** `EC-6` (`TRL <= 4`, analytical 4 K 60 GHz RF link budget) + `EC-3` (SeQUeNCe 1.3.0 non-ideal FDMA DES)
- **Hygiene:** `resource_leaks = 0`, `wired_lost_packets = 0`, `max_events_16x16 = 256270` (`< 300,000`), `qpu_jobs_submitted = 0`

## 1. First-Principles 4 K 60 GHz Cryo-RF Link Budget (`EC-6`, `TRL <= 4`)

- Exact Callen–Welton noise temperature at `60 GHz, 4.0 K`: **`T_CW = 4.171 K`** (`+0.182 dB` above classical 4 K).
- System noise temperature uses IEEE cryogenic addition `T_sys = T_CW + T_LNA = 34.171 K` (at `T_LNA = 30 K`, `NF_290K = 0.43 dB`).
- Sub-gap carrier check: `60.0 GHz < 87.05 GHz` (`2 Delta_Al / h`), `sub_al_gap = True`.

| Corner (`60 GHz, -10 dBm, 6 dB fade, T_LNA=30 K, B=6 GHz, QPSK, 256 b`) | `eta_ant` | `r` (cm) | `P_RX` (dBm) | Thermal SNR (dB) | Eff. SINR (dB) | EVM (%) | Uncoded BER | `PER_256` | Closes (`<=1e-3`)? |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Nominal midpoint | `0.30` | `5.0` | -64.22 | 21.26 | 18.79 | 11.50 | 1.708e-18 | 4.373e-16 | `True` |
| Failing low-efficiency corner (`NEG-NPJ-04A`) | `0.15` | `10.0` | -76.26 | 9.22 | 9.02 | 35.42 | 2.374e-03 | 4.558e-01 | `False` |
| Minimum closing efficiency at 10 cm | `0.30` | `10.0` | -70.24 | 15.24 | 14.48 | 18.88 | 5.939e-08 | 1.520e-05 | `True` |
| Centritto 2025 cryo-Si benchmark at 10 cm | `0.77` | `10.0` | -62.05 | 23.43 | 19.88 | 10.14 | 3.065e-23 | 7.846e-21 | `True` |

## 2. Non-Ideal Plane-Separated FDMA vs. Wired XY (`EC-3`, Paired Clustered Bootstrap & Holm-Bonferroni)

Negative latency delta (`< 0`) favors plane-separated FDMA; positive delta (`> 0`) favors `wired_xy`.

| Cell | Arm | `p_pkt,RF` | `eta_guard` | Quantum Gate $\Delta$ (µs) [95% CI] | Holm $p$ | Classical Msg $\Delta$ (ns) | Holm $p$ | RF Drops/run | Quantum Regime |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `m16_2mhz_bg50k` | `fdma16_p0_g100` | `0` | `1.00` | -0.0483 [-0.0727, -0.0319] | 0.005859 | -441.84 | 0.005859 | 0.0 | `winoc_dominant` |
| `m16_2mhz_bg50k` | `fdma16_p0_g70` | `0` | `0.70` | -0.0258 [-0.0493, -0.0095] | 0.02051 | -404.65 | 0.005859 | 0.0 | `winoc_dominant` |
| `m16_2mhz_bg50k` | `fdma16_p0_g85` | `0` | `0.85` | -0.0393 [-0.0634, -0.0229] | 0.005859 | -426.53 | 0.005859 | 0.0 | `winoc_dominant` |
| `m16_2mhz_bg50k` | `fdma16_p1e2_g100` | `0.01` | `1.00` | -0.0443 [-0.0682, -0.0280] | 0.005859 | -440.68 | 0.005859 | 49.2 | `winoc_dominant` |
| `m16_2mhz_bg50k` | `fdma16_p1e2_g70` | `0.01` | `0.70` | -0.0218 [-0.0449, -0.0058] | 0.04834 | -403.13 | 0.005859 | 49.2 | `winoc_dominant` |
| `m16_2mhz_bg50k` | `fdma16_p1e2_g85` | `0.01` | `0.85` | -0.0353 [-0.0588, -0.0191] | 0.005859 | -425.22 | 0.005859 | 49.2 | `winoc_dominant` |
| `m16_2mhz_bg50k` | `fdma16_p1e3_g100` | `0.001` | `1.00` | -0.0474 [-0.0719, -0.0311] | 0.005859 | -441.73 | 0.005859 | 5.1 | `winoc_dominant` |
| `m16_2mhz_bg50k` | `fdma16_p1e3_g70` | `0.001` | `0.70` | -0.0249 [-0.0485, -0.0087] | 0.02051 | -404.50 | 0.005859 | 5.1 | `winoc_dominant` |
| `m16_2mhz_bg50k` | `fdma16_p1e3_g85` | `0.001` | `0.85` | -0.0384 [-0.0625, -0.0221] | 0.005859 | -426.40 | 0.005859 | 5.1 | `winoc_dominant` |
| `m16_2mhz_bg50k` | `fdma16_p5e2_g100` | `0.05` | `1.00` | -0.0280 [-0.0507, -0.0110] | 0.03711 | -435.90 | 0.005859 | 251.1 | `winoc_dominant` |
| `m16_2mhz_bg50k` | `fdma16_p5e2_g70` | `0.05` | `0.70` | -0.0050 [-0.0271, +0.0123] | 0.9097 | -396.87 | 0.005859 | 251.1 | `inconclusive` |
| `m16_2mhz_bg50k` | `fdma16_p5e2_g85` | `0.05` | `0.85` | -0.0189 [-0.0413, -0.0017] | 0.1543 | -419.84 | 0.005859 | 251.1 | `winoc_dominant` |
| `m8_2mhz_bg50k` | `fdma8_p0_g100` | `0` | `1.00` | -0.0263 [-0.0285, -0.0243] | 2.289e-05 | -51.10 | 2.289e-05 | 0.0 | `winoc_dominant` |
| `m8_2mhz_bg50k` | `fdma8_p0_g70` | `0` | `0.70` | -0.0156 [-0.0177, -0.0136] | 2.289e-05 | -41.62 | 2.289e-05 | 0.0 | `winoc_dominant` |
| `m8_2mhz_bg50k` | `fdma8_p0_g85` | `0` | `0.85` | -0.0220 [-0.0242, -0.0200] | 2.289e-05 | -47.20 | 2.289e-05 | 0.0 | `winoc_dominant` |
| `m8_2mhz_bg50k` | `fdma8_p1e2_g100` | `0.01` | `1.00` | -0.0235 [-0.0260, -0.0212] | 2.289e-05 | -50.64 | 2.289e-05 | 16.1 | `winoc_dominant` |
| `m8_2mhz_bg50k` | `fdma8_p1e2_g70` | `0.01` | `0.70` | -0.0127 [-0.0153, -0.0103] | 2.289e-05 | -41.09 | 2.289e-05 | 16.1 | `winoc_dominant` |
| `m8_2mhz_bg50k` | `fdma8_p1e2_g85` | `0.01` | `0.85` | -0.0192 [-0.0217, -0.0168] | 2.289e-05 | -46.71 | 2.289e-05 | 16.1 | `winoc_dominant` |
| `m8_2mhz_bg50k` | `fdma8_p1e3_g100` | `0.001` | `1.00` | -0.0262 [-0.0284, -0.0241] | 2.289e-05 | -51.05 | 2.289e-05 | 1.6 | `winoc_dominant` |
| `m8_2mhz_bg50k` | `fdma8_p1e3_g70` | `0.001` | `0.70` | -0.0155 [-0.0176, -0.0135] | 2.289e-05 | -41.56 | 2.289e-05 | 1.6 | `winoc_dominant` |
| `m8_2mhz_bg50k` | `fdma8_p1e3_g85` | `0.001` | `0.85` | -0.0219 [-0.0241, -0.0199] | 2.289e-05 | -47.15 | 2.289e-05 | 1.6 | `winoc_dominant` |
| `m8_2mhz_bg50k` | `fdma8_p5e2_g100` | `0.05` | `1.00` | -0.0130 [-0.0158, -0.0103] | 2.289e-05 | -48.99 | 2.289e-05 | 74.2 | `winoc_dominant` |
| `m8_2mhz_bg50k` | `fdma8_p5e2_g70` | `0.05` | `0.70` | -0.0021 [-0.0050, +0.0009] | 0.2611 | -39.14 | 2.289e-05 | 74.2 | `inconclusive` |
| `m8_2mhz_bg50k` | `fdma8_p5e2_g85` | `0.05` | `0.85` | -0.0086 [-0.0115, -0.0059] | 2.67e-05 | -44.94 | 2.289e-05 | 74.2 | `winoc_dominant` |

## 3. Preserved Negative / Boundary Findings

- **`NEG-NPJ-04A` (`EC-6`):** *Low on-chip antenna efficiency (eta_ant=0.15) fails to close 6 GHz 4 K link at 10 cm* — At eta_ant=0.15, r=10 cm, B=6 GHz, 6 dB cavity fade, effective SINR drops to 9.02 dB (PER_256=0.456 > 0.1), failing uncoded link closure without eta_ant >= 0.30 (SINR=14.48 dB, PER_256=1.52e-05) or narrowband B=1.5 GHz / FEC.
- **`NEG-NPJ-04B-m16_2mhz_bg50k` (`EC-3`):** *ARQ retries erase quantum latency crossover on m16_2mhz_bg50k at p_pkt_rf >= 0.05* — On m16_2mhz_bg50k, plane-separated FDMA loses significant negative quantum gate latency delta vs wired_xy at fdma16_p5e2_g70 (p_pkt_rf=0.05, guard=0.70, q_delta=-0.0050 us), confirming that 100 ns ARQ retransmissions bound the allowable uncoded RF PER.
- **`NEG-NPJ-04B-m8_2mhz_bg50k` (`EC-3`):** *ARQ retries erase quantum latency crossover on m8_2mhz_bg50k at p_pkt_rf >= 0.05* — On m8_2mhz_bg50k, plane-separated FDMA loses significant negative quantum gate latency delta vs wired_xy at fdma8_p5e2_g70 (p_pkt_rf=0.05, guard=0.70, q_delta=-0.0021 us), confirming that 100 ns ARQ retransmissions bound the allowable uncoded RF PER.
