"""
EduAI Rapor Üretici
===================
Çalıştırma (proje kökünden):
    python3 reports/generate_reports.py

Üretilen dosyalar:
    reports/01_eda/          — Veri analizi grafikleri
    reports/02_model/        — Model performans + feature importance
    reports/03_benchmark/    — API yanıt süresi benchmarkı
    coverage_report/         — Code coverage (pytest-cov)
    test_report.html         — Pytest HTML raporu
"""

import json
import os
import sys
import time
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import numpy as np
import pandas as pd
import seaborn as sns
from sklearn.metrics import (
    ConfusionMatrixDisplay,
    classification_report,
    confusion_matrix,
    f1_score,
)
from sklearn.model_selection import cross_val_score, train_test_split

PROJECT_ROOT = Path(__file__).resolve().parent.parent
REPORTS_DIR  = PROJECT_ROOT / "reports"
EDA_DIR      = REPORTS_DIR / "01_eda"
MODEL_DIR    = REPORTS_DIR / "02_model"
BENCH_DIR    = REPORTS_DIR / "03_benchmark"

for d in (EDA_DIR, MODEL_DIR, BENCH_DIR):
    d.mkdir(parents=True, exist_ok=True)

CSV_PATH     = PROJECT_ROOT / "StudentsPerformance_Extended.csv"
MODEL_PATH   = PROJECT_ROOT / "tavsiye_modeli_v4.joblib"
FEATURE_COLS = ["math score", "physical score", "chemical score", "study_hours", "sleep_hours"]
FEATURE_TR   = ["Matematik", "Fizik", "Kimya", "Çalışma Saati", "Uyku Saati"]

PALETTE = ["#1D9E75", "#378ADD", "#D85A30", "#8B5CF6", "#F59E0B"]
sns.set_theme(style="whitegrid", font_scale=1.1)

print("=" * 60)
print("  EduAI Rapor Üretici")
print("=" * 60)

# ──────────────────────────────────────────────────────────────
# VERİ YÜKLEMESİ
# ──────────────────────────────────────────────────────────────
df = pd.read_csv(CSV_PATH).dropna()
ortalama = df[["math score", "physical score", "chemical score"]].mean(axis=1)
df["seviye"] = pd.qcut(ortalama, q=5, labels=False, duplicates="drop").astype(int)
seviye_isimleri = {0: "Seviye 0\n(En Düşük)", 1: "Seviye 1", 2: "Seviye 2\n(Orta)", 3: "Seviye 3", 4: "Seviye 4\n(En Yüksek)"}

X = df[FEATURE_COLS]
y = df["seviye"]
X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.20, random_state=42, stratify=y)

model_data = joblib.load(MODEL_PATH)
pipeline   = model_data["pipeline"]

# ══════════════════════════════════════════════════════════════
# 1. VERİ ANALİZİ (EDA)
# ══════════════════════════════════════════════════════════════
print("\n[1/5] Veri Analizi (EDA) grafikleri oluşturuluyor...")

# 1a. Not dağılımları
fig, axes = plt.subplots(1, 3, figsize=(15, 4))
for ax, col, color, title in zip(
    axes,
    ["math score", "physical score", "chemical score"],
    PALETTE[:3],
    ["Matematik", "Fizik", "Kimya"],
):
    ax.hist(df[col], bins=20, color=color, edgecolor="white", alpha=0.85)
    ax.axvline(df[col].mean(), color="#333", linestyle="--", linewidth=1.5, label=f"Ort: {df[col].mean():.1f}")
    ax.set_title(f"{title} Notu Dağılımı", fontweight="bold")
    ax.set_xlabel("Not (0-100)")
    ax.set_ylabel("Öğrenci Sayısı")
    ax.legend(fontsize=9)
fig.suptitle("Akademik Not Dağılımları", fontsize=14, fontweight="bold", y=1.02)
plt.tight_layout()
plt.savefig(EDA_DIR / "1a_not_dagilimi.png", dpi=150, bbox_inches="tight")
plt.close()

