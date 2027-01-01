import zlib
from collections.abc import Mapping, Sequence

import numpy as np
import numpy.typing as npt

from voicewell.benchmark import RATE
from voicewell.shared.languages import SpokenLanguage

_EACH_WORD_SECONDS = 0.5
_BREATH_SECONDS = 0.4
_LIPS_PART_SECONDS = 0.04


class FakeCloner:
    def __init__(self, same_person_as: Mapping[str, str] | None = None) -> None:
        self._same_person_as = same_person_as or {}

    def voiceprint(self, recording: str) -> Sequence[float]:
        return [float(number) for number in _hiss(self._same_person_as.get(recording, recording), 100)]

    def says(self, text: str, *, language: SpokenLanguage, like: str) -> npt.NDArray[np.float32]:
        breath = 0.01 * _hiss(f"{like} breathes", round(_BREATH_SECONDS * RATE))
        words = 0.5 * _hiss(f"{like} says {text} in {language}", round(len(text.split()) * _EACH_WORD_SECONDS * RATE))
        lips_part = 0.5 * _hiss(f"{like} parts their lips", round(_LIPS_PART_SECONDS * RATE))
        return np.concatenate([lips_part, breath, words, breath])


def _hiss(of: str, numbers: int) -> npt.NDArray[np.float32]:
    return np.random.default_rng(zlib.crc32(of.encode())).standard_normal(numbers).astype(np.float32)
