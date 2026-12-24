"""What a session told of its inside, in the owner's words, for the Viewer's timeline and the panel beside it."""

from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from typing import Literal

from voicewell.played_table import Happened, SessionEvent
from voicewell.session.bubbles import BubblesChanged
from voicewell.session.bubbles.events import (
    LanguageTold,
    TranslationAnswered,
    TranslationAsked,
    TranslationFailed,
    TranslationUnseen,
)
from voicewell.session.transcript import TranscriptChange
from voicewell.session.transcript.events import (
    Cut,
    CutShort,
    LineHeard,
    LineSaved,
    Paused,
    SpeakerDecided,
    SpeakerDrifted,
    SpeakersAsked,
    SpotWeighed,
    TooLong,
    TurnFound,
    TurnGiven,
    VoicesMerged,
    VoiceThen,
    WordDropped,
    WordGiven,
    WordsTaken,
)
from voicewell.shared.languages import LANGUAGES

# The part of a session a moment is of.
type Lane = Literal["Hearing", "Who said it", "Lines", "Translation"]


@dataclass(frozen=True)
class LineGrown:
    """The line `line`, by its id, was heard so far, a moment's label being all it then read."""

    line: int


@dataclass(frozen=True)
class Moment:
    """One thing that happened inside a session: when, in seconds on its clock; the lane it is of, and its Phone, by name, None
    for the whole session; said in a few words, its `label`, and in full; and what the timeline draws of it, if anything."""

    at: float
    lane: Lane
    phone: str | None
    label: str
    explanation: str
    drawn: LineGrown | TurnGiven | SpeakerDrifted | SpotWeighed | None


def moments(happened: Sequence[Happened], time_limit: float) -> tuple[Moment, ...]:
    """Every moment of what `happened`, in order, a translation being given up after `time_limit` seconds."""
    telling = _Telling(time_limit)
    return tuple(moment for each in happened for moment in telling.of(each.at, each.event))


