"""Skill inference and adaptive difficulty prediction for authenticated players."""

from pathlib import Path
from typing import Any, Dict, Optional

import joblib
import pandas as pd
from sqlalchemy.orm import Session

from app.ml.features import FEATURE_COLUMNS, build_user_features
from app.ml.train import DEFAULT_MODEL_DIR
from app.models import PlayerProfile

MIN_RUNS_FOR_ML = 3

SKILL_TO_DIFFICULTY: Dict[str, str] = {
    "Beginner": "easy",
    "Intermediate": "normal",
    "Advanced": "hard",
}


def predict_user_difficulty(
    db: Session,
    user_id: int,
    model_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Predict recommended difficulty (easy/normal/hard) for a user.

    Falls back to 'normal' if the user has fewer than 3 runs or if model artifacts are missing.
    """
    target_dir = Path(model_dir) if model_dir else DEFAULT_MODEL_DIR
    user_feats = build_user_features(db, user_id)
    run_count = int(user_feats["run_count"]) if user_feats else 0

    if not user_feats or run_count < MIN_RUNS_FOR_ML:
        return {
            "difficulty": "normal",
            "skill_label": "Unranked",
            "run_count": run_count,
            "is_fallback": True,
            "reason": f"Requires at least {MIN_RUNS_FOR_ML} runs for personalized ML prediction (found {run_count}).",
        }

    kmeans_path = target_dir / "kmeans_model.joblib"
    scaler_path = target_dir / "scaler.joblib"
    map_path = target_dir / "cluster_map.joblib"

    if not (kmeans_path.exists() and scaler_path.exists() and map_path.exists()):
        return {
            "difficulty": "normal",
            "skill_label": "Unranked",
            "run_count": run_count,
            "is_fallback": True,
            "reason": "ML model artifacts not yet trained; defaulting to normal difficulty.",
        }

    kmeans = joblib.load(kmeans_path)
    scaler = joblib.load(scaler_path)
    cluster_map = joblib.load(map_path)

    feature_df = pd.DataFrame([{col: user_feats[col] for col in FEATURE_COLUMNS}], columns=FEATURE_COLUMNS)
    X_scaled = scaler.transform(feature_df)
    cluster_idx = int(kmeans.predict(X_scaled)[0])

    skill_label = str(cluster_map.get(cluster_idx, "Intermediate"))
    difficulty = SKILL_TO_DIFFICULTY.get(skill_label, "normal")

    # Keep player_profiles synchronized
    profile = db.query(PlayerProfile).filter(PlayerProfile.user_id == user_id).first()
    if profile and profile.skill_label != skill_label:
        profile.skill_label = skill_label
        db.commit()

    return {
        "difficulty": difficulty,
        "skill_label": skill_label,
        "run_count": run_count,
        "is_fallback": False,
        "reason": f"Matched cluster '{skill_label}' from {run_count} prior runs.",
    }
