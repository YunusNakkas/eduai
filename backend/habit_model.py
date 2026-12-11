"""Alışkanlık modeli — yalnızca çalışma ve uyku saatinden BEKLENEN not ortalamasını tahmin eder.

Notlu modelden (ml_context.py) tamamen bağımsızdır. Amaç dürüst, sızıntısız bir tahmin:
    Girdi  = study_hours + sleep_hours   (notlar KULLANILMAZ)
    Hedef  = 3 dersin not ortalaması (sürekli, 0-100)

Neden regresyon? Eski sürüm Düşük/Orta/Yüksek sınıflandırması yapıyordu (macro F1 ~0.42).
Regresyon aynı bilgiyi kaybetmeden daha zengin verir: "alışkanlıklarına göre beklenen
ortalaman ~68, benzer alışkanlıktaki öğrencilerin yarısı 60-76 arası alıyor" ve
"+1 saat çalışma ≈ +6.7 puan". Bu, what-if simülasyonunun da temelidir.
Denenen modeller (5-fold CV, R²): Linear 0.33 · Poly-2 0.30 · RF 0.28 · GBR 0.26 →
en basit ve açıklanabilir olan seçildi.

Koşullu güven bandı (QuantileRegressor, %25-%75): veride düşük çalışma saatlerinde not
dağılımı daha geniş, yüksek çalışma saatlerinde daha dardır (heteroskedastik). Sabit
artık aralığı yerine lineer kantil regresyonu ile çalışma saatine göre daralan gerçek
%25-%75 bandı tahmin edilir (5-fold CV kapsaması ~%50).

Monotonluk kısıtı (sorumlu yapay zeka): veride uyku arttıkça not DÜŞÜYOR gibi görünüyor
(büyük ihtimalle sentetik veri / karıştırıcı etki). Model bunu öğrenirse dolaylı olarak
"daha az uyu" der. Bu yüzden LinearRegression(positive=True) kullanılır: hiçbir alışkanlık
artışı daha düşük not tahmini üretemez; uyku katsayısı bilinçli olarak 0'a iner (kantil
regresyonu da yalnızca study_hours kullanır). Uyku tavsiyesi veriden değil sağlık
kılavuzundan gelir (SLEEP_*).
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import joblib  # type: ignore
import numpy as np  # type: ignore
import pandas as pd  # type: ignore

HABIT_FEATURES = ["study_hours", "sleep_hours"]
GRADE_COLS = ["math score", "physical score", "chemical score"]
HABIT_MODEL_FILE = "aliskanlik_modeli.joblib"
CSV_PATH = "StudentsPerformance_Extended.csv"
LEVEL_NAMES = ["Düşük", "Orta", "Yüksek"]
MODEL_KIND = "regression_v2"  # eski bundle'ları yeniden eğitmeyi tetikler

# Uyku kılavuzu (genel öneri: 7-9 saat). Uyku tavsiyesi bu aralıktan gelir, modelden DEĞİL.
SLEEP_MIN = 7.0
SLEEP_MAX = 9.0


def average_score(df: pd.DataFrame) -> pd.Series:
    return df[GRADE_COLS].mean(axis=1)


def grade_bins(df: pd.DataFrame) -> list[float]:
    """3 not-seviyesinin sınır değerleri (ortalama puan eşikleri, eşit dilimler)."""
    _, bins = pd.qcut(average_score(df), q=3, labels=False, duplicates="drop", retbins=True)
    return [float(b) for b in bins]


def grade_tier_from_avg(avg: float, bins: list[float]) -> int:
    """Bir not ortalamasını 3 seviyeye (0/1/2) eşler."""
    if avg <= bins[1]:
        return 0
    if avg <= bins[2]:
        return 1
    return 2


def build_pipeline():
    """Alışkanlık modelinin pipeline'ı (eğitim ve dürüst değerlendirme aynısını kullanır)."""
    from sklearn.linear_model import LinearRegression  # type: ignore
    from sklearn.pipeline import Pipeline  # type: ignore
    from sklearn.preprocessing import StandardScaler  # type: ignore

    return Pipeline(
        [
            ("scaler", StandardScaler()),
            # positive=True → monotonluk kısıtı: daha çok çalışma/uyku asla daha düşük tahmin vermez
            ("regressor", LinearRegression(positive=True)),
        ]
    )


def per_hour_effects(pipeline) -> dict[str, float]:
    """Ölçeklenmiş katsayıları ham birime çevirir: 1 saat artış kaç puan?"""
    coef = pipeline.named_steps["regressor"].coef_
    scale = pipeline.named_steps["scaler"].scale_
    return {f: float(c / s) for f, c, s in zip(HABIT_FEATURES, coef, scale)}


def build_quantile_regressor(quantile: float):
    """Koşullu %25 / %75 not bandı için lineer kantil regresyonu (yalnızca study_hours)."""
    from sklearn.linear_model import QuantileRegressor  # type: ignore

    return QuantileRegressor(quantile=quantile, alpha=0.0)


