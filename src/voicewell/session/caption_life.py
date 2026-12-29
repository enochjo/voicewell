from dataclasses import dataclass

from voicewell.session.messages import Progress
from voicewell.session.turn_life import Sentence
from voicewell.shared.languages import Language


@dataclass(frozen=True)
class Written:
    of: Sentence
    words: str


@dataclass(frozen=True)
class Question:
    about: Sentence


@dataclass(frozen=True)
class NotAsked:
    last: Written | None


@dataclass(frozen=True)
class OnItsWay:
    last: Written | None
    question: Question


@dataclass(frozen=True)
class CameToNothing:
    last: Written | None
    question: Question


@dataclass(frozen=True)
class WantedAnew:
    last: Written | None
    question: Question


type CaptionNow = NotAsked | OnItsWay | CameToNothing | WantedAnew


@dataclass(frozen=True)
class IsFollowed:
    pass


@dataclass(frozen=True)
class IsSaidAs:
    sentence: Sentence
    into: Language


@dataclass(frozen=True)
class IsWaitedFor:
    question: Question


@dataclass(frozen=True)
class Came:
    about: Sentence
    words: str


@dataclass(frozen=True)
class NothingCame:
    question: Question


@dataclass(frozen=True)
class NothingCameThoughSaid:
    question: Question
    said_now: Sentence


@dataclass(frozen=True)
class NewReadersCame:
    pass


@dataclass(frozen=True)
class ItsTurnWent:
    pass


type _NoAnswer = NothingCame | NothingCameThoughSaid
type CaptionHappening = IsFollowed | IsSaidAs | IsWaitedFor | Came | _NoAnswer | NewReadersCame | ItsTurnWent


def after(caption: CaptionNow | None, happened: CaptionHappening) -> CaptionNow | None:
    then: CaptionNow | None
    match caption:
        case None:
            then = _after_nothing(happened)
        case NotAsked():
            then = _after_not_asked(caption, happened)
        case OnItsWay():
            then = _until_it_comes(caption, happened)
        case CameToNothing():
            then = _after_came_to_nothing(caption, happened)
        case WantedAnew():
            then = _until_it_comes(caption, happened)
    return then


def _after_nothing(happened: CaptionHappening) -> NotAsked | None:
    match happened:
        case IsFollowed():
            return NotAsked(None)
        case (
            IsSaidAs()
            | IsWaitedFor()
            | Came()
            | NothingCame()
            | NothingCameThoughSaid()
            | NewReadersCame()
            | ItsTurnWent()
        ):
            return None


def _after_not_asked(caption: NotAsked, happened: CaptionHappening) -> NotAsked | OnItsWay | None:
    match happened:
        case ItsTurnWent():
            return None
        case IsSaidAs(sentence, into) if sentence.language == into:
            return NotAsked(Written(sentence, sentence.said.words))
        case IsWaitedFor(question) if _is_to_be_asked_for(caption, question.about):
            return OnItsWay(caption.last, question)
        case (
            IsFollowed()
            | IsSaidAs()
            | IsWaitedFor()
            | Came()
            | NothingCame()
            | NothingCameThoughSaid()
            | NewReadersCame()
        ):
            return caption


def _after_came_to_nothing(
    caption: CameToNothing, happened: CaptionHappening
) -> NotAsked | OnItsWay | CameToNothing | WantedAnew | None:
    match happened:
        case NewReadersCame():
            return WantedAnew(caption.last, caption.question)
        case (
            IsFollowed() | IsSaidAs() | IsWaitedFor() | Came() | NothingCame() | NothingCameThoughSaid() | ItsTurnWent()
        ):
            return _until_it_comes(caption, happened)


def _until_it_comes[Asked: OnItsWay | CameToNothing | WantedAnew](
    caption: Asked, happened: CaptionHappening
) -> NotAsked | OnItsWay | CameToNothing | Asked | None:
    match happened:
        case ItsTurnWent():
            return None
        case IsSaidAs() | Came():
            return _there_already(caption.last, caption.question, happened) or caption
        case IsWaitedFor(question) if _is_to_be_asked_for(caption, question.about):
            return OnItsWay(caption.last, question)
        case NothingCameThoughSaid(question, said_now) if (
            question is caption.question and said_now.end == question.about.end
        ):
            return CameToNothing(None, question)
        case NothingCame(question) | NothingCameThoughSaid(question) if question is caption.question:
            return CameToNothing(caption.last, question)
        case IsFollowed() | IsWaitedFor() | NothingCame() | NothingCameThoughSaid() | NewReadersCame():
            return caption


def _there_already(last: Written | None, question: Question, happened: IsSaidAs | Came) -> NotAsked | None:
    match happened:
        case IsSaidAs(sentence, into) if sentence.language == into:
            return NotAsked(Written(sentence, sentence.said.words))
        case IsSaidAs(sentence) if last is not None and last.of.same_words_as(sentence):
            return NotAsked(last)
        case Came(about, words) if question.about.same_words_as(about):
            return NotAsked(Written(about, words))
        case IsSaidAs() | Came():
            return None


def _is_of(caption: CaptionNow, sentence: Sentence) -> bool:
    return caption.last is not None and caption.last.of.same_words_as(sentence)


def last_in(caption: CaptionNow) -> Written | None:
    match caption:
        case NotAsked(last) | OnItsWay(last) | CameToNothing(last) | WantedAnew(last):
            return last


def progress_of(caption: CaptionNow, sentence: Sentence) -> Progress:
    if _is_of(caption, sentence):
        return "written"
    return "not_captioned" if _is_given_up_on(caption, sentence) else "on_its_way"


def _is_given_up_on(caption: CaptionNow, sentence: Sentence) -> bool:
    match caption:
        case CameToNothing(question=Question(about)):
            return about.same_words_as(sentence) and about.end == sentence.end
        case NotAsked() | OnItsWay() | WantedAnew():
            return False


def asks(caption: CaptionNow | None, question: Question) -> bool:
    match caption:
        case OnItsWay(question=asked):
            return asked is question
        case None | NotAsked() | CameToNothing() | WantedAnew():
            return False


def is_coming(caption: CaptionNow, sentence: Sentence) -> bool:
    match caption:
        case OnItsWay(question=Question(about)):
            return about.same_words_as(sentence)
        case NotAsked() | CameToNothing() | WantedAnew():
            return False


def _is_to_be_asked_for(caption: CaptionNow, sentence: Sentence) -> bool:
    is_settled = _is_of(caption, sentence) or _is_given_up_on(caption, sentence)
    return not is_settled and not is_coming(caption, sentence)
