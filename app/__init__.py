"""Nadi – monitor tiga endpoint HTTP."""
import logging
from os import getenv
from time import monotonic

import pymysql
from flask import Flask, Response, g, render_template, request
from prometheus_client.exposition import CONTENT_TYPE_PLAIN_0_0_4
from prometheus_client import (
    CollectorRegistry, Counter, Gauge, Histogram, generate_latest,
)

logging.basicConfig(format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("nadi")


def check_database(config):
    """Uji autentikasi, akses ke database, dan kueri MySQL dalam satu koneksi."""
    try:
        with pymysql.connect(
            host=config["MYSQL_HOST"], port=config["MYSQL_PORT"],
            user=config["MYSQL_USER"], password=config["MYSQL_PASSWORD"],
            database=config["MYSQL_DATABASE"], autocommit=True,
            connect_timeout=3, read_timeout=2, write_timeout=2,
        ) as conn:
            with conn.cursor() as cursor:
                cursor.execute("SELECT 1")
                return cursor.fetchone() == (1,)
    except pymysql.MySQLError:
        # Jangan teruskan rincian host, pengguna, atau kredensial ke browser.
        log.error("Database check failed")
        return False


def create_app(config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        MYSQL_HOST=getenv("MYSQL_HOST", "127.0.0.1"),
        MYSQL_PORT=int(getenv("MYSQL_PORT", "3306")),
        MYSQL_USER=getenv("MYSQL_USER", "nadi"),
        MYSQL_PASSWORD=getenv("MYSQL_PASSWORD", ""),
        MYSQL_DATABASE=getenv("MYSQL_DATABASE", "nadi"),
    )
    if config:
        app.config.update(config)

    started = monotonic()
    registry = CollectorRegistry()
    requests = Counter(
        "http_requests_total", "Completed HTTP requests, excluding static files.",
        ["method", "endpoint", "status"], registry=registry,
    )
    duration = Histogram(
        "http_request_duration_seconds", "Server response time in seconds.",
        ["endpoint"], registry=registry,
        buckets=(0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5),
    )
    db_up = Gauge("db_up", "1 if MySQL answers SELECT 1, otherwise 0.", registry=registry)
    uptime = Gauge("app_uptime_seconds", "Time since the worker started.", registry=registry)
    uptime.set_function(lambda: monotonic() - started)
    for path in ("/", "/health", "/metrics"):
        requests.labels("GET", path, "200")
        duration.labels(path)

    @app.before_request
    def start_timer():
        g.started = monotonic()

    @app.after_request
    def record(response):
        if request.endpoint != "static":
            # Kelompokkan URL dan metode tak dikenal untuk membatasi jumlah seri.
            path = request.url_rule.rule if request.url_rule else "other"
            method = request.method if request.method in ("GET", "HEAD", "OPTIONS") else "OTHER"
            requests.labels(method, path, str(response.status_code)).inc()
            duration.labels(path).observe(monotonic() - g.started)
            response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'self'"
        )
        return response

    def database_ready():
        ready = check_database(app.config)
        db_up.set(int(ready))
        return ready

    @app.get("/")
    def index():
        return render_template("index.html", greeting="Hello World!")

    @app.get("/health")
    def health():
        ready = database_ready()
        return {
            "status": "healthy" if ready else "unhealthy",
            "database": "connected" if ready else "disconnected",
        }, 200 if ready else 503

    @app.get("/metrics")
    def metrics():
        # Scrape harus tetap berhasil saat DB gagal, bahkan tanpa panggilan /health.
        database_ready()
        return Response(generate_latest(registry), content_type=CONTENT_TYPE_PLAIN_0_0_4)

    return app
