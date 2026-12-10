"""Öğrenci profil kümeleri — KMeans (denetimsiz) + z-skor profili.

Bu modül ETİKET kullanmaz. Öğrencileri 3 not + çalışma + uyku saatine göre benzer
profillere ayırır ve her yeni öğrenciyi en yakın profile yerleştirir.

Neden sınıflandırma değil? Önceki sürüm notların ortalamasından 5'li etiket üretip yine
aynı notlarla Random Forest'a tahmin ettiriyordu (label leakage → sahte %100 F1). Burada
tahmin edilecek bir etiket yok; amaç "bu öğrenci hangi gruba benziyor ve o gruptan nasıl
farklılaşıyor?" sorusu. Değerlendirme de buna uygun: F1 değil silhouette skoru.

Dürüst not: verideki doğal küme yapısı zayıftır (silhouette k=2..7 için ~0.20-0.34).
k=4 seçildi çünkü notları benzer iki orta grubu alışkanlıklarıyla ayırıyor (biri daha çok
çalışıp daha az uyuyor, diğeri tersi); bu, tavsiye için k=2'den daha anlamlı.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import joblib  # type: ignore
import numpy as np
import pandas as pd  # type: ignore

FEATURE_COLS = ["math score", "physical score", "chemical score", "study_hours", "sleep_hours"]
SCORE_COLS = FEATURE_COLS[:3]
CSV_PATH = "StudentsPerformance_Extended.csv"
MODEL_FILE = "profil_kumeleri.joblib"
MODEL_KIND = "kmeans_v1"
N_CLUSTERS = 4
RANDOM_STATE = 42

_LABELS_TR = {
    "math score": "Matematik", "physical score": "Fizik", "chemical score": "Kimya",
    "study_hours": "Çalışma", "sleep_hours": "Uyku",
}


def z_skoru_durumu(skor: float, mean: float, std: float) -> str:
    if std == 0 or std is None or np.isnan(std):
        return "Ortalama Seviyede"
    z_score = (skor - mean) / std
    if z_score < -1:
        return "Çok Düşük (Kritik)"
    if -1 <= z_score < -0.2:
        return "Ortalamanın Altında (Geliştirilmeli)"
    if -0.2 <= z_score <= 0.5:
        return "Ortalama Seviyede"
    if 0.5 < z_score <= 1.5:
        return "Ortalamanın Üstünde (İyi)"
    return "Çok Yüksek (Mükemmel)"


def build_pipeline():
    from sklearn.cluster import KMeans  # type: ignore
    from sklearn.pipeline import Pipeline  # type: ignore
    from sklearn.preprocessing import StandardScaler  # type: ignore

    return Pipeline([
        ("scaler", StandardScaler()),
        ("kmeans", KMeans(n_clusters=N_CLUSTERS, n_init=20, random_state=RANDOM_STATE)),
    ])


def _profile_name(center: dict[str, float], stats: dict[str, dict[str, float]], avg_mean: float, avg_std: float) -> str:
    """Küme merkezinden okunabilir ad: '<seviye> · <alışkanlık farkı>'."""
    avg = float(np.mean([center[c] for c in SCORE_COLS]))
    z_avg = (avg - avg_mean) / avg_std
    level = "Temel seviye" if z_avg < -0.5 else ("Üst seviye" if z_avg > 0.5 else "Orta seviye")

    def z(col: str) -> float:
        return (center[col] - stats[col]["mean"]) / stats[col]["std"]

    traits = []
    if z("study_hours") > 0.5:
        traits.append("çok çalışan")
    elif z("study_hours") < -0.5:
        traits.append("az çalışan")
    if z("sleep_hours") > 0.5:
        traits.append("daha çok uyuyan")
    elif z("sleep_hours") < -0.5:
        traits.append("daha az uyuyan")
    return f"{level} · {', '.join(traits) if traits else 'dengeli'}"


def train_cluster_model(project_root: Path) -> dict[str, Any]:
    from sklearn.metrics import silhouette_score  # type: ignore

    path = project_root / CSV_PATH
    if not path.is_file():
        raise FileNotFoundError(f"Proje kökünde {CSV_PATH} bulunamadı; profil kümeleri eğitilemiyor.")
    df = pd.read_csv(path).dropna()
    X = df[FEATURE_COLS]

    pipeline = build_pipeline().fit(X)
    scaler, km = pipeline.named_steps["scaler"], pipeline.named_steps["kmeans"]
    raw_labels = km.labels_
    silhouette = float(silhouette_score(scaler.transform(X), raw_labels))

    stats = {c: {"mean": float(df[c].mean()), "std": float(df[c].std())} for c in FEATURE_COLS}
    avg = df[SCORE_COLS].mean(axis=1)
    centers_raw = scaler.inverse_transform(km.cluster_centers_)

    # Kümeleri ortalama nota göre sırala → 0 = en düşük; ham KMeans id'si → sıra
    order = np.argsort(centers_raw[:, :3].mean(axis=1))
    mapping = {int(raw): rank for rank, raw in enumerate(order)}
    profiles = []
    for raw in order:
        center = {c: float(v) for c, v in zip(FEATURE_COLS, centers_raw[raw])}
        profiles.append({
            "name": _profile_name(center, stats, float(avg.mean()), float(avg.std())),
            "center": {c: round(v, 1) for c, v in center.items()},
            "share": round(float((raw_labels == raw).mean()), 3),
        })

    bundle = {
        "kind": MODEL_KIND,
        "pipeline": pipeline,
        "stats": stats,
        "cluster_mapping": mapping,
        "profiles": profiles,
        "silhouette": silhouette,
        "n_clusters": N_CLUSTERS,
    }
    joblib.dump(bundle, project_root / MODEL_FILE)
    return bundle


def load_model_bundle(project_root: Path) -> dict[str, Any] | None:
    path = project_root / MODEL_FILE
    if not path.is_file():
        return None
    try:
        bundle = joblib.load(path)
    except Exception:
        return None
    return bundle if isinstance(bundle, dict) and bundle.get("kind") == MODEL_KIND else None


def ensure_sklearn_model(project_root: Path) -> None:
    """Profil kümeleri yoksa (veya eski formattaysa) CSV'den eğitir."""
    if load_model_bundle(project_root) is None:
        train_cluster_model(project_root)


