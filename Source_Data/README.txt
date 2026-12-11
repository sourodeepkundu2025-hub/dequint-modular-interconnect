DEQUINT Source Data Package (Main Figures 3-6 & Supplementary Figures S1-S3)
==============================================================================

All CSV files are exported programmatically from verified confirmation datasets
by manuscript/master/scripts/generate_figures.py with live numerical assertions.

Files:
  - Source_Data_Fig3.csv : Analytical aging boundary, finite-HOM distillation modes,
                           confirmatory goodput & EPR attempts, and robustness.
  - Source_Data_Fig4.csv : Equal-capacity switch-loss sweep, k-stage crossover &
                           invariant arm ceiling, skew bars, and latency-goodput Pareto.
  - Source_Data_Fig5.csv : Symmetric all-to-all KL/BH forced-cut EPR decomposition,
                           MWPM-decoded surface-code LER (d=3,5,7), and seam thresholds.
  - Source_Data_Fig6.csv : Plane-separated FDMA WiNoC crossover, non-ideal RF PER
                           tolerance, 4 K 60 GHz RF link & 1 K cryogenic thermal
                           envelope, Pure-SimPy concordance, and native photonic check.
  - Source_Data_FigS1.csv: Full (V_HOM, p_dark) heatmaps, uniform vs Zipf k=2..8
                           arm ceilings, and switch reconfiguration delay sensitivity.
  - Source_Data_FigS2.csv: Decoded X-memory LER, multi-noise & 4x4 Z thresholds,
                           Timeline 200 kHz vs 2 MHz dephasing, and exact Stim GHZ.
  - Source_Data_FigS3.csv: 4 K 60 GHz SINR contours, cryo-LNA sensitivity, 76-metric
                           Pure-SimPy vs SeQUeNCe parity, and native dark-count check.

Confidence intervals (ci95_lo, ci95_hi) denote 95% workload-clustered bootstrap
intervals for DES metrics and 95% Wilson score intervals for Bernoulli QEC
logical error rates; deterministic analytical/grid rows leave ci95_lo and
ci95_hi blank and store companion metrics in dedicated secondary/extra columns.
- Source_Data_Table_Heron_r2.csv: All 108 counterbalanced interleaved physical superconducting IBM Heron r2 (ibm_kingston, 1,536 shots/circuit, pinned 7-qubit chain [110, 109, 108, 107, 106, 105, 117]) circuit measurements, finite-shot ideal Hellinger ceilings, hardware TVDs, and Pauli expectation errors (strictly segregated on-chip feed-forward domain; job receipt hashed via SHA-256).
