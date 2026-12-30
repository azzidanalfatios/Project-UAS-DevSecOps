# Build context adalah akar proyek, bukan folder docker/.
FROM python:3.12-alpine AS builder
WORKDIR /build
ENV PIP_DISABLE_PIP_VERSION_CHECK=1
RUN python -m venv /opt/venv
COPY app/requirements.txt app/requirements.txt
RUN /opt/venv/bin/python -m pip install --no-cache-dir -r app/requirements.txt

FROM builder AS test
COPY requirements-test.txt pytest.ini .coveragerc ./
RUN /opt/venv/bin/python -m pip install --no-cache-dir -r requirements-test.txt
COPY app/ app/
COPY tests/ tests/
CMD ["/opt/venv/bin/python", "-m", "pytest"]

FROM builder AS deps
RUN /opt/venv/bin/python -m pip uninstall -y pip

FROM python:3.12-alpine AS runtime
ENV PATH="/opt/venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv
RUN addgroup -g 10001 nadi && adduser -D -H -u 10001 -G nadi nadi && /usr/local/bin/python -m pip uninstall -y pip
COPY --from=deps /opt/venv /opt/venv
COPY app/ app/
RUN mkdir data && chown nadi:nadi data
USER nadi
EXPOSE 5000
HEALTHCHECK --interval=15s --timeout=8s --start-period=15s --retries=3 \
  CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:5000/health', timeout=7).close()"]
# Satu proses agar seluruh permintaan masuk ke registry Prometheus yang sama.
CMD ["gunicorn", "--no-control-socket", "--bind", "0.0.0.0:5000", "--workers", "1", "--threads", "4", "--access-logfile", "-", "app:create_app()"]
