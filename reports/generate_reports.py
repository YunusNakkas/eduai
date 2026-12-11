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
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.metrics import silhouette_score

PROJECT_ROOT = Path(__file__).resolve().parent.parent
REPORTS_DIR  = PROJECT_ROOT / "reports"
EDA_DIR      = REPORTS_DIR / "01_eda"
MODEL_DIR    = REPORTS_DIR / "02_model"
BENCH_DIR    = REPORTS_DIR / "03_benchmark"

for d in (EDA_DIR, MODEL_DIR, BENCH_DIR):
    d.mkdir(parents=True, exist_ok=True)

CSV_PATH     = PROJECT_ROOT / "StudentsPerformance_Extended.csv"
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

import sys
sys.path.insert(0, str(PROJECT_ROOT))
from backend.ml_context import CLUSTER_COLS, cluster_features, ensure_sklearn_model, load_model_bundle  # noqa: E402
ensure_sklearn_model(PROJECT_ROOT)
model_data = load_model_bundle(PROJECT_ROOT)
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
# 2. PROFİL KÜMELERİ (KMeans — denetimsiz)
# ══════════════════════════════════════════════════════════════
print("\n[2/5] Profil kümesi grafikleri oluşturuluyor...")
for old in MODEL_DIR.glob("*"):
    old.unlink()  # eski (sınıflandırıcı) raporlarını temizle

scaler   = pipeline.named_steps["scaler"]
kmeans   = pipeline.named_steps["kmeans"]
Xc       = cluster_features(X)
Xs       = scaler.transform(Xc)
mapping  = model_data["cluster_mapping"]
profiles = model_data["profiles"]
ranks    = np.array([mapping[int(c)] for c in kmeans.predict(Xs)])
sil      = model_data["silhouette"]

# 2a. Kümeler — PCA ile 2 boyuta indirgenmiş dağılım
pca = PCA(n_components=2, random_state=42).fit(Xs)
P = pca.transform(Xs)
fig, ax = plt.subplots(figsize=(8, 6))
for r, prof in enumerate(profiles):
    m = ranks == r
    ax.scatter(P[m, 0], P[m, 1], s=14, alpha=0.6, color=PALETTE[r % len(PALETTE)],
               label=f"{prof['name']} (%{prof['share']*100:.0f})")
C = pca.transform(scaler.transform(pd.DataFrame(
    [[p["center"][c] for c in CLUSTER_COLS] for p in profiles], columns=CLUSTER_COLS)))
ax.scatter(C[:, 0], C[:, 1], s=180, marker="X", color="#222", label="Küme merkezi")
ev = pca.explained_variance_ratio_ * 100
ax.set_xlabel(f"PC1 (%{ev[0]:.0f} varyans)")
ax.set_ylabel(f"PC2 (%{ev[1]:.0f} varyans)")
ax.set_title(f"Öğrenci Profil Kümeleri (KMeans, k={len(profiles)}, silhouette {sil:.2f})",
             fontweight="bold", fontsize=13)
ax.legend(fontsize=9, loc="best")
plt.tight_layout()
plt.savefig(MODEL_DIR / "2a_profil_kumeleri.png", dpi=150, bbox_inches="tight")
plt.close()

# 2b. Küme merkezleri (profillerin tipik değerleri)
centers = pd.DataFrame([p["center"] for p in profiles], index=[p["name"] for p in profiles])[FEATURE_COLS]
centers.columns = FEATURE_TR
z = (centers - X.mean().values) / X.std().values
fig, ax = plt.subplots(figsize=(9, 3.8))
sns.heatmap(z, annot=centers.round(1), fmt="", cmap="RdBu_r", center=0, cbar_kws={"label": "z-skoru"}, ax=ax)
ax.set_title("Profil Merkezleri (renk: veri ortalamasına göre z-skoru)", fontweight="bold", fontsize=13)
ax.set_ylabel("")
plt.tight_layout()
plt.savefig(MODEL_DIR / "2b_profil_merkezleri.png", dpi=150, bbox_inches="tight")
plt.close()

# 2c. k seçimi — silhouette (yüksek = daha ayrık kümeler)
ks = list(range(2, 8))
sils = [silhouette_score(Xs, KMeans(k, n_init=20, random_state=42).fit_predict(Xs)) for k in ks]
fig, ax = plt.subplots(figsize=(8, 4))
ax.plot(ks, sils, marker="o", color="#378ADD")
ax.axvline(len(profiles), color="#D85A30", linestyle="--", label=f"Seçilen k={len(profiles)}")
for k, v in zip(ks, sils):
    ax.text(k, v + 0.005, f"{v:.2f}", ha="center", fontsize=9)
ax.set_xlabel("Küme sayısı (k)")
ax.set_ylabel("Silhouette skoru")
ax.set_title("k Seçimi — Silhouette Skoru", fontweight="bold", fontsize=13)
ax.legend()
plt.tight_layout()
plt.savefig(MODEL_DIR / "2c_silhouette_k.png", dpi=150, bbox_inches="tight")
plt.close()

with open(MODEL_DIR / "2d_profil_ozeti.txt", "w", encoding="utf-8") as f:
    f.write("EduAI Öğrenci Profil Kümeleri (KMeans, denetimsiz)\n")
    f.write("=" * 50 + "\n")
    f.write(f"k = {len(profiles)} · silhouette = {sil:.3f} · {len(df)} öğrenci\n")
    f.write("Not: Silhouette ~0.2-0.3 → verideki doğal küme yapısı zayıf; kümeler\n")
    f.write("     kesin sınıflar değil, benzer öğrencileri gruplayan profillerdir.\n\n")
    for p in profiles:
        c = p["center"]
        f.write(f"- {p['name']} (%{p['share']*100:.1f})\n")
        f.write(f"    Mat {c['math score']} · Fiz {c['physical score']} · Kim {c['chemical score']}"
                f" · Çalışma {c['study_hours']} sa · Uyku {c['sleep_hours']} sa\n")

print(f"   → {MODEL_DIR}/ klasörüne 3 grafik + 1 txt kaydedildi.")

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
     patch("backend.app.genai.configure"), \
     patch("backend.app._gemini_available", return_value=True), \
     patch("backend.app._groq_available", return_value=False):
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
    f"cd '{PROJECT_ROOT}' && python3 -m pytest tests/test_suite.py "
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
print(f"  🤖 Model         → reports/02_model/        (3 grafik + txt)")
print(f"  ⚡ Benchmark     → reports/03_benchmark/    (grafik + JSON)")
print(f"  🧪 Test Raporu   → test_report.html")
print(f"  📈 Coverage      → coverage_report/index.html")
print(f"  📄 API Docs      → http://127.0.0.1:8000/docs  (sunucu açıkken)")
print("=" * 60)
print(f"\n  Profil kümeleri: k={len(profiles)}, silhouette {sil:.3f}")
print(f"  Veri Seti      : {len(df)} satır")
print("=" * 60)
print("\nTüm raporlar hazır.")
