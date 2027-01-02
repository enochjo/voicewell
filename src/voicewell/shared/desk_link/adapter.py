import logging
from collections.abc import Callable, Sequence
from dataclasses import replace
from typing import override

import httpx2
from typing_extensions import TypeForm

from voicewell.shared.desk_link import (
    SESSION_PATH,
    ChangeMark,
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
    secret_header,
)
from voicewell.shared.wire import kind_of, read_any_version, written

log = logging.getLogger(__name__)

_ANSWER_SECONDS = 10


class _VoicesAsked(VoicesAsRead):
    def __init__(self) -> None:
        super().__init__()
        self._unanswered: dict[VoiceId, list[VoiceChange]] = {}

    def read(self, kept: Sequence[KeptVoice]) -> tuple[EnrolledVoice, ...]:
        return tuple(self.reads(each.voice.id, each) for each in kept)

    @override
    def keeps(self, voice: EnrolledVoice) -> KeepVoice:
        newest = next(reversed(self._unanswered.get(voice.id, [])), None)
        return newest if isinstance(newest, KeepVoice) and newest.voice == voice else super().keeps(voice)

    @override
    def forgets(self, voice_id: VoiceId) -> ForgetVoice:
        forgets, unanswered = super().forgets(voice_id), self._unanswered_marks(voice_id)
        return replace(forgets, based_on=unanswered[-1]) if forgets.based_on is None and unanswered else forgets

    def answered(
        self, change: VoiceChange, answer: KeptVoice | VoiceForgotten | None
    ) -> VoiceChange | EnrolledVoice | VoiceForgotten | None:
        if answer is None:
            unanswered = self._unanswered.setdefault(change.voice_id, [])
            if change not in unanswered:
                unanswered.append(change)
            return None
        if isinstance(answer, KeptVoice) and self._is_an_older_change(answer, change):
            return replace(change, based_on=answer.mark)
        self._unanswered.pop(change.voice_id, None)
        return self.reads(change.voice_id, answer)

    def _is_an_older_change(self, kept: KeptVoice, change: VoiceChange) -> bool:
        is_this_change = isinstance(change, KeepVoice) and kept.mark == change.mark
        return not is_this_change and kept.mark in self._unanswered_marks(change.voice_id)

    def _unanswered_marks(self, voice_id: VoiceId) -> Sequence[ChangeMark]:
        return [each.mark for each in self._unanswered.get(voice_id, ()) if isinstance(each, KeepVoice)]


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