# 1b. Uyku & Çalışma dağılımları
fig, axes = plt.subplots(1, 2, figsize=(12, 4))
for ax, col, color, title in zip(
    axes,
    ["sleep_hours", "study_hours"],
    [PALETTE[3], PALETTE[4]],
    ["Uyku Saati", "Çalışma Saati"],
):
    ax.hist(df[col], bins=15, color=color, edgecolor="white", alpha=0.85)
    ax.axvline(df[col].mean(), color="#333", linestyle="--", linewidth=1.5, label=f"Ort: {df[col].mean():.1f}")
    ax.set_title(f"{title} Dağılımı", fontweight="bold")
    ax.set_xlabel("Saat")
    ax.set_ylabel("Öğrenci Sayısı")
    ax.legend(fontsize=9)
fig.suptitle("Günlük Rutin Dağılımları", fontsize=14, fontweight="bold", y=1.02)
plt.tight_layout()
plt.savefig(EDA_DIR / "1b_rutin_dagilimi.png", dpi=150, bbox_inches="tight")
plt.close()

# 1c. Sınıf dengesi
fig, ax = plt.subplots(figsize=(8, 4))
counts = df["seviye"].value_counts().sort_index()
bars = ax.bar([seviye_isimleri[i] for i in counts.index], counts.values,
              color=PALETTE, edgecolor="white")
for bar, val in zip(bars, counts.values):
    ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 3,
            str(val), ha="center", va="bottom", fontsize=10, fontweight="bold")
ax.set_title("Seviye Dağılımı (Sınıf Dengesi)", fontweight="bold", fontsize=13)
ax.set_xlabel("Performans Seviyesi")
ax.set_ylabel("Öğrenci Sayısı")
plt.tight_layout()
plt.savefig(EDA_DIR / "1c_sinif_dengesi.png", dpi=150, bbox_inches="tight")
plt.close()

# 1d. Korelasyon matrisi
fig, ax = plt.subplots(figsize=(7, 6))
corr = df[FEATURE_COLS + ["seviye"]].rename(columns=dict(zip(FEATURE_COLS + ["seviye"], FEATURE_TR + ["Seviye"]))).corr()
mask = np.triu(np.ones_like(corr, dtype=bool), k=1)
sns.heatmap(corr, annot=True, fmt=".2f", cmap="RdYlGn", center=0,
            linewidths=0.5, ax=ax, square=True, cbar_kws={"shrink": 0.8})
ax.set_title("Özellik Korelasyon Matrisi", fontweight="bold", fontsize=13)
plt.tight_layout()
plt.savefig(EDA_DIR / "1d_korelasyon.png", dpi=150, bbox_inches="tight")
plt.close()

# 1e. Seviyeye göre ortalama özellikler
fig, ax = plt.subplots(figsize=(10, 5))
means = df.groupby("seviye")[FEATURE_COLS].mean()
x = np.arange(len(FEATURE_TR))
width = 0.15
for i, (sev, row) in enumerate(means.iterrows()):
    ax.bar(x + i * width, row.values, width, label=f"Seviye {sev}", color=PALETTE[i], alpha=0.85)
ax.set_xticks(x + width * 2)
ax.set_xticklabels(FEATURE_TR)
ax.set_title("Seviyeye Göre Ortalama Özellik Değerleri", fontweight="bold", fontsize=13)
ax.set_ylabel("Ortalama Değer")
ax.legend(title="Performans Seviyesi")
plt.tight_layout()
plt.savefig(EDA_DIR / "1e_seviye_ortalamalar.png", dpi=150, bbox_inches="tight")
plt.close()

print(f"   → {EDA_DIR}/ klasörüne 5 grafik kaydedildi.")

