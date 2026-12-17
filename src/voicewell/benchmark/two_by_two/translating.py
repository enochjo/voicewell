"""How a side translates as it plays: the one Translation direction a run plays, a reader Phone reading in its Target
language beside each Clip's Phones, and from what that reader was sent, each Clause's Latency and forms shown and the
Clip's Normalized erasure (ADR 179)."""

from collections.abc import Sequence
from dataclasses import dataclass
from itertools import islice

from voicewell import languages
from voicewell.benchmark.two_by_two.metrics import ShownClause
from voicewell.hearing import DROWNED_WORD
from voicewell.played_table import Bubble, BubbleEnded, BubbleGone, BubbleNow, PlayedTable, SavedLine, bubble_sent

# The reader Phone each Clip is played with, by its name, as no Phone of a Clip is named.
READER = "reader"


@dataclass(frozen=True)
class TranslationDirection:
    """Translating from the Source language `source` into the Target language `target`, each by its code."""

    source: str
    target: str

    def __str__(self) -> str:
        return f"{self.source}→{self.target}"

    def said(self) -> str:
        """As the owner reads it: "English → Korean"."""
        return f"{languages.english_name(self.source)} → {languages.english_name(self.target)}"


# The one direction every run plays (ADR 179).
ENGLISH_TO_KOREAN = TranslationDirection("eng_Latn", "kor_Hang")


def latencies(played: PlayedTable, target: str, wait_s: float) -> tuple[float, ...]:
    """Each Clause's Latency in `played`, s, from its last Final word's end until its translation first reached the
    reader reading `target`, less the translator's fixed wait `wait_s`."""
    ends = _word_ends(played.saved)
    reached: dict[tuple[tuple[int, int], ...], float] = {}
    for at, bubble in _reached(played, target):
        if isinstance(bubble, BubbleNow):
            for clause in bubble.clauses:
                reached.setdefault(clause.at, at)
    return tuple(
        round(at - ends[clause[-1]] - wait_s, 3) for clause, at in reached.items() if clause and clause[-1] in ends
    )


# A Clause on the reader's screen, by where each word it translates is, by Live line and place there.
type _At = tuple[tuple[int, int], ...]


def shown_clauses(played: PlayedTable, target: str, wait_s: float) -> tuple[ShownClause, ...]:
    """Each Clause shown to the reader reading `target` in `played`, first shown first, guesses filling its "…", its
    Latency less the translator's fixed wait `wait_s`; one whose words were never saved is left out."""
    words = {(line.live_line, place): word for line in played.saved for place, word in enumerate(line.words)}
    first: dict[_At, tuple[float, str]] = {}
    final: dict[_At, str] = {}
    for moment, screen in _screens(played, target):
        for at, text in screen.items():
            first.setdefault(at, (moment, text))
            final[at] = text
    return tuple(
        ShownClause(
            " ".join(words[each].text for each in at),
            text,
            final[at],
            words[at[0]].start,
            words[at[-1]].end,
            moment,
            round(moment - words[at[-1]].end - wait_s, 3),
        )
        for at, (moment, text) in first.items()
        if at and all(each in words for each in at)
    )


def normalized_erasure(played: PlayedTable, target: str) -> float | None:
    """Visible characters taken off the screen of the reader reading `target` in `played`, over those it showed last
    (Arivazhagan et al. 2020, in characters); None if shown none. A Clause rewritten counts only its changed middle."""
    taken_back = 0
    was: dict[_At, str] = {}
    for _, screen in _screens(played, target):
        for at, text in was.items():
            taken_back += languages.visible_characters(_changed(text, screen.get(at, "")))
        was = screen
    shown = sum(languages.visible_characters(text) for text in was.values())
    return round(taken_back / shown, 4) if shown else None


def _changed(was: str, now: str) -> str:
    """What of `was` is no longer in `now`: all but what the two begin and end with alike."""
    start = 0
    while start < min(len(was), len(now)) and was[start] == now[start]:
        start += 1
    end = 0
    while end < min(len(was), len(now)) - start and was[-1 - end] == now[-1 - end]:
        end += 1
    return was[start : len(was) - end]


def _screens(played: PlayedTable, target: str) -> list[tuple[float, dict[_At, str]]]:
    """The translated Clauses on the screen of the reader reading `target`, by where their words are, as it stood each
    moment something reached it, with that moment, every change arriving at once shown together."""
    bubbles: dict[int, dict[_At, str]] = {}
    screens: list[tuple[float, dict[_At, str]]] = []
    moment: float | None = None
    for at, bubble in _reached(played, target):
        if moment is not None and at != moment:
            screens.append((moment, {where: text for clauses in bubbles.values() for where, text in clauses.items()}))
        moment = at
        if isinstance(bubble, BubbleNow):
            bubbles[bubble.id] = _clauses_shown(bubble)
        else:
            bubbles.pop(bubble.id, None)
    if moment is not None:
        screens.append((moment, {where: text for clauses in bubbles.values() for where, text in clauses.items()}))
    return screens


def _clauses_shown(bubble: BubbleNow) -> dict[_At, str]:
    """Each Clause of `bubble` as the reader's screen shows it, each "…" guessed as its guess, by where its words are."""
    words = iter(bubble.translated)
    return {
        clause.at: " ".join(
            word if isinstance(word, str) else word.guess or DROWNED_WORD
            for word in islice(words, len(clause.text.split()))
        )
        for clause in bubble.clauses
    }


def _reached(played: PlayedTable, target: str) -> list[tuple[float, BubbleNow | BubbleGone]]:
    """Each change to a Bubble in `target` the reader was told, with when it reached the reader: each told change
    paired with the next message the reader received that says it."""
    told = list(played.bubbles.get(target, ()))
    reached = []
    for received in played.received.get(READER, ()):
        if not isinstance(received.message, Bubble | BubbleEnded):
            continue
        while told:
            change = told.pop(0)
            if bubble_sent(change) == received.message:
                reached.append((received.at, change))
                break
    return reached


def _word_ends(saved: Sequence[SavedLine]) -> dict[tuple[int, int], float]:
    """When each Final word ended, by its Live line and its place there."""
    return {(line.live_line, place): word.end for line in saved for place, word in enumerate(line.words)}
