# The environment for eval runs. The Copilot CLI binary is mounted from the host.
FROM ghcr.io/astral-sh/uv:0.14-python3.15-trixie
RUN apt-get update \
    && apt-get install -y --no-install-recommends ripgrep \
    && rm -rf /var/lib/apt/lists/* \
    && git config --system user.name "Eval" \
    && git config --system user.email "eval@example.com" \
    && git config --system init.defaultBranch main \
    && git config --system --add safe.directory '*'
ENV UV_LINK_MODE=copy
RUN uv tool install ruff && uv tool install ty
COPY fixture.sh grade.py /evals/
COPY fixtures /evals/fixtures
WORKDIR /work
