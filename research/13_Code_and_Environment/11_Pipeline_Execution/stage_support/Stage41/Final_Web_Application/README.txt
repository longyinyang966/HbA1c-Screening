HbA1c final visual application — author-selected Visual_UI_Plus

Scope: a local-only research presentation and inference adapter. No new fitting,
statistical inference, participant export, clinical validation, or public release.
The five visual source assets are exact copies of the selected Icon Plus package.
The Stage 41H archive, approved web assets, original service, and model environment
are required and remain in their original locations. Do not move or edit them.
The earlier Presentation_Overlay, Visual_UI and Visual_UI_Plus directories are
left unchanged until author acceptance. Final_Web_Application has no runtime
imports from those three development directories. It still depends on Stage 41H.

From the project root, using the MODEL Python interpreter:
  .venv/bin/python 13_Code_and_Environment/11_Pipeline_Execution/stage_support/Stage41/Final_Web_Application/final_web.py --project-root "$PWD" --serve
Open http://127.0.0.1:8767/ manually (no query). Stop an older 8767 visual process
in its own terminal before startup; do not kill unrelated processes. If approved
8765 is already running it is reused, after checking archive, current environment,
served HTML and readiness. Otherwise the original Stage41H entry is started.
Ctrl+C stops only the final adapter and any upstream that it started itself.

In another terminal, keep the service running and use the same entry with --verify.
It looks for BROWSER_PY or ~/.venvs/HbA1c_Figure7_Browser/bin/python. A previously
installed independent Playwright Python may also be supplied via --browser-python.
The browser executable may be set with --browser-executable. No dependency is
installed by the program. The model environment must not be upgraded.

Acceptance suites: 78 US regression checks (modified from historical 92: retire
15 external fixed-stratum result-cell checks, add one development-reference check,
replace the external table visibility check and bilingual-message expectation);
166 aggregate research checks; 26 layout checks; 77 Korean browser/API checks;
13 live source-transfer/recalibration checks; additional final served UI tests
and real four-panel capture. The original test sources were copied from the
Stage41H archive; the first three suites were retested on the selected visual
composition in the preparation environment, not on the user's live service.
The historical 374 and 8 remain separate; counts can overlap in scope and are not
clinical validation. Newly passed tests are recorded separately, not retroactively
assigned to Stage41H. The live suites are intentionally unclaimed until run.

Evidence: 14_Quality_Control_and_Audit/Stage41/Final_Web_Acceptance/<run_id>/.
A new PRIVATE evidence ZIP is written to Downloads, including failure reports on
blocked/failed verification. Only a full PASS_PENDING_AUTHOR_REVIEW is eligible
for review. Do not publish the ZIP or model binaries. Do not insert a failed run's
screenshot into the manuscript. The Figure_07_Live_Presentation.png is a real
browser view of the chosen final UI, using two distinct hypothetical profiles,
a hypothetical recalibration score, and historical weighted cohort statistics.
The 1440 CSS-pixel viewport is captured with device scale factor 2.
Final Figure 7, updated Table S9 and manuscript are not frozen by this program.
Formal freeze and historical UI archival require subsequent human review of the
local acceptance report and screenshots. Never overwrite the Stage41H manifest.
