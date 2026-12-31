from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.dependencies import get_current_user
from app.models import GenerationJob, User
from app.quality_control import QualityInput, evaluate_quality

router = APIRouter(prefix="/quality", tags=["quality"])


@router.post("/preflight")
def quality_preflight(
    payload: QualityInput,
    job_id: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    if job_id:
        job = db.scalar(select(GenerationJob).where(
            GenerationJob.id == job_id, GenerationJob.owner_id == user.id
        ))
        if job is None:
            raise HTTPException(status_code=404, detail="درخواست تولید پیدا نشد.")
        if job.modality != payload.modality:
            raise HTTPException(status_code=422, detail="نوع رسانه با درخواست تولید مطابقت ندارد.")
    result = evaluate_quality(payload)
    return {"job_id": job_id, "owner_scope": "private", **result}
