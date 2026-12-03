"""Synthetic gameplay dataset generator for Mario Analytics (200 users, runs, and events)."""

from datetime import datetime, timedelta, timezone
import random
import sys
from pathlib import Path
from typing import List, Tuple

# Ensure backend root is on sys.path
BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from app.database import SessionLocal
from app.models import Event, Level, PlayerProfile, Run, User
from app.security import get_password_hash

# Hazard hotspots aligned with frontend/src/game/levels/level1.json (tileSize = 32px)
# Weighted towards pits and enemy patrol zones
HAZARD_X_WEIGHTS: List[Tuple[Tuple[float, float], float]] = [
    ((520.0, 620.0), 0.14),   # Enemy 1 (~tile 18)
    ((896.0, 992.0), 0.24),   # Pit 1 (tiles 28-30)
    ((1160.0, 1270.0), 0.12), # Enemy 2 (~tile 38)
    ((1664.0, 1792.0), 0.25), # Pit 2 (tiles 52-55)
    ((1920.0, 2040.0), 0.08), # Enemy 3 (~tile 62)
    ((2496.0, 2592.0), 0.12), # Pit 3 (tiles 78-80)
    ((2640.0, 2740.0), 0.05), # Enemy 4 (~tile 84)
]

COIN_XS = [336, 464, 592, 720, 944, 1136, 1456, 1712, 1968, 2224, 2384, 2960]
ENEMY_XS = [576, 1216, 1984, 2688]


def _pick_death_x(rng: random.Random, skill_label: str) -> float:
    """Pick a realistic death x-coordinate conditioned on player skill."""
    ranges, weights = zip(*HAZARD_X_WEIGHTS)
    if skill_label == "novice":
        # Novices perish more often in earlier hazards
        adj_weights = [weights[0] * 1.4, weights[1] * 1.5, weights[2] * 1.1, weights[3], weights[4] * 0.6, weights[5] * 0.4, weights[6] * 0.3]
    elif skill_label == "expert":
        # Experts mostly make mistakes on later tight jumps
        adj_weights = [weights[0] * 0.3, weights[1] * 0.6, weights[2] * 0.6, weights[3] * 1.2, weights[4] * 1.2, weights[5] * 1.8, weights[6] * 1.6]
    else:
        adj_weights = list(weights)

    chosen_range = rng.choices(ranges, weights=adj_weights, k=1)[0]
    return round(rng.uniform(chosen_range[0], chosen_range[1]), 2)


