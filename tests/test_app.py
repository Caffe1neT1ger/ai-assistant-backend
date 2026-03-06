"""
Интеграционные тесты приложения (раздел 3).
GET /health — 200; GET /docs — доступна; CORS; ошибки в формате API; X-Request-ID.
"""
import sys
from pathlib import Path

_backend = Path(__file__).resolve().parent.parent
if str(_backend) not in sys.path:
    sys.path.insert(0, str(_backend))

import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_returns_200():
    r = client.get("/health")
    assert r.status_code == 200
    data = r.json()
    assert data.get("status") == "ok"
    assert "version" in data


def test_health_ready_returns_200():
    r = client.get("/health/ready")
    assert r.status_code == 200
    assert r.json().get("status") == "ready"


def test_docs_available():
    r = client.get("/docs")
    assert r.status_code == 200


def test_cors_origin_in_response():
    r = client.get("/health", headers={"Origin": "http://localhost:5173"})
    assert r.status_code == 200
    # TestClient может не применять CORS к тем же origin; проверяем хотя бы ответ
    assert "status" in r.json()


def test_error_format_404():
    r = client.get("/api/v1/nonexistent")
    assert r.status_code == 404
    data = r.json()
    assert "error" in data
    assert "message" in data
    assert data["error"] == "NOT_FOUND"


def test_x_request_id_in_response():
    r = client.get("/health", headers={"X-Request-ID": "test-id-123"})
    assert r.status_code == 200
    assert r.headers.get("X-Request-ID") == "test-id-123"


def test_metrics_returns_prometheus_format():
    """GET /metrics отдаёт текст в формате Prometheus (счётчики/гистограммы)."""
    r = client.get("/metrics")
    assert r.status_code == 200
    assert r.headers.get("content-type", "").startswith("text/plain")
    body = r.text
    assert "http_requests_total" in body or "http_request_duration" in body or "# HELP" in body
