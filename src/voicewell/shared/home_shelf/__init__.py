from datetime import timedelta
from typing import Protocol

__all__ = ["HomeShelf", "HomeShelfFailed"]


class HomeShelfFailed(Exception):
    pass


class HomeShelf(Protocol):
    def put(self, name: str, content: bytes) -> None: ...

    def names(self, folder: str) -> list[str]: ...

    def get(self, name: str) -> bytes: ...

    def link_to_read(self, name: str, lasts: timedelta) -> str: ...

    def link_to_write(self, name: str, lasts: timedelta) -> str: ...
