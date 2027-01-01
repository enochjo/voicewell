from collections.abc import Sequence
from typing import Protocol

import numpy as np
import numpy.typing as npt

from voicewell.shared.languages import SpokenLanguage

__all__ = ["Cloner"]


class Cloner(Protocol):
    def voiceprint(self, recording: str) -> Sequence[float]: ...

    def says(self, text: str, *, language: SpokenLanguage, like: str) -> npt.NDArray[np.float32]: ...
