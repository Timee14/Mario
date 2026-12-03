"""Tests for ML feature extraction, KMeans training, and /ml/difficulty fallback & inference."""

from pathlib import Path
from typing import List
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.ml.features import FEATURE_COLUMNS, build_all_user_features, build_user_features
from app.ml.predict import predict_user_difficulty
from app.ml.train import train_skill_model
from app.models import PlayerProfile, Run, User
from app.security import get_password_hash


def _create_user_with_runs(
    db: Session,
    username: str,
    runs_spec: List[dict],
) -> User:
    """Helper to create a user with a list of run specifications."""
    user = User(
        username=username,
        email=f"{username}@mltest.com",
        password_hash=get_password_hash("Password123!"),
    )
    db.add(user)
    db.flush()
    db.add(PlayerProfile(user_id=user.id, skill_label="novice"))

    for spec in runs_spec:
        db.add(
            Run(
                user_id=user.id,
                level_id=1,
                score=spec["score"],
                coins=spec.get("coins", 2),
                enemies_stomped=spec["stomps"],
                deaths=spec["deaths"],
                duration_sec=spec["duration"],
                completed=spec["completed"],
            )
        )
    db.commit()
    db.refresh(user)
    return user


def _login_user(client: TestClient, username: str) -> str:
    res = client.post("/auth/login", json={"username": username, "password": "Password123!"})
    return res.json()["access_token"]


def test_build_user_and_all_features(db_session: Session) -> None:
    """Verify per-user feature aggregation matches expected averages and completion rate."""
    user = _create_user_with_runs(
        db_session,
        "feat_player",
        [
            {"score": 1000, "stomps": 2, "deaths": 1, "duration": 40.0, "completed": True},
            {"score": 200, "stomps": 0, "deaths": 3, "duration": 60.0, "completed": False},
        ],
    )

    feats = build_user_features(db_session, user.id)
    assert feats is not None
    assert feats["run_count"] == 2
    assert feats["avg_deaths"] == 2.0
    assert feats["avg_duration"] == 50.0
    assert feats["completion_rate"] == 0.5
    assert feats["avg_stomps"] == 1.0
    assert feats["avg_score"] == 600.0

    df = build_all_user_features(db_session, min_runs=1)
    assert len(df) == 1
    assert list(df.columns) == ["user_id", "run_count", *FEATURE_COLUMNS]


def test_train_and_predict_difficulty_clusters(db_session: Session, tmp_path: Path) -> None:
    """Verify KMeans training orders clusters into Beginner/Intermediate/Advanced and predicts accurately."""
    # 3 Beginner users
    beginners = []
    for i in range(3):
        u = _create_user_with_runs(
            db_session,
            f"beg_{i}",
            [
                {"score": 150, "stomps": 0, "deaths": 3, "duration": 85.0, "completed": False},
                {"score": 200, "stomps": 0, "deaths": 3, "duration": 80.0, "completed": False},
                {"score": 250, "stomps": 1, "deaths": 2, "duration": 75.0, "completed": False},
            ],
        )
        beginners.append(u)

    # 3 Intermediate users
    for i in range(3):
        _create_user_with_runs(
            db_session,
            f"mid_{i}",
            [
                {"score": 1200, "stomps": 2, "deaths": 1, "duration": 48.0, "completed": True},
                {"score": 900, "stomps": 1, "deaths": 2, "duration": 52.0, "completed": True},
                {"score": 400, "stomps": 1, "deaths": 3, "duration": 55.0, "completed": False},
            ],
        )

    # 3 Advanced users
    advanced = []
    for i in range(3):
        u = _create_user_with_runs(
            db_session,
            f"adv_{i}",
            [
                {"score": 1900, "stomps": 4, "deaths": 0, "duration": 24.0, "completed": True},
                {"score": 1850, "stomps": 3, "deaths": 0, "duration": 26.0, "completed": True},
                {"score": 1750, "stomps": 3, "deaths": 0, "duration": 25.0, "completed": True},
            ],
        )
        advanced.append(u)

    metrics = train_skill_model(db_session, model_dir=tmp_path)
    assert metrics["total_users"] == 9
    assert set(metrics["cluster_sizes"].keys()) == {"Beginner", "Intermediate", "Advanced"}
    assert metrics["cluster_sizes"]["Beginner"] == 3
    assert metrics["cluster_sizes"]["Intermediate"] == 3
    assert metrics["cluster_sizes"]["Advanced"] == 3
    assert (tmp_path / "kmeans_model.joblib").exists()
    assert (tmp_path / "scaler.joblib").exists()
    assert (tmp_path / "cluster_map.joblib").exists()

    beg_pred = predict_user_difficulty(db_session, beginners[0].id, model_dir=tmp_path)
    adv_pred = predict_user_difficulty(db_session, advanced[0].id, model_dir=tmp_path)

    assert beg_pred["skill_label"] == "Beginner"
    assert beg_pred["difficulty"] == "easy"
    assert beg_pred["is_fallback"] is False

    assert adv_pred["skill_label"] == "Advanced"
    assert adv_pred["difficulty"] == "hard"
    assert adv_pred["is_fallback"] is False


