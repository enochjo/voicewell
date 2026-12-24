"""What a reader beside each Clip's Phones, reading in the Target language, is shown: played from what the Clip's Transcript
told, straight into the session's own Phones, so that no Clip is heard again for it; and the figures read from that."""

from collections.abc import Mapping, Sequence
from itertools import groupby

from voicewell.benchmark.parts.part import ReadClause
from voicewell.benchmark.parts.translation.figures import TranslationFigures
from voicewell.benchmark.scoring.units import visible_characters
from voicewell.played_table import Happened, Played, Received, Watching, an_order
from voicewell.session.bubbles import BubblesChanged, WordAt
from voicewell.session.bubbles.translator import ToTranslate, Translation, Translator
from voicewell.session.config import TranslationSection
from voicewell.session.phones import Phones
from voicewell.session.phones.messages import LanguageChosen, ToPhone
from voicewell.session.transcript import TranscriptChange
from voicewell.shared.clock.stepped import SteppedClock

# The reader's Phone, by its name, as no Phone of a Clip is named.
READER = "reader"


async def played_to(
    told: Sequence[Happened],
    reads: Mapping[str, str],
    may_hear: frozenset[str],
    translator: Translator,
    answers_after: float,
    entries: TranslationSection,
) -> Played:
    """A session whose Transcript `told` this, as Phones reading `reads`, by name, are shown it, translated by the Config's
    `entries`, each answer arriving `answers_after` seconds after it was asked for, until all is."""
    clock = SteppedClock.settling()
    watching = Watching(clock)
    order = an_order(clock)
    phones = Phones(
        order,
        may_hear,
        _AnsweredAfter(answers_after, translator, clock),
        clock,
        entries,
        # Nobody here names a Voice or ends the session.
        name_voice=lambda _voice, _name: None,
        end_session=lambda: None,
        watcher=watching,
    )
    phones.open(voices_read=True)
    plain = {name: _PlainPhone(watching) for name in reads}
    for name, language in reads.items():
        await phones.let_in(order.guest_key, plain[name])
        phones.heard_from(plain[name], LanguageChosen(language))
    for each in told:
        if each.at > watching.now():
            await clock.run_on(each.at - watching.now())
        watching.saw(each.event)
        if isinstance(each.event, TranscriptChange):
            phones.follow(each.event)
    await clock.run_until(phones.caught_up())
    return Played(tuple(watching.happened), {name: tuple(phone.received) for name, phone in plain.items()})


class _PlainPhone:
    """A Phone that only writes down what it is told, and when."""

    audio_key = ""

    def __init__(self, watching: Watching) -> None:
        self._watching = watching
        self.received: list[Received] = []

    def tell(self, message: ToPhone) -> None:
        self.received.append(Received(self._watching.now(), message))

    async def told_all(self) -> None:
        pass


class _AnsweredAfter:
    def __init__(self, seconds: float, translator: Translator, clock: SteppedClock) -> None:
        self._seconds = seconds
        self._translator = translator
        self._clock = clock

    async def translate(self, request: ToTranslate) -> Translation | None:
        return await self._clock.done_after(self._seconds, self._translator.translate(request))


# A Clause, by where each word it translates is.
type _At = tuple[WordAt, ...]
# The translated Clauses on the reader's screen, and the moment it stood so.
type _Screen = tuple[float, dict[_At, str]]


def read_in(target: str, clip: str, played: Played, wait_s: float) -> TranslationFigures:
    """The figures of the Clip named `clip`, `played`, read in `target`, before Quality estimates: each wait less the
    translator's fixed one, `wait_s`. A Clause whose words were never saved is left out."""
    words = {WordAt(line.id, place): word for line in played.saved for place, word in enumerate(line.words)}
    changes = [
        (each.at, each.event)
        for each in played.happened
        if isinstance(each.event, BubblesChanged) and each.event.language == target
    ]
    screens = _screens(changes)

    def latency(clause: _At, at: float) -> float:
        return round(at - words[clause[-1]].end - wait_s, 3)

    reached: dict[_At, float] = {}
    for at, change in changes:
        for bubble in change.bubbles:
            for clause in bubble.clauses:
                reached.setdefault(clause.words_at, at)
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
            ReadClause(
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


def _screens(changes: Sequence[tuple[float, BubblesChanged]]) -> list[_Screen]:
    """The reader's screen as it stood each moment some of `changes` reached it, all arriving at once shown together."""
    bubbles: dict[int, dict[_At, str]] = {}
    screens: list[_Screen] = []
    for moment, together in groupby(changes, key=lambda change: change[0]):
        for _, change in together:
            for bubble in change.bubbles:
                bubbles[bubble.id] = {clause.words_at: clause.text for clause in bubble.clauses}
            for gone in change.gone:
                bubbles.pop(gone.id, None)
        screens.append((moment, {where: text for clauses in bubbles.values() for where, text in clauses.items()}))
    return screens


def _normalized_erasure(screens: list[_Screen]) -> float | None:
    """Visible characters taken off `screens`, one after another, over those on the last (Arivazhagan et al. 2020, in
    characters); None if it shows none. A Clause rewritten counts only its changed middle."""
    taken_back = 0
    was: dict[_At, str] = {}
    for _, screen in screens:
        for at, text in was.items():
            taken_back += visible_characters(_changed(text, screen.get(at, "")))
        was = screen
    shown = sum(visible_characters(text) for text in was.values())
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
