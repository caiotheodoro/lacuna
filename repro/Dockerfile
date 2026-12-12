# One numerical stack for `make repro-headline`. Not the rig: rig/ is frozen.
# Docker reads repro/Dockerfile.dockerignore for this build; the root file stays the rig's.
# BLOCKED PREPARATION TEXT ONLY: these digest placeholders are deliberately unresolved.
# No counted hosted container target exists. Any real digest substitution requires a
# pre-outcome Lane 6/owner decision; no digest was fetched or fabricated.
FROM python:3.11-slim-bookworm@sha256:UNRESOLVED_UNTIL_GATE_RULE_ENTRY
COPY --from=ghcr.io/astral-sh/uv@sha256:UNRESOLVED_UNTIL_GATE_RULE_ENTRY /uv /uvx /bin/
ENV OPENBLAS_CORETYPE=Haswell \
    OPENBLAS_NUM_THREADS=1 \
    OMP_NUM_THREADS=1 \
    NPY_DISABLE_CPU_FEATURES="X86_V4" \
    UV_FROZEN=1 UV_PYTHON_DOWNLOADS=never PYTHONHASHSEED=0 TZ=UTC LC_ALL=C.UTF-8
WORKDIR /lacuna
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --group dev --no-install-project
COPY . .
RUN uv sync --frozen --group dev
