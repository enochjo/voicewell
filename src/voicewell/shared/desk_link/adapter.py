import logging
from collections.abc import Callable
from dataclasses import replace

import httpx2
from typing_extensions import TypeForm

from voicewell.shared.desk_link import (
    SESSION_PATH,
    EnrolledVoice,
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
    secret_header,
)
from voicewell.shared.wire import kind_of, read_any_version, written

log = logging.getLogger(__name__)

_ANSWER_SECONDS = 10


class FrontDeskOverTheWeb:
    def __init__(self, order: SessionOrder, made: Callable[[], httpx2.AsyncBaseTransport]) -> None:
        self._address = order.front_desk_address
        self._header = secret_header(order.session_secret)
        self._made = made
        self._as_read = VoicesAsRead()
        self._unanswered: dict[VoiceId, set[EnrolledVoice]] = {}

    async def call_in(self, now: SessionNow) -> Orders | None:
        return await self._asked(now, Orders)

    async def voices(self) -> tuple[EnrolledVoice, ...] | None:
        answer = await self._asked(ReadVoices(), VoicesKept)
        return None if answer is None else tuple(self._as_read.reads(kept) for kept in answer.voices)

    async def keep_voice(self, voice: EnrolledVoice) -> EnrolledVoice | VoiceForgotten | None:
        answer = await self._changed(self._as_read.keeps(voice))
        if answer is None:
            self._unanswered.setdefault(voice.id, set()).add(voice)
        return answer

    async def forget_voice(self, voice_id: VoiceId) -> EnrolledVoice | VoiceForgotten | None:
        return await self._changed(self._as_read.forgets(voice_id))

    async def _changed(self, change: VoiceChange) -> EnrolledVoice | VoiceForgotten | None:
        answer = await self._asked(change, KeptVoice | VoiceForgotten)
        if isinstance(answer, KeptVoice) and self._is_an_older_change_of_ours(answer.voice, change):
            answer = await self._asked(replace(change, version=answer.version), KeptVoice | VoiceForgotten)
        if answer is None:
            return None
        self._unanswered.pop(change.voice_id, None)
        return self._as_read.reads(answer) if isinstance(answer, KeptVoice) else answer

    def _is_an_older_change_of_ours(self, kept: EnrolledVoice, change: VoiceChange) -> bool:
        ours = self._unanswered.get(change.voice_id, set())
        is_only_asked_again = isinstance(change, KeepVoice) and ours == {change.voice}
        return kept in ours and not is_only_asked_again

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
