FROM python:3.12.4-bookworm
ENV PIP_DISABLE_PIP_VERSION_CHECK=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 libglib2.0-0 && rm -rf /var/lib/apt/lists/*
COPY requirements-core.txt /tmp/requirements-core.txt
RUN python -m pip install --timeout 180 --retries 5 --only-binary=:all: --report /tmp/install-report.json -r /tmp/requirements-core.txt && python -m pip check
