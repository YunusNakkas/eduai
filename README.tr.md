# EduAI — Uyarlanabilir Öğrenme Platformu

🇬🇧 English: [README.md](README.md)

Öğrenci performansını yapay zeka ile analiz eden, kişiselleştirilmiş öğrenme tavsiyeleri ve 4 haftalık öğrenme yolu üreten bir web uygulaması.

---

## Özellikler

- **Performans Analizi** — Matematik, Fizik, Kimya notları ve günlük rutin (uyku/çalışma saati) girilir; scikit-learn KMeans ile öğrenci profil kümesi ve z-skor profili çıkarılır, alışkanlık modeli beklenen notu tahmin eder, Google Gemini ile detaylı tavsiyeler üretilir
- **Kişiselleştirilmiş Öğrenme Yolu** — Öğrenci profiline göre 4 haftalık, ders bazlı görev planı
- **Öğrenme Analitiği** — Chart.js ile zaman içindeki not trendleri, ilk analizden bu yana değişim
- **Geçmiş Analizler** — Tüm analizler ve Gemini tavsiyeleri veritabanında saklanır, geçmişe dönük incelenebilir
- **Hedef Yönetimi** — Kişisel öğrenme hedefleri eklenip tamamlanabilir
- **Kullanıcı Yönetimi** — Kayıt, giriş, profil düzenleme, şifre değiştirme, şifre sıfırlama
- **PDF İndirme** — Analiz raporu tek tıkla PDF'e aktarılır
- **Mobil Uyumluluk** — Tüm ekran boyutlarında çalışır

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
│   ├── models.py           # SQLAlchemy modelleri (User, Goal, Analysis, PasswordResetToken)
│   ├── database.py         # Veritabanı bağlantısı (PostgreSQL/SQLite)
│   ├── ml_context.py       # KMeans profil kümeleri + z-skor analizi
│   ├── habit_model.py      # Alışkanlık → beklenen not (monotonik regresyon)
│   ├── gap_analysis.py     # Gerçek vs beklenen not fark analizi
│   ├── email_utils.py      # SMTP e-posta gönderimi (şifre sıfırlama)
│   ├── logger.py           # Dönen dosya logger (logs/app.log)
│   └── requirements.txt
├── alembic/                # Veritabanı migration dosyaları
├── js/
│   └── app.js              # Frontend SPA mantığı
├── index.html              # Ana uygulama sayfası
├── login.html              # Giriş/kayıt sayfası
├── reset.html              # Şifre sıfırlama sayfası
├── 404.html                # Hata sayfası
├── style.css               # Uygulama stilleri
├── StudentsPerformance_Extended.csv  # Eğitim verisi (her analizle büyür)
├── profil_kumeleri.joblib            # KMeans profil kümeleri
├── aliskanlik_modeli.joblib          # Alışkanlık regresyon modeli
└── local.env               # Gizli anahtarlar (git'e eklenmez)
```

---

## ML Modeli

- **Profil kümeleri (denetimsiz):** KMeans (k=4) + StandardScaler; 3 not + çalışma + uyku. Etiket yok; kalite silhouette ile ölçülür (0.24). Her küme merkezinden otomatik adlandırılır (örn. "Orta seviye · daha az uyuyan").
- **Alışkanlık modeli:** `LinearRegression(positive=True)` ile sadece çalışma+uyku saatinden beklenen not ortalaması (CV R² 0.31, MAE 9.4). Monotonluk kısıtı: daha çok çalışma/uyku asla daha düşük tahmin vermez.
- **Akış:** `ensure_sklearn_model()` → `ml_context_paragraph()` (profil + z-skor) ve `analyze_gap()` (gerçek vs beklenen) → LLM prompt'una eklenir
- **Otomatik yeniden eğitim:** `.joblib` dosyaları silinirse ilk `/api/analyze` çağrısında CSV'den yeniden eğitilir
- **Veri:** Kullanıcı girdileri eğitim CSV'sine **yazılmaz** (doğrulanmamış veri modeli kirletir)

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
| POST | `/api/analyze` | Not analizi + Gemini tavsiyesi |
| POST | `/api/learning-path` | 4 haftalık öğrenme yolu |
| GET | `/api/analytics` | Geçmiş analizler + trend |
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
                 tests/test_e2e.py tests/habit_model_test.py tests/test_demo.py
python tests/habit_model_test.py      # Alışkanlık modeli değerlendirme raporu
python reports/generate_reports.py    # EDA, küme grafikleri, API benchmark
```
