FROM node:24.18.0-bookworm-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends python3 ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && npm install --global --ignore-scripts --no-audit --no-fund @prismshadow/penguin-cli@0.2.20 \
    && npm cache clean --force
