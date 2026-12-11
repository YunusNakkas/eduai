# EduAI — Uyarlanabilir Öğrenme Platformu

🇬🇧 English: [README.md](README.md)

Öğrenci performansını yapay zeka ile analiz eden, kişiselleştirilmiş öğrenme tavsiyeleri ve 4 haftalık öğrenme yolu üreten bir web uygulaması.

---

## Özellikler

- **Performans & Fark Analizi** — Matematik, Fizik, Kimya notları ve günlük rutin (uyku/çalışma) girilir; 4D KMeans profil kümesi, alışkanlık regresyonu + koşullu %25–%75 kantil bandı, çapraz ders teşhisi, sınav içi/sözlü analizi ve kişisel geçmiş trendi hesaplanıp Gemini/Groq prompt'una eklenir
- **Ya Şöyle Yaparsan? Simülatörü** — Günlük çalışma ve uyku slider'larıyla canlı beklenen not grafiği + 24 saatlik günlük denge çubuğu
- **Kalıcı & İşaretlenebilir Öğrenme Yolu** — 4 haftalık ders bazlı görev planı veritabanında saklanır; her görev işaretlenebilir (`✓`), canlı ilerleme çubuğu tutulur ve PDF'e aktarılır
- **Öğrenme Analitiği & Kişisel Trend Modeli** — Chart.js grafiği + üstel zaman ağırlıklı ders ivmeleri, sonraki analiz tahmini, hedef eşiği ve plato/düşüş uyarıları
- **Model Kartı (`🧠 Model Kartı`)** — Tüm modellerin canlı CV R² / MAE / Silhouette skorları, 4 küme profili ve sorumlu yapay zeka kısıtları şeffaf biçimde görüntülenir
- **Hedef Yönetimi, PDF İndirme, E-posta Raporu, Karanlık Mod & Tek Tık Demo**
- **Kullanıcı Yönetimi** — JWT + e-posta OTP ile kayıt, profil düzenleme, şifre değiştirme/sıfırlama, hesap silme

---

## Teknoloji Yığını

| Katman | Teknoloji |
|--------|-----------|
| Backend | FastAPI, Python |
| Veritabanı | PostgreSQL (Neon) + SQLAlchemy ORM + Alembic |
| Kimlik Doğrulama | JWT (python-jose) + bcrypt (passlib) |
| Makine Öğrenmesi | scikit-learn (KMeans, kısıtlı Linear Regression, StandardScaler) |
| Yapay Zeka | Google Gemini API (gemini-2.5-flash) |
| Frontend | Vanilla JS SPA, Chart.js, html2pdf.js |
| Güvenlik | Rate limiting (slowapi), CORS, rotating logger |

---

## Kurulum

### 1. Depoyu klonla

```bash
git clone <repo-url>
cd "scikit-learn kopyası"
```

### 2. Bağımlılıkları yükle

```bash
pip install -r backend/requirements.txt
```

### 3. Ortam değişkenlerini ayarla

Proje kökünde `local.env` dosyası oluştur:

```env
GEMINI_API_KEY=your_gemini_api_key
GROQ_API_KEY=your_groq_api_key          # opsiyonel — yedek LLM sağlayıcı
JWT_SECRET_KEY=gizli-bir-anahtar-belirle
ALLOWED_ORIGINS=http://127.0.0.1:8000,http://localhost:8000
DATABASE_URL=postgresql://kullanici:sifre@host/dbadi?sslmode=require
```

