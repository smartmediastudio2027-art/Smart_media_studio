import asyncio

from app.request_body_limit import UploadBodyLimitMiddleware


def _run_middleware(messages, *, max_bytes=5, path="/api/v1/media", method="POST"):
    sent = []

    async def app(scope, receive, send):
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                break
            if not message.get("more_body", False):
                break
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})

    queue = list(messages)

    async def receive():
        if queue:
            return queue.pop(0)
        return {"type": "http.disconnect"}

    async def send(message):
        sent.append(message)

    middleware = UploadBodyLimitMiddleware(app, max_bytes=max_bytes, upload_path="/api/v1/media")
    scope = {"type": "http", "method": method, "path": path}
    asyncio.run(middleware(scope, receive, send))
    return sent


def test_streamed_upload_body_at_limit_is_allowed():
    sent = _run_middleware([
        {"type": "http.request", "body": b"abc", "more_body": True},
        {"type": "http.request", "body": b"de", "more_body": False},
    ])
    assert sent[0]["status"] == 200


def test_streamed_upload_body_over_limit_is_rejected_without_content_length():
    sent = _run_middleware([
        {"type": "http.request", "body": b"abc", "more_body": True},
        {"type": "http.request", "body": b"def", "more_body": False},
    ])
    assert sent[0]["status"] == 413
    assert "حجم درخواست".encode("utf-8") in sent[1]["body"]


def test_streamed_upload_limit_does_not_change_other_routes():
    sent = _run_middleware([
        {"type": "http.request", "body": b"abcdef", "more_body": False},
    ], path="/api/v1/projects")
    assert sent[0]["status"] == 200


def test_streamed_upload_limit_does_not_change_other_methods():
    sent = _run_middleware([
        {"type": "http.request", "body": b"abcdef", "more_body": False},
    ], method="PUT")
    assert sent[0]["status"] == 200
