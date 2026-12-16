"""Hearing's mistakes, made up from a stretch's true words at real hearing's rates, the same every time: words dropped
in runs, more while talked over, misheard, hidden as "…", put in another voice, corrected once final, and shown late."""

import math
import random
from collections.abc import Sequence
from dataclasses import dataclass, field, fields
from statistics import NormalDist

from voicewell.benchmark.timed_turns import Turn
from voicewell.bubbles import SaidWord
from voicewell.hearing import DrownedWord

# How much likelier a word said over another talker is dropped than the average word: 59% against 33% in today's
# hearing (docs/research/real-hearing-mistake-rates.md).
_TALKED_OVER_RATIO = 59 / 33
# How closely one word's fate follows the word before it in a turn, so drops and wrong voices come in runs of a few
# words. Guessed: real hearing's runs were never measured.
_FOLLOWS_ON = 0.8
_NORMAL = NormalDist()
# What made-up hearing's mistakes are drawn from, with the stretch played, so before and after get the same mistakes.
MISTAKES_SEED = 7


@dataclass(frozen=True)
class Mistakes:
    """Hearing's mistakes: shares of words said `dropped`, `misheard`, shown as `ellipsis` and put in the
    `wrong_speaker`'s voice; `corrections` for each final word; and each word live, on the Live line, and final this
    many seconds after its end."""

    dropped: float
    misheard: float
    ellipsis: float
    wrong_speaker: float
    corrections: float
    live_after: float
    final_after: float


# Real hearing's, as measured on English Clips of 8 to 12 people in docs/research/real-hearing-mistake-rates.md.
REAL_HEARING = Mistakes(
    # A third of words said never show; words said over another talker are dropped more (_TALKED_OVER_RATIO), the
    # rest less, so the whole comes to this; they drop in runs of a few words.
    dropped=0.33,
    # 9 in 100 words said show as another word of the same stretch.
    misheard=0.09,
    # 2 in 100 show as a Drowned word, "…", at first. Nothing is guessed on this benchmark, so each stays "…".
    ellipsis=0.02,
    # 8 in 100 show in another talker's voice, or a voice of no one else's when none is there, in runs of a few words.
    wrong_speaker=0.08,
    # 0.05 words shown first as another word and corrected once final, for each final word.
    corrections=0.05,
    # A word first shows a median 1.6 s after its end as said, and is final 2.1 s after it.
    live_after=1.6,
    final_after=2.1,
)


@dataclass(frozen=True)
class HeardWord:
    """A word as made-up hearing shows it: `first` until final, then `final`; each at its wait after `end_s`. It was
    said from `start_s`."""

    first: SaidWord
    final: SaidWord
    start_s: float
    end_s: float


@dataclass(frozen=True)
class HeardLine:
    """Words heard in one voice, by the speaker's AMI letter, or another's; begun at `said_at`."""

    voice: str
    said_at: float
    words: tuple[HeardWord, ...]


@dataclass
class Tally:
    """How many of each mistake made-up hearing made, over how many words said, and in how many runs words dropped."""

    words_said: int = 0
    talked_over_words: int = 0
    dropped: int = 0
    dropped_talked_over: int = 0
    dropped_runs: int = 0
    misheard: int = 0
    ellipsis: int = 0
    wrong_speaker: int = 0
    corrections: int = 0
    final_words: int = 0

    def add(self, other: "Tally") -> None:
        for each in fields(self):
            setattr(self, each.name, getattr(self, each.name) + getattr(other, each.name))

    def figures(self) -> dict[str, float | int]:
        """What hearing's mistakes came to, rounded, each share of the words said."""
        said = self.words_said or 1
        return {
            "words_said": self.words_said,
            "talked_over_words": self.talked_over_words,
            "dropped_share": round(self.dropped / said, 4),
            "dropped_share_talked_over": round(self.dropped_talked_over / (self.talked_over_words or 1), 4),
            "dropped_run_words": round(self.dropped / (self.dropped_runs or 1), 2),
            "misheard_share": round(self.misheard / said, 4),
            "ellipsis_share": round(self.ellipsis / said, 4),
            "wrong_speaker_share": round(self.wrong_speaker / said, 4),
            "corrections_per_final_word": round(self.corrections / (self.final_words or 1), 4),
        }


