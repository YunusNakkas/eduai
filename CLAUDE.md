# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

**EduAI** — A student performance analysis web app. The user enters math/physics/chemistry scores and daily study/sleep hours; the backend assigns a KMeans student-profile cluster + z-score profile, predicts the habit-based expected score (constrained linear regression) for gap analysis, then sends enriched context to the LLM (Gemini, Groq fallback) to generate structured JSON advice. User submissions are NOT written to the training CSV.

## Running the Backend

```bash
# From project root — always use this form (not cd backend && uvicorn app:app)
uvicorn backend.app:app --reload --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/` in the browser. Do **not** open `index.html` via VS Code Live Server — the CSV write-back won't work and the page won't update after submissions.

## API Key Setup

The backend auto-discovers the Gemini key from (in order):
1. `local.env` in project root — `GEMINI_API_KEY=your_key`
2. `gemini_api_key.txt` in project root — raw key on one line

Both files must be plain text (not `.rtf`). Use TextEdit → Format → Make Plain Text on macOS.

**Note:** `students_performance_starter.py` reads the key from `GEMINI_API_KEY` env (line 10) — no hardcoded key. `local.env` and `gemini_api_key.txt` are gitignored; never commit them.

## ML Models (5 modules)

- **Habit model + conditional quantile bands:** `backend/habit_model.py` → `aliskanlik_modeli.joblib` (`regression_v2`). `LinearRegression(positive=True)` predicting average score from study+sleep only (`5-fold CV R² ~0.334`, `MAE ~9.25`, `+6.67 pts/hr`, sleep coefficient constrained to `0`), paired with `QuantileRegressor(q=0.25/0.75)` on `study_hours` for heteroscedastic 50% bands (`CV coverage 49.9%`). Feeds `gap_analysis.py` and the What-If modal (with 24h daily balance bar).
- **Profile clusters (4D KMeans):** `backend/ml_context.py` → `profil_kumeleri.joblib` (`kmeans_v2`). Unsupervised KMeans (`k=4`) on 4 balanced features (`avg_score`, `score_std`, `study_hours`, `sleep_hours`) so correlated grades don't overpower habits (`silhouette ~0.209`). Produces 4 coaching profiles (basic, imbalanced mid, less-sleep top, well-rested top).
- **Cross-subject diagnosis:** `backend/cross_subject.py` → `capraz_ders_modeli.joblib` (`cross_subject_v1`). 3 leak-free linear regressions predicting each subject from the other two (`5-fold CV R²`: Math `0.673`, Physics `0.918`, Chemistry `0.912`) to distinguish isolated subject bottlenecks from general low performance.
- **Exam progression & oral gap:** `backend/exam_analysis.py`. Deterministic analysis of `[exam1, exam2, oral]` per subject (1st→2nd exam delta and oral vs. written gap).
- **Personal history & trend model:** `backend/history_model.py`. Recency-weighted linear regression on the user's own `analyses` rows (`≥ 3` records) for per-subject slopes, next forecast, milestone ETA, plateau/drop alerts, and personal habit correlation (`≥ 4` records).
- **Training:** `.joblib` artifacts auto-train on first use if missing or older `kind`.
- **Flow:** `ml_context` + `gap_analysis` + `cross_subject` + `exam_analysis` + `history_model` → paragraphs injected into the LLM prompt. `/api/model-card` exposes live metrics for the UI transparency modal.

## Architecture

```
frontend/index.html + style.css + js/app.js   ← Browser SPA (vanilla JS + React island)
        ↕  POST /api/analyze, /api/learning-path, GET /api/analytics, /api/model-card
backend/app.py                                ← FastAPI; validates input, builds prompt, calls Gemini/Groq
backend/ml_context.py                         ← 4D KMeans profile clusters + z-score paragraphs
backend/habit_model.py, gap_analysis.py       ← monotonic regression + quantile bands + gap analysis
backend/cross_subject.py                      ← cross-subject bottleneck diagnosis
backend/exam_analysis.py, history_model.py    ← exam/oral diagnostics + personal history trend model
StudentsPerformance_Extended.csv              ← Clean 1000-row training data (read-only at runtime)
*.joblib                                      ← auto-rebuilt if deleted
```

The FastAPI app also serves `index.html`, `style.css`, and `js/` statically so the whole app runs from one origin (`http://127.0.0.1:8000`).

## Training Data

`/api/analyze` never writes to `StudentsPerformance_Extended.csv` (the old write-back loop let test payloads and unverified input poison the data). CI fails if tests modify the CSV.

## Installing Dependencies

```bash
# Uses .venv_backend (separate from .venv)
pip install -r backend/requirements.txt
```

## Tests

All tests live under `tests/` at project root. Run from project root:

```bash
pip install -r requirements-dev.txt
python -m pytest tests/test_suite.py tests/test_security.py tests/test_performans.py \
                 tests/test_e2e.py tests/habit_model_test.py tests/test_demo.py \
                 tests/test_cross_and_history.py tests/test_new_features.py   # what CI runs
python tests/habit_model_test.py              # habit-model evaluation report
python reports/generate_reports.py            # EDA + cluster plots (needs matplotlib/seaborn)
```

## Key Files

| File | Purpose |
|---|---|
| `backend/app.py` | FastAPI app, Gemini/Groq integration, prompt builder, model card & learning path APIs |
| `backend/ml_context.py` | 4D KMeans profile clusters (`avg_score`, `score_std`, `study`, `sleep`), z-score logic |
| `backend/habit_model.py` | Monotonic expected-score regression + `QuantileRegressor` conditional bands |
| `backend/gap_analysis.py` | Actual vs expected gap + what-if params |
| `backend/cross_subject.py` | Cross-subject linear models for isolated subject bottleneck diagnosis |
| `backend/exam_analysis.py` | 1st→2nd exam progression + oral vs written gap analysis |
| `backend/history_model.py` | Recency-weighted personal longitudinal trend & forecast model |
| `backend/demo.py` | One-click demo accounts |
| `students_performance_starter.py` | Standalone CLI version (legacy; hardcoded key) |
| `recommendation/` | Older design docs and model artifacts (not used by the web backend) |