# ══════════════════════════════════════════════════════════════
# 2. MODEL PERFORMANS RAPORU
# ══════════════════════════════════════════════════════════════
print("\n[2/5] Model performans grafikleri oluşturuluyor...")

# Temiz değerlendirme: sadece train seti üzerinde eğit, test setinde ölç
from sklearn.base import clone
fresh_pipeline = clone(pipeline)
fresh_pipeline.fit(X_train, y_train)
y_pred   = fresh_pipeline.predict(X_test)
f1_macro = f1_score(y_test, y_pred, average="macro", zero_division=0)
labels   = sorted(y_test.unique())

# 2a. Karışıklık matrisi
fig, ax = plt.subplots(figsize=(7, 6))
cm = confusion_matrix(y_test, y_pred, labels=labels)
disp = ConfusionMatrixDisplay(confusion_matrix=cm,
                               display_labels=[f"Seviye {i}" for i in labels])
disp.plot(ax=ax, colorbar=True, cmap="Blues")
ax.set_title(f"Karışıklık Matrisi\n(F1 Macro: %{f1_macro*100:.2f})", fontweight="bold", fontsize=13)
plt.tight_layout()
plt.savefig(MODEL_DIR / "2a_karisiklik_matrisi.png", dpi=150, bbox_inches="tight")
plt.close()

# 2b. Sınıf bazlı F1 skoru
f1_per = f1_score(y_test, y_pred, average=None, labels=labels, zero_division=0)
fig, ax = plt.subplots(figsize=(8, 4))
bars = ax.bar([f"Seviye {i}" for i in labels], f1_per * 100, color=PALETTE, edgecolor="white")
ax.axhline(80, color="#D85A30", linestyle="--", linewidth=1.5, label="Eşik: %80")
ax.axhline(f1_macro * 100, color="#1D9E75", linestyle="--", linewidth=1.5,
           label=f"Makro Ort: %{f1_macro*100:.1f}")
for bar, val in zip(bars, f1_per):
    ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.5,
            f"%{val*100:.1f}", ha="center", va="bottom", fontsize=10, fontweight="bold")
ax.set_ylim(0, 110)
ax.set_title("Sınıf Bazlı F1 Skoru", fontweight="bold", fontsize=13)
ax.set_ylabel("F1 Skoru (%)")
ax.legend()
plt.tight_layout()
plt.savefig(MODEL_DIR / "2b_f1_sinif.png", dpi=150, bbox_inches="tight")
plt.close()

# 2c. Feature importance
rf = pipeline.named_steps["classifier"]
importances = rf.feature_importances_
sorted_idx = np.argsort(importances)[::-1]
fig, ax = plt.subplots(figsize=(8, 4))
bars = ax.bar(range(len(FEATURE_COLS)),
              importances[sorted_idx] * 100,
              color=[PALETTE[i % len(PALETTE)] for i in range(len(FEATURE_COLS))],
              edgecolor="white")
ax.set_xticks(range(len(FEATURE_COLS)))
ax.set_xticklabels([FEATURE_TR[i] for i in sorted_idx])
for bar, val in zip(bars, importances[sorted_idx]):
    ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.3,
            f"%{val*100:.1f}", ha="center", va="bottom", fontsize=10, fontweight="bold")
ax.set_title("Özellik Önemi (Feature Importance)", fontweight="bold", fontsize=13)
ax.set_ylabel("Önem Oranı (%)")
plt.tight_layout()
plt.savefig(MODEL_DIR / "2c_feature_importance.png", dpi=150, bbox_inches="tight")
plt.close()

# 2d. Çapraz doğrulama (asıl güvenilir metrik)
cv_scores = cross_val_score(pipeline, X, y, cv=5, scoring="f1_macro") * 100
fig, ax = plt.subplots(figsize=(8, 4))
ax.bar(range(1, 6), cv_scores, color=PALETTE, edgecolor="white")
ax.axhline(cv_scores.mean(), color="#333", linestyle="--", linewidth=1.5,
           label=f"Ortalama: %{cv_scores.mean():.1f}")
