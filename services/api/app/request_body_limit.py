"""Streaming request-body cap for media uploads, including chunked requests.

Starlette's multipart parser may spool request bodies before endpoint code runs.
This middleware counts actual ASGI body bytes before the parser can consume an
unbounded chunked upload. It is intentionally limited to the media upload route.
"""
import json
from typing import Any


class UploadBodyTooLarge(Exception):
    """Raised when the streamed upload body exceeds its configured ceiling."""


class UploadBodyLimitMiddleware:
    def __init__(self, app: Any, *, max_bytes: int, upload_path: str) -> None:
        if max_bytes <= 0:
            raise ValueError("max_bytes must be positive")
        self.app = app
        self.max_bytes = max_bytes
        self.upload_path = upload_path.rstrip("/") or "/"

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        if (
            scope.get("type") != "http"
            or scope.get("method") != "POST"
            or scope.get("path", "").rstrip("/") != self.upload_path
        ):
            await self.app(scope, receive, send)
            return

        received_bytes = 0

        async def limited_receive() -> dict:
            nonlocal received_bytes
            message = await receive()
            if message.get("type") == "http.request":
                received_bytes += len(message.get("body", b""))
                if received_bytes > self.max_bytes:
                    raise UploadBodyTooLarge
            return message

        response_started = False

        async def tracked_send(message: dict) -> None:
            nonlocal response_started
            if message.get("type") == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, limited_receive, tracked_send)
        except UploadBodyTooLarge:
            if response_started:
                # A streaming response cannot safely be replaced after headers
                # have been sent. The upload route parses the full multipart
                # body before responding, so this indicates a programming bug.
                raise
            body = json.dumps(
                {"detail": "حجم درخواست از سقف مجاز بیشتر است."},
                ensure_ascii=False,
            ).encode("utf-8")
            await send({
                "type": "http.response.start",
                "status": 413,
                "headers": [
                    (b"content-type", b"application/json; charset=utf-8"),
                    (b"content-length", str(len(body)).encode("ascii")),
                ],
            })
            await send({"type": "http.response.body", "body": body})
