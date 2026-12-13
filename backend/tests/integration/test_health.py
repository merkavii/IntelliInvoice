"""Integration tests for the Health Check endpoint and database persistence."""

from fastapi.testclient import TestClient


def test_health_endpoint_returns_healthy(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "healthy"
    assert payload["app_name"] == "IntelliInvoice"
    assert payload["database"] == "connected"
    assert payload["details"]["database_dialect"] == "sqlite"
    assert payload["ocr_engine"] in {"available", "unavailable"}
