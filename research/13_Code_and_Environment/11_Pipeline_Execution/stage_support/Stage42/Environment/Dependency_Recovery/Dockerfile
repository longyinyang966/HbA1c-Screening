FROM hba1c-stage42-private-linux:arm64-516117z
COPY requirements-extra.txt constraints.txt /tmp/stage42-extra/
RUN python -m pip install --timeout 180 --retries 5 --only-binary=:all: -c /tmp/stage42-extra/constraints.txt -r /tmp/stage42-extra/requirements-extra.txt --report /tmp/skorch-install-report.json && python -m pip check && python -c "import skorch; import pytabkit.models.nn_models.rtdl_resnet"
