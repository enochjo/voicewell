from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from typing import Literal, NamedTuple

from voicewell.played_table import Happened, SessionEvent
from voicewell.session.bubbles import BubblesChanged, BubblesCorrected
from voicewell.session.bubbles.events import (
    LanguageTold,
    TranslationAnswered,
    TranslationAsked,
    TranslationFailed,
    TranslationUnseen,
)
from voicewell.session.bubbles.translator import ToTranslate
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

type Lane = Literal["Hearing", "Who said it", "Lines", "Translation"]


@dataclass(frozen=True)
class LineGrown:
    line: int


@dataclass(frozen=True)
class Moment:
    at: float
    lane: Lane
    phone: str | None
    label: str
    explanation: str
    drawn: LineGrown | TurnGiven | SpeakerDrifted | SpotWeighed | None


class _Told(NamedTuple):
    lane: Lane
    phone: str | None
    label: str
    explanation: str
    drawn: LineGrown | TurnGiven | SpeakerDrifted | SpotWeighed | None = None


def moments(happened: Sequence[Happened]) -> tuple[Moment, ...]:
    return tuple(
        Moment(each.at, told.lane, told.phone, told.label, told.explanation, told.drawn)
        for each in happened
        for told in _told(each.event)
    )


def _told(event: SessionEvent) -> Iterator[_Told]:
    match event:
        case SpotWeighed():
            yield _weighed(event)
        case WordDropped():
            yield _dropped(event)
        case LineHeard():
            yield from _line_heard(event)
        case TurnFound() | SpeakerDecided() | VoicesMerged() | TurnGiven() | SpeakerDrifted() | WordGiven():
            yield _who_said_it(event)
        case LineSaved(line, why):
            explanation = f'Live line {line.id}, "{" ".join(line.texts)}", was saved: {_why(why)}.'
            yield _Told("Lines", line.words[-1].phone, "saved line", explanation)
        case LanguageTold() | TranslationAsked() | TranslationAnswered() | TranslationFailed() | TranslationUnseen():
            yield _translation(event)
        case TranscriptChange() | BubblesChanged() | BubblesCorrected() | SpeakersAsked() | WordsTaken():
            pass


def _weighed(spot: SpotWeighed) -> _Told:
    shown = spot.candidates[0].word
    listed = ", ".join(
        f"{'nothing said here' if each.word is None else f'"{each.word}"'} ({each.chance:.0%})"
        for each in spot.candidates
    )
    return _Told(
        "Hearing",
        spot.phone,
        "nothing picked" if shown is None else f"word picked: {shown}",
        f"The word scorer weighed what was said from {spot.start:.1f} s to {spot.end:.1f} s: {listed}.",
        spot,
    )


def _dropped(dropped: WordDropped) -> _Told:
    match dropped:
        case WordDropped(word, start, end, final_from, final_to, final_on):
            return _Told(
                "Hearing",
                word.phone,
                f"word dropped: {word.spelling}",
                f'"{word.spelling}", heard from {start:.1f} s to {end:.1f} s, came after its voice\'s words from '
                f"{final_from:.1f} s to {final_to:.1f} s, heard on {final_on}, were final, so it was dropped: a saved "
                "line never changes.",
            )


def _line_heard(heard: LineHeard) -> Iterator[_Told]:
    words = (*heard.final, *heard.partial)
    for phone in dict.fromkeys(word.phone for word in words):
        now_final, may_change = (
            " ".join(word.text for word in heard_so if word.phone == phone) for heard_so in (heard.final, heard.partial)
        )
        parts = [f'"{now_final}", now final'] if now_final else []
        parts += [f'"{may_change}", which may still change'] if may_change else []
        beat = next(word.final for word in words if word.phone == phone)
        yield _Told(
            "Hearing",
            phone,
            " ".join(heard.text),
            f"The Grid run at the beat at {beat:.1f} s heard, for Live line {heard.line}: {'; '.join(parts)}.",
            LineGrown(heard.line),
        )


