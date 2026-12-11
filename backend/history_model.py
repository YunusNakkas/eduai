"""Kişisel geçmiş & trend modeli — öğrencinin kendi analiz geçmişinden gidişat ve tahmin üretir.

Anonim 1000 kişilik CSV yerine doğrudan kullanıcının `analyses` tablosundaki kayıtlarını kullanır:
  - Üstel zaman ağırlıklı doğrusal regresyon (son analizler daha yüksek ağırlık taşır)
  - Ders bazlı ve genel ivme (puan/analiz), bir sonraki analiz projeksiyonu
  - Art arda düşüş (erken uyarı) ve plato (duraksama) tespiti
  - İvmeye dayalı sonraki hedef eşiği tahmini (ör. 70 / 80 / 85 / 90)
  - En az 4 kayıtta kişisel alışkanlık-not korelasyonu (yalnızca pozitif/sağlıklı yönde)

Dürüstlük ilkesi: 3'ten az kayıt varsa uydurma trend üretmez (`enough_data=False`).
"""
from __future__ import annotations

import math
from typing import Any, Iterable

import numpy as np

MIN_RECORDS = 3
DECAY_RATE = 0.35  # yeni analizlere üstel ağırlık (son kayıt = 1.0)
MILESTONES = (60, 70, 75, 80, 85, 90, 95)

_SERIES_META = (
    ("genel", "Genel Ortalama"),
    ("mat", "Matematik"),
    ("fiz", "Fizik"),
    ("kim", "Kimya"),
)


def records_from_orm(rows: Iterable[Any]) -> list[dict[str, Any]]:
    """SQLAlchemy Analysis satırlarını standart sözlük listesine çevirir."""
    out: list[dict[str, Any]] = []
    for r in rows:
        out.append({
            "mat": float(r.mat_avg),
            "fiz": float(r.fiz_avg),
            "kim": float(r.kim_avg),
            "genel": float(r.genel_ort),
            "uyku": float(r.uyku),
            "calisma": float(r.calisma),
        })
    return out


def _weighted_trend(values: list[float]) -> dict[str, Any]:
    y = np.asarray(values, dtype=float)
    n = len(y)
    x = np.arange(n, dtype=float)
    w = np.exp(DECAY_RATE * (x - (n - 1)))
    w_sum = float(w.sum())

    x_bar = float((w * x).sum() / w_sum)
    y_bar = float((w * y).sum() / w_sum)
    denom = float((w * (x - x_bar) ** 2).sum())
    slope = float((w * (x - x_bar) * (y - y_bar)).sum() / denom) if denom > 1e-9 else 0.0
    intercept = float(y_bar - slope * x_bar)

    y_hat = intercept + slope * x
    ss_res = float((w * (y - y_hat) ** 2).sum())
    ss_tot = float((w * (y - y_bar) ** 2).sum())
    r2 = max(0.0, 1.0 - ss_res / ss_tot) if ss_tot > 1e-9 else 1.0
    forecast = float(np.clip(intercept + slope * n, 0.0, 100.0))

    # Sondan geriye art arda düşüş sayısı
    consec_drops = 0
    for i in range(n - 1, 0, -1):
        if y[i] < y[i - 1] - 0.5:
            consec_drops += 1
        else:
            break

    last3 = y[-3:]
    plateau = bool((float(last3.max() - last3.min()) <= 3.0) and (y[-1] < 85.0))
    direction = "yukselis" if slope >= 1.2 else ("dusus" if slope <= -1.2 else "yatay")

    return {
        "current": round(float(y[-1]), 1),
        "first": round(float(y[0]), 1),
        "delta_total": round(float(y[-1] - y[0]), 1),
        "delta_recent": round(float(y[-1] - y[-2]), 1),
        "slope": round(slope, 2),
        "r2": round(r2, 3),
        "forecast_next": round(forecast, 1),
        "consecutive_drops": consec_drops,
        "plateau": plateau,
        "direction": direction,
    }


def _safe_corr(xs: list[float], ys: list[float], min_x_std: float = 0.3, min_y_std: float = 2.0) -> float | None:
    a, b = np.asarray(xs, dtype=float), np.asarray(ys, dtype=float)
    if len(a) < 4 or float(np.std(a)) < min_x_std or float(np.std(b)) < min_y_std:
        return None
    r = float(np.corrcoef(a, b)[0, 1])
    return None if np.isnan(r) else r


