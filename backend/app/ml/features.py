"""Per-user feature extraction from gameplay runs for skill clustering."""

from typing import Dict, List, Optional

import pandas as pd
from sqlalchemy import Integer, cast, func
from sqlalchemy.orm import Session

from app.models import Run

FEATURE_COLUMNS: List[str] = [
    "avg_deaths",
    "avg_duration",
    "completion_rate",
    "avg_stomps",
    "avg_score",
]


def _user_run_aggregates_query(db: Session):
    """Build shared SQLAlchemy aggregation query grouped by user_id."""
    return (
        db.query(
            Run.user_id.label("user_id"),
            func.count(Run.id).label("run_count"),
            func.coalesce(func.avg(Run.deaths), 0.0).label("avg_deaths"),
            func.coalesce(func.avg(Run.duration_sec), 0.0).label("avg_duration"),
            func.coalesce(func.avg(cast(Run.completed, Integer)), 0.0).label("completion_rate"),
            func.coalesce(func.avg(Run.enemies_stomped), 0.0).label("avg_stomps"),
            func.coalesce(func.avg(Run.score), 0.0).label("avg_score"),
        )
        .group_by(Run.user_id)
    )


def build_all_user_features(db: Session, min_runs: int = 1) -> pd.DataFrame:
    """Extract per-user feature matrix across all users meeting min_runs."""
    rows = (
        _user_run_aggregates_query(db)
        .having(func.count(Run.id) >= min_runs)
        .order_by(Run.user_id.asc())
        .all()
    )

    columns = ["user_id", "run_count", *FEATURE_COLUMNS]
    if not rows:
        return pd.DataFrame(columns=columns)

    records = [
        {
            "user_id": int(r.user_id),
            "run_count": int(r.run_count),
            "avg_deaths": float(r.avg_deaths),
            "avg_duration": float(r.avg_duration),
            "completion_rate": float(r.completion_rate),
            "avg_stomps": float(r.avg_stomps),
            "avg_score": float(r.avg_score),
        }
        for r in rows
    ]
    return pd.DataFrame(records, columns=columns)


def build_user_features(db: Session, user_id: int) -> Optional[Dict[str, float]]:
    """Extract aggregated features and run count for a single user."""
    row = (
        _user_run_aggregates_query(db)
        .filter(Run.user_id == user_id)
        .first()
    )
    if not row:
        return None

    return {
        "user_id": int(row.user_id),
        "run_count": int(row.run_count),
        "avg_deaths": float(row.avg_deaths),
        "avg_duration": float(row.avg_duration),
        "completion_rate": float(row.completion_rate),
        "avg_stomps": float(row.avg_stomps),
        "avg_score": float(row.avg_score),
    }
