ARG NODE_TOOLS_IMAGE=aiae-toolchains:build
ARG BROWSER_TOOLS_IMAGE=aiae-python-browser:build
FROM ${NODE_TOOLS_IMAGE} AS node_tools
FROM ${BROWSER_TOOLS_IMAGE}
COPY --from=node_tools /usr/local/bin/node /usr/local/bin/node
COPY --from=node_tools /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -sf /usr/local/lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
    && ln -sf /usr/local/lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx
ENV NEXT_TELEMETRY_DISABLED=1
COPY fullstack/requirements.txt /opt/aiae-fullstack/requirements.txt
RUN python -m pip download --only-binary=:all: --dest /opt/wheels -r /opt/aiae-fullstack/requirements.txt \
    && python -m pip install --no-index --find-links=/opt/wheels -r /opt/aiae-fullstack/requirements.txt
COPY fullstack/package.json /opt/aiae-fullstack/package.json
RUN cd /opt/aiae-fullstack \
    && npm install --package-lock-only --ignore-scripts --no-audit --no-fund --cache=/opt/npm-cache --registry=https://registry.npmjs.org --fetch-retries=1 --fetch-timeout=30000 \
    && npm ci --ignore-scripts --no-audit --no-fund --cache /opt/npm-cache --registry=https://registry.npmjs.org --fetch-retries=1 --fetch-timeout=30000 \
    && chmod -R a+rX /opt/npm-cache /opt/aiae-fullstack /opt/wheels
COPY fullstack/format_project.py fullstack/format_project.mjs fullstack/eslint.config.mjs fullstack/mypy.ini /opt/aiae-fullstack/
