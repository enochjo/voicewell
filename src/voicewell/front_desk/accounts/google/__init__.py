from dataclasses import dataclass
from typing import Protocol

__all__ = ["GoogleAccount", "GoogleSignIn"]


@dataclass(frozen=True)
class GoogleAccount:
    id: str
    name: str
    email: str


class GoogleSignIn(Protocol):
    @property
    def client_id(self) -> str: ...

    async def account(self, id_token: str) -> GoogleAccount | None: ...