def assign_profile(bundle: dict[str, Any], values: dict[str, float]) -> tuple[int, dict[str, Any]]:
    """Öğrenciyi en yakın profile yerleştirir → (sıra, profil)."""
    X = pd.DataFrame([[values[c] for c in FEATURE_COLS]], columns=FEATURE_COLS)
    raw = int(bundle["pipeline"].predict(X)[0])
    rank = int(bundle["cluster_mapping"][raw])
    return rank, bundle["profiles"][rank]


def ml_context_paragraph(
    project_root: Path,
    mat_avg: int,
    fiz_avg: int,
    kim_avg: int,
    calisma: float,
    uyku: float,
) -> tuple[str | None, dict[str, Any]]:
    data = load_model_bundle(project_root)
    if not data:
        return None, {"sklearn_ran": False, "hata": "model_yuklenemedi"}

    values = {
        "math score": float(mat_avg), "physical score": float(fiz_avg), "chemical score": float(kim_avg),
        "study_hours": float(calisma), "sleep_hours": float(uyku),
    }
    try:
        rank, profile = assign_profile(data, values)
    except (KeyError, TypeError, ValueError):
        return None, {"sklearn_ran": False, "hata": "model_bozuk"}

    stats = data["stats"]
    analiz = {_LABELS_TR[c]: z_skoru_durumu(values[c], stats[c]["mean"], stats[c]["std"]) for c in FEATURE_COLS}

    # Öğrencinin kendi grubunun tipik üyesinden farkı (en belirgin 3 fark)
    diffs = []
    for c in FEATURE_COLS:
        d = values[c] - profile["center"][c]
        unit = " saat" if c in ("study_hours", "sleep_hours") else " puan"
        diffs.append((abs(d) / stats[c]["std"], f"{_LABELS_TR[c]} {d:+.1f}{unit}"))
    top_diffs = [t for _, t in sorted(diffs, reverse=True)[:3]]
    c = profile["center"]

    paragraf = (
        f"Öğrenci profil kümesi (KMeans, denetimsiz, {data['n_clusters']} profil): "
        f"'{profile['name']}' (veri setinin %{round(profile['share'] * 100)}'i). "
        f"Bu grubun tipik öğrencisi: Matematik {c['math score']}, Fizik {c['physical score']}, "
        f"Kimya {c['chemical score']}, günde {c['study_hours']} saat çalışma, {c['sleep_hours']} saat uyku. "
        f"Öğrencinin gruptan en belirgin farkları: {', '.join(top_diffs)}. "
        f"İstatistiksel profil: Matematik ({analiz['Matematik']}), Fizik ({analiz['Fizik']}), "
        f"Kimya ({analiz['Kimya']}), Günlük çalışma ({calisma} saat — {analiz['Çalışma']}), "
        f"Uyku ({uyku} saat — {analiz['Uyku']}). Bu bağlamı tavsiyelerinde dikkate al."
    )
    meta = {
        "sklearn_ran": True,
        "method": "kmeans",
        "profile_rank": rank,
        "profile_name": profile["name"],
        "profile_center": profile["center"],
        "profile_share": profile["share"],
        "differences_from_profile": top_diffs,
        "silhouette": round(data["silhouette"], 3),
        "z_skor_ozetleri": analiz,
    }
    return paragraf, meta
