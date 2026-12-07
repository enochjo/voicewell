"""AMI's mirror's port. Nothing tested fetches, so it has no fake."""

from pathlib import Path
from typing import Protocol

__all__ = ["AmiMirror"]


class AmiMirror(Protocol):
    def fetch(self, meeting: str, file_name: str, to: Path) -> None:
        """Puts `meeting`'s audio file `file_name`, such as "IS1001b.Headset-0.wav", at `to`, which holds either the
        whole file or nothing, even when fetching fails partway."""
        ...
