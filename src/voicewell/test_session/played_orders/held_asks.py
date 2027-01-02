import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from functools import partial

from voicewell.session.asks import in_time
from voicewell.session.ids import PhraseId
from voicewell.session.listener import Heard, HeardAs
from voicewell.session.messages import Words, plain, sure
from voicewell.session.writer import ToRead, ToTranslate
from voicewell.shared.desk_link import EnrolledVoice, VoiceForgotten, VoiceId
from voicewell.shared.languages import LanguageCode, SpokenLanguage
from voicewell.test_session.played_orders.events import (
    Forgetting,
    How,
    JudgingOf,
    KeepingOf,
    Question,
    ReadingOf,
    TranslationOf,
)

NAME_ELSEWHERE = "Rob"
MADE_UP = "joint"
KOREAN_FOR: Mapping[str, str] = {"point": "요점", "place": "장소", "and": "또"}
_GOES_ON = ("and", KOREAN_FOR["and"])
NUMBERED = re.compile(r"(\w+) (\d+)\.?")


class Asked:
    def __init__(self, question: Question, may_answer: Mapping[How, Callable[[], None]]) -> None:
        self.question = question
        self.may_answer = may_answer
        self.seconds = 0.0


class _Timer:
    def __init__(self, seconds: float, then: Callable[[], None]) -> None:
        self.left = seconds
        self.then = then

    def pass_time(self, seconds: float) -> None:
        self.left -= seconds


class HeldAsks:
    def __init__(self, *, has_a_writer: bool) -> None:
        self.writer = self if has_a_writer else None
        self.held: list[Asked] = []
        self.kept: dict[VoiceId, EnrolledVoice] = {}
        self._timers: list[_Timer] = []
        self._limits: list[Callable[[], object]] = []

    def readings(
        self, request: ToRead, then: Callable[[tuple[str, ...] | None], None], *, if_late: Callable[[], None]
    ) -> Callable[[], object]:
        likeliest = request.hearings[-1]
        return in_time(
            lambda answered: self._hold(
                ReadingOf(_newest_in(likeliest), likeliest),
                {
                    "confirms the words": partial(answered, (read_as(likeliest, "confirms the words"),)),
                    "finds other words": partial(answered, (read_as(likeliest, "finds other words"),)),
                    "finds no words": partial(answered, ()),
                    "fails": partial(answered, None),
                },
            ),
            then,
            if_late=if_late,
            after=self._limit,
        )

    def judged(
        self,
        _heard: Heard,
        readings: Sequence[str],
        *,
        language: SpokenLanguage,
        then: Callable[[Sequence[HeardAs] | None], None],
    ) -> None:
        self._hold(
            JudgingOf(_newest_in(readings[0]), readings[0]),
            {
                "is judged": partial(then, [HeardAs(language, words, 0.0, frozenset()) for words in readings]),
                "fails": partial(then, None),
            },
        )

    def translated(
        self, request: ToTranslate, then: Callable[[Words | None], None], *, if_late: Callable[[], None]
    ) -> Callable[[], object]:
        words = plain(request.words)
        return in_time(
            lambda answered: self._hold(
                TranslationOf(words, request.into),
                {
                    "is translated": partial(answered, sure(translated(words, into=request.into))),
                    "fails": partial(answered, None),
                },
            ),
            then,
            if_late=if_late,
            after=self._limit,
        )

    def keep_voice(self, voice: EnrolledVoice, then: Callable[[EnrolledVoice | VoiceForgotten | None], None]) -> None:
        def kept_as(name: str) -> None:
            self.kept[voice.id] = replace(voice, name=name)
            then(self.kept[voice.id])

        self._hold(
            KeepingOf(voice.name),
            {
                "is kept": partial(kept_as, voice.name),
                "was renamed elsewhere": partial(kept_as, NAME_ELSEWHERE),
                "fails": partial(then, None),
            },
        )

    def forget_voice(self, voice_id: VoiceId, then: Callable[[EnrolledVoice | VoiceForgotten | None], None]) -> None:
        def forgotten() -> None:
            self.kept.pop(voice_id, None)
            then(VoiceForgotten())

        self._hold(Forgetting(), {"is forgotten": forgotten, "fails": partial(then, None)})

    def after(self, seconds: float, then: Callable[[], None]) -> Callable[[], object]:
        timer = _Timer(seconds, then)
        self._timers.append(timer)
        return partial(self._stop, timer)

    def _limit(self, seconds: float, then: Callable[[], None]) -> Callable[[], object]:
        stop = self.after(seconds, then)
        self._limits.append(stop)
        return stop

    def leave(self) -> None:
        self.held = [each for each in self.held if isinstance(each.question, KeepingOf | Forgetting)]
        for stop in self._limits:
            stop()

    @property
    def moments(self) -> Sequence[float]:
        return [timer.left for timer in self._timers]

    def pass_time(self, seconds: float) -> None:
        for held in self.held:
            held.seconds += seconds
        for timer in self._timers:
            timer.pass_time(seconds)
        for timer in [timer for timer in self._timers if timer.left <= 0]:
            if timer in self._timers:
                self._timers.remove(timer)
                timer.then()

    def _stop(self, timer: _Timer) -> None:
        if timer in self._timers:
            self._timers.remove(timer)

    def _hold(self, question: Question, may_answer: Mapping[How, Callable[[], None]]) -> Callable[[], object]:
        asked = Asked(question, may_answer)
        self.held.append(asked)
        return partial(self._let_go, asked)

    def _let_go(self, asked: Asked) -> None:
        if asked in self.held:
            self.held.remove(asked)


def translated(words: str, *, into: LanguageCode) -> str:
    return f"[{into}] {words}"


def read_as(words: str, how: How) -> str:
    if how == "finds other words":
        return " ".join(f"{MADE_UP} {phrase}" for _, phrase in NUMBERED.findall(words))
    return " ".join(
        f"{word} {phrase}" if word in _GOES_ON else f"{word.capitalize()} {phrase}."
        for word, phrase in NUMBERED.findall(words)
    )


def phrases_in(words: str) -> Mapping[PhraseId, str]:
    phrases: dict[PhraseId, str] = {}
    for each in NUMBERED.finditer(words):
        phrase = PhraseId(int(each[2]))
        phrases[phrase] = f"{phrases[phrase]} {each[0]}" if phrase in phrases else each[0]
    return phrases


def _newest_in(words: str) -> PhraseId:
    return [*phrases_in(words)][-1]
