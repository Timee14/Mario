# Mario Analytics

A full-stack Mario-style HTML5 platformer built with **Phaser 3**, **React**, **FastAPI**, **PostgreSQL**, **Recharts**, and **scikit-learn**. Beyond playable arcade mechanics, the platform captures batched gameplay telemetry in real time, powers an interactive analytics dashboard, and adapts enemy difficulty dynamically using a KMeans player skill model.

> **Live Demo:** `[Live Demo Link Placeholder — Deploy via Vercel + Render + Neon]`  
> **API Docs:** `[https://your-backend.onrender.com/docs]`

---

## Key Features

- **Arcade Platformer Engine (Phaser 3):** Procedural pixel-art textures, variable jump height, coyote time, jump buffering, patrolling Goomba-style enemies with edge/wall reversal, animated coins, 3-life invincibility/respawn rules, and goal flagpole progression.
- **JWT Authentication & Security:** Bcrypt password hashing, HS256 bearer tokens, protected routes, strict Pydantic validation, uniform error JSON envelopes, and sliding-window rate limiting on `/auth/login`.
- **Batched Gameplay Telemetry:** Client-side `TelemetryManager` buffers `jump` (sampled), `coin`, `stomp`, `checkpoint`, and `death` events, flushes every `10s` and on run completion, and preserves unacknowledged batches on failure.
- **SQL Views & Analytics Dashboard (Recharts):** PostgreSQL views (`v_leaderboard`, `v_death_heatmap`, `v_level_completion_rate`) paired with Pandas bucket/time-series normalization, KPI cards, 5-tile death heatmap bar chart, 14-day active user & run trends, and synthetic data toggling.
- **ML Adaptive Difficulty (scikit-learn):** KMeans (`k=3`) clusters player profiles into `Beginner`, `Intermediate`, and `Advanced` tiers to calibrate enemy speed and spawn count before each run (`< 3` runs safely falls back to `normal`).
- **Cloud & Container Ready:** Docker Compose stack (`db`, `backend`, `frontend`), GitHub Actions CI, and ready-to-deploy [render.yaml](render.yaml) + [vercel.json](vercel.json) blueprints.

---

## System Architecture

```mermaid
flowchart LR
    Browser["Player Browser (React 18 + Phaser 3 + Recharts)"]
    Auth["JWT Auth (/auth)"]
    Game["Runs & Leaderboard (/levels, /runs, /leaderboard)"]
    Telemetry["Telemetry Ingest (/telemetry/batch)"]
    Analytics["SQL Views + Pandas (/analytics)"]
    ML["KMeans Inference (/ml/difficulty)"]
    DB[("PostgreSQL 16 (Tables & SQL Views)")]
    Model[("Joblib Model Artifacts (Scaler + KMeans)")]

    Browser -->|"Login / Register"| Auth
    Browser -->|"Start / Update Run"| Game
    Browser -->|"10s Event Batches"| Telemetry
    Browser -->|"Dashboard Charts"| Analytics
    Browser -->|"Pre-Run Difficulty"| ML

    Auth --> DB
    Game --> DB
    Telemetry --> DB
    Analytics --> DB
    ML --> DB
    ML --> Model
```

---

## Tech Stack

| Layer | Technologies |
| --- | --- |
| **Frontend** | React 18, Vite 6, Phaser 3 (Arcade Physics), React Router v6, Axios, Recharts, ESLint |
| **Backend** | Python 3.12, FastAPI, SQLAlchemy 2.0, Alembic, Pydantic v2, Uvicorn |
| **Database** | PostgreSQL 16 (production & CI), SQLite in-memory (isolated unit/API tests) |
| **Analytics & ML** | Pandas, scikit-learn (`StandardScaler`, `KMeans`), joblib |
| **Security & Auth** | `python-jose` (JWT HS256), `passlib` + `bcrypt`, custom sliding-window rate limiter |
| **DevOps & Hosting** | Docker, Docker Compose, Nginx, GitHub Actions CI, Render, Neon, Vercel |

---

## Database Schema & SQL Views

```mermaid
erDiagram
    USERS ||--o{ RUNS : plays
    USERS ||--|| PLAYER_PROFILES : has
    LEVELS ||--o{ RUNS : hosts
    RUNS ||--o{ EVENTS : logs

    USERS {
        int id PK
        string username UK
        string email UK
        string password_hash
        datetime created_at
    }

    LEVELS {
        int id PK
        string name
        string difficulty
        int width_tiles
    }

    RUNS {
        int id PK
        int user_id FK
        int level_id FK
        int score
        int coins
        int enemies_stomped
        int deaths
        float duration_sec
        boolean completed
        boolean is_synthetic
        string difficulty_used
        datetime created_at
    }

    EVENTS {
        int id PK
        int run_id FK
        string event_type
        float x
        float y
        int t_ms
        jsonb meta
    }

    PLAYER_PROFILES {
        int user_id PK
        string skill_label
        float avg_deaths
        float avg_time
        datetime updated_at
    }
```

### PostgreSQL Views (Managed via Alembic)
- `v_leaderboard`: Completed runs joined with usernames for top-score ranking.
- `v_death_heatmap`: Death events grouped by `level_id`, `is_synthetic`, and 5-tile horizontal buckets (`160px` width at `32px/tile`).
- `v_level_completion_rate`: Run counts, cleared counts, and completion percentages per level and `is_synthetic` flag.

