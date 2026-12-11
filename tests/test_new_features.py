"""Sınav içi analiz, kalıcı öğrenme yolu ve model kartı uç noktası testleri."""
import json
import sys
import uuid
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from backend.exam_analysis import analyze_exams, exam_context_paragraph  # noqa: E402


# ── 1. Sınav İçi Gidişat & Sözlü Analizi ──────────────────────────────────────

def test_exam_analysis_detects_drop_and_oral_gaps():
    r = analyze_exams(
        mat=[85, 65, 80],   # 1.→2. sınav -20 (düşüş)
        fiz=[52, 58, 78],   # yazılı ort 55, sözlü 78 (+23 → sozlu_yuksek)
        kim=[86, 88, 65],   # yazılı ort 87, sözlü 65 (-22 → sozlu_dusuk)
    )
    assert r["subjects"]["mat"]["exam_trend"] == "dusus"
    assert r["subjects"]["fiz"]["oral_status"] == "sozlu_yuksek"
    assert r["subjects"]["kim"]["oral_status"] == "sozlu_dusuk"
    assert r["verdict"] == "sinav_dususu_var"
    para = exam_context_paragraph(r)
    assert "SINAV İÇİ" in para and "Matematik" in para and "Fizik" in para


def test_exam_analysis_detects_rise_and_consistent():
    r_rise = analyze_exams([60, 75, 70], [55, 70, 66], [62, 74, 70])
    assert r_rise["verdict"] == "genel_yukselis"
    assert r_rise["avg_exam_delta"] > 10

    r_ok = analyze_exams([75, 78, 76], [70, 72, 71], [80, 82, 81])
    assert r_ok["verdict"] == "tutarli"
    assert r_ok["signals"] == []


# ── 2. Kalıcı Öğrenme Yolu & Model Kartı API Testleri ─────────────────────────

@pytest.fixture(scope="module")
def api_client():
    mock_lp = {
        "ozet": "4 haftalık test planı.",
        "haftalikToplamSaat": 14,
        "haftalar": [
            {
                "hafta": i,
                "odak": f"Hafta {i} odağı",
                "gorevler": {
                    "matematik": [f"Mat görev {i}.1", f"Mat görev {i}.2"],
                    "fizik": [f"Fiz görev {i}.1"],
                    "kimya": [f"Kim görev {i}.1"],
                },
                "motivasyon": "Devam!",
            }
            for i in range(1, 5)
        ],
    }

    with patch("backend.app._generate_raw", return_value=(json.dumps(mock_lp), "mock-model")):
        from backend.app import app
        with TestClient(app, raise_server_exceptions=True) as c:
            yield c


def _create_test_user() -> tuple[str, dict[str, str]]:
    email = f"lp_{uuid.uuid4().hex[:10]}@test.edu"
    from backend.auth import _create_token, _hash_password
    from backend.database import SessionLocal
    from backend.models import User

    db = SessionLocal()
    try:
        u = User(email=email, password_hash=_hash_password("TestPass123!"), ad="Test", soyad="User")
        db.add(u)
        db.commit()
    finally:
        db.close()

    return email, {"Authorization": f"Bearer {_create_token(email)}"}


def _cleanup_test_users(*emails: str) -> None:
    from backend.database import SessionLocal
    from backend.models import LearningPath, User

    db = SessionLocal()
    try:
        users = db.query(User).filter(User.email.in_(emails)).all()
        ids = [u.id for u in users]
        if ids:
            db.query(LearningPath).filter(LearningPath.user_id.in_(ids)).delete(synchronize_session=False)
            db.query(User).filter(User.id.in_(ids)).delete(synchronize_session=False)
            db.commit()
    finally:
        db.close()


def test_model_card_endpoint(api_client: TestClient):
    r = api_client.get("/api/model-card")
    assert r.status_code == 200
    data = r.json()
    assert data["dataset"]["rows"] == 1000
    assert data["dataset"]["read_only"] is True
    ids = {m["id"] for m in data["models"]}
    assert ids == {"habit_regression", "profile_clusters", "cross_subject", "exam_analysis", "history_trend"}
    km_card = next(m for m in data["models"] if m["id"] == "profile_clusters")
    assert len(km_card["profiles"]) == 4


def test_learning_path_persistence_and_checklist(api_client: TestClient):
    # Giriş olmadan latest erişimi 401
    assert api_client.get("/api/learning-path/latest").status_code == 401

    email_a, headers_a = _create_test_user()
    email_b, headers_b = _create_test_user()
    try:
        # Başlangıçta kayıtlı plan yok
        r0 = api_client.get("/api/learning-path/latest", headers=headers_a)
        assert r0.status_code == 200 and r0.json()["exists"] is False

        # Plan üret → DB'ye kaydedilmeli
        payload = {
            "notlar": {"mat": [70, 80, 75], "fiz": [55, 60, 72], "kim": [82, 85, 80]},
            "rutinler": {"uyku": 7.5, "calisma": 3.0},
        }
        r1 = api_client.post("/api/learning-path", json=payload, headers=headers_a)
        assert r1.status_code == 200
        d1 = r1.json()
        assert d1["saved"] is True and d1["id"] is not None
        assert d1["total_count"] == 16 and d1["completed_count"] == 0

        # İlerleme kaydet (2 görev işaretle)
        path_id = d1["id"]
        r2 = api_client.patch(
            f"/api/learning-path/{path_id}/progress",
            json={"completed": ["1:matematik:0", "2:fizik:0", "1:matematik:0"]},
            headers=headers_a,
        )
        assert r2.status_code == 200
        assert r2.json()["completed"] == ["1:matematik:0", "2:fizik:0"]
        assert r2.json()["completed_count"] == 2

        # Yeniden çekince işaretler korunmalı
        r3 = api_client.get("/api/learning-path/latest", headers=headers_a)
        assert r3.status_code == 200
        assert r3.json()["id"] == path_id
        assert r3.json()["completed"] == ["1:matematik:0", "2:fizik:0"]

        # Başka kullanıcı bu planı güncelleyememeli (404)
        r_other = api_client.patch(
            f"/api/learning-path/{path_id}/progress",
            json={"completed": []},
            headers=headers_b,
        )
        assert r_other.status_code == 404
    finally:
        _cleanup_test_users(email_a, email_b)
