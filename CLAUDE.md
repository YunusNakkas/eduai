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

## ML Model

- **Profile clusters:** `backend/ml_context.py` → `profil_kumeleri.joblib`. KMeans (k=4, unsupervised) on 3 scores + study + sleep; clusters ordered by average score and auto-named from centroids. Evaluated with silhouette (~0.24), not F1. (Replaced a Random Forest quintile classifier that had label leakage.)
- **Habit model:** `backend/habit_model.py` → `aliskanlik_modeli.joblib`. `LinearRegression(positive=True)` predicting average score from study+sleep only (CV R² ~0.31). Feeds `gap_analysis.py` and the what-if simulator.
- **Training:** Both auto-train on first `/api/analyze` if the `.joblib` is missing or has an old `kind`.
- **Flow:** `ensure_sklearn_model()` → `ml_context_paragraph()` + `analyze_gap()` → paragraphs injected into the LLM prompt

## Architecture

```
index.html + style.css + js/app.js   ← Browser SPA (vanilla JS)
        ↕  POST /api/analyze (JSON)
backend/app.py                        ← FastAPI; validates input, builds prompt, calls Gemini
backend/ml_context.py                 ← KMeans profile clusters + z-score paragraphs
backend/habit_model.py, gap_analysis.py ← expected-score regression + gap analysis
StudentsPerformance_Extended.csv      ← Training data (read-only at runtime)
profil_kumeleri.joblib, aliskanlik_modeli.joblib ← auto-rebuilt if deleted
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
                 tests/test_e2e.py tests/habit_model_test.py tests/test_demo.py   # what CI runs
python tests/habit_model_test.py              # habit-model evaluation report
python reports/generate_reports.py            # EDA + cluster plots (needs matplotlib/seaborn)
```

## Key Files

| File | Purpose |
|---|---|
| `backend/app.py` | FastAPI app, Gemini integration, prompt builder |
| `backend/ml_context.py` | KMeans profile clusters, z-score logic |
| `backend/habit_model.py` | Expected-score regression (monotonic) |
| `backend/gap_analysis.py` | Actual vs expected gap + what-if params |
| `backend/demo.py` | One-click demo accounts |
| `students_performance_starter.py` | Standalone CLI version (legacy; hardcoded key) |
| `recommendation/` | Older design docs and model artifacts (not used by the web backend) |
