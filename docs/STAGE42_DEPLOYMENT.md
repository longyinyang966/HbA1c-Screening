# Stage 42: research application deployment and software validation

Stage 42 prepares an independent runtime for the existing Stage 41 research application. It uses the frozen models; the deployment work does not refit them.

## Repository layout

The Stage 42 support directory is `research/13_Code_and_Environment/11_Pipeline_Execution/stage_support/Stage42/`. It contains the historical launchers, runtime source, Linux build and dependency records and a code manifest. The corresponding standardized script copies are under `research/13_Code_and_Environment/11_Pipeline_Execution/stages/`. The original launchers retain historical input paths and contracts and require the authorized local project.

Validation evidence is summarized in `research/14_Quality_Control_and_Audit/Stage42/Repository_Evidence/Software_Validation_Summary.json`, with its companion manifest. The full original evidence and fitted assets remain in the source project.

## Recorded verification

| Verification | Passed / total |
|---|---:|
| Local macOS runtime (earlier verification) | 44/44 |
| Linux ARM64 runtime | 44/44 |
| Final interface and simulated public-interface checks | 35/35 |
| US browser regression | 78/78 |
| Offline research browser regression | 166/166 |
| Layout regression | 26/26 |
| Korean browser regression | 77/77 |
| Live research browser regression | 13/13 |
| Final combined interface and browser gate | 395/395 |

The browser checks total 360; the 35 interface checks and 360 browser checks form the final gate. Earlier checks overlap and should be reported separately. The measured peak process RSS was 942.09 MiB and model loading took 2.75 seconds during the final local interface replay.

## Runtime and distribution

The tested platform is Linux ARM64. Build files and recorded package versions are provided in the Stage 42 support directory. Execution requires authorized fitted models and the matching web assets; these are not included in the curated repository. The archived launchers are not advertised as standalone commands from a fresh checkout.

The candidate is private and has not undergone clinical validation. Actual production HTTPS and concurrency testing have not been performed; model distribution authorization is pending.
