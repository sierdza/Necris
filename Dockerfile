FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app
COPY pyproject.toml ./
COPY common ./common
COPY server ./server
RUN pip install -r server/requirements.lock \
    && pip install --no-deps . \
    && useradd --system --uid 10001 --no-create-home komunikator \
    && mkdir /data \
    && chown komunikator /data

USER komunikator
VOLUME /data
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')"]

CMD ["python", "-m", "server", "--host", "0.0.0.0", "--port", "8000", "--db", "/data/server.sqlite3"]
