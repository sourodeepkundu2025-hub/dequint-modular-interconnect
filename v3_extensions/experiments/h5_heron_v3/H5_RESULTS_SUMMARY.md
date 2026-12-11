# EXP-DEQ-05 Physical IBM Heron r2 Hardware Summary (`EC-7a`, Superconducting)

- **Backend:** `ibm_kingston` (IBM Heron r2, `v1.0.0`, modality: `superconducting`)
- **Pinned Chain (`7` qubits):** `[110, 109, 108, 107, 106, 105, 117]`
- **Job Receipt Digest (`job_id_sha256`):** `bd32d2e1c98062cec7f731c992240aa2f0d7d887237bcace240d8a757fad38aa` (`qpu_jobs_submitted = 1`)
- **Execution & Quota:** `108` circuits x `1536` shots = `165888` total shots | `actual_qpu_seconds = 46.0 s` (cap `20.0 s`) | quota remaining `508.0 s -> 462.0 s`
- **Interleaving Drift Residual:** `r = -0.040484` (mirror-symmetric Latin-square schedule, exact `0.0` position skew)

## Per-(Arm, Distance) Physical Hardware Metrics

| Arm | $d$ | Hellinger $F_H$ | Ideal Ceiling | Bias-Adj. Ratio | Phase-Sens. $F_H$ | Mean TVD | Pauli MAE |
| :--- | :-: | :-: | :-: | :-: | :-: | :-: | :-: |
| `swap_chain_cnot` | 2 | 0.9766 +/- 0.0243 | 0.9997 | 0.9769 | 0.9828 | 0.0356 | 0.0424 |
| `swap_chain_cnot` | 4 | 0.9529 +/- 0.0457 | 0.9997 | 0.9532 | 0.9628 | 0.0563 | 0.0645 |
| `swap_chain_cnot` | 6 | 0.9550 +/- 0.0421 | 0.9997 | 0.9553 | 0.9632 | 0.0520 | 0.0572 |
| `telegate_cat_dynamic` | 2 | 0.9665 +/- 0.0333 | 0.9997 | 0.9667 | 0.9718 | 0.0528 | 0.0581 |
| `telegate_cat_dynamic` | 4 | 0.9348 +/- 0.0655 | 0.9997 | 0.9351 | 0.9442 | 0.0855 | 0.0886 |
| `telegate_cat_dynamic` | 6 | 0.9303 +/- 0.0696 | 0.9997 | 0.9306 | 0.9424 | 0.0875 | 0.0917 |
| `rendezvous_midpoint_dynamic` | 2 | 0.9648 +/- 0.0359 | 0.9997 | 0.9650 | 0.9719 | 0.0520 | 0.0567 |
| `rendezvous_midpoint_dynamic` | 4 | 0.9388 +/- 0.0560 | 0.9997 | 0.9391 | 0.9511 | 0.0841 | 0.0904 |
| `rendezvous_midpoint_dynamic` | 6 | 0.9206 +/- 0.0792 | 0.9997 | 0.9209 | 0.9415 | 0.0953 | 0.1008 |

## Workload-Clustered Paired Contrasts (20k Bootstrap + Exact Wilcoxon + Holm-Bonferroni)

