from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

GOOGLE = "https://accounts.google.com/gsi/"


def guarded(app: ASGIApp, any_session_address: str) -> ASGIApp:
    any_session = any_session_address.replace("http", "ws", 1)
    policy = {
        "default-src": "'none'",
        "script-src": f"'self' {GOOGLE}client",
        "style-src": f"'self' 'unsafe-inline' {GOOGLE}style",
        "connect-src": f"'self' {GOOGLE} {any_session}",
        "frame-src": GOOGLE,
        "img-src": "'self' data:",
        "base-uri": "'none'",
        "form-action": "'none'",
        "frame-ancestors": "'none'",
    }
    headers = {
        "Content-Security-Policy": "; ".join(f"{what} {where}" for what, where in policy.items()),
        "Strict-Transport-Security": "max-age=31536000",
        "X-Frame-Options": "DENY",
    }

    async def answered(scope: Scope, receive: Receive, send: Send) -> None:

        async def sent(message: Message) -> None:
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message).update(headers)
            await send(message)

        await app(scope, receive, sent)

    return answered
