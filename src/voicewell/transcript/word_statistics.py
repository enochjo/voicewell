"""Word statistics: the words one Grid run heard, where a guess that spells a likelier word wins over one only a little
surer, with runner-up words beside them."""

import copy
import functools
import gzip
import hashlib
import importlib.metadata
import json
import math
import os
import tempfile
from urllib.request import urlopen  # noqa: TID251 - an install step, not the app: fetches one pinned file once, checked by its hash
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any, NamedTuple, Protocol

import kenlm
import numpy as np
import numpy.typing as npt
from pyctcdecode.alphabet import Alphabet
from pyctcdecode.decoder import BeamSearchDecoderCTC
from pyctcdecode.language_model import LanguageModel, load_unigram_set_from_arpa

from voicewell.hearing import Guesses

# The one word list, English's, by the name the languages table gives it, pinned: LibriSpeech's 3-gram list pruned at 1e-7 (#518), public domain, so paid use is allowed
# (docs/research/word-statistics-decoder-facts.md). Changing it is a change to the code, not a setting.
WORD_LIST_NAME = "librispeech-3-gram"
WORD_LIST_URL = "https://www.openslr.org/resources/11/3-gram.pruned.1e-7.arpa.gz"
WORD_LIST_SHA256 = "71dd880667cb6ea3942bb1982988c91fb1208839a21911eeec7e31c857c4bdfb"
# How long fetching the word list may wait for the next part of it, in seconds. An unmeasured starting value.
WORD_LIST_WAIT_SECONDS = 120
# Today's dials, tuned on the Tuning clip set for the right words from the right person (#428). A word bonus of 0
# (#97) turned misheard words into missed ones.
WEIGHT = 0.5
WORD_BONUS = 1.5
KEPT_GUESSES = 3
BEAM = 50
# How many of the decoder's next likeliest texts, after its top one, give runner-up words: as the word scorer's training
# examples were made (research/training_examples/make.py, #699).
RUNNER_UP_TEXTS = 4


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
    # shortcut: a process-wide setting, as passing it in would thread it through every layer down to WordStatistics.
    global _remembered
    before, _remembered = _remembered, remembered
    try:
        yield
    finally:
        _remembered = before


@functools.cache
def _decoding() -> str:
    """What decoding is, besides its inputs and dials: this file, which pins the word list, and the decoder it runs."""
    versions = [importlib.metadata.version(each) for each in ("pyctcdecode", "kenlm", "numpy")]
    return hashlib.sha256(json.dumps([Path(__file__).read_text(), *versions]).encode()).hexdigest()


class DecodedWord(NamedTuple):
    """One word heard, said from `start` to `end` on the session's clock; whether it is in the `top` text or only a
    runner-up's; and how sure the speech model was of it, `sureness`, a chance a stretch."""

    text: str
    start: float
    end: float
    top: bool
    sureness: float


