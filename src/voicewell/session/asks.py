from collections.abc import Callable, Sequence
from typing import Protocol

from voicewell.session.listener import Heard, HeardAs
from voicewell.session.writer import ToRead, ToTranslate
from voicewell.shared.desk_link import EnrolledVoice, VoiceForgotten, VoiceId
from voicewell.shared.languages import LanguageCode

__all__ = ["Asks", "AsksWriter", "ItsSession", "in_time"]

_LATE_AFTER_SECONDS = 8.0


class AsksWriter(Protocol):
    def readings(
        self, request: ToRead, then: Callable[[tuple[str, ...] | None], None], *, if_late: Callable[[], None]
    ) -> Callable[[], object]: ...

    def translated(
        self, request: ToTranslate, then: Callable[[str | None], None], *, if_late: Callable[[], None]
    ) -> Callable[[], object]: ...


class Asks(Protocol):
    @property
    def writer(self) -> AsksWriter | None: ...

    def judged(
        self,
        heard: Heard,
        readings: Sequence[str],
        *,
        language: LanguageCode,
        then: Callable[[Sequence[HeardAs] | None], None],
    ) -> None: ...

    def keep_voice(
        self, voice: EnrolledVoice, then: Callable[[EnrolledVoice | VoiceForgotten | None], None]
    ) -> None: ...

    def forget_voice(
        self, voice_id: VoiceId, then: Callable[[EnrolledVoice | VoiceForgotten | None], None]
    ) -> None: ...

    def after(self, seconds: float, then: Callable[[], None]) -> Callable[[], object]: ...

    def leave(self) -> None: ...


class ItsSession(Protocol):
    @property
    def is_over(self) -> bool: ...

    @property
    def voices_read(self) -> bool: ...

    def end(self) -> None: ...


def in_time[Answer](
    ask: Callable[[Callable[[Answer], None]], Callable[[], object]],
    then: Callable[[Answer], None],
    *,
    if_late: Callable[[], None],
    after: Callable[[float, Callable[[], None]], Callable[[], object]],
) -> Callable[[], object]:
    no_longer_late = after(_LATE_AFTER_SECONDS, if_late)

    def answered(answer: Answer) -> None:
        no_longer_late()
        then(answer)

    stop_asking = ask(answered)

    def withdraw() -> None:
        no_longer_late()
        stop_asking()

    return withdraw
