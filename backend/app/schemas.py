"""Pydantic schemas for request validation and response serialization."""

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field


class UserCreate(BaseModel):
    """Schema for registering a new user."""

    username: str = Field(
        ...,
        min_length=3,
        max_length=50,
        pattern=r"^[a-zA-Z0-9_.-]+$",
        description="Alphanumeric username (3-50 characters, _ . - allowed)",
    )
    email: str = Field(
        ...,
        min_length=5,
        max_length=255,
        pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$",
        description="Valid email address",
    )
    password: str = Field(
        ...,
        min_length=6,
        max_length=72,
        description="Password (6-72 characters)",
    )


class UserLogin(BaseModel):
    """Schema for user login credentials."""

    username: str = Field(..., min_length=1, max_length=255)
    password: str = Field(..., min_length=1, max_length=72)


class UserOut(BaseModel):
    """Schema for serialized user data output."""

    id: int
    username: str
    email: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class Token(BaseModel):
    """Schema for JWT access token response."""

    access_token: str
    token_type: str = "bearer"


class TokenData(BaseModel):
    """Schema for decoded JWT token payload claims."""

    username: Optional[str] = None


class LevelOut(BaseModel):
    """Schema for game level details."""

    id: int
    name: str
    difficulty: str
    width_tiles: int

    model_config = ConfigDict(from_attributes=True)


class RunCreate(BaseModel):
    """Schema for initiating or submitting a game run."""

    level_id: int = Field(..., ge=1)
    score: int = Field(default=0, ge=0, description="Run score must be non-negative")
    coins: int = Field(default=0, ge=0, description="Collected coins must be non-negative")
    enemies_stomped: int = Field(default=0, ge=0, description="Enemies stomped must be non-negative")
    deaths: int = Field(default=0, ge=0, description="Number of deaths must be non-negative")
    duration_sec: float = Field(default=0.0, ge=0.0, description="Duration in seconds must be non-negative")
    completed: bool = Field(default=False, description="Whether the run reached the goal flag")
    difficulty_used: Literal["easy", "normal", "hard"] = Field(
        default="normal",
        description="Difficulty used during run",
    )


class RunUpdate(BaseModel):
    """Schema for updating run metrics upon completion."""

    score: Optional[int] = Field(default=None, ge=0, description="Run score must be non-negative")
    coins: Optional[int] = Field(default=None, ge=0, description="Collected coins must be non-negative")
    enemies_stomped: Optional[int] = Field(default=None, ge=0, description="Enemies stomped must be non-negative")
    deaths: Optional[int] = Field(default=None, ge=0, description="Number of deaths must be non-negative")
    duration_sec: Optional[float] = Field(default=None, ge=0.0, description="Duration in seconds must be non-negative")
    completed: Optional[bool] = Field(default=None, description="Whether the run reached the goal flag")
    difficulty_used: Optional[Literal["easy", "normal", "hard"]] = Field(
        default=None,
        description="Difficulty used during run",
    )


class RunOut(BaseModel):
    """Schema for serialized game run output."""

    id: int
    user_id: int
    level_id: int
    score: int
    coins: int
    enemies_stomped: int
    deaths: int
    duration_sec: float
    completed: bool
    is_synthetic: bool = False
    difficulty_used: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class LeaderboardEntry(BaseModel):
    """Schema for entries returned by the leaderboard view."""

    run_id: int
    user_id: int
    username: str
    level_id: int
    score: int
    coins: int
    enemies_stomped: int
    deaths: int
    duration_sec: float
    difficulty_used: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class TelemetryEventIn(BaseModel):
    """Schema for an individual telemetry event logged during gameplay."""

    event_type: Literal["death", "coin", "stomp", "checkpoint", "jump"]
    x: float = Field(..., description="Player X coordinate")
    y: float = Field(..., description="Player Y coordinate")
    t_ms: int = Field(..., ge=0, description="Timestamp in milliseconds since run start")
    meta: Optional[Dict[str, Any]] = Field(default_factory=dict, description="Arbitrary event metadata")


class TelemetryBatchIn(BaseModel):
    """Schema for batch ingestion of gameplay telemetry events."""

    run_id: int
    events: List[TelemetryEventIn] = Field(..., max_length=500, description="List of events up to 500")


class TelemetryBatchOut(BaseModel):
    """Schema for telemetry batch ingestion response."""

    status: str = "ok"
    inserted: int


class DeathHeatmapBucket(BaseModel):
    """Schema for a 5-tile death heatmap bucket along a level."""

    bucket_index: int
    tile_start: int
    tile_end: int
    section: str
    death_count: int


class DailyMetricPoint(BaseModel):
    """Schema for daily run and active-user counts over the trailing 14-day window."""

    date: str
    runs: int
    completed_runs: int
    active_users: int


class DailyActiveUsersPoint(BaseModel):
    """Schema for daily active users on a specific date."""

    date: str
    active_users: int


class LevelCompletionRateOut(BaseModel):
    """Schema for per-level completion statistics from v_level_completion_rate."""

    level_id: int
    level_name: str
    total_runs: int
    completed_runs: int
    completion_rate: float


class AnalyticsSummaryOut(BaseModel):
    """Schema for aggregated gameplay analytics summary."""

    total_runs: int
    completed_runs: int
    completion_rate: float
    avg_duration_sec: float
    avg_deaths: float
    active_users_14d: int
    daily_active_users: List[DailyActiveUsersPoint]
    runs_per_day: List[DailyMetricPoint]
    level_completion_rates: List[LevelCompletionRateOut]


class DifficultyRecommendationOut(BaseModel):
    """Schema for ML-predicted player skill label and difficulty recommendation."""

    difficulty: Literal["easy", "normal", "hard"]
    skill_label: str
    run_count: int
    is_fallback: bool
    reason: str
