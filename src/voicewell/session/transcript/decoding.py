import functools
import hashlib
import importlib.metadata
import json
import logging
import math
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import NamedTuple, Protocol

import numpy as np

from voicewell.session.config import WordsAndLines
from voicewell.session.hearing import Guesses

logging.getLogger("pyctcdecode").setLevel(logging.ERROR)

from pyctcdecode.alphabet import Alphabet
from pyctcdecode.decoder import BeamSearchDecoderCTC


@functools.cache
def _decoding() -> str:
    versions = [importlib.metadata.version(each) for each in ("pyctcdecode", "numpy")]
    return hashlib.sha256(json.dumps([Path(__file__).read_text(), *versions]).encode()).hexdigest()


class DecodedWord(NamedTuple):
    text: str
    start: float
    end: float
    sureness: float


class RememberedDecoding(Protocol):
    def words(self, key: Callable[[], str], decode: Callable[[], list[DecodedWord]]) -> list[DecodedWord]: ...


class NothingRemembered:
    def words(self, key: Callable[[], str], decode: Callable[[], list[DecodedWord]]) -> list[DecodedWord]:
        return decode()


class Decoder:
    def __init__(self, entries: WordsAndLines, remembered: RememberedDecoding) -> None:
        self._remembered = remembered
        self._kept_guesses = entries.kept_guesses
        self._beam = entries.beam

    def words(self, window: Sequence[Guesses], preferred: Callable[[str], bool]) -> list[DecodedWord]:
        guesses = [_read(stretch, preferred) for stretch in window]
        return self._remembered.words(lambda: self._key(window, guesses), lambda: self._decoded(window, guesses))

    def _key(self, window: Sequence[Guesses], guesses: Sequence[Sequence[tuple[str, float]]]) -> str:
        read = [
            [float(stretch.start), float(stretch.end), [[spelling, float(score)] for spelling, score in read]]
            for stretch, read in zip(window, guesses, strict=True)
        ]
        return hashlib.sha256(json.dumps([_decoding(), [self._kept_guesses, self._beam], read]).encode()).hexdigest()

    def _decoded(self, window: Sequence[Guesses], guesses: Sequence[Sequence[tuple[str, float]]]) -> list[DecodedWord]:
        labels = ["", " "]
        rows: list[dict[int, float]] = []
        for read in guesses:
            row: dict[int, float] = {}
            for spelling, score in read[: self._kept_guesses]:
                if spelling not in labels:
                    labels.append(spelling)
                row[labels.index(spelling)] = score
            rows.append(row or {0: 0.0})
        if not rows:
            return []
        scores = np.full((len(rows), len(labels)), -math.inf, dtype="float32")
        for number, row in enumerate(rows):
            for label, score in row.items():
                scores[number, label] = score
        decoder = BeamSearchDecoderCTC(Alphabet(labels, is_bpe=False))
        try:
            texts = decoder.decode_beams(scores, beam_width=self._beam)
        finally:
            decoder.cleanup()
        words = []
        _, _, spelt_in, _, _ = texts[0]
        for word, (first, after) in spelt_in:
            after = max(after, first + 1)
            if not word.strip():
                continue
            sureness = _word_sureness(word, guesses[first:after])
            words.append(DecodedWord(word, window[first].start, window[after - 1].end, sureness))
        return words


def _read(stretch: Guesses, preferred: Callable[[str], bool]) -> list[tuple[str, float]]:
    return [guess for rank, guess in enumerate(stretch.likeliest) if not rank or preferred(guess.spelling)]


def _word_sureness(word: str, stretches: Sequence[Sequence[tuple[str, float]]]) -> float:
    its = []
    for guesses in stretches:
        its.append(
            max((score for spelling, score in guesses if spelling in word or spelling == " "), default=-math.inf)
        )
    return math.exp(sum(its) / len(its))
