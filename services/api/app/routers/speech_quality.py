from fastapi import APIRouter, Depends
from app.dependencies import get_current_user
from app.models import User
from app.speech_quality import PersianSpeechInput, evaluate_persian_speech

router = APIRouter(prefix="/quality/speech", tags=["speech-quality"])


@router.post("/preflight")
def speech_preflight(
    payload: PersianSpeechInput,
    user: User = Depends(get_current_user),
) -> dict:
    return {
        "owner_scope": "private",
        "user_id": str(user.id),
        **evaluate_persian_speech(payload),
    }
