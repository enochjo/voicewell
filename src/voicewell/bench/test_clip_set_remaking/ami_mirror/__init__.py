"""AMI's mirror's port: where the Bench fetches the Source meetings' headset audio it lacks (ADR 140). Its adapter sits
beside it; nothing tested fetches, so it has no fake."""

from pathlib import Path
from typing import Protocol

__all__ = ["AmiMirror"]


class AmiMirror(Protocol):
    """AMI's audio of its meetings, served to anyone without an account."""

    def fetch(self, meeting: str, file_name: str, to: Path) -> None:
        """Puts `meeting`'s audio file `file_name`, such as "IS1001b.Headset-0.wav", at `to`, which holds either the
        whole file or nothing, even when fetching fails partway."""
        ...