> **Gemini API anahtarı:** [Google AI Studio](https://aistudio.google.com/) → "Get API key"
>
> **Groq API anahtarı (opsiyonel):** [console.groq.com/keys](https://console.groq.com/keys) → ücretsiz. Tanımlıysa Gemini çökerse/kotası dolarsa istek otomatik Groq'a düşer (ve tersi). `LLM_PROVIDER=groq` ile Groq'u birincil yapabilir, `LLM_FALLBACK=0` ile otomatik geçişi kapatabilirsiniz.
>
> **PostgreSQL:** [Neon.tech](https://neon.tech) ücretsiz plan yeterlidir. `DATABASE_URL` olmadan uygulama yerel SQLite'a düşer.

### 4. Veritabanı tablolarını oluştur

```bash
python -m alembic upgrade head
```

---

## Çalıştırma

```bash
# Proje kökünden çalıştır
uvicorn backend.app:app --reload --host 127.0.0.1 --port 8000
```

Tarayıcıda aç: **http://127.0.0.1:8000**

> `index.html`'i doğrudan tarayıcıda açma — CSV yazılımı ve API çağrıları çalışmaz.

---

## Proje Yapısı

```
├── backend/
│   ├── app.py              # FastAPI ana uygulama, tüm API endpoint'leri
│   ├── auth.py             # JWT kimlik doğrulama, kayıt/giriş/şifre sıfırlama
│   ├── models.py           # SQLAlchemy modelleri (User, Goal, Analysis, LearningPath)
│   ├── database.py         # Veritabanı bağlantısı (PostgreSQL/SQLite)
│   ├── ml_context.py       # 4D KMeans profil kümeleri + z-skor analizi
│   ├── habit_model.py      # Alışkanlık → beklenen not + QuantileRegressor %25-%75 bandı
│   ├── gap_analysis.py     # Gerçek vs beklenen not fark analizi
│   ├── cross_subject.py    # Çapraz ders teşhisi (her ders diğer iki dersten tahmin edilir)
│   ├── exam_analysis.py    # 1.→2. sınav ivmesi ve sözlü–yazılı farkı analizi
│   ├── history_model.py    # Kişisel geçmiş & üstel ağırlıklı trend modeli
│   ├── email_sender.py     # SMTP e-posta gönderimi (OTP ve rapor)
│   ├── logger.py           # Dönen dosya logger (logs/app.log)
│   └── requirements.txt
├── alembic/                # Veritabanı migration dosyaları
├── frontend/               # SPA sayfaları (index, login, reset, style.css, js/app.js)
├── StudentsPerformance_Extended.csv  # 1000 satırlık eğitim verisi (çalışma zamanında salt okunur)
├── profil_kumeleri.joblib            # 4D KMeans profil kümeleri
├── aliskanlik_modeli.joblib          # Alışkanlık regresyon + kantil modeli
├── capraz_ders_modeli.joblib         # Çapraz ders regresyon modelleri
└── local.env               # Gizli anahtarlar (git'e eklenmez)
```

---

## ML ve Analiz Modelleri

- **Alışkanlık modeli + koşullu kantil bandı (`habit_model.py`):** `LinearRegression(positive=True)` ile yalnızca çalışma+uyku saatinden beklenen not ortalaması (**5-fold CV R² = 0.334, MAE = 9.25**, `+1 saat ≈ +6.67 puan`) + `QuantileRegressor(%25 / %75)` ile çalışma saatine göre daralan gerçek belirsizlik bandı (CV kapsaması **%49.9**). Monotonluk kısıtı uyku katsayısını `0` yapar; uyku tavsiyesi sağlık kılavuzundan (`7–9 saat`) gelir.
- **4D Profil kümeleri (`ml_context.py`):** KMeans (`k=4`, denetimsiz) yüksek korelasyonlu 3 notu ayrı ayrı vermek yerine **`avg_score + score_std + study_hours + sleep_hours`** ile dengeli 4 koçluk profili üretir (`silhouette = 0.209`).
- **Çapraz ders teşhisi (`cross_subject.py`):** Her dersi diğer iki dersten tahmin eden 3 sızıntısız regresyon (`CV R²`: Mat `0.673`, Fiz `0.918`, Kim `0.912`) ile ders-özel açıkları genel seviye düşüklüğünden ayırır.
- **Sınav içi & sözlü analizi (`exam_analysis.py`):** 1.→2. sınav ivmesi ve sözlü–yazılı farkını yakalar.
- **Kişisel geçmiş & trend modeli (`history_model.py`):** Kullanıcının `≥ 3` kendi analizinden üstel zaman ağırlıklı eğim, sonraki tahmin, hedef eşiği ve plato/düşüş uyarıları üretir.
- **Veri hijyeni:** Kullanıcı girdileri eğitim CSV'sine **asla yazılmaz**; `.joblib` dosyaları silinirse otomatik yeniden eğitilir.

---

## API Endpoint'leri

| Method | Endpoint | Açıklama |
|--------|----------|----------|
| POST | `/auth/register` | Yeni kullanıcı kaydı |
| POST | `/auth/login` | Giriş, JWT token döner |
| GET | `/auth/me` | Mevcut kullanıcı bilgisi |
| PATCH | `/auth/profile` | Ad/soyad güncelle |
| POST | `/auth/change-password` | Şifre değiştir |
| POST | `/auth/forgot-password` | Şifre sıfırlama bağlantısı gönder |
| POST | `/auth/reset-password` | Yeni şifre belirle |
| POST | `/api/analyze` | Not + alışkanlık analizi (5 model + Gemini/Groq tavsiyesi) |
| POST | `/api/learning-path` | 4 haftalık öğrenme yolu oluştur ve kaydet |
| GET | `/api/learning-path/latest` | Kayıtlı öğrenme yolu ve tamamlanan görevler |
| PATCH | `/api/learning-path/{id}/progress` | İşaretlenen görevleri kaydet |
| GET | `/api/analytics` | Geçmiş analizler + kişisel trend modeli |
| GET | `/api/model-card` | Canlı model metrikleri ve şeffaflık kartı |
| GET/POST | `/api/goals` | Hedef listesi / yeni hedef |
| PATCH/DELETE | `/api/goals/{id}` | Hedef güncelle / sil |

---

## Güvenlik

- Şifreler **bcrypt** ile hashlenir, düz metin asla saklanmaz
- JWT token'lar sadece bellekte tutulur, `localStorage`'a yazılmaz
- Auth endpoint'leri **rate limiting** ile korunur (kayıt: 5/dk, giriş: 10/dk)
- CORS sadece izin verilen origin'lere açık
- Tüm istekler zaman damgalı log dosyasına yazılır (`logs/app.log`)
- Veritabanı URL ve gizli anahtarlar `.gitignore`'daki `local.env`'de tutulur

---

## Test

```bash
pip install -r requirements-dev.txt
python -m pytest tests/test_suite.py tests/test_security.py tests/test_performans.py \
                 tests/test_e2e.py tests/habit_model_test.py tests/test_demo.py \
                 tests/test_cross_and_history.py tests/test_new_features.py
python tests/habit_model_test.py      # Alışkanlık modeli değerlendirme raporu
python reports/generate_reports.py    # EDA, küme grafikleri, API benchmark
```
