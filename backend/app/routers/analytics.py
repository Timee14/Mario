"""Analytics router providing death heatmaps and gameplay KPI summaries."""

from datetime import datetime, timedelta, timezone
from typing import List, Optional

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import case, func, text
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Level, Run
from app.schemas import (
    AnalyticsSummaryOut,
    DailyActiveUsersPoint,
    DailyMetricPoint,
    DeathHeatmapBucket,
    LevelCompletionRateOut,
)

router = APIRouter()


@router.get("/death-heatmap", response_model=List[DeathHeatmapBucket])
def get_death_heatmap(
    level_id: Optional[int] = Query(default=None, description="Filter heatmap by level ID"),
    include_synthetic: bool = Query(default=True, description="Include synthetic runs in aggregation"),
    db: Session = Depends(get_db),
) -> List[DeathHeatmapBucket]:
    """Return death counts grouped by 5-tile x-buckets from v_death_heatmap."""
    width_tiles = 100
    if level_id is not None:
        level = db.query(Level).filter(Level.id == level_id).first()
        if not level:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Level with id {level_id} not found",
            )
        width_tiles = level.width_tiles
    else:
        max_width = db.query(func.max(Level.width_tiles)).scalar()
        if max_width:
            width_tiles = int(max_width)

    clauses = []
    params: dict = {}
    if level_id is not None:
        clauses.append("level_id = :level_id")
        params["level_id"] = level_id
    if not include_synthetic:
        clauses.append("is_synthetic = :is_synthetic")
        params["is_synthetic"] = False

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    stmt = text(f"""
        SELECT
            bucket_index,
            tile_start,
            tile_end,
            SUM(death_count) AS death_count
        FROM v_death_heatmap
        {where_sql}
        GROUP BY bucket_index, tile_start, tile_end
        ORDER BY bucket_index ASC
    """)
    rows = db.execute(stmt, params).mappings().all()

    # Use Pandas to guarantee every 5-tile section across the level width is represented
    num_buckets = max(1, (width_tiles + 4) // 5)
    max_observed = max((int(r["bucket_index"]) for r in rows), default=-1)
    total_buckets = max(num_buckets, max_observed + 1)

    all_buckets = pd.Index(range(total_buckets), name="bucket_index")
    if rows:
        df = pd.DataFrame([dict(r) for r in rows])
        counts = df.set_index("bucket_index")["death_count"].reindex(all_buckets, fill_value=0)
    else:
        counts = pd.Series(0, index=all_buckets, dtype=int)

    return [
        DeathHeatmapBucket(
            bucket_index=int(idx),
            tile_start=int(idx) * 5,
            tile_end=int(idx) * 5 + 5,
            section=f"{int(idx) * 5}-{int(idx) * 5 + 5}",
            death_count=int(count),
        )
        for idx, count in counts.items()
    ]


@router.get("/summary", response_model=AnalyticsSummaryOut)
def get_analytics_summary(
    include_synthetic: bool = Query(default=True, description="Include synthetic runs in aggregation"),
    db: Session = Depends(get_db),
) -> AnalyticsSummaryOut:
    """Return global KPIs, completion rates from v_level_completion_rate, and 14-day daily trends."""
    # 1. Per-level completion rates from SQL view v_level_completion_rate
    view_where = "WHERE is_synthetic = :is_synthetic" if not include_synthetic else ""
    view_params = {"is_synthetic": False} if not include_synthetic else {}
    completion_stmt = text(f"""
        SELECT
            level_id,
            level_name,
            SUM(total_runs) AS total_runs,
            SUM(completed_runs) AS completed_runs,
            ROUND(
                COALESCE(SUM(completed_runs) * 100.0 / NULLIF(SUM(total_runs), 0), 0),
                2
            ) AS completion_rate
        FROM v_level_completion_rate
        {view_where}
        GROUP BY level_id, level_name
        ORDER BY level_id ASC
    """)
    level_rows = db.execute(completion_stmt, view_params).mappings().all()
    level_completion_rates = [
        LevelCompletionRateOut(
            level_id=int(r["level_id"]),
            level_name=str(r["level_name"]),
            total_runs=int(r["total_runs"]),
            completed_runs=int(r["completed_runs"]),
            completion_rate=float(r["completion_rate"] or 0.0),
        )
        for r in level_rows
    ]

    # 2. Overall run KPIs via SQL aggregation
    run_filter = []
    if not include_synthetic:
        run_filter.append(Run.is_synthetic.is_(False))

    agg_row = (
        db.query(
            func.count(Run.id).label("total_runs"),
            func.coalesce(func.sum(case((Run.completed.is_(True), 1), else_=0)), 0).label("completed_runs"),
            func.coalesce(func.avg(Run.duration_sec), 0.0).label("avg_duration_sec"),
            func.coalesce(func.avg(Run.deaths), 0.0).label("avg_deaths"),
        )
        .filter(*run_filter)
        .first()
    )

    total_runs = int(agg_row.total_runs or 0)
    completed_runs = int(agg_row.completed_runs or 0)
    completion_rate = round((completed_runs * 100.0 / total_runs), 2) if total_runs > 0 else 0.0
    avg_duration_sec = round(float(agg_row.avg_duration_sec or 0.0), 2)
    avg_deaths = round(float(agg_row.avg_deaths or 0.0), 2)

    # 3. Trailing 14-day window (today + preceding 13 days)
    today_utc = datetime.now(timezone.utc).date()
    start_date = today_utc - timedelta(days=13)
    cutoff_dt = datetime(start_date.year, start_date.month, start_date.day, tzinfo=timezone.utc)

    active_users_14d = int(
        db.query(func.count(func.distinct(Run.user_id)))
        .filter(Run.created_at >= cutoff_dt, *run_filter)
        .scalar()
        or 0
    )

    daily_rows = (
        db.query(
            func.date(Run.created_at).label("run_date"),
            func.count(Run.id).label("runs"),
            func.coalesce(func.sum(case((Run.completed.is_(True), 1), else_=0)), 0).label("completed_runs"),
            func.count(func.distinct(Run.user_id)).label("active_users"),
        )
        .filter(Run.created_at >= cutoff_dt, *run_filter)
        .group_by(func.date(Run.created_at))
        .order_by(func.date(Run.created_at).asc())
        .all()
    )

    # Use Pandas to build a continuous, zero-filled 14-day timeline
    date_strings = [d.strftime("%Y-%m-%d") for d in pd.date_range(start=start_date, end=today_utc, freq="D")]
    date_index = pd.Index(date_strings, name="date")

    if daily_rows:
        daily_df = pd.DataFrame(
            [
                {
                    "date": str(r.run_date)[:10],
                    "runs": int(r.runs),
                    "completed_runs": int(r.completed_runs),
                    "active_users": int(r.active_users),
                }
                for r in daily_rows
            ]
        )
        daily_df = daily_df.groupby("date", as_index=True).sum().reindex(date_index, fill_value=0)
    else:
        daily_df = pd.DataFrame(
            {"runs": 0, "completed_runs": 0, "active_users": 0},
            index=date_index,
        )

    runs_per_day = [
        DailyMetricPoint(
            date=str(date_str),
            runs=int(row["runs"]),
            completed_runs=int(row["completed_runs"]),
            active_users=int(row["active_users"]),
        )
        for date_str, row in daily_df.iterrows()
    ]

    daily_active_users = [
        DailyActiveUsersPoint(
            date=str(date_str),
            active_users=int(row["active_users"]),
        )
        for date_str, row in daily_df.iterrows()
    ]

    return AnalyticsSummaryOut(
        total_runs=total_runs,
        completed_runs=completed_runs,
        completion_rate=completion_rate,
        avg_duration_sec=avg_duration_sec,
        avg_deaths=avg_deaths,
        active_users_14d=active_users_14d,
        daily_active_users=daily_active_users,
        runs_per_day=runs_per_day,
        level_completion_rates=level_completion_rates,
    )
