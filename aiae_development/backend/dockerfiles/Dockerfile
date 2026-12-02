# Example toolchain image only. Applications still choose their own approved stack.
FROM node:22-bookworm-slim AS node
FROM python:3.14-slim
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=node /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -s /usr/local/lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
    && ln -s /usr/local/lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx
RUN python -m pip download --dest /opt/wheels \
    pytest==9.0.3 ruff==0.14.14 packaging==25.0
RUN mkdir -p /opt/node-project \
    && cd /opt/node-project \
    && npm init -y \
    && npm install --ignore-scripts --cache /opt/npm-cache decimal.js@10.6.0 \
    && chmod -R a+rX /opt/npm-cache /opt/node-project /opt/wheels
