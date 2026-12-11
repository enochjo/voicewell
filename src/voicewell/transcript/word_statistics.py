"""Word statistics (ADR 122): the words one Grid run heard, decoded from the speech model's kept guesses with how often
words follow one another in a word list, so a guess that spells a likelier word wins over one only a little surer; and
the decoder's runner-up words beside them, for the word scorer (spec #709)."""

import copy
import functools
import gzip
import hashlib
import math
import os
import tempfile
from urllib.request import urlopen  # noqa: TID251 - Outside systems are ports, handed in: this is an install step, not the app; it fetches one pinned file once and checks it by its hash
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any, NamedTuple

import kenlm
import numpy as np
import numpy.typing as npt
from pyctcdecode.alphabet import Alphabet
from pyctcdecode.decoder import BeamSearchDecoderCTC
from pyctcdecode.language_model import LanguageModel, load_unigram_set_from_arpa

from voicewell.hearing import Guesses

# The word list, pinned: LibriSpeech's 3-gram KenLM word list pruned at 1e-7, the larger of its two pruned lists (#518),
# from openslr.org/11, in the public domain, so paid use is allowed (docs/research/word-statistics-decoder-facts.md).
# Changing it is a change to the code, not a setting.
WORD_LIST_URL = "https://www.openslr.org/resources/11/3-gram.pruned.1e-7.arpa.gz"
WORD_LIST_SHA256 = "71dd880667cb6ea3942bb1982988c91fb1208839a21911eeec7e31c857c4bdfb"
# The dials, tuned on the Tuning clip set for the right words from the right person (ADR 122, #428): how much the word
# list weighs against the speech model; the bonus each word earns, above #97's 0, which turned misheard words into
# missed ones; how many of the speech model's guesses at each moment are kept; and how many candidate texts the search
# keeps.
WEIGHT = 0.5
WORD_BONUS = 1.5
KEPT_GUESSES = 3
BEAM = 50
# How many of the decoder's next likeliest texts, after its top one, give runner-up words: as the word scorer's training
# examples were made (research/training_examples/make.py, #699).
RUNNER_UP_TEXTS = 4


class TopGuess(NamedTuple):
    """What the speech model's likeliest guesses alone spell over a decoded word's stretches, `text`, and how sure the
    model was of each, as a chance a stretch: `word_sureness` of the word decoded, `sureness` of this (spec #625)."""

    text: str
    word_sureness: float
    sureness: float


class DecodedWord(NamedTuple):
    """One word decoded, and when it was said, from `start` to `end`, on the session's clock; whether it is in the
    decoder's `top` text, or only a runner-up's; and how sure the speech model was of it, `sureness`, a chance a
    stretch (spec #709)."""

    text: str
    start: float
    end: float
    top: bool
    sureness: float


class WordStatistics:
    """Decodes what a Grid run heard into words, weighing the speech model's guesses by the pinned word list `weight`
    against the speech model, each word earning `word_bonus`, from the `kept_guesses` likeliest guesses at each
    stretch, the search keeping `beam` candidate texts; in a session today's, WEIGHT, WORD_BONUS, KEPT_GUESSES and
    BEAM.

    The word list is read once a program, as the Transcript is first loaded, which takes a second or two, after fetching
    it from its publisher unless an earlier program on this machine already did."""

    def __init__(
        self,
        weight: float,
        word_bonus: float,
        kept_guesses: int,
        beam: int,
    ) -> None:
        self._word_list = _word_list(weight, word_bonus)
        self._kept_guesses = kept_guesses
        self._beam = beam

    def words(self, window: Sequence[Guesses], allowed: Callable[[str], bool]) -> list[DecodedWord]:
        """The words heard over `window`'s stretches, from its kept guesses, the likeliest guesses at each stretch for
        which `allowed` holds; a stretch with none is heard as nothing: the decoder's top text's words in order, then
        each word of its RUNNER_UP_TEXTS next likeliest texts not already given over the same stretches, likelier
        texts first. Each word is said from the start of the first stretch it was spelt in to the end of its last."""
        labels = ["", " "]
        rows: list[dict[int, float]] = []
        for stretch in window:
            row: dict[int, float] = {}
            for spelling, score in [guess for guess in stretch.likeliest if allowed(guess.spelling)][
                : self._kept_guesses
            ]:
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
        decoder = BeamSearchDecoderCTC(Alphabet(labels, False), self._word_list)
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
                sureness = _top_guess(word, window[first:after], allowed).word_sureness
                words.append(DecodedWord(word, window[first].start, window[after - 1].end, rank == 0, sureness))
        return words


def _top_guess(word: str, stretches: Sequence[Guesses], allowed: Callable[[str], bool]) -> TopGuess:
    """What the likeliest allowed guess at each of `stretches` alone spells, and how sure the speech model was of
    `word` and of that, each the chance a stretch its guesses there had, on average in log score. Reads only the scores
    the decoder was given, so it changes no word."""
    letters: list[str] = []
    last = None
    tops, its = [], []
    for stretch in stretches:
        guesses = [guess for guess in stretch.likeliest if allowed(guess.spelling)]
        top = guesses[0] if guesses else None
        if top is not None and top.spelling != last:
            letters.append(top.spelling)
        last = None if top is None else top.spelling
        tops.append(-math.inf if top is None else top.score)
        # shortcut: `word`'s own guess at a stretch is taken as its likeliest one spelling a part of it or a word
        # break, as the decoder's path isn't given back; upgrade if the explanations mislead.
        its.append(
            max(
                (guess.score for guess in guesses if guess.spelling in word or guess.spelling == " "), default=-math.inf
            )
        )
    return TopGuess(" ".join("".join(letters).split()), math.exp(sum(its) / len(its)), math.exp(sum(tops) / len(tops)))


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
    """The pinned word list weighed by `weight`, each word earning `word_bonus`, lowercased as the speech model spells
    (issue #94); fetched into this machine's cache first unless it is already there. Each window is cut from the middle
    of speech, so no sentence starts or ends at its edges."""
    kept = Path.home() / ".cache" / "voicewell" / f"word-list-{WORD_LIST_SHA256[:16]}.arpa"
    if not kept.exists():
        kept.parent.mkdir(parents=True, exist_ok=True)
        with urlopen(WORD_LIST_URL, timeout=120) as fetched:
            packed = fetched.read()
        assert hashlib.sha256(packed).hexdigest() == WORD_LIST_SHA256, f"{WORD_LIST_URL} is not the pinned word list"
        # Written whole under another name first, so programs fetching at once never read a part.
        with tempfile.NamedTemporaryFile("wb", dir=kept.parent, delete=False) as written:
            written.write(gzip.decompress(packed).lower())
        os.replace(written.name, kept)
    return _WordList(
        kenlm.Model(str(kept)),
        load_unigram_set_from_arpa(str(kept)),
        alpha=weight,
        beta=word_bonus,
        score_boundary=False,
    )


# Read as the module loads, so processes forked after, such as the Bench's clip players, share it rather than each
# reading it again: that took 1.5 s a clip player.
_word_list(WEIGHT, WORD_BONUS)
