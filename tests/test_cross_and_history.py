"""Çapraz ders teşhisi (cross_subject.py) ve kişisel geçmiş trend modeli (history_model.py) testleri."""
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from backend.cross_subject import (  # noqa: E402
    cross_subject_paragraph,
    diagnose_subjects,
    ensure_cross_subject_model,
)
from backend.history_model import (  # noqa: E402
    analyze_history,
    history_context_paragraph,
)


# ── 1. Çapraz Ders Teşhisi ────────────────────────────────────────────────────

def test_cross_subject_cv_quality():
    bundle = ensure_cross_subject_model(PROJECT_ROOT)
    assert bundle["kind"] == "cross_subject_v1"
    for key, min_r2 in (("mat", 0.55), ("fiz", 0.80), ("kim", 0.80)):
        m = bundle["models"][key]
        assert m["cv_r2"] >= min_r2, f"{key} CV R² beklenenden düşük: {m['cv_r2']}"
        assert m["cv_mae"] < 10.0
        assert key not in m["inputs"]  # sıfır leakage: ders kendi girdisi olamaz


def test_cross_subject_detects_isolated_bottleneck():
    r = diagnose_subjects(PROJECT_ROOT, math=50, physical=85, chemical=84)
    assert r["verdict"] == "ders_ozel_eksik"
    assert r["bottleneck"] == "mat"
    assert r["subjects"]["mat"]["expected"] > 72
    assert r["subjects"]["mat"]["residual"] < -15
    para = cross_subject_paragraph(r)
    assert "Matematik" in para and "ÇAPRAZ DERS" in para


def test_cross_subject_detects_balanced_profile():
    r = diagnose_subjects(PROJECT_ROOT, math=70, physical=72, chemical=71)
    assert r["verdict"] == "dengeli"
    assert r["bottleneck"] is None


def test_cross_subject_detects_standout_subject():
    r = diagnose_subjects(PROJECT_ROOT, math=96, physical=62, chemical=61)
    assert r["verdict"] == "one_cikan_ders"
    assert r["standout"] == "mat"


# ── 2. Kişisel Geçmiş & Trend Modeli ──────────────────────────────────────────

def test_history_insufficient_data_honest():
    r0 = analyze_history([])
    assert r0["enough_data"] is False and r0["count"] == 0
    assert history_context_paragraph(r0) is None

    r2 = analyze_history([
        {"mat": 60, "fiz": 60, "kim": 60, "genel": 60, "calisma": 2.0, "uyku": 7.5},
        {"mat": 66, "fiz": 64, "kim": 65, "genel": 65, "calisma": 3.0, "uyku": 7.5},
    ])
    assert r2["enough_data"] is False
    assert r2["delta_recent"]["genel"] == 5.0
    assert history_context_paragraph(r2) is None


def test_history_rising_trend_and_milestone():
    records = [
        {"mat": 55, "fiz": 58, "kim": 60, "genel": 58, "calisma": 2.0, "uyku": 7.5},
        {"mat": 62, "fiz": 64, "kim": 65, "genel": 64, "calisma": 3.0, "uyku": 7.5},
        {"mat": 68, "fiz": 70, "kim": 71, "genel": 70, "calisma": 3.5, "uyku": 8.0},
        {"mat": 74, "fiz": 76, "kim": 76, "genel": 75, "calisma": 4.5, "uyku": 8.0},
    ]
    t = analyze_history(records)
    assert t["enough_data"] is True
    assert t["series"]["genel"]["direction"] == "yukselis"
    assert t["series"]["genel"]["slope"] > 4.0
    assert t["series"]["genel"]["forecast_next"] > 75.0
    assert t["milestone"] is not None and t["milestone"]["target"] == 80
    assert t["habit_insight"] is not None
    para = history_context_paragraph(t)
    assert para is not None and "KİŞİSEL GEÇMİŞ" in para


def test_history_drop_alert():
    records = [
        {"mat": 80, "fiz": 82, "kim": 78, "genel": 80, "calisma": 4.0, "uyku": 8.0},
        {"mat": 74, "fiz": 75, "kim": 73, "genel": 74, "calisma": 3.0, "uyku": 7.0},
        {"mat": 66, "fiz": 68, "kim": 67, "genel": 67, "calisma": 2.0, "uyku": 6.5},
    ]
    t = analyze_history(records)
    assert t["series"]["genel"]["direction"] == "dusus"
    assert t["series"]["genel"]["consecutive_drops"] == 2
    assert any(a["type"] == "dusus" for a in t["alerts"])


def test_history_plateau_alert():
    records = [
        {"mat": 70, "fiz": 69, "kim": 71, "genel": 70, "calisma": 3.0, "uyku": 8.0},
        {"mat": 71, "fiz": 70, "kim": 70, "genel": 70, "calisma": 3.0, "uyku": 8.0},
        {"mat": 70, "fiz": 71, "kim": 71, "genel": 71, "calisma": 3.0, "uyku": 8.0},
    ]
    t = analyze_history(records)
    assert t["series"]["genel"]["plateau"] is True
    assert any(a["type"] == "plato" for a in t["alerts"])