class _Telling:
    # Tells events in order, as what some say rests on one before: why two voices merged, and why a line was saved.

    def __init__(self, time_limit: float) -> None:
        self._limit = f"the time limit of {time_limit} s"
        self._decided: SpeakerDecided | None = None
        self._cut: dict[int, Cut] = {}

    def of(self, at: float, event: SessionEvent) -> Iterator[Moment]:
        def who(
            phone: str | None, label: str, explanation: str, drawn: TurnGiven | SpeakerDrifted | None = None
        ) -> Moment:
            return Moment(at, "Who said it", phone, label, explanation, drawn)

        def heard(phone: str, label: str, explanation: str, drawn: LineGrown | SpotWeighed | None = None) -> Moment:
            return Moment(at, "Hearing", phone, label, explanation, drawn)

        def translation(label: str, explanation: str) -> Moment:
            return Moment(at, "Translation", None, label, explanation, None)

        match event:
            case TurnFound(phone, _, start, end):
                yield who(phone, "turn found", f"The Diarizer marked a turn from {start:.1f} s to {end:.1f} s.")
            case SpeakerDecided():
                self._decided = event
                yield _decided(event, who)
            case VoicesMerged(merged, into, named_alike):
                assert named_alike or self._decided is not None, "a voice left empty was left by a Local speaker"
                because = (
                    "both were given one Voice name"
                    if self._decided is None or named_alike
                    else f"its last Local speaker, {self._decided.speaker} on {self._decided.phone}, moved"
                )
                yield who(None, "voices merged", f"{_called(merged)} was merged into {_called(into)}: {because}.")
            case TurnGiven(phone, speaker, start, end, voice):
                yield who(
                    phone,
                    f"given to {_called(voice)}",
                    f"The turn from {start:.1f} s to {end:.1f} s was given to {_called(voice)}, as its Local speaker "
                    f"{speaker} was.",
                    event,
                )
            case SpeakerDrifted(phone, speaker, start, end, sounds_like, chance, its_own):
                like = "no known voice" if sounds_like is None else _called(sounds_like)
                yield who(
                    phone,
                    f"Local speaker {speaker} drifted",
                    f"Local speaker {speaker}'s speech from {start:.1f} s to {end:.1f} s sounds more like {like} than its "
                    f"own before it: the Voice decision found it {chance:.2f} likely {like}, against {its_own:.2f} its own. "
                    "Only flagged: nothing was split or moved.",
                    event,
                )
            case WordGiven(word, speaker, chance):
                went = f"went to Local speaker {speaker}"
                because = (
                    f"the Diarizer's likeliest over it, at a mean chance of {chance:.0%}"
                    if chance is not None
                    else "the one last heard there, as the Diarizer gave nobody a chance over it"
                )
                yield who(
                    word.phone,
                    f'"{word.spelling}" {went}',
                    f'"{word.spelling}", heard from {word.start:.1f} s to {word.end:.1f} s, {went}, {because}, and so to its '
                    "voice.",
                )
            case SpotWeighed(phone, start, end, candidates):
                shown = candidates[0].word
                listed = ", ".join(
                    f"{'nothing said here' if each.word is None else f'"{each.word}"'} ({each.chance:.0%})"
                    for each in candidates
                )
                yield heard(
                    phone,
                    "nothing picked" if shown is None else f"word picked: {shown}",
                    f"The word scorer weighed what was said from {start:.1f} s to {end:.1f} s: {listed}.",
                    event,
                )
            case WordDropped(word, start, end, final_from, final_to, final_on):
                yield heard(
                    word.phone,
                    f"word dropped: {word.spelling}",
                    f'"{word.spelling}", heard from {start:.1f} s to {end:.1f} s, came after its voice\'s words from '
                    f"{final_from:.1f} s to {final_to:.1f} s, heard on {final_on}, were final, so it was dropped: a saved "
                    "line never changes.",
                )
            case LineHeard(line, final, provisional, text):
                for phone in dict.fromkeys(word.phone for word in (*final, *provisional)):
                    now_final, may_change = (
                        " ".join(word.text for word in words if word.phone == phone) for words in (final, provisional)
                    )
                    parts = [f'"{now_final}", now final'] if now_final else []
                    parts += [f'"{may_change}", which may still change'] if may_change else []
                    beat = next(word.final for word in (*final, *provisional) if word.phone == phone)
                    yield heard(
                        phone,
                        " ".join(text),
                        f"The Grid run at the beat at {beat:.1f} s heard, for Live line {line}: {'; '.join(parts)}.",
                        LineGrown(line),
                    )
            case LineSaved(line, why):
                self._cut[line] = why
            case TranscriptChange():
                # The change after a LineSaved holds the line's words and Phone.
                for saved in (line for line in event.lines if line.saved):
                    explanation = (
                        f'Live line {saved.id}, "{" ".join(saved.texts)}", was saved: {_why(self._cut[saved.id])}.'
                    )
                    yield Moment(at, "Lines", saved.words[-1].phone, "saved line", explanation, None)
            case LanguageTold(_, words, _, _, language, kept):
                name = "a language no Phone speaks" if language is None else LANGUAGES[language].english_name
                how = "kept" if kept else "told"
                yield translation(f"language {how}", f'The Bubble "{" ".join(words)}" was {how} to be in {name}.')
            case TranslationAsked(request, showing):
                after = f', its Bubble already showing "{showing}"' if showing else ""
                asked = f'Asked the translator for {request.target_language} of "{" ".join(request.speech)}"{after}.'
                yield translation("requested", asked)
            case TranslationAnswered(request, answer, seconds):
                speech = " ".join(request.speech)
                yield translation("answered", f'Answered after {seconds:.1f} s for "{speech}": "{answer.text}".')
            case TranslationFailed(request, seconds, too_late):
                failed = (
                    f"it timed out at {self._limit}"
                    if too_late
                    else f"the translator gave no translation, within {self._limit}, after {seconds:.1f} s, as when it fails "
                    "or refuses"
                )
                speech = " ".join(request.speech)
                yield translation(
                    "no answer", f'No answer for "{speech}": {failed}; its words wait for the next request.'
                )
            case TranslationUnseen(request, answer):
                yield translation(
                    "answer unseen",
                    f'Never shown: "{answer.text}", for "{" ".join(request.speech)}", as none of its clauses was ready to '
                    "show, or its Bubble's words changed or it ended first.",
                )
            case BubblesChanged() | SpeakersAsked() | WordsTaken():
                # The phone shows the first, and only fitting the scorers reads the others.
                pass


def _decided(decided: SpeakerDecided, who: Callable[[str, str, str], Moment]) -> Moment:
    speaker, voice = f"Local speaker {decided.speaker}", _called(decided.voice)
    to = "a new voice" if decided.is_new else voice
    if decided.was is None:
        label = how = f"joined {to}"
        found, now = "the Voice decision found it", ""
    else:
        label = f"moved from {_called(decided.was)} to {to}"
        how = f"{label}, with its earlier lines"
        found, now = "asked again as its speech grew, the Voice decision found it", "now "
    likely = "someone new" if decided.is_new else voice
    return who(
        decided.phone,
        f"{speaker} {label}",
        f"{speaker}, heard {decided.seconds:.1f} s so far, {how}: {found} {decided.chance:.2f} likely {likely}, {now}its "
        "likeliest answer.",
    )


def _called(voice: VoiceThen) -> str:
    if voice.number is not None:
        return f"Voice {voice.number}"
    named = "" if voice.name is None else f' ("{voice.name}")'
    return f"voice #{voice.made}{named}, not shown yet"


def _why(cut: Cut) -> str:
    match cut:
        case Paused(seconds, least):
            return f"a pause of {seconds:.1f} s, at least the pause of {least} s"
        case TooLong(seconds, longest):
            return f"the next word would make it {seconds:.1f} s long, past the longest line length {longest} s"
        case CutShort(by):
            return by
