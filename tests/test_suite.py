"""
EduAI Backend Test Paketi
=========================
Çalıştırma:
    python3 -m pytest tests/test_suite.py -v
    python3 -m pytest tests/test_suite.py -v --tb=short --html=test_report.html
"""

import json
import os
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import joblib
import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sklearn.metrics import silhouette_score

# Proje kökünü path'e ekle
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

# ──────────────────────────────────────────────
# Sabitler
# ──────────────────────────────────────────────
MODEL_PATH   = PROJECT_ROOT / "profil_kumeleri.joblib"
CSV_PATH     = PROJECT_ROOT / "StudentsPerformance_Extended.csv"
FEATURE_COLS = ["math score", "physical score", "chemical score", "study_hours", "sleep_hours"]

VALID_PAYLOAD = {
    "notlar": {
        "mat": [75.0, 80.0, 70.0],
        "fiz": [60.0, 65.0, 70.0],
        "kim": [85.0, 90.0, 80.0],
    },
    "rutinler": {"uyku": 7.0, "calisma": 3.0},
}

# ──────────────────────────────────────────────
# Fixtures
# ──────────────────────────────────────────────

@pytest.fixture(scope="session")
def model_data():
    from backend.ml_context import ensure_sklearn_model, load_model_bundle
    ensure_sklearn_model(PROJECT_ROOT)
    data = load_model_bundle(PROJECT_ROOT)
    assert data is not None, f"Profil kümeleri yüklenemedi: {MODEL_PATH}"
    return data


@pytest.fixture(scope="session")
def dataset():
    assert CSV_PATH.exists(), f"CSV bulunamadı: {CSV_PATH}"
    df = pd.read_csv(CSV_PATH).dropna()
    return df[FEATURE_COLS], df


@pytest.fixture(scope="module")
def client():
    """FastAPI TestClient — Gemini çağrıları mock'lanır."""
    mock_response = {
        "matematikDurum": "İyi",
        "matematikTrend": "+5 ↑",
        "matematikTavsiyeler": ["Tavsiye 1", "Tavsiye 2", "Tavsiye 3"],
        "fizikDurum": "Orta",
        "fizikTrend": "0 →",
        "fizikTavsiyeler": ["Tavsiye 1", "Tavsiye 2", "Tavsiye 3"],
        "kimyaDurum": "Çok İyi",
        "kimyaTrend": "+10 ↑",
        "kimyaTavsiyeler": ["Tavsiye 1", "Tavsiye 2", "Tavsiye 3"],
        "uykuDurum": "Normal",
        "uykuTavsiyeler": ["Tavsiye 1", "Tavsiye 2"],
        "calismaDurum": "Yeterli",
        "calismaTavsiyeler": ["Tavsiye 1", "Tavsiye 2"],
    }
    mock_lp = {
        "ozet": "Genel özet.",
        "haftalikToplamSaat": 15,
        "haftalar": [
            {
                "hafta": i,
                "odak": f"Hafta {i} odağı",
                "gorevler": {
                    "matematik": ["Görev A"],
                    "fizik": ["Görev B"],
                    "kimya": ["Görev C"],
                },
                "motivasyon": "Başarabilirsin!",
            }
            for i in range(1, 5)
        ],
    }

    def fake_generate(prompt, *a, **kw):
        m = MagicMock()
        if "learning" in prompt.lower() or "hafta" in prompt.lower() or "öğrenme" in prompt.lower():
            m.text = json.dumps(mock_lp)
        else:
            m.text = json.dumps(mock_response)
        return m

    with patch("backend.app.genai.GenerativeModel") as mock_model_cls, \
         patch("backend.app._pick_model_name", return_value="models/gemini-1.5-flash"), \
         patch("backend.app._gemini_available", return_value=True), \
         patch("backend.app._groq_available", return_value=False), \
         patch("backend.app.genai.configure"):
        instance = MagicMock()
        instance.generate_content.side_effect = fake_generate
        mock_model_cls.return_value = instance

        from backend.app import app
        with TestClient(app, raise_server_exceptions=True) as c:
            yield c


