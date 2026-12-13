# HbA1c screening: NHANES and KNHANES

This directory preserves the analysis code, archived aggregate results and publication figure and table inputs for the study of concurrent HbA1c ≥ 5.7% and capacity-constrained testing prioritization.

## Reproduction

From the repository root, use `python run.py check`, `python run.py figures` and `python run.py tables` after installing the figure and table requirements described in the [main README](../README.md). Output directories are separate from the archived publication files. The editable Figure 1 Draw.io source is included; a matching final export remains to be verified.

Original analysis stages retain their historical input contracts. Replaying model training and evaluation requires authorized survey data and the corresponding private dependencies. See [reproduction scope](docs/REPRODUCIBILITY.md), [data access](docs/DATA_ACCESS.md), and the [stage index](docs/STAGE_INDEX.txt).

## Research application

Stage 41 contains the local application source. Stage 42 adds the Linux ARM64 runtime build records, historical launchers and software verification evidence. The final private candidate passed 395/395 interface and browser checks. See the [deployment notes](../docs/STAGE42_DEPLOYMENT.md) and [verification status](../docs/REPRODUCTION_STATUS.md). Fitted models and private web assets are not distributed; production hosting and clinical implementation validation have not been established.

Historical packaging and correction records remain in `docs/` and `../docs/`. The release checklist governs distribution, licensing and citation metadata.
