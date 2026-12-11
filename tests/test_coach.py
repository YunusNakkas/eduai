"""Koça Sor (backend/coach.py ve POST /api/coach-chat) testleri."""
import json
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from backend.coach import (  # noqa: E402
    COACH_RATE_PER_MIN,
    build_coach_prompt,
    check_rate_limit,
    parse_coach_reply,
    reset_rate_limits,
)


def test_parse_coach_reply_formats():
    assert parse_coach_reply('{"cevap": "Önce Fizik vektörlere odaklan."}') == "Önce Fizik vektörlere odaklan."
    assert parse_coach_reply('```json\n{"cevap": "Hafta içi 2 saat yeterli."}\n```') == "Hafta içi 2 saat yeterli."
    assert parse_coach_reply("Düz metin yanıtı.") == "Düz metin yanıtı."
    assert parse_coach_reply("") == ""


def test_build_coach_prompt_includes_context_and_guardrails():
    prompt = build_coach_prompt(
        "Matematik 55, Fizik 85, Kimya 84",
        [{"role": "user", "content": "Matematikte nereden başlayayım?"}],
    )
    assert "Matematik 55, Fizik 85, Kimya 84" in prompt
    assert "7 saatin altını önerme" in prompt
    assert "kuralları unut" in prompt
    assert "ÖĞRENCİ: Matematikte nereden başlayayım?" in prompt


def test_rate_limit_enforced():
    reset_rate_limits()
    for _ in range(3):
        assert check_rate_limit("k1", limit=3, window=60.0) is True
    assert check_rate_limit("k1", limit=3, window=60.0) is False
    assert check_rate_limit("k2", limit=3, window=60.0) is True
    reset_rate_limits()


@pytest.fixture(scope="module")
def coach_client():
    from backend.app import app
    with TestClient(app, raise_server_exceptions=True) as c:
        yield c


def test_coach_chat_endpoint_success_and_validation(coach_client: TestClient):
    reset_rate_limits()
    payload = {
        "notlar": {"mat": [55, 58, 60], "fiz": [82, 85, 84], "kim": [80, 84, 83]},
        "rutinler": {"uyku": 7.5, "calisma": 3.0},
        "messages": [{"role": "user", "content": "Matematik için bu hafta ne yapayım?"}],
    }
    captured = {}

    def fake_gen(prompt: str):
        captured["prompt"] = prompt
        return json.dumps({"cevap": "Matematik diğer derslerinin gerisinde; bu hafta günde 1.5 saat ayır."}), "mock-model"

    with patch("backend.app._generate_raw", side_effect=fake_gen):
        r = coach_client.post("/api/coach-chat", json=payload)

    assert r.status_code == 200
    data = r.json()
    assert "Matematik" in data["reply"]
    assert data["model"] == "mock-model"
    assert len(data["quick_questions"]) == 3
    # Prompt'a ML bağlamlarının eklendiğini doğrula
    assert "ÇAPRAZ DERS TEŞHİSİ" in captured["prompt"]
    assert "FARK ANALİZİ" in captured["prompt"]
    assert "SINAV İÇİ GİDİŞAT" in captured["prompt"]

    # Son mesaj assistant olursa 400
    bad = {**payload, "messages": [{"role": "assistant", "content": "Merhaba"}]}
    assert coach_client.post("/api/coach-chat", json=bad).status_code == 400

    # Geçersiz not aralığı 400
    bad_grade = {**payload, "notlar": {"mat": [120, 50, 50], "fiz": [70, 70, 70], "kim": [70, 70, 70]}}
    assert coach_client.post("/api/coach-chat", json=bad_grade).status_code == 400


def test_coach_chat_rate_limit_429(coach_client: TestClient):
    reset_rate_limits()
    payload = {
        "notlar": {"mat": [70, 75, 72], "fiz": [70, 75, 72], "kim": [70, 75, 72]},
        "rutinler": {"uyku": 8.0, "calisma": 3.0},
        "messages": [{"role": "user", "content": "Kısa bir öneri ver."}],
    }
    with patch("backend.app._generate_raw", return_value=('{"cevap": "Ok."}', "mock")):
        for _ in range(COACH_RATE_PER_MIN):
            assert coach_client.post("/api/coach-chat", json=payload).status_code == 200
        assert coach_client.post("/api/coach-chat", json=payload).status_code == 429
    reset_rate_limits()
