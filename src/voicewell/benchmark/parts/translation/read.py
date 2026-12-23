"""What the reader Phone beside each Clip's Phones, reading in the Target language, was shown, from what it was sent."""

from itertools import groupby, islice

from voicewell.benchmark.parts.translation.figures import TranslationFigures
from voicewell.benchmark.viewer_file import ViewerClause
from voicewell.played_table import Bubble, BubbleEnded, BubbleGone, BubbleNow, PlayedTable, bubble_sent
from voicewell.shared import languages

# The reader Phone each Clip is played with, by its name, as no Phone of a Clip is named.
READER = "reader"


# A Clause, by where each word it translates is, by Live line and place there.
type _At = tuple[tuple[int, int], ...]
# The translated Clauses on the reader's screen, and the moment it stood so.
type _Screen = tuple[float, dict[_At, str]]


def read_by_the_reader(clip: str, played: PlayedTable, target: str, wait_s: float) -> TranslationFigures:
    """The figures of the Clip named `clip`, `played`, read in `target`, before Quality estimates: each wait less the
    translator's fixed one, `wait_s`. A Clause whose words were never saved is left out."""
    words = {(line.live_line, place): word for line in played.saved for place, word in enumerate(line.words)}
    changes = _reached(played, target)
    screens = _screens(changes)

    def latency(clause: _At, at: float) -> float:
        return round(at - words[clause[-1]].end - wait_s, 3)

    reached: dict[_At, float] = {}
    for at, bubble in changes:
        if isinstance(bubble, BubbleNow):
            for clause in bubble.clauses:
                reached.setdefault(clause.at, at)
    first: dict[_At, tuple[float, str]] = {}
    final: dict[_At, str] = {}
    for moment, screen in screens:
        for where, text in screen.items():
            first.setdefault(where, (moment, text))
            final[where] = text
    return TranslationFigures(
        clip,
        tuple(latency(clause, at) for clause, at in reached.items() if clause and clause[-1] in words),
        _normalized_erasure(screens),
        tuple(
            ViewerClause(
                " ".join(words[each].text for each in where),
                text,
                final[where],
                words[where[0]].start,
                words[where[-1]].end,
                moment,
                latency(where, moment),
                None,
                None,
            )
            for where, (moment, text) in first.items()
            if where and all(each in words for each in where)
        ),
    )


def _normalized_erasure(screens: list[_Screen]) -> float | None:
    """Visible characters taken off `screens`, one after another, over those on the last (Arivazhagan et al. 2020, in
    characters); None if it shows none. A Clause rewritten counts only its changed middle."""
    taken_back = 0
    was: dict[_At, str] = {}
    for _, screen in screens:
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


def _screens(changes: list[tuple[float, BubbleNow | BubbleGone]]) -> list[_Screen]:
    """The reader's screen as it stood each moment some of `changes` reached it, every change arriving at once shown
    together."""
    bubbles: dict[int, dict[_At, str]] = {}
    screens: list[_Screen] = []
    for moment, together in groupby(changes, key=lambda change: change[0]):
        for _, bubble in together:
            if isinstance(bubble, BubbleNow):
                bubbles[bubble.id] = _clauses_shown(bubble)
            else:
                bubbles.pop(bubble.id, None)
        screens.append((moment, {where: text for clauses in bubbles.values() for where, text in clauses.items()}))
    return screens


def _clauses_shown(bubble: BubbleNow) -> dict[_At, str]:
    """Each Clause of `bubble` as the reader's screen shows it, by where its words are."""
    words = iter(bubble.translated)
    return {clause.at: " ".join(islice(words, len(clause.text.split()))) for clause in bubble.clauses}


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