def analyze_history(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Kullanıcının analiz geçmişinden kişisel gidişat, erken uyarı ve projeksiyon döndürür."""
    n = len(records)
    if n < MIN_RECORDS:
        delta_recent = None
        if n == 2:
            delta_recent = {
                k: round(float(records[1][k]) - float(records[0][k]), 1)
                for k, _ in _SERIES_META
            }
            dg = delta_recent["genel"]
            summary = (
                f"Önceki analize göre genel ortalama {dg:+.1f} puan değişti "
                f"(kişisel trend tahmini için {MIN_RECORDS - n} analiz daha gerekli)."
            )
        else:
            summary = f"Kişisel trend tahmini için en az {MIN_RECORDS} analiz kaydı gerekli (şu an {n})."
        return {
            "enough_data": False,
            "count": n,
            "needed": MIN_RECORDS,
            "delta_recent": delta_recent,
            "headline": "Geçmiş birikiyor",
            "summary": summary,
            "series": {},
            "alerts": [],
            "milestone": None,
            "habit_insight": None,
        }

    series: dict[str, dict[str, Any]] = {}
    for key, label in _SERIES_META:
        st = _weighted_trend([float(r[key]) for r in records])
        st["label"] = label
        series[key] = st

    genel = series["genel"]
    subj_keys = ("mat", "fiz", "kim")
    fastest_up = max(subj_keys, key=lambda k: series[k]["slope"])
    steepest_down = min(subj_keys, key=lambda k: series[k]["slope"])

    alerts: list[dict[str, str]] = []
    # 1) Düşüş uyarıları (genel veya ders bazlı)
    if genel["slope"] <= -2.0 or genel["consecutive_drops"] >= 2:
        alerts.append({
            "type": "dusus",
            "icon": "📉",
            "text": (
                f"Genel ortalaman son {n} analizde düşüş eğiliminde "
                f"({genel['slope']:+.1f} puan/analiz). Rutinini ve eksik konuları gözden geçir."
            ),
        })
    for k in subj_keys:
        s = series[k]
        if s["slope"] <= -2.5 or s["consecutive_drops"] >= 2:
            alerts.append({
                "type": "dusus",
                "icon": "⚠️",
                "text": (
                    f"{s['label']} dersinde belirgin düşüş var "
                    f"(son değişim {s['delta_recent']:+.1f}, eğim {s['slope']:+.1f} puan/analiz)."
                ),
            })

    # 2) Plato (duraksama) uyarısı
    if genel["plateau"]:
        alerts.append({
            "type": "plato",
            "icon": "⏸️",
            "text": (
                f"Genel ortalaman son 3 analizdir ~{genel['current']:g} bandında sabit kaldı (plato). "
                f"Süre artırmaktan çok çalışma yöntemini ve soru zorluğunu değiştirmeyi dene."
            ),
        })

    # 3) Pozitif ivme notu
    if series[fastest_up]["slope"] >= 2.0:
        s = series[fastest_up]
        alerts.append({
            "type": "yukselis",
            "icon": "🚀",
            "text": f"En hızlı yükselen dersin {s['label']} ({s['slope']:+.1f} puan/analiz).",
        })

    # Sonraki hedef eşiği (ETA)
    milestone = None
    if genel["slope"] >= 1.0 and genel["current"] < MILESTONES[-1]:
        next_target = next((m for m in MILESTONES if m > genel["current"] + 1.5), None)
        if next_target is not None:
            steps = int(math.ceil((next_target - genel["current"]) / genel["slope"]))
            if 1 <= steps <= 8:
                milestone = {
                    "target": next_target,
                    "steps": steps,
                    "text": f"Mevcut ivmeyle yaklaşık {steps} analiz sonra {next_target} ortalamaya ulaşabilirsin.",
                }

    # Kişisel alışkanlık korelasyonu (4+ kayıtta, yalnızca pozitif/sağlıklı ilişki raporlanır)
    habit_insight = None
    genel_vals = [float(r["genel"]) for r in records]
    r_study = _safe_corr([float(r.get("calisma", 0.0)) for r in records], genel_vals)
    r_sleep = _safe_corr([float(r.get("uyku", 0.0)) for r in records], genel_vals)
    if r_study is not None and r_study >= 0.5:
        habit_insight = (
            f"Kendi geçmişinde çalışma saatini artırdığın dönemlerde ortalaman da belirgin yükselmiş (r={r_study:+.2f})."
        )
    elif r_sleep is not None and r_sleep >= 0.5:
        habit_insight = (
            f"Kendi geçmişinde daha iyi uyuduğun dönemlerde notların daha yüksek çıkmış (r={r_sleep:+.2f})."
        )

    if genel["direction"] == "yukselis":
        headline = f"Yükseliş trendinde ({genel['slope']:+.1f} puan/analiz)"
    elif genel["direction"] == "dusus":
        headline = f"Düşüş uyarısı ({genel['slope']:+.1f} puan/analiz)"
    elif genel["plateau"]:
        headline = f"Plato dönemindesin (~{genel['current']:g} bandı)"
    else:
        headline = f"İstikrarlı seyir (~{genel['current']:g} ort.)"

    summary = (
        f"Son {n} analizde genel ortalaman {genel['first']:g} → {genel['current']:g} "
        f"({genel['delta_total']:+.1f} puan, eğim {genel['slope']:+.1f}/analiz); "
        f"bir sonraki analiz projeksiyonu ~{genel['forecast_next']:g}."
    )

    return {
        "enough_data": True,
        "count": n,
        "needed": MIN_RECORDS,
        "headline": headline,
        "summary": summary,
        "fastest_rising": fastest_up if series[fastest_up]["slope"] > 0.5 else None,
        "steepest_dropping": steepest_down if series[steepest_down]["slope"] < -0.5 else None,
        "series": series,
        "alerts": alerts,
        "milestone": milestone,
        "habit_insight": habit_insight,
    }


def history_context_paragraph(trend: dict[str, Any] | None) -> str | None:
    """LLM prompt'una eklenecek kişisel gidişat özeti (yeterli veri yoksa None)."""
    if not trend or not trend.get("enough_data"):
        return None
    s = trend["series"]
    subj_txt = ", ".join(
        f"{s[k]['label']} {s[k]['slope']:+.1f}/analiz (son {s[k]['current']:g})"
        for k in ("mat", "fiz", "kim")
    )
    parts = [
        f"KİŞİSEL GEÇMİŞ & TREND ({trend['count']} analiz): {trend['headline']}. {trend['summary']}",
        f"Ders bazlı gidişat: {subj_txt}.",
    ]
    if trend.get("milestone"):
        parts.append(trend["milestone"]["text"])
    if trend.get("habit_insight"):
        parts.append(trend["habit_insight"])
    if trend.get("alerts"):
        parts.append("Uyarılar: " + " | ".join(a["text"] for a in trend["alerts"][:3]))
    parts.append("Tavsiyelerini öğrencinin bu gerçek geçmiş gidişatına (yükseliş, plato veya düşüş) göre kişiselleştir.")
    return " ".join(parts)