def generate_synthetic_data(num_users: int = 200, seed: int = 42) -> None:
    """Generate synthetic users, runs, profiles, and telemetry events marked is_synthetic=True."""
    rng = random.Random(seed)
    db = SessionLocal()

    try:
        # Ensure at least World 1-1 exists
        level = db.query(Level).filter(Level.id == 1).first()
        if not level:
            level = Level(name="World 1-1", difficulty="normal", width_tiles=100)
            db.add(level)
            db.commit()
            db.refresh(level)

        # Clean previously generated synthetic users so re-runs are idempotent
        existing_synth_users = db.query(User).filter(User.username.like("synth_player_%")).all()
        if existing_synth_users:
            print(f"Removing {len(existing_synth_users)} prior synthetic users before regenerating...")
            for u in existing_synth_users:
                db.delete(u)
            db.commit()

        # Also delete any orphaned synthetic runs created directly
        db.query(Run).filter(Run.is_synthetic.is_(True)).delete(synchronize_session=False)
        db.commit()

        shared_password_hash = get_password_hash("SyntheticPass123!")
        now_utc = datetime.now(timezone.utc)

        skill_choices = ["novice", "intermediate", "expert"]
        skill_weights = [0.35, 0.45, 0.20]

        users: List[User] = []
        user_skills: List[str] = []

        for idx in range(1, num_users + 1):
            skill = rng.choices(skill_choices, weights=skill_weights, k=1)[0]
            user_skills.append(skill)
            user = User(
                username=f"synth_player_{idx:03d}",
                email=f"synth_player_{idx:03d}@synthetic.local",
                password_hash=shared_password_hash,
                created_at=now_utc - timedelta(days=rng.randint(14, 30)),
            )
            users.append(user)

        db.add_all(users)
        db.flush()

        runs: List[Run] = []
        profiles: List[PlayerProfile] = []
        run_metadata: List[Tuple[Run, str]] = []

        for user, skill in zip(users, user_skills):
            num_runs = rng.randint(2, 6)
            total_deaths_u = 0
            total_time_u = 0.0

            for _ in range(num_runs):
                # Spread timestamps over the trailing 14 calendar days [today - 13d .. today]
                day_offset = rng.choices(
                    range(14),
                    weights=[1.5 if d < 5 else 1.0 for d in range(14)],
                    k=1,
                )[0]
                target_day = (now_utc - timedelta(days=day_offset)).replace(
                    hour=0, minute=0, second=0, microsecond=0
                )
                max_seconds = int((now_utc - target_day).total_seconds()) if day_offset == 0 else 86399
                run_ts = target_day + timedelta(seconds=rng.randint(0, max(1, max_seconds)))

                if skill == "novice":
                    completed = rng.random() < 0.35
                    deaths = 3 if not completed else rng.choices([0, 1, 2], weights=[0.2, 0.45, 0.35])[0]
                    duration_sec = round(rng.uniform(42.0, 92.0), 2)
                    coins = rng.randint(2, 9)
                    stomped = rng.randint(0, 2)
                elif skill == "intermediate":
                    completed = rng.random() < 0.72
                    deaths = 3 if not completed else rng.choices([0, 1, 2], weights=[0.45, 0.40, 0.15])[0]
                    duration_sec = round(rng.uniform(32.0, 62.0), 2)
                    coins = rng.randint(5, 13)
                    stomped = rng.randint(1, 3)
                else:  # expert
                    completed = rng.random() < 0.92
                    deaths = 3 if not completed else rng.choices([0, 1], weights=[0.8, 0.2])[0]
                    duration_sec = round(rng.uniform(21.0, 39.0), 2)
                    coins = rng.randint(6, len(COIN_XS))
                    stomped = rng.randint(2, 4)

                score = coins * 50 + stomped * 100 + (1000 if completed else 0)
                run = Run(
                    user_id=user.id,
                    level_id=level.id,
                    score=score,
                    coins=coins,
                    enemies_stomped=stomped,
                    deaths=deaths,
                    duration_sec=duration_sec,
                    completed=completed,
                    is_synthetic=True,
                    difficulty_used="normal",
                    created_at=run_ts,
                )
                runs.append(run)
                run_metadata.append((run, skill))
                total_deaths_u += deaths
                total_time_u += duration_sec

            profiles.append(
                PlayerProfile(
                    user_id=user.id,
                    skill_label=skill,
                    avg_deaths=round(total_deaths_u / num_runs, 2),
                    avg_time=round(total_time_u / num_runs, 2),
                )
            )

        db.add_all(runs)
        db.add_all(profiles)
        db.flush()

        # Build realistic telemetry events per run
        events: List[Event] = []
        for run, skill in run_metadata:
            duration_ms = max(2000, int(run.duration_sec * 1000))

            # Sampled jump events
            num_jumps = rng.randint(5, 14)
            for j in range(num_jumps):
                t_ms = int((j + 1) * (duration_ms / (num_jumps + 1)))
                x_pos = round(rng.uniform(64.0, 2900.0 if run.completed else 2400.0), 2)
                events.append(
                    Event(
                        run_id=run.id,
                        event_type="jump",
                        x=x_pos,
                        y=round(rng.uniform(220.0, 355.0), 2),
                        t_ms=t_ms,
                        meta={"synthetic": True},
                    )
                )

            # Coin events
            picked_coins = rng.sample(COIN_XS, k=min(run.coins, len(COIN_XS)))
            for idx_c, cx in enumerate(sorted(picked_coins), start=1):
                events.append(
                    Event(
                        run_id=run.id,
                        event_type="coin",
                        x=float(cx),
                        y=round(rng.uniform(208.0, 320.0), 2),
                        t_ms=min(duration_ms - 500, int((cx / 3100.0) * duration_ms)),
                        meta={"coin_count": idx_c, "synthetic": True},
                    )
                )

            # Stomp events
            stomped_enemies = rng.sample(ENEMY_XS, k=min(run.enemies_stomped, len(ENEMY_XS)))
            for idx_s, ex in enumerate(sorted(stomped_enemies), start=1):
                events.append(
                    Event(
                        run_id=run.id,
                        event_type="stomp",
                        x=float(ex),
                        y=352.0,
                        t_ms=min(duration_ms - 400, int((ex / 3100.0) * duration_ms)),
                        meta={"enemies_stomped": idx_s, "synthetic": True},
                    )
                )

            # Death events
            for d_idx in range(run.deaths):
                dx = _pick_death_x(rng, skill)
                is_pit = any(low <= dx <= high for (low, high), _ in [HAZARD_X_WEIGHTS[1], HAZARD_X_WEIGHTS[3], HAZARD_X_WEIGHTS[5]])
                events.append(
                    Event(
                        run_id=run.id,
                        event_type="death",
                        x=dx,
                        y=460.0 if is_pit else 352.0,
                        t_ms=min(duration_ms - 100, rng.randint(1200, max(1500, duration_ms - 200))),
                        meta={
                            "cause": "pit" if is_pit else "enemy",
                            "lives_remaining": max(0, 2 - d_idx),
                            "synthetic": True,
                        },
                    )
                )

            # Checkpoint / goal flag event
            if run.completed:
                events.append(
                    Event(
                        run_id=run.id,
                        event_type="checkpoint",
                        x=1600.0,
                        y=350.0,
                        t_ms=int(duration_ms * 0.5),
                        meta={"type": "midpoint", "synthetic": True},
                    )
                )
                events.append(
                    Event(
                        run_id=run.id,
                        event_type="checkpoint",
                        x=3072.0,
                        y=384.0,
                        t_ms=duration_ms,
                        meta={"type": "goal_flag", "synthetic": True},
                    )
                )

        db.bulk_save_objects(events)
        db.commit()

        print(
            f"Synthetic generation complete: {len(users)} users, "
            f"{len(runs)} runs (is_synthetic=True), {len(events)} telemetry events."
        )
    except Exception as exc:
        db.rollback()
        print(f"Error generating synthetic data: {exc}", file=sys.stderr)
        raise
    finally:
        db.close()


if __name__ == "__main__":
    generate_synthetic_data()