def _who_said_it(
    event: TurnFound | SpeakerDecided | VoicesMerged | TurnGiven | SpeakerDrifted | WordGiven,
) -> _Told:
    match event:
        case TurnFound() | TurnGiven() | SpeakerDrifted():
            return _turn(event)
        case SpeakerDecided():
            return _decided(event)
        case VoicesMerged(merged, into, left_by):
            because = (
                "both were given one Voice name"
                if left_by is None
                else f"its last Local speaker, {left_by.speaker} on {left_by.phone}, moved"
            )
            explanation = f"{_called(merged)} was merged into {_called(into)}: {because}."
            return _Told("Who said it", None, "voices merged", explanation)
        case WordGiven(word, speaker, chance):
            went = f"went to Local speaker {speaker}"
            because = (
                f"the Diarizer's likeliest over it, at a mean chance of {chance:.0%}"
                if chance is not None
                else "the one last heard there, as the Diarizer gave nobody a chance over it"
            )
            return _Told(
                "Who said it",
                word.phone,
                f'"{word.spelling}" {went}',
                f'"{word.spelling}", heard from {word.start:.1f} s to {word.end:.1f} s, {went}, {because}, and so to its '
                "voice.",
            )


def _turn(event: TurnFound | TurnGiven | SpeakerDrifted) -> _Told:
    match event:
        case TurnFound(phone, _, start, end):
            explanation = f"The Diarizer marked a turn from {start:.1f} s to {end:.1f} s."
            return _Told("Who said it", phone, "turn found", explanation)
        case TurnGiven(phone, speaker, start, end, voice):
            return _Told(
                "Who said it",
                phone,
                f"given to {_called(voice)}",
                f"The turn from {start:.1f} s to {end:.1f} s was given to {_called(voice)}, as its Local speaker "
                f"{speaker} was.",
                event,
            )
        case SpeakerDrifted(phone, speaker, start, end, sounds_like, chance, its_own):
            like = "no known voice" if sounds_like is None else _called(sounds_like)
            return _Told(
                "Who said it",
                phone,
                f"Local speaker {speaker} drifted",
                f"Local speaker {speaker}'s speech from {start:.1f} s to {end:.1f} s sounds more like {like} than its "
                f"own before it: the Voice decision found it {chance:.2f} likely {like}, against {its_own:.2f} its own. "
                "Only flagged: nothing was split or moved.",
                event,
            )


def _translation(
    event: LanguageTold | TranslationAsked | TranslationAnswered | TranslationFailed | TranslationUnseen,
) -> _Told:
    match event:
        case LanguageTold(_, words, _, _, language, kept):
            name = "a language no Phone speaks" if language is None else LANGUAGES[language].english_name
            how = "kept" if kept else "told"
            explanation = f'The Bubble "{" ".join(words)}" was {how} to be in {name}.'
            return _Told("Translation", None, f"language {how}", explanation)
        case TranslationAsked(request, showing):
            after = f', its Bubble already showing "{showing}"' if showing else ""
            explanation = f'Asked the translator for {request.target_language} of "{_speech(request)}"{after}.'
            return _Told("Translation", None, "requested", explanation)
        case TranslationAnswered(request, answer, seconds):
            explanation = f'Answered after {seconds:.1f} s for "{_speech(request)}": "{answer.text}".'
            return _Told("Translation", None, "answered", explanation)
        case TranslationFailed():
            return _unanswered(event)
        case TranslationUnseen(request, answer):
            explanation = (
                f'Never shown: "{answer.text}", for "{_speech(request)}", as none of its clauses was ready to show, or '
                "its Bubble's words changed or it ended first."
            )
            return _Told("Translation", None, "answer unseen", explanation)


def _unanswered(event: TranslationFailed) -> _Told:
    limit = f"the time limit of {event.time_limit_seconds} s"
    failed = (
        f"it timed out at {limit}"
        if event.too_late
        else f"the translator gave no translation, within {limit}, after {event.seconds:.1f} s, as when it fails or refuses"
    )
    explanation = f'No answer for "{_speech(event.request)}": {failed}; its words wait for the next request.'
    return _Told("Translation", None, "no answer", explanation)


def _speech(request: ToTranslate) -> str:
    return " ".join(request.speech)


def _decided(decided: SpeakerDecided) -> _Told:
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
    return _Told(
        "Who said it",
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