ax.axhline(80, color="#D85A30", linestyle="--", linewidth=1.5, label="Eşik: %80")
for i, val in enumerate(cv_scores):
    ax.text(i + 1, val + 0.3, f"%{val:.1f}", ha="center", va="bottom",
            fontsize=10, fontweight="bold")
ax.set_ylim(0, 110)
ax.set_xticks(range(1, 6))
ax.set_xticklabels([f"Fold {i}" for i in range(1, 6)])
ax.set_title("5-Fold Çapraz Doğrulama F1 Skorları", fontweight="bold", fontsize=13)
ax.set_ylabel("F1 Skoru (%)")
ax.legend()
plt.tight_layout()
plt.savefig(MODEL_DIR / "2d_cv_scores.png", dpi=150, bbox_inches="tight")
plt.close()

# Sınıflandırma raporu metin dosyası
report_text = classification_report(
    y_test, y_pred,
    target_names=[f"Seviye {i}" for i in labels],
    zero_division=0,
)
with open(MODEL_DIR / "2e_classification_report.txt", "w", encoding="utf-8") as f:
    f.write("EduAI Model Sınıflandırma Raporu\n")
    f.write("=" * 45 + "\n")
    f.write(f"F1 Macro (Temiz %80/%20 split): %{f1_macro*100:.2f}\n")
    f.write(f"CV Ortalaması (5-fold):          %{cv_scores.mean():.2f}\n")
    f.write(f"Test Seti: {len(X_test)} örnek (%20)\n")
    f.write("NOT: Model üretimde tüm veriyle eğitilir;\n")
    f.write("     bu rapordaki skor bağımsız değerlendirme içindir.\n\n")
    f.write(report_text)

print(f"   → {MODEL_DIR}/ klasörüne 4 grafik + 1 txt kaydedildi.")

# ══════════════════════════════════════════════════════════════
# 3. API BENCHMARK (TestClient ile)
# ══════════════════════════════════════════════════════════════
print("\n[3/5] API yanıt süresi benchmarkı ölçülüyor...")

import json as _json
from unittest.mock import MagicMock, patch

VALID_PAYLOAD = {
    "notlar": {"mat": [75.0, 80.0, 70.0], "fiz": [60.0, 65.0, 70.0], "kim": [85.0, 90.0, 80.0]},
    "rutinler": {"uyku": 7.0, "calisma": 3.0},
}

mock_ai = {k: "Test" for k in [
    "matematikDurum","matematikTrend","fizikDurum","fizikTrend",
    "kimyaDurum","kimyaTrend","uykuDurum","calismaDurum"
]}
mock_ai.update({k: ["T1", "T2", "T3"] for k in [
    "matematikTavsiyeler","fizikTavsiyeler","kimyaTavsiyeler",
    "uykuTavsiyeler","calismaTavsiyeler"
]})
mock_lp = {
    "ozet": "Test",
    "haftalikToplamSaat": 15,
    "haftalar": [{"hafta": i, "odak": "test", "gorevler": {"matematik": ["G"], "fizik": ["G"], "kimya": ["G"]}, "motivasyon": "T"} for i in range(1, 5)],
}

def fake_gen(prompt, *a, **kw):
    m = MagicMock()
    m.text = _json.dumps(mock_lp if "hafta" in prompt else mock_ai)
    return m

ENDPOINTS = [
    ("GET",  "/api/health",        None),
    ("GET",  "/",                  None),
    ("GET",  "/login",             None),
    ("POST", "/api/analyze",       VALID_PAYLOAD),
    ("POST", "/api/learning-path", VALID_PAYLOAD),
]
N = 10