# ══════════════════════════════════════════════
# 1. MODEL PERFORMANS TESTLERİ
# ══════════════════════════════════════════════

class TestProfilKumeleri:
    """KMeans profil kümeleri — denetimsiz; etiket/F1 yok, kümeleme kalitesi ve tutarlılık test edilir."""

    def test_model_dosyasi_mevcut(self, model_data):
        assert MODEL_PATH.exists(), "profil_kumeleri.joblib bulunamadı"

    def test_model_yapisi(self, model_data):
        for key in ("pipeline", "stats", "profiles", "cluster_mapping", "silhouette"):
            assert key in model_data, f"model_data içinde '{key}' yok"
        assert len(model_data["profiles"]) == model_data["n_clusters"] == 4

    def test_csv_mevcut(self):
        assert CSV_PATH.exists(), "StudentsPerformance_Extended.csv bulunamadı"

    def test_csv_gerekli_kolonlar(self, dataset):
        _, df = dataset
        for col in FEATURE_COLS:
            assert col in df.columns, f"Kolon eksik: {col}"

    def test_veri_boyutu(self, dataset):
        _, df = dataset
        assert len(df) >= 100, f"Veri seti çok küçük: {len(df)} satır"

    def test_silhouette_kayitli_degerle_tutarli(self, model_data, dataset):
        from backend.ml_context import cluster_features
        X, _ = dataset
        pipe = model_data["pipeline"]
        Xs = pipe.named_steps["scaler"].transform(cluster_features(X))
        sil = silhouette_score(Xs, pipe.named_steps["kmeans"].predict(Xs))
        assert sil > 0.15, f"Kümeler anlamsız: silhouette {sil:.3f}"
        assert abs(sil - model_data["silhouette"]) < 0.02

    def test_kumeler_dengeli(self, model_data):
        """Hiçbir profil verinin %5'inden küçük olmamalı (tek kişilik/aykırı küme yok)."""
        for p in model_data["profiles"]:
            assert p["share"] >= 0.05, f"{p['name']} çok küçük: {p['share']}"
        assert abs(sum(p["share"] for p in model_data["profiles"]) - 1) < 0.01  # paylar 3 haneye yuvarlı

    def test_profiller_not_ortalamasina_gore_sirali(self, model_data):
        avgs = [np.mean([p["center"][c] for c in FEATURE_COLS[:3]]) for p in model_data["profiles"]]
        assert avgs == sorted(avgs)

    def test_atama_kararli(self, model_data):
        """Aynı öğrenci her zaman aynı profile, uç ve dengesiz öğrenciler beklenen profillere atanmalı."""
        from backend.ml_context import assign_profile
        low = {"math score": 35, "physical score": 38, "chemical score": 36, "study_hours": 1.5, "sleep_hours": 8.0}
        imbalanced = {"math score": 45, "physical score": 80, "chemical score": 75, "study_hours": 3.0, "sleep_hours": 8.0}
        high_rested = {"math score": 92, "physical score": 94, "chemical score": 93, "study_hours": 5.0, "sleep_hours": 8.5}
        assert assign_profile(model_data, low)[0] == 0
        assert "dengesiz" in assign_profile(model_data, imbalanced)[1]["name"]
        assert assign_profile(model_data, high_rested)[0] == len(model_data["profiles"]) - 1
        assert assign_profile(model_data, low) == assign_profile(model_data, low)


# ══════════════════════════════════════════════
# 2. API ENDPOINT TESTLERİ
# ══════════════════════════════════════════════

class TestHealthEndpoint:

    def test_health_200(self, client):
        r = client.get("/api/health")
        assert r.status_code == 200

    def test_health_json_yapisı(self, client):
        r = client.get("/api/health")
        data = r.json()
        assert "ok" in data
        assert data["ok"] is True

    def test_health_gemini_key_alani(self, client):
        r = client.get("/api/health")
        assert "gemini_key_loaded" in r.json()


