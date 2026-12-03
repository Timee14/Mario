"""Integration tests for analytics views, summary KPIs, and death heatmap endpoints."""

from datetime import datetime, timedelta, timezone
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Event, PlayerProfile, Run, User
from app.security import get_password_hash


def _seed_analytics_data(db: Session) -> None:
    """Seed deterministic real and synthetic runs and death events into the test DB."""
    pw_hash = get_password_hash("TestPass123!")
    now = datetime.now(timezone.utc)

    real_user = User(username="real_alice", email="alice@test.com", password_hash=pw_hash)
    synth_user = User(username="synth_bob", email="bob@test.com", password_hash=pw_hash)
    db.add_all([real_user, synth_user])
    db.flush()

    db.add_all([
        PlayerProfile(user_id=real_user.id, skill_label="expert", avg_deaths=1.0, avg_time=40.0),
        PlayerProfile(user_id=synth_user.id, skill_label="novice", avg_deaths=3.0, avg_time=60.0),
    ])

    # Real run 1: completed in 40s with 1 death at tile ~18 (x=580 -> bucket 3: tiles 15-20)
    real_run_win = Run(
        user_id=real_user.id,
        level_id=1,
        score=1250,
        coins=5,
        enemies_stomped=2,
        deaths=1,
        duration_sec=40.0,
        completed=True,
        is_synthetic=False,
        created_at=now - timedelta(days=1),
    )

    # Real run 2: incomplete in 20s with 3 deaths (all at tile ~28, x=910 -> bucket 5: tiles 25-30)
    real_run_loss = Run(
        user_id=real_user.id,
        level_id=1,
        score=100,
        coins=2,
        enemies_stomped=0,
        deaths=3,
        duration_sec=20.0,
        completed=False,
        is_synthetic=False,
        created_at=now,
    )

    # Synthetic run 1: completed in 60s with 2 deaths at tile ~53 (x=1700 -> bucket 10: tiles 50-55)
    synth_run = Run(
        user_id=synth_user.id,
        level_id=1,
        score=1100,
        coins=2,
        enemies_stomped=1,
        deaths=2,
        duration_sec=60.0,
        completed=True,
        is_synthetic=True,
        created_at=now - timedelta(days=2),
    )

    db.add_all([real_run_win, real_run_loss, synth_run])
    db.flush()

    events = [
        # Real deaths
        Event(run_id=real_run_win.id, event_type="death", x=580.0, y=352.0, t_ms=5000, meta={"cause": "enemy"}),
        Event(run_id=real_run_loss.id, event_type="death", x=900.0, y=450.0, t_ms=3000, meta={"cause": "pit"}),
        Event(run_id=real_run_loss.id, event_type="death", x=910.0, y=450.0, t_ms=6000, meta={"cause": "pit"}),
        Event(run_id=real_run_loss.id, event_type="death", x=920.0, y=450.0, t_ms=9000, meta={"cause": "pit"}),
        # Non-death event (should be excluded from v_death_heatmap)
        Event(run_id=real_run_win.id, event_type="coin", x=580.0, y=250.0, t_ms=2000, meta={}),
        # Synthetic deaths
        Event(run_id=synth_run.id, event_type="death", x=1700.0, y=450.0, t_ms=12000, meta={"cause": "pit"}),
        Event(run_id=synth_run.id, event_type="death", x=1720.0, y=450.0, t_ms=18000, meta={"cause": "pit"}),
    ]
    db.add_all(events)
    db.commit()


def test_analytics_summary_include_and_exclude_synthetic(client: TestClient, db_session: Session) -> None:
    """Verify GET /analytics/summary aggregates SQL KPIs and filters synthetic runs correctly."""
    _seed_analytics_data(db_session)

    # 1. Including synthetic data (3 runs: 2 completed, avg duration 40s, avg deaths 2.0, 2 DAU over 14d)
    res_all = client.get("/analytics/summary?include_synthetic=true")
    assert res_all.status_code == 200
    data_all = res_all.json()

    assert data_all["total_runs"] == 3
    assert data_all["completed_runs"] == 2
    assert data_all["completion_rate"] == 66.67
    assert data_all["avg_duration_sec"] == 40.0
    assert data_all["avg_deaths"] == 2.0
    assert data_all["active_users_14d"] == 2
    assert len(data_all["runs_per_day"]) == 14
    assert len(data_all["daily_active_users"]) == 14
    assert sum(d["runs"] for d in data_all["runs_per_day"]) == 3
    assert len(data_all["level_completion_rates"]) == 1
    assert data_all["level_completion_rates"][0]["completion_rate"] == 66.67

    # 2. Excluding synthetic data (2 real runs: 1 completed, avg duration 30s, avg deaths 2.0, 1 DAU over 14d)
    res_real = client.get("/analytics/summary?include_synthetic=false")
    assert res_real.status_code == 200
    data_real = res_real.json()

    assert data_real["total_runs"] == 2
    assert data_real["completed_runs"] == 1
    assert data_real["completion_rate"] == 50.0
    assert data_real["avg_duration_sec"] == 30.0
    assert data_real["avg_deaths"] == 2.0
    assert data_real["active_users_14d"] == 1
    assert sum(d["runs"] for d in data_real["runs_per_day"]) == 2
    assert data_real["level_completion_rates"][0]["completion_rate"] == 50.0


def test_death_heatmap_buckets_and_synthetic_toggle(client: TestClient, db_session: Session) -> None:
    """Verify GET /analytics/death-heatmap returns 20 5-tile buckets and respects synthetic toggle."""
    _seed_analytics_data(db_session)

    # Include synthetic: buckets 3 (1 death), 5 (3 deaths), 10 (2 deaths)
    res_all = client.get("/analytics/death-heatmap?level_id=1&include_synthetic=true")
    assert res_all.status_code == 200
    buckets_all = res_all.json()

    assert len(buckets_all) == 20  # 100 tiles / 5 tiles per bucket
    by_idx_all = {b["bucket_index"]: b for b in buckets_all}
    assert by_idx_all[3]["section"] == "15-20"
    assert by_idx_all[3]["death_count"] == 1
    assert by_idx_all[5]["death_count"] == 3
    assert by_idx_all[10]["death_count"] == 2
    assert by_idx_all[0]["death_count"] == 0

    # Exclude synthetic: bucket 10 should drop to 0
    res_real = client.get("/analytics/death-heatmap?level_id=1&include_synthetic=false")
    assert res_real.status_code == 200
    buckets_real = res_real.json()
    by_idx_real = {b["bucket_index"]: b for b in buckets_real}
    assert by_idx_real[3]["death_count"] == 1
    assert by_idx_real[5]["death_count"] == 3
    assert by_idx_real[10]["death_count"] == 0


def test_death_heatmap_invalid_level(client: TestClient) -> None:
    """Verify requesting heatmap for an invalid level returns 404."""
    res = client.get("/analytics/death-heatmap?level_id=9999")
    assert res.status_code == 404


def test_analytics_empty_database(client: TestClient) -> None:
    """Verify analytics endpoints return clean zeroed metrics when no runs exist."""
    summary_res = client.get("/analytics/summary")
    assert summary_res.status_code == 200
    summary = summary_res.json()
    assert summary["total_runs"] == 0
    assert summary["completion_rate"] == 0.0
    assert summary["avg_duration_sec"] == 0.0
    assert len(summary["runs_per_day"]) == 14

    heatmap_res = client.get("/analytics/death-heatmap?level_id=1")
    assert heatmap_res.status_code == 200
    heatmap = heatmap_res.json()
    assert len(heatmap) == 20
    assert all(b["death_count"] == 0 for b in heatmap)
