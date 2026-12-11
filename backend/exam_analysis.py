"""Sınav içi gidişat ve sözlü–sınav farkı analizi.

Diğer modeller 3 notun yalnızca ortalamasını kullanır; bu modül ise [1. Sınav, 2. Sınav, Sözlü]
içindeki yapıyı çözümler:
  - 1. Sınav → 2. Sınav ivmesi: [55, 70, 88] ile [88, 70, 55] aynı ortalamaya sahip ama zıt yönde.
  - Sözlü vs yazılı sınav farkı:
      * Sözlü belirgin yüksek (+12+ puan) → konuyu anlıyor ama yazılı sınav pratiği / süre / kaygı sorunu
      * Yazılı belirgin yüksek (-12- puan) → bilgisi güçlü ama derse katılım / ödev / sözlü hazırlığı zayıf

Tamamen deterministiktir, sıfır veri sızıntısı içerir ve ekstra form alanı gerektirmez.
"""
from __future__ import annotations

from typing import Any, Sequence

EXAM_TREND_THRESHOLD = 8.0   # 1.→2. sınav anlamlı değişim eşiği (puan)
ORAL_GAP_THRESHOLD = 12.0    # sözlü - yazılı ort. anlamlı fark eşiği (puan)

_SUBJECTS = (
    ("mat", "Matematik"),
    ("fiz", "Fizik"),
    ("kim", "Kimya"),
)


def _analyze_one(label: str, grades: Sequence[float]) -> dict[str, Any]:
    s1, s2, oral = float(grades[0]), float(grades[1]), float(grades[2])
    exam_avg = (s1 + s2) / 2.0
    exam_delta = s2 - s1
    oral_gap = oral - exam_avg

    if exam_delta >= EXAM_TREND_THRESHOLD:
        exam_trend = "yukselis"
    elif exam_delta <= -EXAM_TREND_THRESHOLD:
        exam_trend = "dusus"
    else:
        exam_trend = "stabil"

    if oral_gap >= ORAL_GAP_THRESHOLD:
        oral_status = "sozlu_yuksek"
    elif oral_gap <= -ORAL_GAP_THRESHOLD:
        oral_status = "sozlu_dusuk"
    else:
        oral_status = "uyumlu"

    return {
        "label": label,
        "exam1": round(s1, 1),
        "exam2": round(s2, 1),
        "oral": round(oral, 1),
        "exam_avg": round(exam_avg, 1),
        "exam_delta": round(exam_delta, 1),
        "exam_trend": exam_trend,
        "oral_gap": round(oral_gap, 1),
        "oral_status": oral_status,
    }


def analyze_exams(
    mat: Sequence[float],
    fiz: Sequence[float],
    kim: Sequence[float],
) -> dict[str, Any]:
    """3 dersin [1. Sınav, 2. Sınav, Sözlü] dizilerinden sınav içi ivme ve sözlü farkı teşhisi üretir."""
    raw = {"mat": mat, "fiz": fiz, "kim": kim}
    subjects = {key: _analyze_one(label, raw[key]) for key, label in _SUBJECTS}

    signals: list[dict[str, str]] = []
    for key, _ in _SUBJECTS:
        s = subjects[key]
        if s["exam_trend"] == "dusus":
            signals.append({
                "type": "sinav_dusus",
                "subject": key,
                "icon": "📉",
                "text": (
                    f"{s['label']} 1. sınavdan 2. sınava düştü ({s['exam1']:g} → {s['exam2']:g}, "
                    f"{s['exam_delta']:+.0f} puan); yeni ünitelerde kopma olabilir."
                ),
            })
        elif s["exam_trend"] == "yukselis":
            signals.append({
                "type": "sinav_yukselis",
                "subject": key,
                "icon": "📈",
                "text": (
                    f"{s['label']} 1. sınavdan 2. sınava belirgin yükseldi "
                    f"({s['exam1']:g} → {s['exam2']:g}, {s['exam_delta']:+.0f} puan)."
                ),
            })

        if s["oral_status"] == "sozlu_yuksek":
            signals.append({
                "type": "sozlu_yuksek",
                "subject": key,
                "icon": "📝",
                "text": (
                    f"{s['label']} sözlü notun ({s['oral']:g}) yazılı ortalamandan ({s['exam_avg']:g}) "
                    f"+{s['oral_gap']:.0f} puan yüksek — konuyu anlıyorsun ama yazılı sınav pratiği, "
                    f"süre yönetimi veya sınav kaygısı puanını aşağı çekiyor olabilir."
                ),
            })
        elif s["oral_status"] == "sozlu_dusuk":
            signals.append({
                "type": "sozlu_dusuk",
                "subject": key,
                "icon": "🗣️",
                "text": (
                    f"{s['label']} yazılı ortalaman ({s['exam_avg']:g}) sözlü notundan ({s['oral']:g}) "
                    f"belirgin yüksek ({s['oral_gap']:+.0f} puan) — bilgin güçlü, derse katılım ve ödev "
                    f"düzenini toparlarsan ortalaman kolayca yükselir."
                ),
            })

    avg_delta = round(sum(subjects[k]["exam_delta"] for k in ("mat", "fiz", "kim")) / 3.0, 1)
    has_drop = any(sig["type"] == "sinav_dusus" for sig in signals)
    has_oral_gap = any(sig["type"] in ("sozlu_yuksek", "sozlu_dusuk") for sig in signals)

    if has_drop:
        verdict = "sinav_dususu_var"
        headline = "2. sınavda düşüş sinyali"
    elif has_oral_gap:
        verdict = "sozlu_sinav_farki"
        headline = "Yazılı–sözlü dengesinde fark"
    elif avg_delta >= 5.0:
        verdict = "genel_yukselis"
        headline = f"Sınavlarda yükseliş ivmesi ({avg_delta:+.1f} puan)"
    else:
        verdict = "tutarli"
        headline = "Sınav ve sözlü notları tutarlı"

    summary = (
        signals[0]["text"]
        if signals
        else "1. sınav, 2. sınav ve sözlü notların tüm derslerde dengeli ve tutarlı ilerliyor."
    )

    return {
        "verdict": verdict,
        "headline": headline,
        "summary": summary,
        "avg_exam_delta": avg_delta,
        "subjects": subjects,
        "signals": signals,
    }


def exam_context_paragraph(result: dict[str, Any]) -> str:
    """LLM prompt'una eklenecek sınav içi gidişat ve sözlü farkı özeti."""
    s = result["subjects"]
    compact = "; ".join(
        f"{s[k]['label']}: 1.Sınav {s[k]['exam1']:g}→2.Sınav {s[k]['exam2']:g} ({s[k]['exam_delta']:+.0f}), "
        f"Sözlü {s[k]['oral']:g} (yazılıya fark {s[k]['oral_gap']:+.1f})"
        for k in ("mat", "fiz", "kim")
    )
    sigs = " | ".join(sig["text"] for sig in result["signals"][:4])
    extra = f" Öne çıkan sinyaller: {sigs}" if sigs else " Belirgin sınav-sözlü sapması yok."
    return (
        f"SINAV İÇİ GİDİŞAT & SÖZLÜ ANALİZİ: {compact}. "
        f"Genel durum: {result['headline']}.{extra} "
        f"Eğer sözlü-yazılı farkı veya 2. sınav düşüşü varsa tavsiyelerinde mutlaka değin."
    )
