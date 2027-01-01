ARG NODE_TOOLS_IMAGE=aiae-toolchains:build
ARG BROWSER_TOOLS_IMAGE=aiae-python-browser:build
FROM ${NODE_TOOLS_IMAGE} AS node_tools
FROM ${BROWSER_TOOLS_IMAGE}
COPY --from=node_tools /usr/local/bin/node /usr/local/bin/node
COPY --from=node_tools /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -sf /usr/local/lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
    && ln -sf /usr/local/lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx
COPY fullstack/requirements.txt fullstack/requirements-features.txt /tmp/
RUN mkdir -p /opt/aiae-fullstack \
    && cat /tmp/requirements.txt /tmp/requirements-features.txt > /opt/aiae-fullstack/requirements.txt \
    && python -m pip download --only-binary=:all: --dest /opt/wheels -r /opt/aiae-fullstack/requirements.txt \
    && python -m pip install --no-index --find-links=/opt/wheels -r /tmp/requirements.txt \
    && python -m venv /work/venv \
    && /work/venv/bin/python -m pip install --no-index --find-links=/opt/wheels -r /tmp/requirements.txt \
    && /work/venv/bin/python -m pip check \
    && mv /work/venv /opt/aiae-fullstack/base-venv \
    && cp /tmp/requirements.txt /opt/aiae-fullstack/base-pins.txt \
    && rm /tmp/requirements.txt /tmp/requirements-features.txt
COPY fullstack/package.json fullstack/package-lock.json /opt/aiae-fullstack/
RUN cd /opt/aiae-fullstack \
    && npm ci --ignore-scripts --no-audit --no-fund --cache /opt/npm-cache --registry=https://registry.npmjs.org --fetch-retries=1 --fetch-timeout=30000 \
    && chmod -R a+rX /opt/npm-cache /opt/aiae-fullstack /opt/wheels
COPY fullstack/format_project.py fullstack/format_project.mjs fullstack/eslint.config.mjs fullstack/mypy.ini fullstack/ci.yml /opt/aiae-fullstack/
RUN mkdir -p /work \
    && ln -s /opt/aiae-fullstack/base-venv /work/venv \
    && printf 'import alembic, email_validator, fastapi, httpx, jwt, pwdlib, pydantic, pydantic_settings, sqlalchemy, uvicorn\n' > /tmp/_mypy_warmup.py \
    && (/work/venv/bin/mypy --config-file=/opt/aiae-fullstack/mypy.ini --cache-dir=/opt/aiae-fullstack/mypy-cache /tmp/_mypy_warmup.py || test -d /opt/aiae-fullstack/mypy-cache/3.14) \
    && rm -rf /tmp/_mypy_warmup.py /work/venv \
    && chmod -R a+rX /opt/aiae-fullstack/mypy-cache
