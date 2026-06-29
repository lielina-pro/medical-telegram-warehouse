"""
Integration tests for the analytical API.

These hit a real Postgres database (the one configured via .env), since
the endpoints are thin wrappers around SQL aggregations — mocking the DB
would mostly just test that mocks return what they're told to return.
Run after `dbt run` has populated the marts.
"""

import pytest
from fastapi.testclient import TestClient

from api.main import app

client = TestClient(app)


def test_root():
    response = client.get("/")
    assert response.status_code == 200


def test_docs_available():
    response = client.get("/docs")
    assert response.status_code == 200


def test_top_products_returns_results():
    response = client.get("/api/reports/top-products?limit=5")
    assert response.status_code == 200
    body = response.json()
    assert body["limit"] == 5
    assert isinstance(body["results"], list)
    assert len(body["results"]) <= 5
    if body["results"]:
        assert "term" in body["results"][0]
        assert "mentions" in body["results"][0]


def test_top_products_limit_validation():
    response = client.get("/api/reports/top-products?limit=0")
    assert response.status_code == 422  # below ge=1


def test_channel_activity_known_channel():
    response = client.get("/api/channels/CheMed123/activity")
    assert response.status_code == 200
    body = response.json()
    assert body["channel_name"] == "CheMed123"
    assert body["total_messages"] >= 1
    assert "recent_activity" in body


def test_channel_activity_unknown_channel_returns_404():
    response = client.get("/api/channels/DefinitelyNotARealChannel/activity")
    assert response.status_code == 404


def test_search_messages_finds_known_term():
    response = client.get("/api/search/messages?query=Paracetamol&limit=5")
    assert response.status_code == 200
    body = response.json()
    assert body["count"] >= 1
    assert all("paracetamol" in r["message_text"].lower() for r in body["results"])


def test_search_messages_requires_query_param():
    response = client.get("/api/search/messages")
    assert response.status_code == 422


def test_visual_content_report_shape():
    response = client.get("/api/reports/visual-content")
    assert response.status_code == 200
    body = response.json()
    assert "total_images_analyzed" in body
    assert "by_category" in body
    assert "by_channel" in body
    assert isinstance(body["by_channel"], list)
