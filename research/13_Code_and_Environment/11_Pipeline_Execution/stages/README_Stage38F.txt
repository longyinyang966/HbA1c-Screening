Stage38F — Five-level bidirectional direct transfer (M0)

Install only the Stage38F Python script and this README in the existing stages directory.
Do not replace Stage38D or Stage38E or edit their freeze records.
Requires the exact Stage38D and Stage38E scripts and their verified local evidence chain.

From the project root:
  F="13_Code_and_Environment/11_Pipeline_Execution/stages/Stage 38F_Five_Level_Bidirectional_Transportability.py"
  E_RUN_ID="Stage38E_20261125T100115_582456Z"
  .venv/bin/python "$F" --mode selftest
  .venv/bin/python "$F" --mode inspect --e-run-id "$E_RUN_ID"
  .venv/bin/python "$F" --mode prepare --e-run-id "$E_RUN_ID"
Then use the new run ID printed by prepare for approve, run, audit, freeze and verify.
Approval and freeze require explicit researcher declarations. Do not overwrite approvals.

60 opposite-country evaluation cells: US -> KR2024 (15), KR -> three US cohorts (45).
Frozen source-model preprocessing; raw M0 probabilities only; no training or recalibration.
Same four signed F4 cohorts, metrics, capacity fractions and fixed DCA thresholds as Stage38E.
Outputs: Cross_National_Five_Level_Performance.csv (60), TopK_Capture.csv (240), DCA_Data.csv (960), full-design input contract and private paired predictions. Private files stay local.
All results post hoc. No design-based CIs or P-values in Stage38F. Earlier US cycles are retrospective transfer tests.
AutoGluon optional-backend availability/ensemble composition remains a limitation.

Validation performed on this package: Python AST syntax and synthetic metrics, ID normalization and opposite-country routing selftest. No real project data/models were available to execute local preflight or full transfer here.
