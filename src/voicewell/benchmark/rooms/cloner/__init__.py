from collections.abc import Sequence
from typing import Protocol

import numpy as np
import numpy.typing as npt

from voicewell.shared.languages import LanguageCode

__all__ = ["Cloner"]


class Cloner(Protocol):
    def voiceprint(self, recording: str) -> Sequence[float]: ...

    def says(self, text: str, *, language: LanguageCode, like: str) -> npt.NDArray[np.float32]: ...