def test_ml_difficulty_endpoint_fallback_under_3_runs(client: TestClient, db_session: Session) -> None:
    """Verify GET /ml/difficulty requires auth and falls back to 'normal' when user has < 3 runs."""
    unauth = client.get("/ml/difficulty")
    assert unauth.status_code == 401

    _create_user_with_runs(
        db_session,
        "newcomer",
        [
            {"score": 200, "stomps": 0, "deaths": 3, "duration": 70.0, "completed": False},
            {"score": 300, "stomps": 1, "deaths": 3, "duration": 65.0, "completed": False},
        ],
    )
    token = _login_user(client, "newcomer")

    res = client.get("/ml/difficulty", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    payload = res.json()
    assert payload["difficulty"] == "normal"
    assert payload["run_count"] == 2
    assert payload["is_fallback"] is True


def test_ml_difficulty_endpoint_uses_trained_model(
    client: TestClient,
    db_session: Session,
    tmp_path: Path,
    monkeypatch,
) -> None:
    """Verify GET /ml/difficulty serves trained cluster recommendations for >= 3 runs."""
    # Seed 3 distinct tiers
    for i in range(2):
        _create_user_with_runs(
            db_session,
            f"ep_beg_{i}",
            [
                {"score": 150, "stomps": 0, "deaths": 3, "duration": 85.0, "completed": False},
                {"score": 180, "stomps": 0, "deaths": 3, "duration": 82.0, "completed": False},
                {"score": 120, "stomps": 0, "deaths": 3, "duration": 88.0, "completed": False},
            ],
        )
        _create_user_with_runs(
            db_session,
            f"ep_mid_{i}",
            [
                {"score": 1100, "stomps": 2, "deaths": 1, "duration": 46.0, "completed": True},
                {"score": 1000, "stomps": 1, "deaths": 1, "duration": 50.0, "completed": True},
                {"score": 950, "stomps": 1, "deaths": 2, "duration": 52.0, "completed": True},
            ],
        )
        _create_user_with_runs(
            db_session,
            f"ep_adv_{i}",
            [
                {"score": 1950, "stomps": 4, "deaths": 0, "duration": 22.0, "completed": True},
                {"score": 1900, "stomps": 4, "deaths": 0, "duration": 24.0, "completed": True},
                {"score": 1850, "stomps": 3, "deaths": 0, "duration": 25.0, "completed": True},
            ],
        )

    train_skill_model(db_session, model_dir=tmp_path)
    monkeypatch.setattr("app.ml.predict.DEFAULT_MODEL_DIR", tmp_path)

    token_beg = _login_user(client, "ep_beg_0")
    token_adv = _login_user(client, "ep_adv_0")

    res_beg = client.get("/ml/difficulty", headers={"Authorization": f"Bearer {token_beg}"})
    assert res_beg.status_code == 200
    assert res_beg.json()["difficulty"] == "easy"
    assert res_beg.json()["skill_label"] == "Beginner"
    assert res_beg.json()["is_fallback"] is False

    res_adv = client.get("/ml/difficulty", headers={"Authorization": f"Bearer {token_adv}"})
    assert res_adv.status_code == 200
    assert res_adv.json()["difficulty"] == "hard"
    assert res_adv.json()["skill_label"] == "Advanced"
    assert res_adv.json()["is_fallback"] is False
