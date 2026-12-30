from collections.abc import Sequence
from typing import Protocol

__all__ = ["Network"]


class Network(Protocol):
    def addresses(self) -> Sequence[str]: ...
