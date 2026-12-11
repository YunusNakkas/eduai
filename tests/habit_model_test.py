"""Alışkanlık modeli testi — sadece çalışma + uyku saatinden beklenen not ortalaması.

Notlar GİRDİ DEĞİLDİR (label leakage yok); bu yüzden R² orta düzeydedir ve bu
DÜRÜST bir skordur: alışkanlıklar başarıyı kısmen açıklar.

Çalıştırma (proje kökünden):
    python tests/habit_model_test.py          # rapor
    python -m pytest tests/habit_model_test.py # assert'ler
"""
import sys
from pathlib import Path

import numpy as np  # type: ignore
import pandas as pd  # type: ignore
from sklearn.metrics import mean_absolute_error, r2_score  # type: ignore
from sklearn.model_selection import train_test_split  # type: ignore

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from backend.gap_analysis import analyze_gap  # noqa: E402
from backend.habit_model import (  # noqa: E402
    HABIT_FEATURES,
    SLEEP_MIN,
    average_score,
    build_pipeline,
    ensure_habit_model,
    expected_range,
    expected_score,
    per_hour_effects,
    simulator_params,
)

CSV_PATH = PROJECT_ROOT / "StudentsPerformance_Extended.csv"


def _holdout():
    """DÜRÜST değerlendirme: modeli SADECE train'e eğit, test'i hiç görmesin."""
    df = pd.read_csv(CSV_PATH).dropna()
    X, y = df[HABIT_FEATURES], average_score(df)
    X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.20, random_state=42)
    pipe = build_pipeline().fit(X_tr, y_tr)
    return pipe, X_te, y_te, float(y_tr.mean())


def test_beats_mean_baseline():
    pipe, X_te, y_te, train_mean = _holdout()
    mae = mean_absolute_error(y_te, pipe.predict(X_te))
    baseline = mean_absolute_error(y_te, np.full(len(y_te), train_mean))
    assert mae < baseline * 0.95
    assert r2_score(y_te, pipe.predict(X_te)) > 0.15


def test_monotonic_no_negative_effects():
    """Daha çok çalışma ya da uyku asla daha düşük not tahmini vermemeli."""
    pipe, *_ = _holdout()
    assert all(v >= 0 for v in per_hour_effects(pipe).values())
    bundle = ensure_habit_model(PROJECT_ROOT)
    for study in (1.0, 3.0, 5.0):
        assert expected_score(bundle, study, 9.5) >= expected_score(bundle, study, 6.0)
        assert expected_score(bundle, study + 1, 8.0) >= expected_score(bundle, study, 8.0)


def test_never_advises_less_sleep():
    for sleep in (4.0, 6.5, 7.5, 9.0, 10.5):
        for scores in ((40, 45, 50), (70, 70, 70), (95, 95, 95)):
            r = analyze_gap(PROJECT_ROOT, *scores, study_hours=3.0, sleep_hours=sleep)
            assert r["target"]["sleep"] >= max(sleep, SLEEP_MIN)


def test_gap_verdicts():
    lazy_genius = analyze_gap(PROJECT_ROOT, 95, 95, 95, study_hours=1.0, sleep_hours=8.0)
    assert lazy_genius["verdict"] == "risk"
    assert lazy_genius["target"]["study"] > 1.0
    hard_worker = analyze_gap(PROJECT_ROOT, 45, 45, 45, study_hours=6.0, sleep_hours=8.0)
    assert hard_worker["verdict"] == "potansiyel"
    lo, hi = lazy_genius["expected_range"]
    assert lo <= lazy_genius["expected_score"] <= hi


def test_simulator_matches_backend():
    """Tarayıcıdaki what-if formülü, backend'in expected_score() ve expected_range() ile aynı sonucu vermeli."""
    bundle = ensure_habit_model(PROJECT_ROOT)
    p = simulator_params(bundle)
    for study, sleep in ((0, 6), (2.5, 7.5), (4, 9), (12, 8)):
        s = min(max(study, 0), p["study_max"])
        js = min(max(p["intercept"] + p["study_effect"] * s + p["sleep_effect"] * sleep, 0), 100)
        assert abs(js - expected_score(bundle, study, sleep)) < 0.01
        lo = min(min(max(p["q25_intercept"] + p["q25_slope"] * s, 0), 100), js)
        hi = max(min(max(p["q75_intercept"] + p["q75_slope"] * s, 0), 100), js)
        b_lo, b_hi = expected_range(bundle, study, sleep)
        assert abs(lo - b_lo) < 0.01 and abs(hi - b_hi) < 0.01


def test_quantile_band_calibrated_and_narrows():
    """Kantil bandı CV'de ~%50 kapsamalı ve çalışma saati arttıkça daralmalı (heteroskedastik)."""
    bundle = ensure_habit_model(PROJECT_ROOT)
    assert 0.44 <= bundle["cv_iqr_coverage"] <= 0.56
    lo1, hi1 = expected_range(bundle, 1.0, 8.0)
    lo6, hi6 = expected_range(bundle, 6.0, 8.0)
    assert lo1 <= expected_score(bundle, 1.0, 8.0) <= hi1
    assert lo6 <= expected_score(bundle, 6.0, 8.0) <= hi6
    assert (hi6 - lo6) < (hi1 - lo1)


def main() -> None:
    bundle = ensure_habit_model(PROJECT_ROOT)
    pipe, X_te, y_te, train_mean = _holdout()
    pred = pipe.predict(X_te)

    print("\n📂 Alışkanlık Modeli (çalışma + uyku → beklenen not ortalaması)")
    print(f"   Test seti: {len(X_te)} öğrenci (%20) — eğitimde GÖSTERİLMEDİ")
    print(f"   5-fold CV  R²: {bundle['cv_r2']:.3f} · MAE: {bundle['cv_mae']:.2f} puan")
    print("\n" + "=" * 60)
    print("🎯 TEST SETİ")
    print("=" * 60)
    print(f"   R²  : {r2_score(y_te, pred):.3f}")
    print(f"   MAE : {mean_absolute_error(y_te, pred):.2f} puan")
    print(f"   Baseline MAE (hep ortalamayı tahmin et): "
          f"{mean_absolute_error(y_te, np.full(len(y_te), train_mean)):.2f} puan")
    print("\n📐 Saat başına etki (monotonluk kısıtlı)")
    for f, v in per_hour_effects(pipe).items():
        print(f"   {f:12s}: {v:+.2f} puan / saat")
    q25, q75 = bundle["q25"], bundle["q75"]
    lo1, hi1 = expected_range(bundle, 1.0, 8.0)
    lo6, hi6 = expected_range(bundle, 6.0, 8.0)
    print(f"\n📏 Koşullu %25-%75 kantil bandı (5-fold CV kapsama: %{bundle['cv_iqr_coverage']*100:.1f})")
    print(f"   q25 = {q25['intercept']:.1f} + {q25['slope']:.2f}·çalışma  |  q75 = {q75['intercept']:.1f} + {q75['slope']:.2f}·çalışma")
    print(f"   1 saat → {lo1:.1f}-{hi1:.1f} (genişlik {hi1-lo1:.1f})  ·  6 saat → {lo6:.1f}-{hi6:.1f} (genişlik {hi6-lo6:.1f})")
    print("\n✅ R² orta düzeyse normaldir — alışkanlıklar başarıyı kısmen açıklar.")


if __name__ == "__main__":
    main()
