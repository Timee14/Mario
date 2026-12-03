"""Train KMeans (k=3) player skill model and update player_profiles."""

from pathlib import Path
import sys
from typing import Any, Dict, Optional

import joblib
import numpy as np
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import StandardScaler
from sqlalchemy.orm import Session

# Allow running directly as `python backend/app/ml/train.py`
BACKEND_ROOT = Path(__file__).resolve().parent.parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.database import SessionLocal
from app.ml.features import FEATURE_COLUMNS, build_all_user_features
from app.models import PlayerProfile

DEFAULT_MODEL_DIR = Path(__file__).resolve().parent / "artifacts"
SKILL_LABELS = ["Beginner", "Intermediate", "Advanced"]


def _compute_cluster_skill_score(scaled_center: np.ndarray) -> float:
    """Compute combined skill score from scaled cluster center.

    Feature order: [avg_deaths, avg_duration, completion_rate, avg_stomps, avg_score].
    Higher completion_rate, avg_score, and avg_stomps raise skill; higher deaths and duration lower it.
    """
    z_deaths, z_duration, z_completion, z_stomps, z_score = scaled_center
    return float(z_completion + z_score + 0.5 * z_stomps - z_deaths - z_duration)


def train_skill_model(
    db: Session,
    model_dir: Optional[Path] = None,
    min_runs: int = 1,
) -> Dict[str, Any]:
    """Scale user features, fit KMeans(k=3), persist artifacts, and write labels to DB."""
    target_dir = Path(model_dir) if model_dir else DEFAULT_MODEL_DIR
    target_dir.mkdir(parents=True, exist_ok=True)

    df = build_all_user_features(db, min_runs=min_runs)
    if len(df) < 3:
        raise ValueError(f"At least 3 users with >= {min_runs} run(s) required to fit k=3 KMeans (found {len(df)}).")

    X = df[FEATURE_COLUMNS]
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X)

    kmeans = KMeans(n_clusters=3, random_state=42, n_init=10)
    raw_clusters = kmeans.fit_predict(X_scaled)

    # Order clusters by ascending combined skill score -> Beginner, Intermediate, Advanced
    scored_clusters = sorted(
        ((idx, _compute_cluster_skill_score(center)) for idx, center in enumerate(kmeans.cluster_centers_)),
        key=lambda item: item[1],
    )
    cluster_map: Dict[int, str] = {
        int(cluster_idx): SKILL_LABELS[rank]
        for rank, (cluster_idx, _) in enumerate(scored_clusters)
    }

    df = df.copy()
    df["cluster"] = raw_clusters
    df["skill_label"] = df["cluster"].map(cluster_map)

    sil_score = (
        float(silhouette_score(X_scaled, raw_clusters))
        if len(set(raw_clusters)) > 1 and len(df) > 3
        else 0.0
    )

    # Save artifacts via joblib
    joblib.dump(kmeans, target_dir / "kmeans_model.joblib")
    joblib.dump(scaler, target_dir / "scaler.joblib")
    joblib.dump(cluster_map, target_dir / "cluster_map.joblib")

    # Write skill labels back to player_profiles
    existing_profiles = {
        p.user_id: p
        for p in db.query(PlayerProfile).filter(PlayerProfile.user_id.in_(df["user_id"].tolist())).all()
    }
    for _, row in df.iterrows():
        uid = int(row["user_id"])
        profile = existing_profiles.get(uid)
        if profile:
            profile.skill_label = str(row["skill_label"])
            profile.avg_deaths = round(float(row["avg_deaths"]), 2)
            profile.avg_time = round(float(row["avg_duration"]), 2)
        else:
            db.add(
                PlayerProfile(
                    user_id=uid,
                    skill_label=str(row["skill_label"]),
                    avg_deaths=round(float(row["avg_deaths"]), 2),
                    avg_time=round(float(row["avg_duration"]), 2),
                )
            )
    db.commit()

    cluster_sizes = {
        label: int((df["skill_label"] == label).sum())
        for label in SKILL_LABELS
    }
    cluster_summary = {}
    for label in SKILL_LABELS:
        subset = df[df["skill_label"] == label]
        if not subset.empty:
            cluster_summary[label] = {
                "count": int(len(subset)),
                "avg_deaths": round(float(subset["avg_deaths"].mean()), 2),
                "avg_duration": round(float(subset["avg_duration"].mean()), 2),
                "completion_rate": round(float(subset["completion_rate"].mean()), 3),
                "avg_stomps": round(float(subset["avg_stomps"].mean()), 2),
                "avg_score": round(float(subset["avg_score"].mean()), 1),
            }

    return {
        "total_users": int(len(df)),
        "silhouette_score": round(sil_score, 4),
        "cluster_sizes": cluster_sizes,
        "cluster_summary": cluster_summary,
        "cluster_map": cluster_map,
        "model_dir": str(target_dir),
    }


def main() -> None:
    """CLI entrypoint for training the player skill clustering model."""
    db = SessionLocal()
    try:
        metrics = train_skill_model(db)
        print("=== Player Skill Model Evaluation (KMeans k=3) ===")
        print(f"Total users clustered: {metrics['total_users']}")
        print(f"Silhouette score:      {metrics['silhouette_score']}")
        print("Cluster sizes:")
        for label, count in metrics["cluster_sizes"].items():
            stats = metrics["cluster_summary"].get(label, {})
            print(
                f"  - {label:<12}: {count:>3} users | "
                f"completion={stats.get('completion_rate', 0):.2f}, "
                f"deaths={stats.get('avg_deaths', 0):.2f}, "
                f"duration={stats.get('avg_duration', 0):.1f}s, "
                f"score={stats.get('avg_score', 0):.0f}"
            )
        print(f"Artifacts saved to:    {metrics['model_dir']}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
