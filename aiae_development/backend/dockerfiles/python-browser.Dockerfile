# Python application and real-browser QA tools; no application source is baked in.
FROM python:3.14-slim-bookworm
ENV PLAYWRIGHT_BROWSERS_PATH=/opt/ms-playwright
RUN python -m pip download --dest /opt/wheels \
    pytest==9.0.3 ruff==0.14.14 playwright==1.58.0 \
    && python -m pip install --no-index --find-links=/opt/wheels pytest==9.0.3 playwright==1.58.0 \
    && python -m playwright install --with-deps --only-shell chromium \
    && chmod -R a+rX /opt/wheels /opt/ms-playwright \
    && rm -rf /var/lib/apt/lists/* /root/.cache/pip
