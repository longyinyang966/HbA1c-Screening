# HbA1c screening: NHANES and KNHANES

Research code and archived aggregate results for identifying concurrent HbA1c ≥ 5.7% and prioritizing HbA1c testing under fixed capacity. The study examines how the incremental value of non-laboratory information varies across models, survey periods and populations.

## Reproduce figures and tables

From the repository root:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r research/requirements-figures.txt
python run.py check
python run.py figures
python run.py tables
```

These commands render archived aggregate results in a separate output directory. For the available original-code checks, use `python run.py original-check`; for the supported reproduction modes, use `python run.py status`. The December 8 original-code audit recorded 19 successful checks; two additional entry points require controlled inputs. These results are distinct from a full data-to-model rerun.

## Repository contents

| Path | Contents |
|---|---|
| `research/00_Project_Management/` | Selected model registers and analysis configuration |
| `research/07_Statistical_Results/` | Archived statistical outputs |
| `research/09_Final_Figures_and_Tables/` | Reference figures, source tables and legends |
| `research/13_Code_and_Environment/` | Analysis and research software source |
| `research/16_Figure_and_Table_Code/` | Figure and table scripts |
| `research/environment/` | Recorded Python and R environments |
| `submission/` | Author-supplied editable publication materials |
| `data/` | Survey access instructions and source-file fingerprints |
| `docs/` | Reproduction status, revision records and release requirements |

The original workflows require authorized survey data, compatible dependencies and historical input contracts. See [data access](data/README.md), [workflow documentation](research/docs/REPRODUCIBILITY.md) and [verification status](docs/REPRODUCTION_STATUS.md).

## Research web application

Stage 41 implements native prediction, cross-national recalibration and capacity-constrained screening. Stage 42 packages the local research application and verifies the frozen inference runtime on Linux ARM64. The final local candidate passed 35 interface checks and 360 browser checks (395 in total). See [Stage 41](docs/STAGE41_REPRODUCTION.md) and [Stage 42](docs/STAGE42_DEPLOYMENT.md).

The fitted models and private web assets are not distributed. Public hosting, production HTTPS and concurrency testing remain pending. The software tests are not clinical validation.

## Publication materials and release

See [publication materials](submission/README.md) and the dated revision records in `docs/` for current figure and table versions. The editable Figure 1 source is included; a matching final export remains to be verified. The repository remains a private review candidate. Distribution rights, citation metadata and licensing are subject to author confirmation; see the [release checklist](docs/RELEASE_CHECKLIST.md).

For integrity and packaging, use `python release.py check`, `python release.py raw-check` (authorized local raw files only), or `python release.py export --output PATH` (new directory outside the repository). `python release.py stage` stages the exact pinned allowlist without committing or pushing. Historical records and reporting corrections are indexed in [verification status](docs/REPRODUCTION_STATUS.md).
