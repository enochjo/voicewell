from starlette.types import ASGIApp

from voicewell.hosting.phone_page import PageReaches, guarded

_GOOGLE = "https://accounts.google.com/gsi/"


def guarded_beside_google(app: ASGIApp, any_session_address: str, *, checkout_pages: str) -> ASGIApp:
    any_session = any_session_address.replace("http", "ws", 1)
    reaches = PageReaches(
        connections=f"{_GOOGLE} {any_session}",
        scripts=f"{_GOOGLE}client",
        styles=f"{_GOOGLE}style",
        frames=_GOOGLE,
        forms=f"'self' {checkout_pages}",
    )
    return guarded(app, lambda: reaches, more_headers={"Strict-Transport-Security": "max-age=31536000"})
