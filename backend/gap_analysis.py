"""Fark analizi — gerçek notları, alışkanlıklardan BEKLENEN notla kıyaslayarak içgörü üretir.

İki kaynak AYRI kalır (birleştirmek leakage getirir, bkz. habit_model.py):
  - Gerçek ortalama : öğrencinin notlarından (mevcut DURUM)
  - Beklenen ortalama : sadece çalışma+uyku saatinden regresyon TAHMİNİ

Aradaki fark (artık) asıl bilgidir. "Benzer alışkanlıktaki öğrencilerin yarısının" aldığı
aralık (CV artıklarının %25-%75 dilimi) referans alınır:
  gerçek > aralık  → sonuç iyi ama düzen riskli (sürdürülemez olabilir)
  gerçek < aralık  → düzen iyi, henüz nota yansımamış (potansiyel)
  aralık içinde    → tutarlı

Çalışma hedefi modelin saat başına etkisinden hesaplanır ("+1 saat ≈ +6.5 puan").
Uyku hedefi ise modelden DEĞİL sağlık kılavuzundan (7-9 saat) gelir: model asla
"daha az uyu" tavsiyesine dönüşmemeli.
"""
from __future__ import annotations

import math as _m
from pathlib import Path
from typing import Any

from .habit_model import (
    LEVEL_NAMES,
    SLEEP_MAX,
    SLEEP_MIN,
    ensure_habit_model,
    expected_range,
    expected_score,
    grade_tier_from_avg,
    simulator_params,
)


MAX_STEP_HOURS = 2.0  # bir sonraki adım için önerilen en fazla günlük çalışma artışı


def _fmt(x: float) -> str:
    """Sade sayı: 3.0 -> '3', 0.5 -> '0.5', 67.83 -> '67.8'."""
    return f"{round(x, 1):g}"


def _round_up_half(x: float) -> float:
    """Saat hedefini yarım saate yukarı yuvarlar (3.2 -> 3.5)."""
    return _m.ceil(x * 2) / 2


def _verdict_key(avg: float, lo: float, hi: float, grade_tier: int) -> str:
    if avg > hi:
        return "risk"
    if avg < lo:
        return "potansiyel"
    return {2: "uyumlu_yuksek", 1: "uyumlu_orta", 0: "uyumlu_dusuk"}[grade_tier]


def _study_target(key: str, study: float, avg: float, expected: float,
                  effect: float, bins: list[float], study_max: float) -> float:
    """Önerilen günlük çalışma saati (modelin saat başına etkisinden)."""
    if key in ("potansiyel", "uyumlu_yuksek") or effect <= 0.1:
        return study
    if key == "risk":
        # Beklenen not, şu anki gerçek ortalamayı taşıyacak düzeye çıksın
        points = avg - expected
    else:
        # Bir üst seviyenin eşiğine ulaşmak için gereken puan
        threshold = bins[1] if key == "uyumlu_dusuk" else bins[2]
        points = max(threshold - avg, 0.0) + 1.0
    target = _round_up_half(study + max(points, 0.0) / effect)
    # Kademeli: tek adımda en fazla +2 saat (1 → 7.5 saat gibi gerçekçi olmayan sıçramalar yok)
    target = min(target, study + MAX_STEP_HOURS, _round_up_half(study_max))
    return max(target, study + 0.5)


def _sleep_advice(sleep: float) -> tuple[float, str]:
    """(hedef uyku, not) — sağlık kılavuzundan; asla uykuyu azaltmayı önermez."""
    if sleep < SLEEP_MIN:
        return SLEEP_MIN, (f"Uykun {_fmt(sleep)} saat; önerilen {_fmt(SLEEP_MIN)}-{_fmt(SLEEP_MAX)} "
                           f"saatin altında. En az {_fmt(SLEEP_MIN)} saate çıkar.")
    if sleep <= SLEEP_MAX:
        return sleep, f"Uykun ({_fmt(sleep)} saat) önerilen {_fmt(SLEEP_MIN)}-{_fmt(SLEEP_MAX)} saat aralığında; koru."
    return sleep, (f"Uykun ({_fmt(sleep)} saat) önerilen aralığın üstünde; gün içinde yorgunluk "
                   f"hissediyorsan düzenini gözden geçir.")


