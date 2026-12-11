"""Öğrenci profil kümeleri — dengeli özellikli KMeans (denetimsiz) + z-skor profili.

Bu modül ETİKET kullanmaz. 3 ders notu birbiriyle çok yüksek korelasyonlu (r ~0.80-0.94)
olduğu için KMeans'e ham 3 notu ayrı ayrı vermek not seviyesine alışkanlıklara kıyasla
~3 kat ağırlık veriyordu. Bunun yerine her öğrenci 4 dengeli boyutta kümelenir:
    1) avg_score   : 3 dersin ortalaması (genel başarı düzeyi)
    2) score_std   : 3 ders arasındaki standart sapma (dersler arası dengesizlik)
    3) study_hours : günlük çalışma süresi
    4) sleep_hours : günlük uyku süresi

Neden sınıflandırma değil? Önceki sürüm notların ortalamasından 5'li etiket üretip yine
aynı notlarla Random Forest'a tahmin ettiriyordu (label leakage → sahte %100 F1). Burada
tahmin edilecek bir etiket yok; amaç "bu öğrenci hangi gruba benziyor ve o gruptan nasıl
farklılaşıyor?" sorusu. Değerlendirme de buna uygun: F1 değil silhouette skoru.

Dürüst not: verideki doğal küme yapısı zayıftır (silhouette ~0.21); kümeler kesin
sınıflar değil, koçluk için anlamlı 4 profil (temel, dersleri dengesiz orta,
az uyuyan üst, dinlenmiş üst) üretir.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import joblib  # type: ignore
import numpy as np
import pandas as pd  # type: ignore

FEATURE_COLS = ["math score", "physical score", "chemical score", "study_hours", "sleep_hours"]
SCORE_COLS = FEATURE_COLS[:3]
CLUSTER_COLS = ["avg_score", "score_std", "study_hours", "sleep_hours"]
CSV_PATH = "StudentsPerformance_Extended.csv"
MODEL_FILE = "profil_kumeleri.joblib"
MODEL_KIND = "kmeans_v2"
N_CLUSTERS = 4
RANDOM_STATE = 42

_LABELS_TR = {
    "math score": "Matematik", "physical score": "Fizik", "chemical score": "Kimya",
    "study_hours": "Çalışma", "sleep_hours": "Uyku",
}


def cluster_features(df: pd.DataFrame) -> pd.DataFrame:
    """Ham 5 sütundan dengeli 4 boyutlu kümeleme özelliklerini üretir."""
    scores = df[SCORE_COLS]
    return pd.DataFrame({
        "avg_score": scores.mean(axis=1),
        "score_std": scores.std(axis=1, ddof=0),
        "study_hours": df["study_hours"].astype(float),
        "sleep_hours": df["sleep_hours"].astype(float),
    }, index=df.index)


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


def _profile_name(center: dict[str, float], cluster_stats: dict[str, dict[str, float]]) -> str:
    """Küme merkezinden okunabilir ad: '<seviye> · <ayırt edici özellikler>'."""
    def z(col: str) -> float:
        std = cluster_stats[col]["std"]
        return 0.0 if not std else (center[col] - cluster_stats[col]["mean"]) / std

    z_avg = z("avg_score")
    level = "Temel seviye" if z_avg < -0.5 else ("Üst seviye" if z_avg > 0.5 else "Orta seviye")

    traits = []
    if z("score_std") > 0.5:
        traits.append("dersler dengesiz")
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
    Xc = cluster_features(df)

    pipeline = build_pipeline().fit(Xc)
    scaler, km = pipeline.named_steps["scaler"], pipeline.named_steps["kmeans"]
    raw_labels = km.labels_
    silhouette = float(silhouette_score(scaler.transform(Xc), raw_labels))

    stats = {c: {"mean": float(df[c].mean()), "std": float(df[c].std())} for c in FEATURE_COLS}
    cluster_stats = {c: {"mean": float(Xc[c].mean()), "std": float(Xc[c].std())} for c in CLUSTER_COLS}

    # Kümeleri ortalama nota göre sırala → 0 = en düşük; ham KMeans id'si → sıra
    cluster_avgs = [float(Xc.loc[raw_labels == r, "avg_score"].mean()) for r in range(N_CLUSTERS)]
    order = np.argsort(cluster_avgs)
    mapping = {int(raw): rank for rank, raw in enumerate(order)}
    profiles = []
    for raw in order:
        mask = raw_labels == raw
        center = {c: float(df.loc[mask, c].mean()) for c in FEATURE_COLS}
        center["avg_score"] = float(Xc.loc[mask, "avg_score"].mean())
        center["score_std"] = float(Xc.loc[mask, "score_std"].mean())
        profiles.append({
            "name": _profile_name(center, cluster_stats),
            "center": {c: round(v, 1) for c, v in center.items()},
            "share": round(float(mask.mean()), 3),
        })

    bundle = {
        "kind": MODEL_KIND,
        "cluster_features": CLUSTER_COLS,
        "pipeline": pipeline,
        "stats": stats,
        "cluster_stats": cluster_stats,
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
    X_raw = pd.DataFrame([[values[c] for c in FEATURE_COLS]], columns=FEATURE_COLS)
    raw = int(bundle["pipeline"].predict(cluster_features(X_raw))[0])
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
    student_std = float(np.std([values[c] for c in SCORE_COLS]))

    # Öğrencinin kendi grubunun tipik üyesinden farkı (en belirgin 3 fark)
    diffs = []
    for c in FEATURE_COLS:
        d = values[c] - profile["center"][c]
        unit = " saat" if c in ("study_hours", "sleep_hours") else " puan"
        diffs.append((abs(d) / stats[c]["std"], f"{_LABELS_TR[c]} {d:+.1f}{unit}"))
    top_diffs = [t for _, t in sorted(diffs, reverse=True)[:3]]
    c = profile["center"]

    paragraf = (
        f"Öğrenci profil kümesi (KMeans, denetimsiz, {data['n_clusters']} profil — "
        f"ortalama+dengesizlik+çalışma+uyku): '{profile['name']}' (veri setinin %{round(profile['share'] * 100)}'i). "
        f"Bu grubun tipik öğrencisi: Matematik {c['math score']}, Fizik {c['physical score']}, "
        f"Kimya {c['chemical score']} (dersler arası std {c['score_std']}), "
        f"günde {c['study_hours']} saat çalışma, {c['sleep_hours']} saat uyku. "
        f"Öğrencinin gruptan en belirgin farkları: {', '.join(top_diffs)} "
        f"(öğrencinin dersler arası std: {student_std:.1f}). "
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
