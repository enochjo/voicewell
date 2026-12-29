from collections.abc import Sequence
from typing import Protocol

import numpy as np
import numpy.typing as npt

__all__ = ["RATE", "Cloner"]

RATE = 24_000


class Cloner(Protocol):
    def voiceprint(self, recording: str) -> Sequence[float]: ...

    def says(self, text: str, *, language: str, like: str) -> npt.NDArray[np.float32]: ...
