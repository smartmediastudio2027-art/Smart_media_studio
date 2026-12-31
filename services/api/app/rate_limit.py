import hashlib

from fastapi import HTTPException, Request, status
from redis import Redis
from redis.exceptions import RedisError

from app.config import settings

_client = Redis.from_url(settings.redis_url, decode_responses=True, socket_connect_timeout=2, socket_timeout=2)


def enforce_rate_limit(request: Request, scope: str, identity: str, limit: int, window_seconds: int) -> None:
    client_ip = request.client.host if request.client else "unknown"
    digest = hashlib.sha256(f"{client_ip}:{identity.strip().lower()}".encode()).hexdigest()
    key = f"sms:rate:{scope}:{digest}"
    try:
        count = _client.incr(key)
        if count == 1:
            _client.expire(key, window_seconds)
        if count > limit:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="تعداد درخواست‌ها بیش از حد مجاز است. کمی بعد دوباره تلاش کنید.",
                headers={"Retry-After": str(window_seconds)},
            )
    except RedisError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="سرویس کنترل امنیتی موقتاً در دسترس نیست.",
            headers={"Retry-After": "30"},
        ) from exc