results = {}
sys.path.insert(0, str(PROJECT_ROOT))
with patch("backend.app.genai.GenerativeModel") as mcls, \
     patch("backend.app._pick_model_name", return_value="models/gemini-1.5-flash"), \
     patch("backend.app.genai.configure"):
    inst = MagicMock(); inst.generate_content.side_effect = fake_gen; mcls.return_value = inst
    from fastapi.testclient import TestClient
    from backend.app import app
    client = TestClient(app)
    for method, path, payload in ENDPOINTS:
        times = []
        for _ in range(N):
            t0 = time.perf_counter()
            if method == "GET":
                client.get(path)
            else:
                client.post(path, json=payload)
            times.append((time.perf_counter() - t0) * 1000)
        results[path] = {
            "mean_ms":   round(np.mean(times), 2),
            "min_ms":    round(np.min(times), 2),
            "max_ms":    round(np.max(times), 2),
            "p95_ms":    round(np.percentile(times, 95), 2),
            "method":    method,
        }

# Benchmark grafiği
fig, ax = plt.subplots(figsize=(10, 5))
names  = list(results.keys())
means  = [results[k]["mean_ms"] for k in names]
p95s   = [results[k]["p95_ms"]  for k in names]
x      = np.arange(len(names))
w      = 0.35
bars1 = ax.bar(x - w/2, means, w, label="Ortalama", color="#1D9E75", edgecolor="white")
bars2 = ax.bar(x + w/2, p95s,  w, label="P95",      color="#378ADD", edgecolor="white")
for bar in list(bars1) + list(bars2):
    ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.3,
            f"{bar.get_height():.1f}", ha="center", va="bottom", fontsize=8)
ax.set_xticks(x)
ax.set_xticklabels(names, rotation=20, ha="right", fontsize=9)
ax.set_title(f"API Yanıt Süresi Benchmarkı (N={N} istek)", fontweight="bold", fontsize=13)
ax.set_ylabel("Süre (ms)")
ax.legend()
plt.tight_layout()
plt.savefig(BENCH_DIR / "3a_benchmark.png", dpi=150, bbox_inches="tight")
plt.close()

with open(BENCH_DIR / "3b_benchmark.json", "w", encoding="utf-8") as f:
    _json.dump(results, f, ensure_ascii=False, indent=2)

print(f"   → {BENCH_DIR}/ klasörüne grafik + JSON kaydedildi.")

# ══════════════════════════════════════════════════════════════
# 4. PYTEST + CODE COVERAGE
# ══════════════════════════════════════════════════════════════
print("\n[4/5] Pytest + Code Coverage çalıştırılıyor...")
os.system(
    f"cd '{PROJECT_ROOT}' && python3 -m pytest backend/test_suite.py "
    "--cov=backend --cov-report=html:coverage_report "
    "--html=test_report.html --self-contained-html -q 2>&1"
)
print(f"   → coverage_report/index.html ve test_report.html oluşturuldu.")

# ══════════════════════════════════════════════════════════════
# 5. ÖZET
# ══════════════════════════════════════════════════════════════
print("\n[5/5] Özet...")
print("\n" + "=" * 60)
print("  OLUŞTURULAN RAPORLAR")
print("=" * 60)
print(f"  📊 EDA           → reports/01_eda/          (5 grafik)")
print(f"  🤖 Model         → reports/02_model/        (4 grafik + txt)")
print(f"  ⚡ Benchmark     → reports/03_benchmark/    (grafik + JSON)")
print(f"  🧪 Test Raporu   → test_report.html")
print(f"  📈 Coverage      → coverage_report/index.html")
print(f"  📄 API Docs      → http://127.0.0.1:8000/docs  (sunucu açıkken)")
print("=" * 60)
print(f"\n  Model F1 Macro : %{f1_macro*100:.2f}")
print(f"  CV Ortalama    : %{cv_scores.mean():.2f}")
print(f"  Veri Seti      : {len(df)} satır")
print(f"  Test Seti      : {len(X_test)} örnek")
print("=" * 60)
print("\nTüm raporlar hazır.")
