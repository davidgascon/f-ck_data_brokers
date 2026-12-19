# The web front end and the tool in one small image. Build from the repository folder:
#   docker build -f webapp/docker/Dockerfile -t fdb-web .
# or let webapp/docker/docker-compose.yml build it.
FROM python:3.12-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends tzdata ca-certificates \
 && rm -rf /var/lib/apt/lists/* \
 && groupadd --system --gid 10001 fdb \
 && useradd --system --uid 10001 --gid fdb --home-dir /data --shell /usr/sbin/nologin fdb \
 && install -d -o fdb -g fdb -m 700 /data

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    FDB_WEB_DATA=/data \
    FDB_WEB_BIND=0.0.0.0 \
    FDB_WEB_PORT=8088 \
    FDB_WEB_TOOL=/app

WORKDIR /app
COPY src/ /app/src/
COPY webapp/fdb_web/ /app/webapp/fdb_web/
COPY webapp/run.py /app/webapp/run.py

USER fdb
VOLUME /data
EXPOSE 8088

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8088/healthz', timeout=4)" || exit 1

CMD ["python", "/app/webapp/run.py", "serve"]