@dataclass
class _Following:
    """A word-by-word chance that follows on from the word before, so what it picks comes in runs, yet each word is
    picked as often as its own share: a standard normal walk, picking a word when it lies below that share."""

    rng: random.Random
    at: float = field(init=False)

    def __post_init__(self) -> None:
        self.at = self.rng.gauss()

    def picks(self, share: float) -> bool:
        picked = _NORMAL.cdf(self.at) < share
        self.at = _FOLLOWS_ON * self.at + math.sqrt(1 - _FOLLOWS_ON**2) * self.rng.gauss()
        return picked


def heard(turns: Sequence[Turn], mistakes: Mistakes, stretch: str) -> tuple[tuple[HeardLine, ...], Tally]:
    """`turns` as made-up hearing hears them, one line or more a turn, with the tally of its mistakes; seeded by
    the fixed MISTAKES_SEED and `stretch`, which names the stretch they are played in."""
    rng = random.Random(f"{MISTAKES_SEED} {stretch}")
    vocabulary = sorted({word.text for turn in turns for word in turn.words})
    speakers = sorted({turn.speaker for turn in turns})
    over = [
        [
            any(
                word.start_s < other.end_s and other.start_s < word.end_s
                for other in turns
                if other.speaker != turn.speaker
            )
            for word in turn.words
        ]
        for turn in turns
    ]
    tally = Tally(words_said=sum(len(turn.words) for turn in turns), talked_over_words=sum(map(sum, over)))
    share_over = tally.talked_over_words / (tally.words_said or 1)
    # Words talked over are dropped more, the rest less, so the whole stretch drops real hearing's share.
    dropped_over = min(1.0, mistakes.dropped * _TALKED_OVER_RATIO, mistakes.dropped / (share_over or 1))
    dropped_alone = (mistakes.dropped - share_over * dropped_over) / (1 - share_over) if share_over < 1 else 0.0
    lines: list[HeardLine] = []
    for turn, overs in zip(turns, over, strict=True):
        dropping, wronging = _Following(rng), _Following(rng)
        pieces: list[tuple[str, list[HeardWord], float]] = []
        wrong_voice: str | None = None
        was_dropped = False
        for word, talked_over in zip(turn.words, overs, strict=True):
            drop = dropped_over if talked_over else dropped_alone
            if dropping.picks(drop):
                tally.dropped += 1
                tally.dropped_talked_over += talked_over
                tally.dropped_runs += not was_dropped
                was_dropped = True
                continue
            was_dropped = False
            kept = 1 - drop
            final: SaidWord = word.text
            chance = rng.random()
            if chance < (misheard := min(1.0, mistakes.misheard / kept)):
                final = _another(rng, vocabulary, word.text)
                tally.misheard += final != word.text
            elif chance < misheard + mistakes.ellipsis / kept:
                final = DrownedWord((), 0.0)
                tally.ellipsis += 1
            first = final
            tally.final_words += 1
            if rng.random() < mistakes.corrections:
                first = _another(rng, vocabulary, final if isinstance(final, str) else "")
                tally.corrections += first != final
            if wronging.picks(min(1.0, mistakes.wrong_speaker / kept)):
                others = [speaker for speaker in speakers if speaker != turn.speaker]
                if wrong_voice is None:
                    wrong_voice = rng.choice(others) if others else f"{turn.speaker} again"
                tally.wrong_speaker += 1
                voice = wrong_voice
            else:
                wrong_voice = None
                voice = turn.speaker
            if not pieces or pieces[-1][0] != voice:
                pieces.append((voice, [], word.start_s))
            pieces[-1][1].append(HeardWord(first, final, word.start_s, word.end_s))
        lines += [HeardLine(voice, said_at, tuple(words)) for voice, words, said_at in pieces]
    return tuple(lines), tally


def _another(rng: random.Random, vocabulary: Sequence[str], word: str) -> str:
    """A word of `vocabulary` other than `word`, or `word` itself when there is no other."""
    others = [other for other in vocabulary if other != word]
    return rng.choice(others) if others else word
