# Reproduction scope

The 185 selected source files are exact bytes from the December 7 source inventory. Their original path names and SHA-256 are in `ORIGINAL_SOURCE_SHA256.json`. The collection of 166 additional files was checked against its source-package manifest; 160 were included (two documented changes), and six were omitted. See `PACKAGING_CHANGES.tsv` and `EXCLUDED_INPUTS.tsv`. No estimates, model fits, thresholds, or original code were changed.

## Reproduction levels

| Level | Result in the packaging environment |
| --- | --- |
| Original Figure 2–4 read-only data checks | 3 passed |
| Other original figure/table read-only entry points tested | 18 stopped on missing pinned historical inputs |
| Portable rendering from supplied output data (Figures 2–7 and S1–S6) | 12/12 completed in preview mode (02 and 07 exported full formats) |
| Portable Word table formatting (Tables 1–2 and S1–S9) | 11/11 completed; not a page-by-page Word layout acceptance |
| End-to-end from authorized raw survey files, model refitting and validation | Not run |
| Live Stage 41 service | Not rerun here; original recorded local software tests are separate |

The portable renderer for Figures 2–4 uses the original `load` checks and original `draw` functions. The renderer for Figures 5–6 and S1–S6 uses the original drawing functions with archived final plotting tables and, where possible, original validation functions. Figure 7 uses the original screenshot builder. This is presentation-level reproduction, not new statistical inference. The table formatter calls the original document-formatting functions on archived final table aggregates. S9 is explicitly labeled as historical; its values are unchanged. Output hashes need not equal historical PDFs or Word files because runtime/fonts and metadata may differ.

The author-local browser interpreter and executable fields were removed from the shared `Final_Web_Acceptance.json`. The archived acceptance counts, output hashes, and live-value records were retained. The private Figure 7 freeze manifest was not included because the public asset set is intentionally incomplete and includes the sanitized acceptance report. The original local freeze is not changed.

## Original workflows

| Workflow | Entry points | Required additional inputs |
| --- | --- | --- |
| Raw import, harmonization, cohort construction | Stages 01–10 | Authorized survey files, original analysis contracts and run-specific configurations |
| Model development | Stages 11–24 and extensions | Harmonized cohorts, grouped fold plans, full model dependencies |
| Temporal / cross-national evaluation | Stages 25–37 | Frozen estimators, validation data, survey design and signed contracts |
| Independent R and sensitivity analyses | Stages 38–40 and correction support | Historical input manifests, corrected analysis artifacts, original R survey environment |
| Research web implementation | Stage 41 and final visual application | Stage41H local release, approved data and fitted models |

Use `STAGE_INDEX.txt` to locate the original scripts. Consult their command-line documentation and source before invoking them. The current version includes dependent scripts with historical exact path and hash requirements; do not substitute reconstructed files for pinned original evidence. The list `KNOWN_EXTERNAL_DEPENDENCIES.tsv` is a static reference, not a complete dependency solver. Use `Original_Entrypoint_Checks.json` to see the actual first blockers for the original graph/table entry points.

`requirements-figures.txt` is for tested figure and table formatting. Root `requirements.txt` is an original Stage 01 requirements file. `requirements-stage18.txt` and `requirements-tested.txt` have historical scopes; the Python/R snapshots in `environment/` are not confirmed to match the final full runtime. The older root launcher and version manifest were excluded because they did not reflect the current project. Full data-to-model portability needs additional work and access to original inputs; no claim of full reproduction is made here.

## Stage 42 software reproduction

Stage 42 adds historical launcher copies, Linux ARM64 environment records and private-runtime verification evidence. See [deployment notes](../../docs/STAGE42_DEPLOYMENT.md) for tested scope and required private assets. The full original data-to-model workflow still requires authorized inputs.
