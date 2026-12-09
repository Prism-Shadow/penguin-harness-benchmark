FROM node:24.18.0-bookworm-slim AS cli-build

# DSH's terminal dependency compiles a native addon on Linux.
RUN apt-get update \
    && apt-get install -y --no-install-recommends g++ make python3 \
    && rm -rf /var/lib/apt/lists/*

# Claude Code installs its platform binary in postinstall. Keep install scripts enabled.
RUN npm install --global --prefix /opt/harness-cli --no-audit --no-fund \
        @prismshadow/penguin-cli@0.2.20 \
        @earendil-works/pi-coding-agent@1.7.0 \
        @deepseek-ai/dsh@0.2.2-rc.5 \
        @openai/codex@0.172.0 \
        @anthropic-ai/claude-code@2.1.327

FROM node:24.18.0-bookworm-slim
RUN apt-get update \
    && apt-get install -y --no-install-recommends bash ca-certificates curl git python3 ripgrep \
    && rm -rf /var/lib/apt/lists/*
COPY --from=cli-build /opt/harness-cli /opt/harness-cli
ENV PATH="/opt/harness-cli/bin:$PATH"
RUN penguin --version && pi --version && dsh --version && codex --version && claude --version