| Scope | Contrast | Metric | $n$ | Mean A | Mean B | Delta [95% CI] | RoM | Raw $p$ | Holm $p_{\text{fam}}$ | Holm $p_{\text{glob}}$ |
| :--- | :--- | :--- | :-: | :-: | :-: | :---: | :-: | :-: | :-: | :-: |
| `all_d` | `telegate_cat_dynamic` vs `swap_chain_cnot` | `hellinger_fidelity` | 36 | 0.9439 | 0.9615 | -0.0176 [-0.0264, -0.0096] | -1.84% | 2.548e-05 | 5.097e-05 | 0.0005351 |
| `all_d` | `telegate_cat_dynamic` vs `swap_chain_cnot` | `pauli_mae` | 36 | 0.0795 | 0.0547 | +0.0248 [+0.0160, +0.0341] | +45.33% | 1.834e-06 | 5.503e-06 | 4.219e-05 |
| `all_d` | `rendezvous_midpoint_dynamic` vs `swap_chain_cnot` | `hellinger_fidelity` | 36 | 0.9414 | 0.9615 | -0.0201 [-0.0293, -0.0119] | -2.09% | 1.298e-06 | 3.893e-06 | 3.115e-05 |
| `all_d` | `rendezvous_midpoint_dynamic` vs `swap_chain_cnot` | `pauli_mae` | 36 | 0.0826 | 0.0547 | +0.0279 [+0.0163, +0.0414] | +51.10% | 1.454e-05 | 2.909e-05 | 0.00032 |
| `all_d` | `telegate_cat_dynamic` vs `rendezvous_midpoint_dynamic` | `hellinger_fidelity` | 36 | 0.9439 | 0.9414 | +0.0025 [-0.0041, +0.0095] | +0.26% | 0.4601 | 0.4601 | 1 |
| `all_d` | `telegate_cat_dynamic` vs `rendezvous_midpoint_dynamic` | `pauli_mae` | 36 | 0.0795 | 0.0826 | -0.0032 [-0.0127, +0.0059] | -3.82% | 0.8398 | 0.8398 | 1 |
| `d2` | `telegate_cat_dynamic` vs `swap_chain_cnot` | `hellinger_fidelity` | 12 | 0.9665 | 0.9766 | -0.0102 [-0.0185, -0.0030] | -1.04% | 0.009277 | 0.02783 | 0.1577 |
| `d2` | `telegate_cat_dynamic` vs `swap_chain_cnot` | `pauli_mae` | 12 | 0.0581 | 0.0424 | +0.0157 [+0.0069, +0.0249] | +37.03% | 0.009277 | 0.02783 | 0.1577 |
| `d2` | `rendezvous_midpoint_dynamic` vs `swap_chain_cnot` | `hellinger_fidelity` | 12 | 0.9648 | 0.9766 | -0.0119 [-0.0198, -0.0046] | -1.21% | 0.03418 | 0.06836 | 0.4102 |
| `d2` | `rendezvous_midpoint_dynamic` vs `swap_chain_cnot` | `pauli_mae` | 12 | 0.0567 | 0.0424 | +0.0143 [+0.0043, +0.0254] | +33.79% | 0.02441 | 0.04883 | 0.3174 |
| `d2` | `telegate_cat_dynamic` vs `rendezvous_midpoint_dynamic` | `hellinger_fidelity` | 12 | 0.9665 | 0.9648 | +0.0017 [-0.0017, +0.0053] | +0.18% | 0.3804 | 0.3804 | 1 |
| `d2` | `telegate_cat_dynamic` vs `rendezvous_midpoint_dynamic` | `pauli_mae` | 12 | 0.0581 | 0.0567 | +0.0014 [-0.0060, +0.0088] | +2.42% | 0.8984 | 0.8984 | 1 |
| `d4` | `telegate_cat_dynamic` vs `swap_chain_cnot` | `hellinger_fidelity` | 12 | 0.9348 | 0.9529 | -0.0181 [-0.0352, -0.0041] | -1.90% | 0.03418 | 0.06836 | 0.4102 |
| `d4` | `telegate_cat_dynamic` vs `swap_chain_cnot` | `pauli_mae` | 12 | 0.0886 | 0.0645 | +0.0242 [+0.0071, +0.0452] | +37.49% | 0.03418 | 0.1025 | 0.4102 |
| `d4` | `rendezvous_midpoint_dynamic` vs `swap_chain_cnot` | `hellinger_fidelity` | 12 | 0.9388 | 0.9529 | -0.0141 [-0.0216, -0.0069] | -1.48% | 0.002441 | 0.007324 | 0.04883 |
| `d4` | `rendezvous_midpoint_dynamic` vs `swap_chain_cnot` | `pauli_mae` | 12 | 0.0904 | 0.0645 | +0.0260 [+0.0057, +0.0507] | +40.29% | 0.04248 | 0.1025 | 0.4102 |
| `d4` | `telegate_cat_dynamic` vs `rendezvous_midpoint_dynamic` | `hellinger_fidelity` | 12 | 0.9348 | 0.9388 | -0.0040 [-0.0156, +0.0074] | -0.43% | 0.4697 | 0.4697 | 1 |
| `d4` | `telegate_cat_dynamic` vs `rendezvous_midpoint_dynamic` | `pauli_mae` | 12 | 0.0886 | 0.0904 | -0.0018 [-0.0169, +0.0132] | -2.00% | 0.8501 | 0.8501 | 1 |
| `d6` | `telegate_cat_dynamic` vs `swap_chain_cnot` | `hellinger_fidelity` | 12 | 0.9303 | 0.9550 | -0.0247 [-0.0421, -0.0073] | -2.59% | 0.01611 | 0.03223 | 0.2256 |
| `d6` | `telegate_cat_dynamic` vs `swap_chain_cnot` | `pauli_mae` | 12 | 0.0917 | 0.0572 | +0.0345 [+0.0195, +0.0486] | +60.30% | 0.003418 | 0.01025 | 0.06494 |
| `d6` | `rendezvous_midpoint_dynamic` vs `swap_chain_cnot` | `hellinger_fidelity` | 12 | 0.9206 | 0.9550 | -0.0344 [-0.0576, -0.0136] | -3.60% | 0.009277 | 0.02783 | 0.1577 |
| `d6` | `rendezvous_midpoint_dynamic` vs `swap_chain_cnot` | `pauli_mae` | 12 | 0.1008 | 0.0572 | +0.0435 [+0.0199, +0.0708] | +76.11% | 0.003418 | 0.01025 | 0.06494 |
| `d6` | `telegate_cat_dynamic` vs `rendezvous_midpoint_dynamic` | `hellinger_fidelity` | 12 | 0.9303 | 0.9206 | +0.0097 [-0.0057, +0.0259] | +1.06% | 0.2661 | 0.2661 | 1 |
| `d6` | `telegate_cat_dynamic` vs `rendezvous_midpoint_dynamic` | `pauli_mae` | 12 | 0.0917 | 0.1008 | -0.0090 [-0.0314, +0.0123] | -8.97% | 0.7334 | 0.7334 | 1 |
