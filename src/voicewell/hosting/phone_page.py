from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

__all__ = ["MOST_BYTES_ASKED", "PHONE_PAGE", "PageReaches", "guarded"]

MOST_BYTES_ASKED = 1_000_000
PHONE_PAGE = Path(__file__).resolve().parents[3] / "phone_page/dist"


@dataclass(frozen=True)
class PageReaches:
    connections: str
    scripts: str
    styles: str
    frames: str
    forms: str


def guarded(app: ASGIApp, reaches: Callable[[], PageReaches], *, more_headers: Mapping[str, str]) -> ASGIApp:

    async def answered(scope: Scope, receive: Receive, send: Send) -> None:

        async def sent(message: Message) -> None:
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message).update({**_headers(reaches()), **more_headers})
            await send(message)

        await app(scope, receive, sent)

    return answered


def _headers(reaches: PageReaches) -> Mapping[str, str]:
    policy = {
        "default-src": "'none'",
        "script-src": f"'self' {reaches.scripts}",
        "style-src": f"'self' 'unsafe-inline' {reaches.styles}",
        "connect-src": f"'self' {reaches.connections}",
        "frame-src": reaches.frames,
        "img-src": "'self' data:",
        "base-uri": "'none'",
        "form-action": reaches.forms,
        "frame-ancestors": "'none'",
    }
    return {
        "Content-Security-Policy": "; ".join(f"{what} {where}".rstrip() for what, where in policy.items()),
        "X-Frame-Options": "DENY",
    }
