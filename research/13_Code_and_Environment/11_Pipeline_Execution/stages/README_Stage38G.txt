Stage38G — Information gain and non-monotonic response inference
================================================================
Purpose: exploratory survey-design paired inference for the frozen Stage38D,
Stage38E and Stage38F five-level fixed-procedure results. No model fitting,
selection, recalibration or target tuning. Earlier confirmatory conclusions
remain unchanged.

Install this Python script into 13_Code_and_Environment/11_Pipeline_Execution/stages.
Keep the existing Stage38D/E/F scripts unchanged. Use the project's .venv.
Requires the existing Rscript and CRAN survey package on PATH for the
independent Brier audit. The R code is embedded in the Python script.

Run in sequence: --mode selftest; --mode inspect --f-run-id <frozen F run>;
--mode prepare --f-run-id <frozen F run>; then --mode approve --run-id <G run>;
--mode run --run-id <G run>; --mode audit --run-id <G run>; --mode freeze
--run-id <G run>; --mode verify --run-id <G run>. Read the declarations and
approve explicitly. Never delete approvals or overwrite prior run files.
Inspect/prepare reads signed hashes and headers; no Stage38G participant value
parsing before approval. All actual input records remain on the local machine.
The audit's private R temporary file is removed upon normal context exit.

Output under 07_Statistical_Results/Stage38G/<run>:
- Paired_Contrasts.csv: 1800 rows; 300 contrasts each for Brier, AUROC,
  and Top-10%, 20%, 30%, 40% capture. Each metric has 96 adjacent, 60 direct
  cross-minus-local, 96 algorithm gain interactions, 48 cross-minus-local
  gain interactions. Positive Brier gain = improvement, positive cross-minus-
  local Brier = worse imported probabilities. AUROC and capture gain = later
  minus earlier. Family-specific Holm correction across all four targets.
- Joint_Rebound.csv: 72 intersection-union directional Brier tests, Holm over
  all 72. Joint p = max of the two one-sided p values. Includes every triple.
- Cell_Estimates_CI.csv: 720 nominal cell-level estimates and CIs.
- DCA_Paired_Descriptive_CI.csv: 2496 paired nominal CIs; no P values.
- Brier_Decomposition_Calibration.csv: 120 rows, fixed decile-width probability
  bins, within-bin residual retained so decomposition is algebraically exact.
  Grouped calibration/resolution terms are descriptive, not exact unbinned
  calibration error. Existing calibration summaries are carried forward.
- Full_Design_Audit.csv: four aggregate full-frame and F4 design summaries.
- M29_Saved_Artifact_Inventory.csv: ten AutoGluon saved model inventories.
  This does not establish identical candidate search, realised ensemble
  weights, actual membership, or FastAI training-attempt history.

Variance: signed FULL design with zero contribution outside F4; stratified
first-stage PSU Taylor covariance for Brier and DCA, no FPC assumed. Nonlinear
AUROC and capture use stratified delete-one PSU JKn with full-estimate-centered
variance; weighted cutoffs and ties recomputed in every replicate. Approximate
95% t intervals use full design degrees of freedom. Intervals are nominal;
Holm-adjusted P values are family-specific, not global. Zero variance has no P.
Singleton full-frame strata, invalid replicate denominators, source drift,
and discrepancy with frozen metric points stop execution.

Audit independently computes Brier means and covariance using R survey on the
full design (ratio delta method). Other metrics are replayed using the same
Python code, not independently reimplemented in R. Inference is conditional
on fitted models; training variability not included. No causal interpretation,
no population-wide coverage claim, and no equivalence claims.

Delivery verification: Python syntax, synthetic statistical selftest, synthetic
four-target aggregate matrix test with mocked source loaders completed in the
packaging environment. Actual frozen input files and R survey are unavailable
there; real-data execution and independent R audit remain to be performed
locally. Synthetic matrix test is a packaging check, not a real project audit.
