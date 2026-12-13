# Stage42: deployment engineering

Stage42 packages and tests the Stage41 research web application without retraining the frozen models. The validated runtime is Python 3.12 on Linux ARM64. The final private candidate passed 35 interface and 360 browser checks (395 total). These are software tests, not clinical validation.

## Archive contents

- `Historical_Launchers/`: original, hash-verified execution scripts. These refer to the historical author-side Downloads layout, fixed evidence names, and local Docker image; they are retained for provenance, not a turnkey installer.
- `Runtime/`: the independent Python runtime and final interface adapter. Both require authorized fitted assets and other private runtime files.
- `Environment/`: original dependency-only Docker build recipes and observed Linux package versions. Build the base recipe first; the recovery recipe references the historical local base image tag. The freeze is an observed package-version inventory, not a wheel-hash lock or a production image.

The adjacent quality-control directory contains a derived, minimized validation summary. Original reports, fitted assets and logs remain in the source project. The repository does not include the model payload or the fitted HTML; independent end-to-end execution requires authorized access to those assets. No public release, real HTTPS test, or concurrent production load verification has been completed. Cloud hosting and model distribution authorization remain pending. The research calculator is not approved for clinical use.
