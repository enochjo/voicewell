"""The Home shelf port's one fake, for tests (ADR 39)."""


class FakeHomeShelf:
    """A Home shelf kept in memory. `files` holds every file kept, by its name."""

    def __init__(self) -> None:
        self.files: dict[str, bytes] = {}

    def put(self, name: str, content: bytes) -> None:
        self.files[name] = content

    def get(self, name: str) -> bytes:
        return self.files[name]
