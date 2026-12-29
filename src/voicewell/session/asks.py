from collections.abc import Callable, Sequence
from typing import Protocol

from voicewell.session.listener import Heard, HeardAs
from voicewell.session.writer import ToRead, ToTranslate
from voicewell.shared.desk_link import EnrolledVoice, VoiceAnswer, VoiceId
from voicewell.shared.languages import Language
from voicewell.shared.tasks import Failed

__all__ = ["Asks", "ItsSession", "in_time"]

_LATE_AFTER_SECONDS = 8.0


class Asks(Protocol):
    def readings(
        self, request: ToRead, then: Callable[[tuple[str, ...] | Failed], None], *, if_late: Callable[[], None]
    ) -> None: ...

    def judged(
        self,
        heard: Heard,
        readings: Sequence[str],
        *,
        language: Language,
        then: Callable[[Sequence[HeardAs] | Failed], None],
    ) -> None: ...

    def translated(
        self, request: ToTranslate, then: Callable[[str | Failed], None], *, if_late: Callable[[], None]
    ) -> None: ...

    def keep_voice(self, voice: EnrolledVoice, then: Callable[[VoiceAnswer | Failed], None]) -> None: ...

    def forget_voice(self, voice_id: VoiceId, then: Callable[[VoiceAnswer | Failed], None]) -> None: ...

    def new_voice_id(self) -> VoiceId: ...

    def after(self, seconds: float, then: Callable[[], None]) -> Callable[[], object]: ...

    def leave(self) -> None: ...


class ItsSession(Protocol):
    @property
    def is_over(self) -> bool: ...

    @property
    def voices_read(self) -> bool: ...

    def end(self) -> None: ...


def in_time[Answer](
    then: Callable[[Answer], None],
    *,
    if_late: Callable[[], None],
    after: Callable[[float, Callable[[], None]], Callable[[], object]],
) -> Callable[[Answer], None]:
    no_longer_late = after(_LATE_AFTER_SECONDS, if_late)

    def answered(answer: Answer) -> None:
        no_longer_late()
        then(answer)

    return answered