---

## Getting Started

### Option 1: Docker Compose (Recommended)
Run PostgreSQL 16, FastAPI (auto-running migrations + seeding), and Nginx-served React frontend:

```bash
docker compose up --build
```

- **Frontend:** [http://localhost:5173](http://localhost:5173)
- **Backend API & Swagger:** [http://localhost:8000/docs](http://localhost:8000/docs)

### Option 2: Local Development Setup

#### 1. Start PostgreSQL
```bash
docker compose up -d db
```

#### 2. Backend Setup
```bash
cd backend
python -m venv venv

# Windows
venv\Scripts\activate
# macOS / Linux
source venv/bin/activate

pip install -r requirements.txt
cp .env.example .env

alembic upgrade head
python scripts/seed.py

# Optional: populate 200 synthetic players & train the KMeans difficulty model
python scripts/generate_synthetic_data.py
python app/ml/train.py

uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

#### 3. Frontend Setup
```bash
cd frontend
npm install
npm run dev
```

Open [http://localhost:5173](http://localhost:5173).

For cloud hosting instructions on **Neon + Render + Vercel**, see [DEPLOYMENT.md](DEPLOYMENT.md).

---

## API Summary

| Method | Endpoint | Auth | Description |
| --- | --- | --- | --- |
| `GET` | `/health` | Public | Service availability probe |
| `POST` | `/auth/register` | Public | Register user account and initialize profile |
| `POST` | `/auth/login` | Public (10/60s) | Issue JWT bearer token (rate-limited by IP) |
| `GET` | `/auth/me` | JWT | Retrieve authenticated user profile |
| `GET` | `/levels` | Public | List playable game levels |
| `POST` | `/runs` | JWT | Create an in-progress or completed run |
| `PATCH` | `/runs/{run_id}` | JWT (Owner) | Update final score, deaths, completion, difficulty |
| `GET` | `/runs/me` | JWT | Fetch authenticated user's run history |
| `GET` | `/leaderboard?level_id=` | Public | Top 10 completed runs from `v_leaderboard` |
| `POST` | `/telemetry/batch` | JWT (Owner) | Bulk-insert up to `500` gameplay events per batch |
| `GET` | `/analytics/death-heatmap` | Public | 5-tile death buckets (supports `level_id`, `include_synthetic`) |
| `GET` | `/analytics/summary` | Public | Global KPIs, level completion rates, 14-day DAU & runs |
| `GET` | `/ml/difficulty` | JWT | Adaptive difficulty (`easy`/`normal`/`hard`) with `< 3`-run fallback |

---

## ML Player Skill Model & Limitations

### Approach
1. **Feature Extraction ([features.py](backend/app/ml/features.py)):** Computes five per-user aggregates from `runs`: `avg_deaths`, `avg_duration`, `completion_rate`, `avg_stomps`, and `avg_score`.
2. **Clustering & Labeling ([train.py](backend/app/ml/train.py)):** Standardizes features via `StandardScaler` and trains `KMeans(n_clusters=3)`. Cluster centers are sorted by a combined z-score skill index (`completion_rate + avg_score + 0.5 * avg_stomps - avg_deaths - avg_duration`) and mapped deterministically to `Beginner`, `Intermediate`, and `Advanced`, saving joblib artifacts and syncing labels to `player_profiles`.
3. **Adaptation ([predict.py](backend/app/ml/predict.py), [difficulty.js](frontend/src/game/difficulty.js)):** `GET /ml/difficulty` maps `Beginner -> easy` (`2` enemies at `45 px/s`), `Intermediate -> normal` (`4` enemies at `65 px/s`), and `Advanced -> hard` (`6` enemies at `95 px/s`). Players with fewer than `3` runs fall back to `normal`.

### Known Limitations
- **Synthetic Bootstrap Bias:** Initial clusters trained on generated synthetic runs reflect simulated player archetypes rather than organic human behavior until sufficient live gameplay accumulates.
- **Static Lifetime Aggregation:** Averaging across all historical runs mixes older attempts with recent skill improvements and blends runs played under different difficulty presets.
- **KMeans Geometry Assumptions:** Unsupervised spherical clustering can group distinct playstyles (e.g., fast speedrunners skipping coins vs. cautious coin collectors) into overlapping clusters.
- **Offline Retraining:** Predictions update per run immediately, whereas KMeans centroids remain fixed until `python app/ml/train.py` is re-run.

---

## Testing & Verification

### Backend Tests (`pytest`)
```bash
cd backend
pytest -v
```
Covers authentication, rate limiting, consistent error envelopes, PostgreSQL models, run/leaderboard endpoints, batched telemetry validation, analytics SQL views, and ML feature/fallback inference.

### Frontend Lint & Production Build
```bash
cd frontend
npm run lint
npm run build
```

---

## Screenshots

| Gameplay (Phaser 3 + Adaptive HUD) | Analytics Dashboard (Recharts) |
| --- | --- |
| `![Gameplay Screenshot Placeholder](docs/screenshots/gameplay-placeholder.png)` | `![Dashboard Screenshot Placeholder](docs/screenshots/dashboard-placeholder.png)` |

| Global Leaderboard | Login & Registration |
| --- | --- |
| `![Leaderboard Screenshot Placeholder](docs/screenshots/leaderboard-placeholder.png)` | `![Auth Screenshot Placeholder](docs/screenshots/auth-placeholder.png)` |
