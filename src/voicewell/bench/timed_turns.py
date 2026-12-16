"""Turns timed word by word by a human transcriber, as both Bench routes read them, and the timing rules both label
them by, so a label's name means the same thing on either route. It also says which tables are Small tables, for the
clip maker, the Bench and the fitting script alike."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

# A short reply is a turn this long or shorter, whatever its words.
_SHORT_REPLY_SECONDS = 1.0
# How many people sit at a Small table, fewest and most: an unmeasured starting value (spec #944).
SMALL_TABLE_PEOPLE = (2, 4)


@dataclass(frozen=True)
class Word:
    """Timed by a human transcriber, in seconds from the start of what it was said in."""

    text: str
    start_s: float
    end_s: float


@dataclass(frozen=True)
class Turn:
    """One turn, in seconds from the start of what it was said in, by `speaker`, in their language `language`, a
    language code such as "eng_Latn"."""

    speaker: str
    start_s: float
    end_s: float
    words: tuple[Word, ...]
    language: str

    @property
    def said(self) -> str:
        """Its words, as one line."""
        return " ".join(word.text for word in self.words)

    @property
    def short_reply(self) -> bool:
        """Whether it lasts 1 s or less, whatever its words."""
        return self.end_s - self.start_s <= _SHORT_REPLY_SECONDS


def talked_over(turns: Sequence[Turn], number: int) -> bool:
    """Whether the turn numbered `number` of `turns` lasts over 1 s and at least half its words share some time with
    another talker's turn of over 1 s. A word merely touching that turn's start or end shares no time with it."""
    turn = turns[number]
    if turn.short_reply or not turn.words:
        return False
    others = [other for other in turns if other.speaker != turn.speaker and not other.short_reply]
    over = [
        word
        for word in turn.words
        if any(word.start_s < other.end_s and other.start_s < word.end_s for other in others)
    ]
    return 2 * len(over) >= len(turn.words)


def small_table(people: int, talk: Iterable[tuple[str, float]]) -> bool:
    """Whether a table `people` sit at is a Small table: 2 to 4 people, one of whom says over half the talk, `talk`
    being each stretch of it as its talker and its seconds."""
    seconds: dict[str, float] = {}
    for talker, said in talk:
        seconds[talker] = seconds.get(talker, 0.0) + said
    fewest, most = SMALL_TABLE_PEOPLE
    return fewest <= people <= most and 2 * max(seconds.values(), default=0.0) > sum(seconds.values())
