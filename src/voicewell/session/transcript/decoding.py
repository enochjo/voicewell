"""Decoding: the words one Grid run heard, spelt from the speech model's guesses alone, alike in every language."""

import functools
import hashlib
import importlib.metadata
import json
import logging
import math
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any, NamedTuple, Protocol

import numpy as np
import numpy.typing as npt

from voicewell.session.config import WordsAndLines
from voicewell.session.hearing import Guesses

# Before it loads, as it then warns that KenLM, which only a word list needs, isn't installed.
logging.getLogger("pyctcdecode").setLevel(logging.ERROR)

from pyctcdecode.alphabet import Alphabet  # noqa: E402 - only once its log is quieted
from pyctcdecode.decoder import BeamSearchDecoderCTC  # noqa: E402 - only once its log is quieted


class RememberedDecoding(Protocol):
    """Where decoded words are kept between plays, each by a key naming everything they were decoded from: the words
    it gives back for a key are always the words decoding would give."""

    def recall(self, key: str) -> bytes | None: ...

    def keep(self, key: str, words: bytes) -> None: ...


# Where this process remembers decoded words, while the Benchmark plays; a live session remembers none.
_remembered: RememberedDecoding | None = None


@contextmanager
def remembering_decoding(remembered: RememberedDecoding) -> Iterator[None]:
    """Every window this process decodes until the block ends is taken from `remembered` when decoded before, and kept
    there when not: a Benchmark play's, never a live session's."""
    # shortcut: a process-wide setting, as passing it in would thread it through every layer down to Decoder.
    global _remembered
    before, _remembered = _remembered, remembered
    try:
        yield
    finally:
        _remembered = before


@functools.cache
def _decoding() -> str:
    """What decoding is, besides its inputs and the Config's entries: this file and the libraries it runs."""
    versions = [importlib.metadata.version(each) for each in ("pyctcdecode", "numpy")]
    return hashlib.sha256(json.dumps([Path(__file__).read_text(), *versions]).encode()).hexdigest()


class DecodedWord(NamedTuple):
    """One word heard, said from `start` to `end` on the session's clock, and how sure the speech model was of it,
    `sureness`, a chance a stretch."""

    text: str
    start: float
    end: float
    sureness: float


class Decoder:
    """Turns what a Grid run heard into words, decoding by the Config's `entries`."""

    def __init__(self, entries: WordsAndLines) -> None:
        self._kept_guesses = entries.kept_guesses
        self._beam = entries.beam

    def words(self, window: Sequence[Guesses], preferred: Callable[[str], bool]) -> list[DecodedWord]:
        """The words heard over `window`, from each stretch's guesses `preferred` holds for and its top guess: its
        likeliest text's."""
        guesses = [_read(stretch, preferred) for stretch in window]
        remembered = _remembered
        if remembered is None:
            return self._decoded(window, guesses)
        # The guesses read and the Config's decoding entries are all a decoding depends on besides its code.
        read = [
            [float(stretch.start), float(stretch.end), [[spelling, float(score)] for spelling, score in read]]
            for stretch, read in zip(window, guesses, strict=True)
        ]
        key = hashlib.sha256(json.dumps([_decoding(), [self._kept_guesses, self._beam], read]).encode()).hexdigest()
        if (kept := remembered.recall(key)) is not None:
            return [DecodedWord(*word) for word in json.loads(kept)]
        words = self._decoded(window, guesses)
        remembered.keep(key, json.dumps(words).encode())
        return words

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
        # Any precision of float, as pyctcdecode takes.
        scores: npt.NDArray[Any] = np.full((len(rows), len(labels)), -math.inf, dtype=np.float32)
        for number, row in enumerate(rows):
            for label, score in row.items():
                scores[number, label] = score
        decoder = BeamSearchDecoderCTC(Alphabet(labels, False))
        try:
            texts = decoder.decode_beams(scores, beam_width=self._beam)
        finally:
            # pyctcdecode keeps an entry for each decoder in a table they all share, until it is cleaned up.
            decoder.cleanup()
        words = []
        _, _, spelt_in, _, _ = texts[0]
        for word, (first, after) in spelt_in:
            after = max(after, first + 1)
            # A text may spell a word of nothing but a break.
            if not word.strip():
                continue
            sureness = _word_sureness(word, guesses[first:after])
            words.append(DecodedWord(word, window[first].start, window[after - 1].end, sureness))
        return words


def _read(stretch: Guesses, preferred: Callable[[str], bool]) -> list[tuple[str, float]]:
    """The guesses at `stretch` the decoder reads, likeliest first: those `preferred` holds for, and its top guess
    though it doesn't, so speech in an unexpected script is kept rather than heard as nothing."""
    return [guess for rank, guess in enumerate(stretch.likeliest) if not rank or preferred(guess.spelling)]


def _word_sureness(word: str, stretches: Sequence[Sequence[tuple[str, float]]]) -> float:
    """How sure the speech model was of `word` over `stretches`, the chance a stretch its guesses read there had, on
    average in log score. The word scorer learned from it, so a change to how it is worked out moves the Benchmark."""
    its = []
    for guesses in stretches:
        # shortcut: `word`'s own guess at a stretch is taken as its likeliest one spelling a part of it or a word
        # break, as the decoder's path isn't given back.
        its.append(
            max((score for spelling, score in guesses if spelling in word or spelling == " "), default=-math.inf)
        )
    return math.exp(sum(its) / len(its))
