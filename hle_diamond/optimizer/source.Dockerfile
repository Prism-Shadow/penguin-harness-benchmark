# Only the clean, pinned release and locked dependencies enter the online layer.
ARG TARGET=penguin-hle-diamond:local
FROM ${TARGET} AS builder
WORKDIR /build
ENV CI=true PENGUIN_BUILD_JS_ONLY=1
RUN npm install -g --ignore-scripts --no-audit --no-fund pnpm@11.18.0
COPY base/ ./
RUN pnpm --filter @prismshadow/penguin-server... --filter @prismshadow/penguin-cli... \
    --filter '@penguinharness/*' --filter '!@penguinharness/sandbox-*' --filter . \
    install --frozen-lockfile --ignore-scripts
ENV PENGUIN_BENCHMARKS_SOURCE=/opt/harness-cli/lib/node_modules/@prismshadow/penguin-cli/dist/builtin-benchmarks
# Use the bundled native Git plugin. Its packaging step otherwise downloads binaries.
RUN plugin=/opt/harness-cli/lib/node_modules/@prismshadow/penguin-cli/node_modules/@penguinharness/agent-state-git && cp -r "$plugin/dist" "$plugin/ifaces.json" plugins/agent-state-git/
COPY overlay/ ./
RUN --network=none pnpm --filter @prismshadow/penguin-server... --filter @prismshadow/penguin-cli... \
    --filter '!@prismshadow/penguin-ui' --filter '@penguinharness/*' --filter '!@penguinharness/sandbox-*' --filter '!@penguinharness/agent-state-git' build

# Keep benchmark adapters, tools, npm dependencies and CLI launch path fixed.
FROM ${TARGET}
WORKDIR /opt/harness-cli/lib/node_modules/@prismshadow/penguin-cli
RUN rm -rf dist node_modules/@prismshadow/penguin-server/dist node_modules/@prismshadow/penguin-core/dist
COPY --from=builder /build/packages/core/dist/ node_modules/@prismshadow/penguin-core/dist/
COPY --from=builder /build/packages/server/dist/ node_modules/@prismshadow/penguin-server/dist/
COPY --from=builder /build/packages/cli/dist/ dist/
RUN --network=none chmod +x dist/penguin.js && test "$(penguin --version)" = v0.2.20
# Fail the build if the candidate cannot start a fresh, isolated server.
RUN --network=none --mount=type=tmpfs,target=/tmp \
    PENGUIN_HOME=/tmp/probe HOST=127.0.0.1 PORT=0 penguin server >/dev/null 2>&1 & \
    pid=$!; for i in $(seq 1 100); do \
        if test -s /tmp/probe/server.lock; then kill "$pid"; wait "$pid"; exit 0; fi; \
        kill -0 "$pid" || exit 1; sleep .2; \
    done; exit 1
WORKDIR /
