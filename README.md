# Mario Analytics

A full-stack Mario-style platformer with gameplay telemetry and ML-driven difficulty adaptation and analytics.

---

## Architecture & Tech Stack

- **Frontend:** React, Vite, Phaser 3 (Arcade Physics), react-router-dom, axios, Recharts
- **Backend:** Python FastAPI, SQLAlchemy 2.0, Alembic, Pydantic v2
- **Database:** PostgreSQL 16 (Docker)
- **Auth:** JWT (`python-jose`) + bcrypt (`passlib`)
- **Analytics & ML:** Pandas, scikit-learn, joblib
- **Testing & DevOps:** pytest, httpx, Docker Compose, GitHub Actions

---

## Directory Structure

```text
mario-analytics/
  docker-compose.yml
  README.md
  backend/
    app/
      main.py
      config.py
      routers/
      ml/
    alembic/
    tests/
    requirements.txt
    .env.example
  frontend/
    src/
      api/
      pages/
      components/
      game/
        config.js
        scenes/
        entities/
        levels/
        telemetry.js
        difficulty.js
```

---

## Getting Started

### 1. Quick Start with Docker Compose

Run the entire stack (PostgreSQL 16 with Alembic migrations + seeding, FastAPI backend, and Nginx-served React frontend) with a single command:

```bash
docker compose up --build
```

- **Frontend:** [http://localhost:5173](http://localhost:5173) (Nginx proxies `/api/` to backend)
- **Backend API & Docs:** [http://localhost:8000/docs](http://localhost:8000/docs)

---

### 2. Manual Local Setup (PostgreSQL 16)

Start PostgreSQL using Docker Compose:

```bash
docker compose up -d
```

- **Host:** `localhost`
- **Port:** `5432`
- **Database:** `mario_analytics`
- **User:** `mario`
- **Password:** `mariopassword`

### 2. Backend Setup

```bash
cd backend
python -m venv venv

# Windows
venv\Scripts\activate
# macOS/Linux
source venv/bin/activate

pip install -r requirements.txt
cp .env.example .env
```

Start the FastAPI backend server:

```bash
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Verify backend health check:

```bash
curl http://127.0.0.1:8000/health
# Response: {"status":"ok"}
```

Run backend unit tests:

```bash
pytest
```

### 3. Frontend Setup

```bash
cd frontend
npm install
npm run dev
```

Open [http://localhost:5173](http://localhost:5173) in your browser to view the application.

---

## Verification Summary

- **Backend Health Check:** `GET http://127.0.0.1:8000/health` returns `{"status":"ok"}`
- **Frontend Dev Server:** Running on `http://localhost:5173`
- **Backend Tests:** Run with `pytest` inside `backend/`

---

## ML Adaptive Difficulty Approach & Limitations

### Pipeline Overview
1. **Feature Engineering ([features.py](backend/app/ml/features.py)):** Aggregates per-user historical gameplay runs into five features: `avg_deaths`, `avg_duration`, `completion_rate`, `avg_stomps`, and `avg_score`.
2. **Unsupervised Clustering ([train.py](backend/app/ml/train.py)):** Standardizes features using `StandardScaler` and trains `KMeans(n_clusters=3)`. Cluster centroids are ordered ascending by a combined z-score skill index (`completion_rate + avg_score + 0.5 * avg_stomps - avg_deaths - avg_duration`) and mapped deterministically to `Beginner`, `Intermediate`, and `Advanced`. The scaler, model, and cluster map are persisted with `joblib` and synced to `player_profiles`.
3. **Inference & Adaptation ([predict.py](backend/app/ml/predict.py), [difficulty.js](frontend/src/game/difficulty.js)):** `GET /ml/difficulty` classifies authenticated players and maps `Beginner -> easy`, `Intermediate -> normal`, and `Advanced -> hard`. Players with fewer than 3 runs safely fall back to `normal`. Before a run starts, Phaser adjusts enemy speed (`45 / 65 / 95 px/s`) and enemy count (`2 / 4 / 6`), displays the active difficulty on the HUD, and persists `difficulty_used` on the run record.

### Known Limitations
- **Synthetic Bootstrap Bias:** Initial clusters trained on generated synthetic runs reflect simulated player archetypes (`novice`, `intermediate`, `expert`) rather than organic human distributions until enough real player data accumulates.
- **Static Feature Aggregation:** Averaging across all historical runs ignores recent skill progression (a player who improved significantly over their last 3 runs still carries older losses in their lifetime mean) and mixes runs played across different difficulty levels (`easy`, `normal`, `hard`), creating feedback shift unless normalized or filtered by difficulty.
- **Unlabeled KMeans Assumptions:** KMeans assumes roughly spherical, equal-variance clusters in standardized feature space; edge-case playstyles (e.g., speedrunners who skip coins vs. completionists) may be grouped together without explicit labels.
- **Offline Retraining:** The KMeans centroids remain fixed between runs of `python backend/app/ml/train.py`; new player runs update their cluster prediction immediately, but do not re-fit centroids dynamically in real time.

