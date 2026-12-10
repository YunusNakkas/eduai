"""Alışkanlık modeli testi — sadece çalışma + uyku saatinden performans seviyesi.

Notlu modelden (model_test_f1.py) farklı olarak burada notlar GİRDİ DEĞİLDİR;
bu yüzden F1 düşüktür ve bu DÜRÜST bir skordur (label leakage yok).

Çalıştırma (proje kökünden):
    python tests/habit_model_test.py
"""
import sys
from pathlib import Path

import pandas as pd  # type: ignore
from sklearn.metrics import classification_report, confusion_matrix, f1_score  # type: ignore
from sklearn.model_selection import train_test_split  # type: ignore

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from backend.habit_model import (  # noqa: E402
    HABIT_FEATURES,
    LEVEL_NAMES,
    build_pipeline,
    ensure_habit_model,
    make_labels,
)

CSV_PATH = PROJECT_ROOT / "StudentsPerformance_Extended.csv"


def main() -> None:
    # Kayıtlı CV skoru referans için (model.joblib'den)
    cv_f1 = ensure_habit_model(PROJECT_ROOT).get("cv_f1_macro_mean")

    df = pd.read_csv(CSV_PATH).dropna()
    X = df[HABIT_FEATURES]
    y = make_labels(df)

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.20, random_state=42, stratify=y
    )

    # DÜRÜST değerlendirme: modeli SADECE train'e eğit, test'i hiç görmesin.
    # (Kayıtlı modeli kullanmak sızıntı olur — o tüm veriye eğitilmiştir.)
    pipe = build_pipeline()
    pipe.fit(X_train, y_train)

    print("\n📂 Alışkanlık Modeli Testi (sadece çalışma + uyku saati)")
    print(f"   Toplam Veri: {len(df)}")
    print(f"   Test Seti: {len(X_test)} (%20) — modele eğitimde GÖSTERİLMEDİ")
    if cv_f1 is not None:
        print(f"   Kayıtlı Çapraz Doğrulama (CV) Skoru: %{cv_f1 * 100:.1f}")

    y_pred = pipe.predict(X_test)

    print("\n" + "=" * 60)
    print("🎯 TEST SETİ SONUÇLARI")
    print("=" * 60)
    print(f"   F1 Skoru (Macro): %{f1_score(y_test, y_pred, average='macro') * 100:.2f}")

    print("\n📋 SINIFLANDIRMA RAPORU")
    print("-" * 60)
    print(classification_report(
        y_test, y_pred,
        target_names=[LEVEL_NAMES[i] for i in sorted(y.unique())],
        zero_division=0,
    ))

    print("🔢 KARMAŞIKLIK MATRİSİ (Satır: Gerçek, Sütun: Tahmin)")
    print("-" * 60)
    cm = confusion_matrix(y_test, y_pred)
    print(cm)

    print("\n✅ Test tamamlandı. Bu skor düşükse normaldir — alışkanlıklar")
    print("   başarıyı kısmen açıklar, notlar gibi birebir belirlemez.")


if __name__ == "__main__":
    main()
