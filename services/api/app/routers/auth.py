from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.dependencies import get_current_user
from app.models import User
from app.account_lifecycle import cancel_active_generation_jobs
from app.schemas import TokenResponse, UserCreate, UserLogin, UserPublic
from app.security import create_access_token, hash_password, verify_password
from app.rate_limit import enforce_rate_limit

router = APIRouter(prefix="/auth", tags=["authentication"])


@router.post("/register", response_model=UserPublic, status_code=status.HTTP_201_CREATED)
def register(payload: UserCreate, request: Request, db: Session = Depends(get_db)) -> User:
    email = str(payload.email).strip().lower()
    enforce_rate_limit(request, "register-global", "registration", 60, 3600)
    enforce_rate_limit(request, "register-email", email, 3, 3600)
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status_code=409, detail="این ایمیل قبلاً ثبت شده است.")
    user = User(email=email, password_hash=hash_password(payload.password))
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@router.post("/login", response_model=TokenResponse)
def login(payload: UserLogin, request: Request, db: Session = Depends(get_db)) -> TokenResponse:
    email = str(payload.email).strip().lower()
    enforce_rate_limit(request, "login", email, 10, 900)
    user = db.scalar(select(User).where(User.email == email))
    if user is None or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="ایمیل یا گذرواژه صحیح نیست.")
    token, expires = create_access_token(user.id)
    return TokenResponse(access_token=token, expires_in=expires)


@router.get("/me", response_model=UserPublic)
def me(user: User = Depends(get_current_user)) -> User:
    return user


@router.delete("/account", status_code=status.HTTP_202_ACCEPTED)
def request_account_deletion(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Disable the account and fence active generation jobs pending data cleanup."""
    account = db.scalar(select(User).where(User.id == user.id).with_for_update())
    if account is None or not account.is_active:
        raise HTTPException(status_code=404, detail="حساب کاربری پیدا نشد.")

    requested_at = datetime.now(timezone.utc)
    cancel_active_generation_jobs(
        db,
        account.id,
        reason="Account deletion requested; generation cancelled.",
        now=requested_at,
    )
    account.is_active = False
    account.deletion_requested_at = requested_at
    db.commit()
    return {"status": "deletion_pending", "message": "درخواست حذف ثبت شد؛ دسترسی حساب غیرفعال شد و پاک‌سازی داده‌ها در انتظار تکمیل است."}
