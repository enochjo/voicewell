import itertools
from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from functools import partial

from voicewell.session.asks import in_time
from voicewell.session.ids import TurnId
from voicewell.session.listener import Heard, HeardAs
from voicewell.session.writer import ToRead, ToTranslate
from voicewell.shared.desk_link import EnrolledVoice, VoiceAnswer, VoiceId
from voicewell.shared.languages import Language
from voicewell.shared.tasks import Failed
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
    def __init__(self) -> None:
        self.held: list[Asked] = []
        self.kept: dict[VoiceId, EnrolledVoice] = {}
        self._said_in: dict[str, TurnId] = {}
        self._timers: list[_Timer] = []
        self._limits: list[Callable[[], object]] = []
        self._new_voices = itertools.count(1)

    def are_words_of(self, turn: TurnId, words: str) -> None:
        self._said_in[words] = turn

    def readings(
        self, request: ToRead, then: Callable[[tuple[str, ...] | Failed], None], *, if_late: Callable[[], None]
    ) -> None:
        likeliest = request.hearings[-1]
        other, turn = likeliest.replace("point", "joint"), self._said_in[likeliest]
        self.are_words_of(turn, other)
        answered = in_time(then, if_late=if_late, after=self._limit)
        self._hold(
            ReadingOf(turn, likeliest),
            {
                "confirms the words": partial(answered, (likeliest,)),
                "finds other words": partial(answered, (other,)),
                "finds no words": partial(answered, ()),
                "fails": partial(answered, Failed()),
            },
        )

    def judged(
        self,
        _heard: Heard,
        readings: Sequence[str],
        *,
        language: Language,
        then: Callable[[Sequence[HeardAs] | Failed], None],
    ) -> None:
        self._hold(
            JudgingOf(self._said_in[readings[0]], readings[0]),
            {
                "is judged": partial(then, [HeardAs(language, words, 0.0) for words in readings]),
                "fails": partial(then, Failed()),
            },
        )

    def translated(
        self, request: ToTranslate, then: Callable[[str | Failed], None], *, if_late: Callable[[], None]
    ) -> None:
        words = request.said.words
        answered = in_time(then, if_late=if_late, after=self._limit)
        self._hold(
            TranslationOf(self._said_in[words], words, request.into),
            {
                "is translated": partial(answered, translated(words, into=request.into)),
                "fails": partial(answered, Failed()),
            },
        )

    def keep_voice(self, voice: EnrolledVoice, then: Callable[[VoiceAnswer | Failed], None]) -> None:
        def kept_as(name: str) -> None:
            self.kept[voice.id] = replace(voice, name=name)
            then(self.kept[voice.id])

        self._hold(
            KeepingOf(voice.name),
            {
                "is kept": partial(kept_as, voice.name),
                "was renamed elsewhere": partial(kept_as, NAME_ELSEWHERE),
                "fails": partial(then, Failed()),
            },
        )

    def forget_voice(self, voice_id: VoiceId, then: Callable[[VoiceAnswer | Failed], None]) -> None:
        def forgotten() -> None:
            self.kept.pop(voice_id, None)
            then("forgotten")

        self._hold(Forgetting(), {"is forgotten": forgotten, "fails": partial(then, Failed())})

    def new_voice_id(self) -> VoiceId:
        return VoiceId(f"voice {next(self._new_voices)}")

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

    def _hold(self, question: Question, may_answer: Mapping[How, Callable[[], None]]) -> None:
        self.held.append(Asked(question, may_answer))


def translated(words: str, *, into: Language) -> str:
    return f"[{into}] {words}"
