from dataclasses import dataclass
from typing import Protocol

__all__ = ["CantKeepKeys", "KeyStore"]


@dataclass(frozen=True)
class CantKeepKeys:
    why: str


class KeyStore(Protocol):
    @property
    def called(self) -> str: ...

    def key_for(self, whom: str) -> str | CantKeepKeys | None: ...

    def keep(self, key: str, *, whom: str) -> CantKeepKeys | None: ...
