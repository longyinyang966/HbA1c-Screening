# Stage 41 research software reproduction

The original local-only Stage 41H service and final visual adapter are preserved as source. The original approved web archive explicitly marks public release and clinical validation false. This repository is a code/aggregate reviewer candidate, not a public calculator deployment. Do not upload the private collection ZIP or model folders.

## Offline browser regression
With author-authorized local `HbA1c_Final_Dependency_Collection_PRIVATE_20261208_142352_545814.zip`, Python with Playwright and a Chromium executable, run:

```sh
python run.py stage41-offline --assets-zip /path/to/private_collection.zip --browser-executable /path/to/chromium
```

The command reads four hash-pinned web inputs from the private ZIP, composes the exact historical final HTML in a temporary directory, executes the original US, research and layout suites and writes reports outside the repository. No Korean model loading or new clinical validation. The 2026-12-08 independent run passed 78 + 166 + 26 = 270 checks; all three JSON report hashes matched the historical fixed outputs. Final HTML SHA-256: `7fdd738bf4bcc9f97da58f0ec1ac7eb050ec2a7b04788b31280bcd96e2af1886`.

## Full local runtime (author's existing authorized project only)

The original launcher requires the full historical archive, checked manifests and original compatible backend; the 70 Korean asset records total about 655 MiB and include cached training/validation data and validation predictions. Do not distribute them wholesale. The collected inventory lists 710 entries across 675 distinct relative paths; existence on the author's Mac was reported, not a fresh content-hash audit of all entries. The full service is **not standalone from this candidate**. On the original project with its historical environment:

```sh
MAIN="$HOME/Desktop/科研/HbA1c_Information_Algorithm_Study"
"$MAIN/.venv/bin/python" "$MAIN/13_Code_and_Environment/11_Pipeline_Execution/stage_support/Stage41/Final_Web_Application/final_web.py" --project-root "$MAIN" --serve
```

Open http://127.0.0.1:8767/ locally. The original launcher checks historical pins; missing or altered dependencies stop execution. No public hosting, no substitute model. The 139 live checks from the historical 409 suite were not rerun in the isolated test here. Model distribution and any separately curated inference-only export require author/data-provider authorization and numerical validation; no retraining is required for package organization.

## Author-side cache-excluded Korean model replay (2026-12-08)

The author ran the supplied [private inference preparation tool](../tools/prepare_kr_inference_private.py) using the original pinned backend. The [returned JSON report](KR_Inference_Check_20261208_155850_569451.json) records 70 source files verified, 28 known cache files excluded, 42 retained (685,654,089 bytes), three matching rounded-to-8-decimal probability fingerprints on the same 8,243 development participants and 18 synthetic singleton-versus-batch tests (maximum absolute error 5.960464477539063e-08). These are technical replay checks, not new performance estimates. The author also reported the integrated offline browser command passed 270/270 on macOS using Playwright 1.65.3 and greenlet 3.5.6.

The tool requires the existing authorized original project, its frozen models, its private development input and compatible Python environment. It does not recreate fitted models from GitHub alone. To view the file-selection plan without opening data or models:

```sh
python tools/prepare_kr_inference_private.py --plan
```

To reproduce the private technical replay only, authorized users may run with the original Python environment and explicit `--project-root` and `--repo` paths. The tool writes the candidate and a summary report outside the repository, and does not change the original model files. The candidate models and private input archives are not distributed. Serialized fitted objects may contain training information; the report explicitly records `public_release: false`. No full web service has been tested with the cache-excluded models. The original signed full-runtime loader is unchanged; it requires the original complete inventory. Do not substitute the trimmed files into that directory or weaken its checks. Access to the original local runtime, private web assets and models must be arranged only where authorized by the authors and data-provider terms.

December 9 environment capture: see `../research/environment/2026-12-09/README.md` and the separate Stage41_Web package list (Playwright 1.65.3, Chrome 158.0.8127.108). The original private Korean inference environment is separate. No web test or model inference was rerun for this presentation update.

## Subsequent Stage 42 verification

The later Stage 42 private runtime and browser verification is documented in [Stage 42 deployment notes](STAGE42_DEPLOYMENT.md). The Stage 41 historical checks above retain their original scope and status.
