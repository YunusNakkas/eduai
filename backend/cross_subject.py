"""Çapraz ders teşhisi — her dersin notunu DİĞER İKİ DERSTEN tahmin ederek konu/temel eksiği saptar.

Alışkanlık modelinden ve KMeans'ten bağımsızdır; sıfır veri sızıntısı (leakage) vardır:
    mat ← physical + chemical   (5-fold CV R² ~0.67, MAE ~7.1)
    fiz ← math + chemical       (5-fold CV R² ~0.92, MAE ~3.4)
    kim ← math + physical       (5-fold CV R² ~0.91, MAE ~3.6)

Amaç: "Mat 55, Fiz 85, Kim 84" gibi profillerde sadece "Matematik düşük" demek yerine
"diğer iki dersteki seviyene göre Matematikten ~80 beklenirdi; burada genel çalışma değil,
Matematikte spesifik temel/konu eksiği var" teşhisini üretmektir.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import joblib  # type: ignore
import numpy as np
import pandas as pd  # type: ignore

CSV_PATH = "StudentsPerformance_Extended.csv"
MODEL_FILE = "capraz_ders_modeli.joblib"
MODEL_KIND = "cross_subject_v1"

SUBJECTS = (
    ("mat", "math score", "Matematik"),
    ("fiz", "physical score", "Fizik"),
    ("kim", "chemical score", "Kimya"),
)
_KEY_TO_COL = {k: col for k, col, _ in SUBJECTS}
_KEY_TO_LABEL = {k: lbl for k, _, lbl in SUBJECTS}


def train_cross_subject_model(project_root: Path) -> dict[str, Any]:
    """Her ders için diğer iki dersten beklenen notu tahmin eden 3 lineer model eğitir."""
    from sklearn.linear_model import LinearRegression  # type: ignore
    from sklearn.model_selection import KFold, cross_val_predict  # type: ignore

    path = project_root / CSV_PATH
    if not path.is_file():
        raise FileNotFoundError(f"Proje kökünde {CSV_PATH} bulunamadı; çapraz ders modeli eğitilemiyor.")
    df = pd.read_csv(path).dropna()
    cv = KFold(n_splits=5, shuffle=True, random_state=42)

    models: dict[str, dict[str, Any]] = {}
    for key, target_col, label in SUBJECTS:
        other_keys = [k for k, _, _ in SUBJECTS if k != key]
        other_cols = [_KEY_TO_COL[k] for k in other_keys]
        X = df[other_cols]
        y = df[target_col]

        reg = LinearRegression()
        pred_cv = cross_val_predict(reg, X, y, cv=cv)
        resid = (y - pred_cv).to_numpy()
        ss_tot = float(((y - y.mean()) ** 2).sum())
        reg.fit(X, y)

        models[key] = {
            "label": label,
            "inputs": other_keys,
            "intercept": float(reg.intercept_),
            "coefs": {ok: float(c) for ok, c in zip(other_keys, reg.coef_)},
            "cv_r2": 1.0 - float((resid ** 2).sum()) / ss_tot,
            "cv_mae": float(np.abs(resid).mean()),
            "resid_std": float(np.std(resid)),
            "resid_q": {q: float(np.percentile(resid, q)) for q in (10, 25, 75, 90)},
        }

    bundle = {
        "kind": MODEL_KIND,
        "models": models,
    }
    joblib.dump(bundle, project_root / MODEL_FILE)
    return bundle


def load_cross_subject_model(project_root: Path) -> dict[str, Any] | None:
    path = project_root / MODEL_FILE
    if not path.is_file():
        return None
    try:
        bundle = joblib.load(path)
    except Exception:
        return None
    return bundle if isinstance(bundle, dict) and bundle.get("kind") == MODEL_KIND else None


def ensure_cross_subject_model(project_root: Path) -> dict[str, Any]:
    existing = load_cross_subject_model(project_root)
    return existing if existing is not None else train_cross_subject_model(project_root)


def _status_from_resid(resid: float, q: dict[int, float]) -> str:
    if resid < q[10]:
        return "kritik_eksik"
    if resid < q[25]:
        return "eksik"
    if resid > q[90]:
        return "cok_guclu"
    if resid > q[75]:
        return "guclu"
    return "beklenen"


def diagnose_subjects(
    project_root: Path,
    math: float,
    physical: float,
    chemical: float,
) -> dict[str, Any]:
    """Öğrencinin 3 ders notunu çapraz regresyonlarla kıyaslayıp ders-özel eksik/güçlü yönleri döndürür."""
    bundle = ensure_cross_subject_model(project_root)
    scores = {"mat": float(math), "fiz": float(physical), "kim": float(chemical)}
    avg = (scores["mat"] + scores["fiz"] + scores["kim"]) / 3.0

    per_subject: dict[str, dict[str, Any]] = {}
    for key, _, label in SUBJECTS:
        m = bundle["models"][key]
        raw_exp = m["intercept"] + sum(m["coefs"][ok] * scores[ok] for ok in m["inputs"])
        exp = float(np.clip(raw_exp, 0.0, 100.0))
        resid = scores[key] - exp
        std = m["resid_std"] or 1.0
        z = resid / std
        q = m["resid_q"]
        per_subject[key] = {
            "label": label,
            "actual": round(scores[key], 1),
            "expected": round(exp, 1),
            "residual": round(resid, 1),
            "z_score": round(z, 2),
            "status": _status_from_resid(resid, q),
            "cv_r2": round(m["cv_r2"], 3),
            "cv_mae": round(m["cv_mae"], 2),
        }

    # Darboğaz (en belirgin ders-özel eksik): ortalamanın altında ve istatistiksel olarak anlamlı negatif sapma
    bottleneck_candidates = [
        (per_subject[k]["z_score"], k)
        for k in ("mat", "fiz", "kim")
        if scores[k] < avg - 1.5
        and (per_subject[k]["status"] == "kritik_eksik" or per_subject[k]["z_score"] <= -1.2)
    ]
    bottleneck_key = min(bottleneck_candidates)[1] if bottleneck_candidates else None

    # Öne çıkan güçlü ders: ortalamanın üstünde ve anlamlı pozitif sapma
    standout_candidates = [
        (per_subject[k]["z_score"], k)
        for k in ("mat", "fiz", "kim")
        if scores[k] > avg + 1.5
        and (per_subject[k]["status"] == "cok_guclu" or per_subject[k]["z_score"] >= 1.2)
    ]
    standout_key = max(standout_candidates)[1] if standout_candidates else None

    # Baskın sinyal seçimi: öne çıkan ders sapması darboğaz sapmasının belirgin şekilde
    # üstündeyse (örn. Mat 96, Fiz 62, Kim 61) gerçek neden "öne çıkan ders"tir.
    use_standout_primary = (
        standout_key is not None
        and (
            bottleneck_key is None
            or per_subject[standout_key]["z_score"] > abs(per_subject[bottleneck_key]["z_score"]) * 1.3
        )
    )

    if use_standout_primary and standout_key is not None:
        s = per_subject[standout_key]
        verdict = "one_cikan_ders"
        headline = f"{s['label']} diğer derslerinin belirgin önünde"
        message = (
            f"Diğer iki dersteki seviyene göre {s['label']} dersinden ~{s['expected']:g} beklenirken "
            f"{s['actual']:g} ({s['residual']:+.1f} puan) tutturmuşsun. "
            f"Bu dersteki çalışma yöntemini diğer iki derse de uyarlayabilirsin."
        )
    elif bottleneck_key:
        b = per_subject[bottleneck_key]
        verdict = "ders_ozel_eksik"
        headline = f"{b['label']} dersinde belirgin açık"
        message = (
            f"Diğer iki dersteki seviyene göre {b['label']} dersinden ~{b['expected']:g} beklenirdi; "
            f"mevcut ortalaman {b['actual']:g} ({b['residual']:+.1f} puan). "
            f"Bu tablo genel çalışma azlığından çok {b['label']} dersine özgü konu veya temel eksiğine işaret ediyor."
        )
    else:
        verdict = "dengeli"
        headline = "Dersler birbiriyle uyumlu"
        message = (
            "Matematik, Fizik ve Kimya notların birbirine göre beklenen aralıkta seyrediyor; "
            "tek bir derste izole bir kopukluk görünmüyor."
        )

    return {
        "verdict": verdict,
        "headline": headline,
        "message": message,
        "bottleneck": bottleneck_key,
        "bottleneck_label": _KEY_TO_LABEL[bottleneck_key] if bottleneck_key else None,
        "standout": standout_key,
        "standout_label": _KEY_TO_LABEL[standout_key] if standout_key else None,
        "subjects": per_subject,
    }


def cross_subject_paragraph(result: dict[str, Any]) -> str:
    """LLM prompt'una eklenecek tek paragraflık çapraz ders teşhisi özeti."""
    s = result["subjects"]
    parts = [
        f"{s[k]['label']} gerçek {s[k]['actual']:g} / diğer derslere göre beklenen ~{s[k]['expected']:g} ({s[k]['residual']:+.1f})"
        for k in ("mat", "fiz", "kim")
    ]
    return (
        f"ÇAPRAZ DERS TEŞHİSİ (dersler arası regresyon, CV R² 0.67-0.92): "
        f"{'; '.join(parts)}. "
        f"Teşhis: {result['headline']}. {result['message']} "
        f"Ders tavsiyelerinde bu çapraz farkı mutlaka kullan."
    )