class WordStatistics:
    """Turns what a Grid run heard into words: the word list, where one is leant on, weighs `weight` against the speech
    model, each word earning `word_bonus`; the `kept_guesses` likeliest guesses at each stretch are kept, and `beam`
    candidate texts. The word list is read once a program, taking a second or two, after fetching it unless this machine
    already has it."""

    def __init__(self, weight: float, word_bonus: float, kept_guesses: int, beam: int) -> None:
        self._word_list = _word_list(weight, word_bonus)
        self._weight = weight
        self._word_bonus = word_bonus
        self._kept_guesses = kept_guesses
        self._beam = beam

    def words(
        self, window: Sequence[Guesses], preferred: Callable[[str], bool], word_list: str | None
    ) -> list[DecodedWord]:
        """The words heard over `window`, from each stretch's guesses `preferred` holds for and its top guess, leaning on
        the word list named `word_list` or none: the top text's words first, then runner-ups not given there."""
        if word_list not in (None, WORD_LIST_NAME):
            raise ValueError(f"no word list is named {word_list!r}")
        with_word_list = word_list is not None
        guesses = [_read(stretch, preferred) for stretch in window]
        remembered = _remembered
        if remembered is None:
            return self._decoded(window, guesses, with_word_list)
        # Only the guesses read, the dials and which word list is leant on are all a decoding depends on besides
        # its code.
        read = [
            [float(stretch.start), float(stretch.end), [[spelling, float(score)] for spelling, score in read]]
            for stretch, read in zip(window, guesses, strict=True)
        ]
        dials = [self._weight, self._word_bonus, self._kept_guesses, self._beam, word_list]
        key = hashlib.sha256(json.dumps([_decoding(), dials, read]).encode()).hexdigest()
        if (kept := remembered.recall(key)) is not None:
            return [DecodedWord(*word) for word in json.loads(kept)]
        words = self._decoded(window, guesses, with_word_list)
        remembered.keep(key, json.dumps(words).encode())
        return words

    def _decoded(
        self, window: Sequence[Guesses], guesses: Sequence[Sequence[tuple[str, float]]], with_word_list: bool
    ) -> list[DecodedWord]:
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
        decoder = BeamSearchDecoderCTC(Alphabet(labels, False), self._word_list if with_word_list else None)
        try:
            texts = decoder.decode_beams(scores, beam_width=self._beam)
        finally:
            # The decoder keeps the word list in a table shared by every decoder, until it is cleaned up.
            decoder.cleanup()
        words = []
        # Each word given, with the stretches it was spelt over.
        given: list[tuple[str, int, int]] = []
        for rank, (_, _, spelt_in, _, _) in enumerate(texts[: 1 + RUNNER_UP_TEXTS]):
            for word, (first, after) in spelt_in:
                after = max(after, first + 1)
                # A runner-up text may spell a word of nothing but a break.
                if not word.strip():
                    continue
                if any(
                    text == word and other_first < after and first < other_after
                    for text, other_first, other_after in given
                ):
                    continue
                given.append((word, first, after))
                sureness = _word_sureness(word, guesses[first:after])
                words.append(DecodedWord(word, window[first].start, window[after - 1].end, rank == 0, sureness))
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


class _WordList(LanguageModel):
    """The word list as pyctcdecode reads it, scoring no extra word for a text that ends on a word break (pyctcdecode
    issue #120, open upstream)."""

    def score(self, prev_state: kenlm.State, word: str, is_last_word: bool = False) -> tuple[float, kenlm.State]:
        if word == "":
            return 0.0, prev_state
        return super().score(prev_state, word, is_last_word)


@functools.cache
def _word_list(weight: float, word_bonus: float) -> _WordList:
    """The pinned word list weighed by `weight`, each word earning `word_bonus`, as the decoder reads it, once a program
    for each pair: today's read whole, any other a copy of today's weighed otherwise, sharing what was read."""
    if (weight, word_bonus) != (WEIGHT, WORD_BONUS):
        weighed = copy.copy(_word_list(WEIGHT, WORD_BONUS))
        weighed.alpha, weighed.beta = weight, word_bonus
        return weighed
    return _read_word_list(weight, word_bonus)


def _read_word_list(weight: float, word_bonus: float) -> _WordList:
    """The pinned word list weighed by `weight`, each word earning `word_bonus`, lowercased as the speech model spells;
    fetched into this machine's cache first unless it is already there."""
    kept = Path.home() / ".cache" / "voicewell" / f"word-list-{WORD_LIST_SHA256[:16]}.arpa"
    if not kept.exists():
        kept.parent.mkdir(parents=True, exist_ok=True)
        with urlopen(WORD_LIST_URL, timeout=WORD_LIST_WAIT_SECONDS) as fetched:
            packed = fetched.read()
        if hashlib.sha256(packed).hexdigest() != WORD_LIST_SHA256:
            raise RuntimeError(f"{WORD_LIST_URL} sent a file that is not the pinned word list, so nothing was kept")
        # Written whole under another name first, so programs fetching at once never read a part.
        with tempfile.NamedTemporaryFile("wb", dir=kept.parent, delete=False) as written:
            written.write(gzip.decompress(packed).lower())
        os.replace(written.name, kept)
    # Each window is cut from the middle of speech, so no sentence starts or ends at its edges.
    return _WordList(
        kenlm.Model(str(kept)),
        load_unigram_set_from_arpa(str(kept)),
        alpha=weight,
        beta=word_bonus,
        score_boundary=False,
    )


# Read as the module loads, so processes forked after, such as the Benchmark's clip players, share it rather than each
# reading it again: that took 1.5 s a clip player.
_word_list(WEIGHT, WORD_BONUS)
