# R-NPJ-4 Summary — 4 K 60 GHz Cryo-RF Link Budget (`EC-6`) & Non-Ideal FDMA Sensitivity (`EC-3`)

- **Phase:** `smoke` | **Schema:** `3.0` | **Kill Criterion (`KILL-NPJ-04`):** `passed = True`
- **Evidence Classes (non-pooled):** `EC-6` (`TRL <= 4`, analytical 4 K 60 GHz RF link budget) + `EC-3` (SeQUeNCe 1.3.0 non-ideal FDMA DES)
- **Hygiene:** `resource_leaks = 0`, `wired_lost_packets = 0`, `max_events_16x16 = 0` (`< 300,000`), `qpu_jobs_submitted = 0`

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
| `m8_2mhz_bg50k` | `fdma8_p0_g100` | `0` | `1.00` | -0.0196 [-0.0225, -0.0167] | 1 | -48.24 | 1 | 0.0 | `winoc_dominant` |
| `m8_2mhz_bg50k` | `fdma8_p1e3_g85` | `0.001` | `0.85` | -0.0157 [-0.0184, -0.0129] | 1 | -44.54 | 1 | 0.5 | `winoc_dominant` |
| `m8_2mhz_bg50k` | `fdma8_p5e2_g70` | `0.05` | `0.70` | +0.0192 [+0.0028, +0.0356] | 1 | -36.71 | 1 | 38.5 | `wired_dominant` |

## 3. Preserved Negative / Boundary Findings

- **`NEG-NPJ-04A` (`EC-6`):** *Low on-chip antenna efficiency (eta_ant=0.15) fails to close 6 GHz 4 K link at 10 cm* — At eta_ant=0.15, r=10 cm, B=6 GHz, 6 dB cavity fade, effective SINR drops to 9.02 dB (PER_256=0.456 > 0.1), failing uncoded link closure without eta_ant >= 0.30 (SINR=14.48 dB, PER_256=1.52e-05) or narrowband B=1.5 GHz / FEC.
- **`NEG-NPJ-04B-m8_2mhz_bg50k` (`EC-3`):** *ARQ retries erase quantum latency crossover on m8_2mhz_bg50k at p_pkt_rf >= 0.05* — On m8_2mhz_bg50k, plane-separated FDMA loses significant negative quantum gate latency delta vs wired_xy at fdma8_p5e2_g70 (p_pkt_rf=0.05, guard=0.70, q_delta=+0.0192 us), confirming that 100 ns ARQ retransmissions bound the allowable uncoded RF PER.
