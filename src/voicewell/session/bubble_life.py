from dataclasses import dataclass

from voicewell.session.messages import Bubble, is_captioned, is_written
from voicewell.shared.languages import Language


@dataclass(frozen=True)
class ToBeShown:
    pass


@dataclass(frozen=True)
class InTheirLanguage:
    shown: Bubble


@dataclass(frozen=True)
class StillIn:
    language: Language
    shown: Bubble


@dataclass(frozen=True)
class LeftIn:
    language: Language
    shown: Bubble


type BubbleRead = ToBeShown | InTheirLanguage | StillIn | LeftIn


@dataclass(frozen=True)
class TurnChanged:
    pass


@dataclass(frozen=True)
class ReadsInstead:
    language: Language
    before: Language


@dataclass(frozen=True)
class ReadsInsteadTooSoon:
    language: Language
    before: Language


@dataclass(frozen=True)
class Drawn:
    as_read: Bubble


@dataclass(frozen=True)
class DrawnInBoth:
    as_read: Bubble
    in_theirs: Bubble


@dataclass(frozen=True)
class LeftWithItsTurn:
    pass


type BubbleHappening = TurnChanged | ReadsInstead | ReadsInsteadTooSoon | Drawn | DrawnInBoth | LeftWithItsTurn


def after(bubble: BubbleRead | None, happened: BubbleHappening) -> BubbleRead | None:
    then: BubbleRead | None
    match bubble:
        case None:
            then = _after_none(happened)
        case ToBeShown():
            then = _after_to_be_shown(bubble, happened)
        case InTheirLanguage():
            then = _after_in_their_language(bubble, happened)
        case StillIn():
            then = _after_still_in(bubble, happened)
        case LeftIn():
            then = _after_left_in(bubble, happened)
    return then


def _after_none(happened: BubbleHappening) -> ToBeShown | None:
    match happened:
        case TurnChanged():
            return ToBeShown()
        case ReadsInstead() | ReadsInsteadTooSoon() | Drawn() | DrawnInBoth() | LeftWithItsTurn():
            return None


def _after_to_be_shown(bubble: ToBeShown, happened: BubbleHappening) -> ToBeShown | InTheirLanguage | None:
    match happened:
        case LeftWithItsTurn():
            return None
        case Drawn(as_read) | DrawnInBoth(as_read):
            return InTheirLanguage(as_read)
        case TurnChanged() | ReadsInstead() | ReadsInsteadTooSoon():
            return bubble


def _after_in_their_language(
    bubble: InTheirLanguage, happened: BubbleHappening
) -> InTheirLanguage | StillIn | LeftIn | None:
    match happened:
        case LeftWithItsTurn():
            return None
        case Drawn(as_read) | DrawnInBoth(as_read):
            return InTheirLanguage(as_read)
        case ReadsInstead(language, before) | ReadsInsteadTooSoon(language, before) if language == before:
            return bubble
        case ReadsInsteadTooSoon(before=before):
            return StillIn(before, bubble.shown)
        case ReadsInstead(before=before):
            return LeftIn(before, bubble.shown) if is_written(bubble.shown.progress) else StillIn(before, bubble.shown)
        case TurnChanged():
            return bubble


def _after_still_in(bubble: StillIn, happened: BubbleHappening) -> StillIn | InTheirLanguage | None:
    match happened:
        case LeftWithItsTurn():
            return None
        case DrawnInBoth(as_read, in_theirs) if _gives_way(as_read, to=in_theirs):
            return InTheirLanguage(in_theirs)
        case Drawn(as_read) | DrawnInBoth(as_read):
            return StillIn(bubble.language, as_read)
        case ReadsInstead(language) | ReadsInsteadTooSoon(language) if language == bubble.language:
            return InTheirLanguage(bubble.shown)
        case TurnChanged() | ReadsInstead() | ReadsInsteadTooSoon():
            return bubble


def _after_left_in(bubble: LeftIn, happened: BubbleHappening) -> LeftIn | StillIn | InTheirLanguage | None:
    match happened:
        case LeftWithItsTurn():
            return None
        case TurnChanged():
            return StillIn(bubble.language, bubble.shown)
        case Drawn(as_read) | DrawnInBoth(as_read):
            return LeftIn(bubble.language, as_read)
        case ReadsInstead(language) | ReadsInsteadTooSoon(language) if language == bubble.language:
            return InTheirLanguage(bubble.shown)
        case ReadsInsteadTooSoon():
            return StillIn(bubble.language, bubble.shown)
        case ReadsInstead():
            return bubble if is_written(bubble.shown.progress) else StillIn(bubble.language, bubble.shown)


def _gives_way(bubble: Bubble, *, to: Bubble) -> bool:
    if is_written(to.progress) or is_written(bubble.progress):
        return is_written(to.progress)
    return is_captioned(to) or not is_captioned(bubble) or to.progress != bubble.progress


def language_of(bubble: BubbleRead, *, theirs: Language) -> Language:
    match bubble:
        case ToBeShown() | InTheirLanguage():
            return theirs
        case StillIn(language) | LeftIn(language):
            return language


def shown_as(bubble: BubbleRead | None) -> Bubble | None:
    match bubble:
        case None | ToBeShown():
            return None
        case InTheirLanguage(shown) | StillIn(shown=shown) | LeftIn(shown=shown):
            return shown


def is_awaited(bubble: BubbleRead) -> bool:
    match bubble:
        case ToBeShown() | InTheirLanguage() | StillIn():
            return True
        case LeftIn():
            return False
