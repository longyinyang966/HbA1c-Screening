HbA1c project — Stage38D / Stage38E (post-hoc exploratory)
========================================================
Installation: put the two .py files together in
13_Code_and_Environment/11_Pipeline_Execution/stages/
Installation procedure: back up and replace only the existing Stage38D and
Stage38E Python scripts and this README. Do not overwrite Stage01–38C,
Stage39, or any historical model, result, approval, or data.
Use the project's existing .venv.

Changes: correct US development parquet path; validate Stage17 approval
using its original status and freeze scope, and validate the historical
approval/manifest links. Stage38E is unchanged, included for replacement.
If a Stage38D/E run contract was previously prepared with an older script,
keep that contract and create a new run after inspection; never edit its hash.

The source pins and known frozen artifact paths were taken from the uploaded
HbA1c_Reviewer_Code_CANDIDATE_v4.zip and the 20261121 aggregate-results archive.
If the current project has moved or modified these approved sources, inspect
and reconcile provenance first; do not remove the SHA gates to force a pass.

Run from the project root (zsh):

STAGE_DIR="13_Code_and_Environment/11_Pipeline_Execution/stages"
D="$STAGE_DIR/Stage 38D_Five_Level_Fixed_Algorithm_Development_and_Freeze.py"
E="$STAGE_DIR/Stage 38E_Five_Level_Domestic_Temporal_Evaluation.py"
.venv/bin/python "$D" --mode selftest
.venv/bin/python "$E" --mode selftest
.venv/bin/python "$D" --mode inspect
.venv/bin/python "$D" --mode prepare

Copy the Stage38D run ID printed by prepare into D_RUN below. Execute each
command separately and continue only after successful exit. Type yes only
after reviewing the contract and limitations when prompted.

D_RUN="REPLACE_WITH_ACTUAL_STAGE38D_RUN_ID"
.venv/bin/python "$D" --mode approve --run-id "$D_RUN"
.venv/bin/python "$D" --mode run --run-id "$D_RUN"
.venv/bin/python "$D" --mode audit --run-id "$D_RUN"
.venv/bin/python "$D" --mode freeze --run-id "$D_RUN"
.venv/bin/python "$D" --mode verify --run-id "$D_RUN"

.venv/bin/python "$E" --mode inspect --d-run-id "$D_RUN"
.venv/bin/python "$E" --mode prepare --d-run-id "$D_RUN"
E_RUN="REPLACE_WITH_ACTUAL_STAGE38E_RUN_ID"
.venv/bin/python "$E" --mode approve --run-id "$E_RUN"
.venv/bin/python "$E" --mode run --run-id "$E_RUN"
.venv/bin/python "$E" --mode audit --run-id "$E_RUN"
.venv/bin/python "$E" --mode freeze --run-id "$E_RUN"
.venv/bin/python "$E" --mode verify --run-id "$E_RUN"

Design and caveats:
- 30 fixed-algorithm source model cells: KR/US x M03/M24/M29 x I3/I5/I7/I9/I10.
- 18 known historical candidates, 12 direct new-fit cells. Actual reuse/refit
  counts depend on local checks. Integrity failure stops; a protocol mismatch
  permits only the predetermined fixed refit. No target-based selection.
- KR uses Stage12; US M03 uses Stage19; US M24/M29 uses Stage12 to match
  Stage24B. In particular US Stage24A I9 complex models use different
  preprocessing and are deliberately not spliced into this new curve.
- M03 fixed C=0.1, l1_ratio=0.5, saga; M24 64 epochs; M29 120 seconds.
  KR M03 is a new prespecified-for-this-addendum reference, not a KR champion.
- 60 domestic evaluation cells (KR2024 and three later US periods), same F4,
  exact survey weights, 4 weighted capacities, 16 DCA thresholds (5% steps).
- No CI/P or claims of statistical rebound at Stage38E. Stage38G must do
  survey-domain paired inference using the signed full-frame source contract.
- Stage38D and Stage38E audit fresh-process prediction replay, not full
  independent training reproduction or independent R statistical inference.
- No modification to historical results. New outputs are run-ID isolated.
- DO NOT upload Stage38D model bundles, development probes, private prediction
  files or F4 paired parquet files. They may include restricted microdata or
  model-internal data. Export only aggregate CSV and non-sensitive QC files.
- If a partial worker fails, preserve its folder/log. Do not delete or edit
  historical artifacts. Resume only completed tasks automatically; partial
  tasks deliberately block until reviewed.

Output folders:
  05_Modeling_and_Validation/Stage38D/<run_id>/
  07_Statistical_Results/Stage38D/<run_id>/Training_Reuse_Inventory.csv
  14_Quality_Control_and_Audit/Stage38D/<run_id>/
  07_Statistical_Results/Stage38E/<run_id>/Local_Five_Level_Performance.csv
  07_Statistical_Results/Stage38E/<run_id>/TopK_Capture.csv
  07_Statistical_Results/Stage38E/<run_id>/DCA_Data.csv
  07_Statistical_Results/Stage38E/<run_id>/Stage38G_Full_Design_Source_Contract.json
  07_Statistical_Results/Stage38E/<run_id>/Private_Predictions/ (LOCAL ONLY)
  14_Quality_Control_and_Audit/Stage38E/<run_id>/

Validation performed when generating these scripts: Python compilation,
structural and synthetic metric checks; actual archived Stage13 M03 backend
synthetic fit/reload for KR and US at I3 and I9. M24/M29 and the original
participant-level data/model artifacts were not executed in this environment.
Local full integration and real-data execution are still required.
