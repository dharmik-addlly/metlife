# Stage approved manifests and a Linux npm cache in web-toolchains/ before first use.
# Both base images must already exist or be supplied through approved registries.
ARG NODE_TOOLS_IMAGE=aiae-toolchains:build
ARG BROWSER_TOOLS_IMAGE=aiae-python-browser:build
FROM ${NODE_TOOLS_IMAGE} AS node_tools
FROM ${BROWSER_TOOLS_IMAGE}
COPY --from=node_tools /usr/local/bin/node /usr/local/bin/node
COPY --from=node_tools /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -s /usr/local/lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
    && ln -s /usr/local/lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx
ENV NEXT_TELEMETRY_DISABLED=1
COPY web-toolchains/ /opt/web-toolchains/
COPY verify-web-toolchain.cjs /opt/verify-web-toolchain.cjs
RUN --network=none test -f /opt/web-toolchains/package-lock.json \
    && cd /opt/web-toolchains \
    && npm ci --offline --ignore-scripts --include=optional --cache ./npm-cache \
    && mv ./npm-cache /opt/npm-cache \
    && python -m pip install --no-index --find-links=/opt/wheels pytest==9.0.1 \
    && node /opt/verify-web-toolchain.cjs \
    && chmod -R a+rX /opt/npm-cache /opt/web-toolchains
