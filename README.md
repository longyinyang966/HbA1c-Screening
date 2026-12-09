# HbA1c screening — NHANES × KNHANES

Reviewer repository candidate, December 2026. Prediction of concurrent laboratory HbA1c ≥5.7% and fixed-capacity testing prioritization. Research only; not a validated clinical tool.

## Start here

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r research/requirements-figures.txt
python run.py check
python run.py figures
python run.py tables
```

Default rendering output is a new directory outside the repository. These commands use archived aggregate data, not model refitting. `python run.py status` describes the actual capabilities. `python release.py check` verifies the release allowlist. `python release.py raw-check` optionally checks locally obtained survey files against the supplied source-archive hashes without exporting records.

## Repository map

| Location | Purpose |
|---|---|
| [research/13_Code_and_Environment](research/13_Code_and_Environment/) | Original analysis and web prototype source |
| [research/00_Project_Management](research/00_Project_Management/) | Selected model registers and routing configuration |
| [research/07_Statistical_Results](research/07_Statistical_Results/) | Selected corrected and reporting-level aggregate results |
| [research/09_Final_Figures_and_Tables](research/09_Final_Figures_and_Tables/) | 12 PDF figures, table and figure source data |
| [research/16_Figure_and_Table_Code](research/16_Figure_and_Table_Code/) | Original figure and table code |
| [submission](submission/) | 11 author-supplied Word tables (four updated Dec 9, S1 subsequently corrected); Figure 1 editable Draw.io source |
| [data](data/) | Data-access guidance and 43 raw-file fingerprints; no microdata |
| [research/environment](research/environment/) | Historical and December 9 installed Python/R/browser version snapshots |
| [docs](docs/) | Current verification scope and release checklist |

The historical inner paths are deliberately preserved to avoid breaking scientific code. Its original README and status reports remain as historical packaging records, superseded for current inventory and verification scope by [this status](docs/REPRODUCTION_STATUS.md).

## Additional original-code checks (2026-12-08)

69 exact historical CSV/JSON reference inputs have been restored at the paths required by the unchanged original scripts. Run `python run.py original-check` for the 19 aggregate-input original-code checks. Table 1 and Table S1 need controlled participant-level data and contracts; their portable archived-aggregate outputs remain available via `python run.py tables`. The earlier 21-script audit gave 19 PASS, 2 blocked. This is not end-to-end model reproduction. The original inner manifest is archived in `docs/REPOSITORY_MANIFEST_20261208_HISTORICAL.json`; the active inner manifest reflects the December 9 table and figure updates; `python release.py check` validates the expanded release.

See [recovered inputs](docs/RECOVERED_REFERENCE_INPUTS.tsv) and [verification summary](docs/2026-12-08_VERIFICATION_SUMMARY.json). `release.py stage` stages **only** the exact manifest files (including the individually allowed recovered reference inputs) and verifies Git index hashes; it never commits or pushes. Do not use a blanket `git add -f`.

## Scientific reproduction

The completed original analyses and historical verification are not rerun as part of packaging. Original code retains fixed run IDs and private input contracts. The author's local early-data adapter ran Stage 01–07 successfully, but is not part of this curated release. Full independently runnable data-to-model reproduction from a fresh checkout is not established. See [historical dependencies](research/docs/KNOWN_EXTERNAL_DEPENDENCIES.tsv), [stage index](research/docs/STAGE_INDEX.txt) and [data access](data/README.md). No training, validation or statistics command is advertised as ready.

## Web research prototype

The original source is included, but the live service needs the authorized Stage 41H runtime, fitted models and approved web assets. Figure 7 is reproduced from archived screenshots; the recorded 409/409 software tests are not clinical validation. Table S9 describes historical tests separately. No live public service is included.

See [Stage 41 local and offline instructions](docs/STAGE41_REPRODUCTION.md): 270 offline browser checks were independently replayed; exact HTML and all three report SHA-256 matched. The private assets ZIP is intentionally not distributed in this repository. The author also verified a private cache-excluded Korean inference candidate: three matching historical development probability fingerprints and 18 synthetic tests, with 28 cache files excluded. The [report](docs/KR_Inference_Check_20261208_155850_569451.json) and [preparation tool](tools/prepare_kr_inference_private.py) are included; no model binaries or private web assets are shipped. Full live web service with the reduced candidate is not verified.

## Release status

Private reviewer candidate only. Before any public push, the authors must confirm distribution rights, choose a license, supply citation metadata and review final manuscript/Figure 1. See [release checklist](docs/RELEASE_CHECKLIST.md). Use `release.py export --output PATH` to create an exact allowlisted copy outside this working repository; this does not publish anything. Never upload the entire local working tree.

## December 9 presentation update

Tables S1, S2, S4 and S9 use the author's revised scripts and Word files; the aggregate renderer now calls the new display-only paths. In the first December 9 update, all scientific CSVs remained unchanged. The editable Figure 1 source is now included at `research/09_Final_Figures_and_Tables/01_Main_Figures/figure1.drawio`; the earlier WebP remains a raster draft, not a verified export of that design. See [revision notes](docs/2026-12-09_UPDATE.md) and [environment snapshots](research/environment/2026-12-09/README.md).

## December 9 follow-up: Figure 2 and Table S1

Figure 2 changes `Primary` to `Focal` only; original aggregate inputs and caption are unchanged. The author-supplied S1 correction reports positive-weight historical NHANES frame counts and zero-weight exclusions; final analytic samples and model results are unchanged. The full S1 source retains its original-input requirements, and the aggregate renderer calls its formatter directly. See [follow-up record](docs/2026-12-09_FIGURE_TABLE_SYNC.md). Figure 1 editable source remains included; final export has not been supplied.

## December 9 historical-weight reporting correction (later update)

The author-approved reporting overlay `20261209T091731_490693Z` supplies the current Figure 6, Table 2, Table S5 and Table S7. The three canonical submission Word files are updated; Figure 6 PDF and alternate formats reside in `research/09_Final_Figures_and_Tables`. Use the individual `Figure_06_Caption.txt`, not the older combined legend. Historical scientific freezes, old Stage 39 reference inputs and original model estimates are retained. The updated renderers for these four items call the original pinned aggregate loaders and require the exact author reporting approval record. No participant-level data or refitting is included. The overlay approval does not authorize publication. Figure 1 final export is still pending.


## Current Figure 1 replacement

The author replaced the earlier raster draft with `submission/figure_1.drawio`. The retired WebP is excluded from the current release. The editable source under research contains exactly the same bytes as the submission copy. Earlier references to the WebP are historical only. A matching final PDF or raster export and distribution authorization remain pending.

Current editable source SHA-256: `193214c416c725d90f62200f1da7b8bd08d721b57dc4873aabe84a0951d04f6e`.
