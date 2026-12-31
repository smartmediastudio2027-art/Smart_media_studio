from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session
import jwt

from app.config import settings
from app.db import get_db
from app.models import User

bearer = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="اعتبار ورود معتبر نیست.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if credentials is None or len(settings.jwt_secret_key) < 32:
        raise unauthorized
    try:
        payload = jwt.decode(
            credentials.credentials,
            settings.jwt_secret_key,
            algorithms=["HS256"],
            options={"require": ["sub", "iat", "exp"]},
        )
        subject = payload.get("sub")
        if not isinstance(subject, str) or not subject.strip():
            raise unauthorized
    except jwt.PyJWTError:
        raise unauthorized
    user = db.get(User, subject)
    if user is None or not user.is_active:
        raise unauthorized
    return user
