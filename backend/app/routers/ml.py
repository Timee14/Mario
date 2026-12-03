"""ML router exposing personalized difficulty recommendations."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.ml.predict import predict_user_difficulty
from app.models import User
from app.schemas import DifficultyRecommendationOut
from app.security import get_current_user

router = APIRouter()


@router.get("/difficulty", response_model=DifficultyRecommendationOut)
def get_recommended_difficulty(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DifficultyRecommendationOut:
    """Return adaptive difficulty (easy/normal/hard) for the authenticated user."""
    result = predict_user_difficulty(db, current_user.id)
    return DifficultyRecommendationOut(**result)
