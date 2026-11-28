"""The Home shelf's port: the one way the Bench keeps files between machines (ADR 39). Its adapter and its fake sit
beside it. It lives in the Bench while nothing else uses the Home shelf (spec #58)."""

from typing import Protocol

from voicewell.bench.home_shelf.fake import FakeHomeShelf

__all__ = ["FakeHomeShelf", "HomeShelf"]


class HomeShelf(Protocol):
    """The Bench's folder on the Home shelf: named files, each name a path of folders and a file, split by `/`."""

    def put(self, name: str, content: bytes) -> None:
        """Keeps `content` under `name`, replacing whatever was kept there."""
        ...

    def get(self, name: str) -> bytes:
        """What is kept under `name`. Asking for a name nothing is kept under is a bug, and stops the program."""
        ...
