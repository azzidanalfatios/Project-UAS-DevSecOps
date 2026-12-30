from unittest.mock import MagicMock

import pymysql
import pytest
from prometheus_client.parser import text_string_to_metric_families

from app import create_app


@pytest.fixture()
def db(monkeypatch):
    connect = MagicMock()
    conn = connect.return_value.__enter__.return_value
    conn.cursor.return_value.__enter__.return_value.fetchone.return_value = (1,)
    monkeypatch.setattr("app.pymysql.connect", connect)
    return connect


@pytest.fixture()
def client(db):
    return create_app({
        "TESTING": True, "MYSQL_HOST": "local", "MYSQL_PORT": 3306,
        "MYSQL_DATABASE": "unit", "MYSQL_USER": "tester", "MYSQL_PASSWORD": "dummy",
    }).test_client()


def samples(response):
    return [sample for family in text_string_to_metric_families(response.text)
            for sample in family.samples]


def value(response, name, **labels):
    return next(s.value for s in samples(response) if s.name == name and s.labels == labels)


def test_home(client, db):
    response = client.get("/")
    assert response.status_code == 200
    assert response.mimetype == "text/html"
    assert "Hello World!" in response.text
    assert "Nadi" in response.text
    assert "/health" in response.text and "/metrics" in response.text
    assert response.headers["Cache-Control"] == "no-store"
    db.assert_not_called()


def test_health_queries_and_closes_database(client, db):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json == {"status": "healthy", "database": "connected"}
    db.assert_called_once_with(
        host="local", port=3306, user="tester", password="dummy", database="unit",
        autocommit=True, connect_timeout=3, read_timeout=2, write_timeout=2,
    )
    cursor = db.return_value.__enter__.return_value.cursor.return_value
    cursor.__enter__.return_value.execute.assert_called_once_with("SELECT 1")
    cursor.__exit__.assert_called_once()
    db.return_value.__exit__.assert_called_once()


def test_connection_failure_does_not_expose_credentials(client, db):
    db.side_effect = pymysql.OperationalError("secretPassword")
    r = client.get("/health")
    assert r.status_code == 503
    assert r.json == {"status": "unhealthy", "database": "disconnected"}
    assert "secretPassword" not in r.text
    assert client.get("/").status_code == 200


def test_sql_error(client, db):
    cursor = db.return_value.__enter__.return_value.cursor.return_value.__enter__.return_value
    cursor.execute.side_effect = pymysql.DatabaseError()
    assert client.get("/health").status_code == 503
    db.return_value.__exit__.assert_called_once()


def test_unexpected_query_result(client, db):
    cursor = db.return_value.__enter__.return_value.cursor.return_value.__enter__.return_value
    cursor.fetchone.return_value = None
    assert client.get("/health").status_code == 503


def test_metrics_prometheus(client):
    client.get("/")
    client.get("/health")
    r = client.get("/metrics")
    assert r.status_code == 200 and r.mimetype == "text/plain"
    assert "version=" in r.content_type
    assert "# TYPE http_requests_total counter" in r.text
    assert "# TYPE http_request_duration_seconds histogram" in r.text
    assert value(r, "db_up") == 1
    assert value(r, "app_uptime_seconds") >= 0
    assert value(r, "http_request_duration_seconds_count", endpoint="/health") == 1
    assert value(r, "http_requests_total", method="GET", endpoint="/", status="200") == 1
    r = client.get("/metrics")
    assert value(r, "http_requests_total", method="GET", endpoint="/metrics", status="200") == 1


def test_scrape_independently_detects_downtime_and_recovery(client, db):
    db.side_effect = pymysql.OperationalError("private")
    r = client.get("/metrics")
    assert r.status_code == 200 and value(r, "db_up") == 0
    assert "private" not in r.text
    assert client.get("/health").status_code == 503
    db.side_effect = None
    r = client.get("/metrics")
    assert value(r, "db_up") == 1
    assert value(r, "http_requests_total", method="GET", endpoint="/health", status="503") == 1


def test_unknown_route_and_unsupported_method(client):
    assert client.get("/random-123").status_code == 404
    assert client.post("/health").status_code == 405
    r = client.get("/metrics")
    assert "/random-123" not in r.text
    assert value(r, "http_requests_total", method="GET", endpoint="other", status="404") == 1
    assert value(r, "http_requests_total", method="OTHER", endpoint="other", status="405") == 1


def test_assets_excluded_from_metrics(client):
    assert client.get("/static/dashboard.js").status_code == 200
    r = client.get("/metrics")
    assert 'endpoint="/static' not in r.text
    assert "dashboard.js" not in r.text


def test_new_process_has_independent_registry(client):
    client.get("/")
    second = create_app({"TESTING": True}).test_client()
    assert value(second.get("/metrics"), "http_requests_total",
                 method="GET", endpoint="/", status="200") == 0


def test_mysql_environment(monkeypatch):
    monkeypatch.delenv("MYSQL_PORT", raising=False)
    assert create_app().config["MYSQL_PORT"] == 3306
    monkeypatch.setenv("MYSQL_PORT", "3307")
    monkeypatch.setenv("MYSQL_DATABASE", "praktikum")
    config = create_app().config
    assert config["MYSQL_PORT"] == 3307 and config["MYSQL_DATABASE"] == "praktikum"


def test_mysql_rejected_login(client, db):
    db.side_effect = pymysql.OperationalError(1045, "Access denied for user tester")
    response = client.get("/health")
    assert response.status_code == 503
    assert "tester" not in response.text
    assert value(client.get("/metrics"), "db_up") == 0
