"""Demo hesapları — jüri/ziyaretçi kayıt ve e-posta doğrulaması olmadan uygulamayı denesin.

Her "Demo ile dene" tıklaması YALITILMIŞ, geçici bir kullanıcı açar (ziyaretçiler birbirinin
verisini görmez) ve onu örnek geçmişle doldurur: 4 haftalık analiz trendi + hedefler, böylece
Analitik/Geçmiş ekranları ilk andan dolu görünür. DEMO_TTL_HOURS'tan eski demo hesapları
her yeni demo açılışında silinir.

DEMO_ENABLED=0 ile tamamen kapatılabilir.
"""
from __future__ import annotations

import os
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from .models import Analysis, Goal, User

DEMO_DOMAIN = "demo.invalid"  # RFC 2606: asla gerçek bir posta kutusu değildir
DEMO_TTL_HOURS = 24

# Örnek öğrenci: çalışma süresini haftadan haftaya artırıyor, notlar da yükseliyor.
# (hafta önce, mat, fiz, kim, uyku, çalışma)
_SAMPLE_HISTORY = [
    (4, 55, 58, 54, 6.0, 1.5),
    (3, 58, 62, 57, 6.5, 2.0),
    (2, 63, 65, 61, 7.0, 2.5),
    (1, 66, 70, 65, 7.5, 3.0),
]
_SAMPLE_GOALS = [
    ("Günde 3 saat düzenli çalış", "Pomodoro ile 6 × 30 dk", 1),
    ("Uykuyu 7.5 saate sabitle", "Her gün aynı saatte yat", 0),
    ("Fizikte 75'i geç", "Haftada 2 deneme çöz", 0),
]


def demo_enabled() -> bool:
    return (os.environ.get("DEMO_ENABLED") or "1").strip().lower() not in ("0", "false", "no")


def is_demo_email(email: str) -> bool:
    return (email or "").lower().endswith("@" + DEMO_DOMAIN)


def _purge_expired(db: Session) -> None:
    cutoff = datetime.now(timezone.utc) - timedelta(hours=DEMO_TTL_HOURS)
    old = [
        u for u in db.query(User).filter(User.email.like(f"%@{DEMO_DOMAIN}")).all()
        if u.created_at is not None
        and (u.created_at if u.created_at.tzinfo else u.created_at.replace(tzinfo=timezone.utc)) < cutoff
    ]
    for u in old:
        db.query(Goal).filter(Goal.user_id == u.id).delete()
        db.query(Analysis).filter(Analysis.user_id == u.id).delete()
        db.delete(u)


def create_demo_user(db: Session, password_hash: str) -> User:
    """Yeni bir demo kullanıcısı açar, örnek geçmişle doldurur ve döndürür."""
    _purge_expired(db)
    user = User(
        email=f"demo-{secrets.token_hex(4)}@{DEMO_DOMAIN}",
        password_hash=password_hash,  # rastgele, kimsenin bilmediği şifre → sadece demo token ile girilir
        ad="Demo",
        soyad="Öğrenci",
    )
    db.add(user)
    db.flush()  # user.id

    now = datetime.now(timezone.utc)
    for weeks_ago, mat, fiz, kim, uyku, calisma in _SAMPLE_HISTORY:
        db.add(Analysis(
            user_id=user.id,
            mat_avg=mat, fiz_avg=fiz, kim_avg=kim,
            genel_ort=round((mat + fiz + kim) / 3),
            uyku=uyku, calisma=calisma,
            ai_json=None,
            created_at=now - timedelta(weeks=weeks_ago),
        ))
    for baslik, aciklama, tamamlandi in _SAMPLE_GOALS:
        db.add(Goal(user_id=user.id, baslik=baslik, aciklama=aciklama, tamamlandi=tamamlandi))
    db.commit()
    return user
