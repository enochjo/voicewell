import logging
from collections.abc import Callable, Sequence

import httpx2
from typing_extensions import TypeForm

from voicewell.shared.desk_link import (
    SESSION_PATH,
    EnrolledVoice,
    ForgetVoice,
    FromSession,
    KeepVoice,
    KeptVoice,
    Orders,
    ReadVoices,
    SessionNow,
    SessionOrder,
    VoiceChange,
    VoiceForgotten,
    VoiceId,
    VoicesAsRead,
    VoicesKept,
    based_on,
    secret_header,
)
from voicewell.shared.wire import kind_of, read_any_version, written

log = logging.getLogger(__name__)

_ANSWER_SECONDS = 10


class _VoicesAsked(VoicesAsRead):
    def __init__(self) -> None:
        super().__init__()
        self._unanswered: dict[VoiceId, set[KeepVoice]] = {}

    def read(self, kept: Sequence[KeptVoice]) -> tuple[EnrolledVoice, ...]:
        return tuple(self.reads(each.voice.id, each) for each in kept)

    def answered(
        self, change: VoiceChange, answer: KeptVoice | VoiceForgotten | None
    ) -> VoiceChange | EnrolledVoice | VoiceForgotten | None:
        if answer is None:
            if isinstance(change, KeepVoice):
                self._unanswered.setdefault(change.voice_id, set()).add(change)
            return None
        if isinstance(answer, KeptVoice) and self._may_be_undone(answer, change):
            return based_on(answer, change)
        self._unanswered.pop(change.voice_id, None)
        return self.reads(change.voice_id, answer)

    def _may_be_undone(self, kept: KeptVoice, change: VoiceChange) -> bool:
        is_as_asked = isinstance(change, KeepVoice) and kept.voice == change.voice
        return any(
            unanswered.version == kept.version or (unanswered.voice == kept.voice and not is_as_asked)
            for unanswered in self._unanswered.get(change.voice_id, ())
        )


class FrontDeskOverTheWeb:
    def __init__(self, order: SessionOrder, made: Callable[[], httpx2.AsyncBaseTransport]) -> None:
        self._address = order.front_desk_address
        self._header = secret_header(order.session_secret)
        self._made = made
        self._voices = _VoicesAsked()

    async def call_in(self, now: SessionNow) -> Orders | None:
        return await self._asked(now, Orders)

    async def voices(self) -> tuple[EnrolledVoice, ...] | None:
        answer = await self._asked(ReadVoices(), VoicesKept)
        return None if answer is None else self._voices.read(answer.voices)

    async def keep_voice(self, voice: EnrolledVoice) -> EnrolledVoice | VoiceForgotten | None:
        return await self._changed(self._voices.keeps(voice))

    async def forget_voice(self, voice_id: VoiceId) -> EnrolledVoice | VoiceForgotten | None:
        return await self._changed(self._voices.forgets(voice_id))

    async def _changed(self, change: VoiceChange) -> EnrolledVoice | VoiceForgotten | None:
        while True:
            told = self._voices.answered(change, await self._asked(change, KeptVoice | VoiceForgotten))
            if not isinstance(told, KeepVoice | ForgetVoice):
                return told
            change = told

    async def _asked[Answer](self, said: FromSession, one_of: TypeForm[Answer]) -> Answer | None:
        try:
            async with httpx2.AsyncClient(
                base_url=self._address, headers=self._header, transport=self._made(), timeout=_ANSWER_SECONDS
            ) as client:
                answered = await client.post(SESSION_PATH, content=written(said))
            return read_any_version(answered.raise_for_status().text, one_of)
        except httpx2.TransportError:
            return None
        except (httpx2.HTTPStatusError, ValueError) as wrong:
            log.warning("The Front desk didn't answer %s: %s", kind_of(type(said)), wrong)
            return None