class TestAnalyzeEndpoint:

    def test_gecerli_istek_200(self, client):
        r = client.post("/api/analyze", json=VALID_PAYLOAD)
        assert r.status_code == 200, r.text

    def test_yanit_alanlari(self, client):
        r = client.post("/api/analyze", json=VALID_PAYLOAD)
        data = r.json()
        assert "ai" in data
        assert "ortalamalar" in data
        assert "sklearn" in data

    def test_profil_kumesi_yanitta(self, client):
        sk = client.post("/api/analyze", json=VALID_PAYLOAD).json()["sklearn"]
        assert sk["sklearn_ran"] is True and sk["method"] == "kmeans"
        assert sk["profile_name"] and 0 <= sk["profile_rank"] <= 3

    def test_analiz_egitim_verisine_yazmaz(self, client):
        """Kullanıcı girdileri eğitim CSV'sine eklenmemeli."""
        before = CSV_PATH.read_bytes()
        assert client.post("/api/analyze", json=VALID_PAYLOAD).status_code == 200
        assert CSV_PATH.read_bytes() == before

    def test_ortalamalar_hesaplama(self, client):
        r = client.post("/api/analyze", json=VALID_PAYLOAD)
        o = r.json()["ortalamalar"]
        assert o["mat"] == 75   # (75+80+70)/3 = 75
        assert o["fiz"] == 65   # (60+65+70)/3 = 65
        assert o["kim"] == 85   # (85+90+80)/3 = 85

    def test_not_siniri_asagi(self, client):
        payload = {**VALID_PAYLOAD, "notlar": {"mat": [-1.0, 50.0, 50.0], "fiz": [50.0, 50.0, 50.0], "kim": [50.0, 50.0, 50.0]}}
        r = client.post("/api/analyze", json=payload)
        assert r.status_code == 400

    def test_not_siniri_yukari(self, client):
        payload = {**VALID_PAYLOAD, "notlar": {"mat": [101.0, 50.0, 50.0], "fiz": [50.0, 50.0, 50.0], "kim": [50.0, 50.0, 50.0]}}
        r = client.post("/api/analyze", json=payload)
        assert r.status_code == 400

    def test_eksik_alan(self, client):
        r = client.post("/api/analyze", json={"notlar": {"mat": [70, 75, 80]}})
        assert r.status_code == 422

    def test_bos_istek(self, client):
        r = client.post("/api/analyze", json={})
        assert r.status_code == 422

    def test_sifir_notlar(self, client):
        payload = {
            "notlar": {"mat": [0.0, 0.0, 0.0], "fiz": [0.0, 0.0, 0.0], "kim": [0.0, 0.0, 0.0]},
            "rutinler": {"uyku": 8.0, "calisma": 2.0},
        }
        r = client.post("/api/analyze", json=payload)
        assert r.status_code == 200

    def test_maksimum_notlar(self, client):
        payload = {
            "notlar": {"mat": [100.0, 100.0, 100.0], "fiz": [100.0, 100.0, 100.0], "kim": [100.0, 100.0, 100.0]},
            "rutinler": {"uyku": 8.0, "calisma": 6.0},
        }
        r = client.post("/api/analyze", json=payload)
        assert r.status_code == 200

    def test_uyku_sinir_asimi(self, client):
        payload = {**VALID_PAYLOAD, "rutinler": {"uyku": 25.0, "calisma": 3.0}}
        r = client.post("/api/analyze", json=payload)
        assert r.status_code == 422

    def test_calisma_negatif(self, client):
        payload = {**VALID_PAYLOAD, "rutinler": {"uyku": 7.0, "calisma": -1.0}}
        r = client.post("/api/analyze", json=payload)
        assert r.status_code == 422

    def test_iki_not_gonderilince_422(self, client):
        payload = {**VALID_PAYLOAD, "notlar": {"mat": [70.0, 80.0], "fiz": [60.0, 65.0, 70.0], "kim": [85.0, 90.0, 80.0]}}
        r = client.post("/api/analyze", json=payload)
        assert r.status_code == 422

    def test_dort_not_gonderilince_422(self, client):
        payload = {**VALID_PAYLOAD, "notlar": {"mat": [70.0, 80.0, 75.0, 90.0], "fiz": [60.0, 65.0, 70.0], "kim": [85.0, 90.0, 80.0]}}
        r = client.post("/api/analyze", json=payload)
        assert r.status_code == 422


