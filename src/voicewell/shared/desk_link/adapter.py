import logging
from collections.abc import Callable
from datetime import timedelta

import httpx2

from voicewell.shared.desk_link import (
    SESSION_PATH,
    EnrolledVoice,
    ForgetVoice,
    FromSession,
    KeepVoice,
    Orders,
    ReadVoices,
    SessionNow,
    SessionOrder,
    VoiceAnswer,
    VoiceId,
)
from voicewell.shared.desk_link.voices import KeptVoice, standing_told, voices_told
from voicewell.shared.tasks import Failed
from voicewell.shared.web import Site, Text, key_header
from voicewell.shared.wire import Unread, kind_of, read_any_version, written

log = logging.getLogger(__name__)

_ANSWERS_WITHIN = timedelta(seconds=10)


class FrontDeskOverTheWeb:
    def __init__(self, order: SessionOrder, made: Callable[[], httpx2.AsyncBaseTransport]) -> None:
        self._front_desk = Site(order.front_desk_address, made, key_header(order.session_secret), _ANSWERS_WITHIN)
        self._versions: dict[VoiceId, int] = {}
        self._unanswered: dict[VoiceId, list[EnrolledVoice]] = {}

    async def call_in(self, now: SessionNow) -> Orders | Failed:
        return await self._asked(now, lambda answer: read_any_version(answer, Orders))

    async def voices(self) -> tuple[EnrolledVoice, ...] | Failed:
        voices = await self._asked(ReadVoices(), voices_told)
        return voices if isinstance(voices, Failed) else tuple(self._known(kept) for kept in voices)

    async def keep_voice(self, voice: EnrolledVoice) -> VoiceAnswer | Failed:
        answer = await self._changed(voice.id, lambda version: KeepVoice(voice, version))
        if isinstance(answer, Failed):
            self._unanswered.setdefault(voice.id, []).append(voice)
        return answer

    async def forget_voice(self, voice_id: VoiceId) -> VoiceAnswer | Failed:
        return await self._changed(voice_id, lambda version: ForgetVoice(voice_id, version))

    async def _changed(
        self, voice_id: VoiceId, change: Callable[[int | None], KeepVoice | ForgetVoice]
    ) -> VoiceAnswer | Failed:
        answer = await self._asked(change(self._versions.get(voice_id)), standing_told)
        if isinstance(answer, KeptVoice) and answer.voice in self._unanswered.get(voice_id, ()):
            answer = await self._asked(change(answer.version), standing_told)
        if isinstance(answer, Failed):
            return answer
        self._unanswered.pop(voice_id, None)
        return self._known(answer) if isinstance(answer, KeptVoice) else "forgotten"

    def _known(self, kept: KeptVoice) -> EnrolledVoice:
        self._versions[kept.voice.id] = kept.version
        return kept.voice

    async def _asked[Answer](self, said: FromSession, read: Callable[[Unread], Answer]) -> Answer | Failed:
        try:
            return read(await self._front_desk.post(SESSION_PATH, Text(written(said))))
        except (httpx2.HTTPError, ValueError) as wrong:
            if not isinstance(wrong, httpx2.TransportError):
                log.warning("The Front desk didn't answer %s: %s", kind_of(type(said)), wrong)
            return Failed()