def train_habit_model(project_root: Path) -> dict[str, Any]:
    """Modeli eğitir; dürüst CV metrikleri, CV artıkları ve kantil bandıyla kaydeder."""
    from sklearn.model_selection import KFold, cross_val_predict  # type: ignore

    df = pd.read_csv(project_root / CSV_PATH).dropna()
    X = df[HABIT_FEATURES]
    X_study = df[["study_hours"]]
    y = average_score(df)

    pipeline = build_pipeline()
    cv = KFold(n_splits=5, shuffle=True, random_state=42)
    # Artıklar modelin GÖRMEDİĞİ verilerden → dürüst CV değerlendirmesi
    resid = (y - cross_val_predict(pipeline, X, y, cv=cv)).to_numpy()
    ss_tot = float(((y - y.mean()) ** 2).sum())
    pipeline.fit(X, y)

    # Koşullu %25-%75 bandı: çalışma saati arttıkça daralan gerçek belirsizlik aralığı
    q25_cv = cross_val_predict(build_quantile_regressor(0.25), X_study, y, cv=cv)
    q75_cv = cross_val_predict(build_quantile_regressor(0.75), X_study, y, cv=cv)
    cv_iqr_coverage = float(((y >= q25_cv) & (y <= q75_cv)).mean())

    qr25 = build_quantile_regressor(0.25).fit(X_study, y)
    qr75 = build_quantile_regressor(0.75).fit(X_study, y)

    bundle = {
        "kind": MODEL_KIND,
        "pipeline": pipeline,
        "features": HABIT_FEATURES,
        "cv_r2": 1.0 - float((resid ** 2).sum()) / ss_tot,
        "cv_mae": float(np.abs(resid).mean()),
        "baseline_mae": float((y - y.mean()).abs().mean()),
        "resid_q": {q: float(np.percentile(resid, q)) for q in (10, 25, 75, 90)},
        "q25": {"intercept": float(qr25.intercept_), "slope": float(qr25.coef_[0])},
        "q75": {"intercept": float(qr75.intercept_), "slope": float(qr75.coef_[0])},
        "cv_iqr_coverage": cv_iqr_coverage,
        "effects": per_hour_effects(pipeline),
        "study_max": float(X["study_hours"].max()),
        "grade_bins": grade_bins(df),
    }
    joblib.dump(bundle, project_root / HABIT_MODEL_FILE)
    return bundle


def load_habit_model(project_root: Path) -> dict[str, Any] | None:
    """Kayıtlı modeli döndürür; yoksa ya da eski formattaysa None."""
    path = project_root / HABIT_MODEL_FILE
    if not path.is_file():
        return None
    bundle = joblib.load(path)
    return bundle if isinstance(bundle, dict) and bundle.get("kind") == MODEL_KIND else None


def ensure_habit_model(project_root: Path) -> dict[str, Any]:
    """Model yoksa / eski formattaysa eğitir, varsa yükler."""
    existing = load_habit_model(project_root)
    return existing if existing is not None else train_habit_model(project_root)


def expected_score(bundle: dict[str, Any], study_hours: float, sleep_hours: float) -> float:
    """Alışkanlıklara göre beklenen not ortalaması (0-100).

    Çalışma saati eğitim verisinin üst sınırına kıstırılır: veride hiç görülmemiş
    değerlere (örn. 14 saat) doğrusal uzatma yapıp abartılı vaatte bulunmamak için.
    """
    study = min(max(float(study_hours), 0.0), bundle["study_max"])
    X = pd.DataFrame([[study, float(sleep_hours)]], columns=HABIT_FEATURES)
    return float(np.clip(bundle["pipeline"].predict(X)[0], 0.0, 100.0))


def expected_range(bundle: dict[str, Any], study_hours: float, sleep_hours: float) -> tuple[float, float]:
    """Benzer çalışma süresindeki öğrencilerin ortadaki yarısı (%25-%75 koşullu bant)."""
    study = min(max(float(study_hours), 0.0), bundle["study_max"])
    exp = expected_score(bundle, study_hours, sleep_hours)
    lo = float(np.clip(bundle["q25"]["intercept"] + bundle["q25"]["slope"] * study, 0.0, 100.0))
    hi = float(np.clip(bundle["q75"]["intercept"] + bundle["q75"]["slope"] * study, 0.0, 100.0))
    # Güvenlik: kantil çizgileri hiçbir noktada beklenen değerin tersine geçmesin
    return min(lo, exp), max(hi, exp)


def simulator_params(bundle: dict[str, Any]) -> dict[str, Any]:
    """What-if simülatörü için modelin tamamı (lineer olduğu için birkaç sayı yeter).

    Tarayıcı bu sayılarla beklenen notu ve %25-%75 kantil bandını anında hesaplar;
    slider her oynadığında sunucuya istek gitmez. Formüller expected_score() ve
    expected_range() ile birebir aynıdır:
        exp = clip(intercept + study_effect·min(study, study_max) + sleep_effect·sleep, 0, 100)
        q25 = min(clip(q25_intercept + q25_slope·min(study, study_max), 0, 100), exp)
        q75 = max(clip(q75_intercept + q75_slope·min(study, study_max), 0, 100), exp)
    """
    X0 = pd.DataFrame([[0.0, 0.0]], columns=HABIT_FEATURES)
    return {
        "intercept": round(float(bundle["pipeline"].predict(X0)[0]), 4),
        "study_effect": round(bundle["effects"]["study_hours"], 4),
        "sleep_effect": round(bundle["effects"]["sleep_hours"], 4),
        "study_max": bundle["study_max"],
        "resid_lo": round(bundle["resid_q"][25], 2),
        "resid_hi": round(bundle["resid_q"][75], 2),
        "q25_intercept": round(bundle["q25"]["intercept"], 4),
        "q25_slope": round(bundle["q25"]["slope"], 4),
        "q75_intercept": round(bundle["q75"]["intercept"], 4),
        "q75_slope": round(bundle["q75"]["slope"], 4),
        "grade_bins": [round(b, 2) for b in bundle["grade_bins"]],
        "level_names": LEVEL_NAMES,
        "sleep_min": SLEEP_MIN,
        "sleep_max": SLEEP_MAX,
    }