class TestLearningPathEndpoint:

    def test_gecerli_istek_200(self, client):
        r = client.post("/api/learning-path", json=VALID_PAYLOAD)
        assert r.status_code == 200, r.text

    def test_plan_alani_var(self, client):
        r = client.post("/api/learning-path", json=VALID_PAYLOAD)
        assert "plan" in r.json()

    def test_plan_haftalar_listesi(self, client):
        r = client.post("/api/learning-path", json=VALID_PAYLOAD)
        plan = r.json()["plan"]
        assert "haftalar" in plan
        assert isinstance(plan["haftalar"], list)

    def test_dort_hafta_donuyor(self, client):
        r = client.post("/api/learning-path", json=VALID_PAYLOAD)
        haftalar = r.json()["plan"]["haftalar"]
        assert len(haftalar) == 4

    def test_hafta_gorevler_yapisi(self, client):
        r = client.post("/api/learning-path", json=VALID_PAYLOAD)
        for h in r.json()["plan"]["haftalar"]:
            assert "gorevler" in h
            assert "matematik" in h["gorevler"]
            assert "fizik" in h["gorevler"]
            assert "kimya" in h["gorevler"]

    def test_eksik_payload_422(self, client):
        r = client.post("/api/learning-path", json={})
        assert r.status_code == 422


class TestStaticServing:

    def test_anasayfa_200(self, client):
        r = client.get("/")
        assert r.status_code == 200

    def test_login_sayfasi_200(self, client):
        r = client.get("/login")
        assert r.status_code == 200

    def test_reset_sayfasi_200(self, client):
        r = client.get("/reset")
        assert r.status_code == 200

    def test_css_200(self, client):
        r = client.get("/style.css")
        assert r.status_code == 200

    def test_js_200(self, client):
        r = client.get("/js/app.js")
        assert r.status_code == 200

    def test_olmayan_sayfa_404(self, client):
        r = client.get("/olmayan-sayfa-xyz")
        assert r.status_code == 404


# ══════════════════════════════════════════════
# 3. VERİ DOĞRULAMA TESTLERİ
# ══════════════════════════════════════════════

class TestDataIntegrity:

    def test_csv_bos_satirlar(self, dataset):
        _, df = dataset
        assert df.isnull().sum().sum() == 0, "CSV'de NaN değerler var (dropna sonrası)"

    def test_notlar_aralik(self, dataset):
        _, df = dataset
        for col in ["math score", "physical score", "chemical score"]:
            assert df[col].between(0, 100).all(), f"{col} 0-100 dışında değer içeriyor"

    def test_uyku_saatleri_mantikli(self, dataset):
        _, df = dataset
        if "sleep_hours" in df.columns:
            assert df["sleep_hours"].between(0, 24).all(), "sleep_hours 0-24 dışında"

    def test_calisma_saatleri_mantikli(self, dataset):
        _, df = dataset
        if "study_hours" in df.columns:
            assert df["study_hours"].between(0, 24).all(), "study_hours 0-24 dışında"

    def test_tekrarlanan_satir_az(self, dataset):
        """Aynı satırın topluca tekrarı (geçmişteki 217x spam gibi) olmamalı."""
        _, df = dataset
        assert df.duplicated().sum() <= 20, f"Çok fazla tekrarlanan satır: {df.duplicated().sum()}"
