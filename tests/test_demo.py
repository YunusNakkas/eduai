"""Demo girişi: kayıtsız, yalıtılmış, örnek verili geçici hesap."""
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="module")
def client():
    with patch("backend.app._gemini_available", return_value=True), \
         patch("backend.app._groq_available", return_value=False):
        from backend.app import app
        with TestClient(app) as c:
            yield c


def _demo_headers(client):
    r = client.post("/auth/demo")
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_demo_login_has_seeded_history(client):
    h = _demo_headers(client)
    me = client.get("/auth/me", headers=h).json()
    assert me["is_demo"] is True
    analyses = client.get("/api/analytics", headers=h).json()["analyses"]
    assert len(analyses) == 4
    assert analyses[0]["genel"] < analyses[-1]["genel"]  # yükselen trend
    assert len(client.get("/api/goals", headers=h).json()["goals"]) == 3


def test_demo_users_are_isolated(client):
    h1, h2 = _demo_headers(client), _demo_headers(client)
    assert client.get("/auth/me", headers=h1).json()["email"] != client.get("/auth/me", headers=h2).json()["email"]


def test_demo_blocks_email_features(client):
    h = _demo_headers(client)
    assert client.post("/auth/request-password-code", headers=h).status_code == 403


def test_demo_can_be_disabled(client, monkeypatch):
    monkeypatch.setenv("DEMO_ENABLED", "0")
    assert client.post("/auth/demo").status_code == 404