def _build_message(key: str, study: float, avg: float, expected: float,
                   rng: tuple[float, float], effect: float,
                   study_tgt: float, sleep_tgt: float) -> tuple[str, str]:
    """(mesaj, somut_aksiyon) — öğrencinin kendi sayılarıyla kişiselleştirilmiş."""
    s, a, e = _fmt(study), _fmt(avg), _fmt(expected)
    lo, hi = _fmt(rng[0]), _fmt(rng[1])
    ts, tu, ef = _fmt(study_tgt), _fmt(sleep_tgt), _fmt(effect)
    sleep_part = f", uykuyu ~{tu} saatte tut"

    if key == "risk":
        msg = (f"Günde {s} saat çalışan öğrencilerin ortalaması tipik olarak {lo}-{hi} arası; "
               f"sen {a} tutturmuşsun. Şu an yeteneğin seni taşıyor, ama bu tempo başarını "
               f"uzun vadede taşımayabilir.")
        act = f"Çalışmayı günde {s} → ~{ts} saate çıkar (veride +1 saat ≈ +{ef} puan){sleep_part}."
    elif key == "potansiyel":
        msg = (f"Alışkanlıklarına göre beklenen ortalaman ~{e} (benzerlerinin yarısı {lo}-{hi} arası), "
               f"ama notların {a}. Düzenin iyi; sorun büyük ihtimalle süre değil, yöntem.")
        act = ("Süreyi artırmaya gerek yok; yönteme odaklan — hangi derse ne kadar ayırdığını "
               "ve takıldığın konuları gözden geçir.")
    elif key == "uyumlu_dusuk":
        msg = (f"Notların ({a}) alışkanlıklarınla tutarlı (beklenen ~{e}). Tablo net: en hızlı "
               f"gelişebileceğin nokta çalışma süresi.")
        act = f"Çalışmayı kademeli olarak {s} → ~{ts} saate çıkar (+1 saat ≈ +{ef} puan){sleep_part}."
    elif key == "uyumlu_orta":
        msg = (f"Çalışman (günde {s} saat) ve notların ({a}) dengeli, orta seviyedesin. "
               f"Bir üst gruba çıkmak gerçekçi bir hedef.")
        act = f"Yüksek gruba geçmek için çalışmayı ~{ts} saate çıkar (+1 saat ≈ +{ef} puan){sleep_part}."
    else:  # uyumlu_yuksek
        msg = (f"Hem çalışman (günde {s} saat) hem notların ({a}) yüksek ve birbiriyle tutarlı — "
               f"başarın sağlam bir düzene dayanıyor.")
        act = f"Bu tempoyu koru (~{ts} saat çalışma, ~{tu} saat uyku); aşırıya kaçıp tükenme."
    return msg, act


_HEADLINES = {
    "risk": ("⚠️", "Sürdürülebilirlik riski"),
    "potansiyel": ("💡", "Kullanılmayan potansiyel"),
    "uyumlu_dusuk": ("🔴", "Öncelikli gelişim alanı"),
    "uyumlu_orta": ("✅", "Dengeli — bir üst seviye yakın"),
    "uyumlu_yuksek": ("✅", "Tutarlı ve güçlü"),
}


def analyze_gap(
    project_root: Path,
    math: float,
    physical: float,
    chemical: float,
    study_hours: float,
    sleep_hours: float,
) -> dict[str, Any]:
    """Gerçek ve beklenen ortalamayı kıyaslar, kişiselleştirilmiş fark analizi döndürür."""
    bundle = ensure_habit_model(project_root)
    bins = bundle["grade_bins"]
    effect = bundle["effects"]["study_hours"]

    avg = (math + physical + chemical) / 3.0
    expected = expected_score(bundle, study_hours, sleep_hours)
    resid = avg - expected
    rng = expected_range(bundle, study_hours, sleep_hours)

    grade_tier = grade_tier_from_avg(avg, bins)
    habit_tier = grade_tier_from_avg(expected, bins)
    key = _verdict_key(avg, rng[0], rng[1], grade_tier)

    study_tgt = _study_target(key, study_hours, avg, expected, effect, bins, bundle["study_max"])
    sleep_tgt, sleep_note = _sleep_advice(sleep_hours)
    icon, headline = _HEADLINES[key]
    message, next_step = _build_message(
        key, study_hours, avg, expected, rng, effect, study_tgt, sleep_tgt)

    return {
        "verdict": key,
        "grade_tier": grade_tier,
        "grade_tier_name": LEVEL_NAMES[grade_tier],
        "habit_tier": habit_tier,
        "habit_tier_name": LEVEL_NAMES[habit_tier],
        "gap": grade_tier - habit_tier,
        "icon": icon,
        "headline": headline,
        "message": message,
        "next_step": next_step,
        "sleep_note": sleep_note,
        "average_score": round(avg, 1),
        "expected_score": round(expected, 1),
        "expected_range": [round(rng[0], 1), round(rng[1], 1)],
        "residual": round(resid, 1),
        "study_effect_per_hour": round(effect, 2),
        "study_hours": study_hours,
        "sleep_hours": sleep_hours,
        "target": {"study": study_tgt, "sleep": sleep_tgt},
        "model": {
            "cv_r2": round(bundle["cv_r2"], 3),
            "cv_mae": round(bundle["cv_mae"], 2),
            "cv_iqr_coverage": round(bundle["cv_iqr_coverage"], 3),
        },
        "simulator": simulator_params(bundle),
    }


def gap_context_paragraph(result: dict[str, Any]) -> str:
    """LLM prompt'una eklenecek tek paragraflık özet."""
    lo, hi = result["expected_range"]
    return (
        f"FARK ANALİZİ — Gerçek not ortalaması: {result['average_score']} ({result['grade_tier_name']}). "
        f"Yalnız çalışma+uyku saatinden tahmin edilen beklenen ortalama: {result['expected_score']} "
        f"(benzer alışkanlıktakilerin yarısı {lo}-{hi} arası). "
        f"Veride günlük +1 saat çalışma ≈ +{result['study_effect_per_hour']} puan. "
        f"Durum: {result['headline']}. {result['message']} Önerilen somut adım: {result['next_step']} "
        f"Uyku: {result['sleep_note']} "
        f"Tavsiyelerini bu farkı dikkate alarak yaz. Uyku için ASLA {SLEEP_MIN:g} saatin altını önerme; "
        f"uyku tavsiyesini {SLEEP_MIN:g}-{SLEEP_MAX:g} saat kılavuzuna dayandır."
    )
