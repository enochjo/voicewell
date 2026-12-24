"""Accounts' Google sign-in port: the one way the Front desk learns whom a Phone signed in as with Google. Its adapter
and its fake sit beside it."""

from dataclasses import dataclass
from typing import Protocol

__all__ = ["GoogleAccount", "GoogleSignIn"]


@dataclass(frozen=True)
class GoogleAccount:
    """A Google account, as Google names it: its own id, which never changes, and the person's name and email."""

    id: str
    name: str
    email: str


class GoogleSignIn(Protocol):
    """Google's sign-in, for Voicewell's own sign-in client."""

    @property
    def client_id(self) -> str:
        """Voicewell's sign-in client, which the Phone page's Google sign-in button signs in for."""
        ...

    async def account(self, id_token: str) -> GoogleAccount | None:
        """The Google account `id_token` signs in, or None unless Google signed it for this client and it hasn't
        expired."""
        ...
