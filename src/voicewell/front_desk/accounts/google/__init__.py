from dataclasses import dataclass
from typing import Protocol

from voicewell.shared.tasks import WentWrong

__all__ = ["GoogleAccount", "GoogleSignIn", "NotFromGoogle"]


@dataclass(frozen=True)
class GoogleAccount:
    id: str
    name: str
    email: str


@dataclass(frozen=True)
class NotFromGoogle(WentWrong):
    pass


class GoogleSignIn(Protocol):
    @property
    def client_id(self) -> str: ...

    async def account(self, id_token: str) -> GoogleAccount | NotFromGoogle: ...
