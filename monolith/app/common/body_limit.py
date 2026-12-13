from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.common.errors import error_body


class BodySizeLimit:
    """Refuse request bodies over max_bytes before they are parsed or spooled to disk.

    Without it, a multipart upload is received in full (and before the login check runs)
    and only then compared with MAX_UPLOAD_MB.
    """

    def __init__(self, app: ASGIApp, max_bytes: int) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        declared = dict(scope["headers"]).get(b"content-length")
        if declared is not None and (not declared.isdigit() or int(declared) > self.max_bytes):
            response = JSONResponse(
                error_body("payload_too_large", "The request is too large."), status_code=413
            )
            await response(scope, receive, send)
            return

        received = 0

        async def limited_receive() -> Message:
            nonlocal received
            message = await receive()
            received += len(message.get("body", b""))
            if received > self.max_bytes:  # sent without Content-Length (chunked)
                raise HTTPException(413, "The request is too large.")
            return message

        await self.app(scope, limited_receive, send)
