import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass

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
    based_on,
    secret_header,
)
from voicewell.shared.wire import kind_of, read_any_version, written

log = logging.getLogger(__name__)

_ANSWER_SECONDS = 10


@dataclass(frozen=True)
class _VoiceAsked:
    change: VoiceChange
    is_asked_again: bool


class _VoicesAsked:
    def __init__(self) -> None:
        self._as_read = VoicesAsRead()
        self._unanswered: dict[VoiceId, set[EnrolledVoice]] = {}

    def read(self, kept: Sequence[KeptVoice]) -> tuple[EnrolledVoice, ...]:
        return tuple(self._as_read.reads(each.voice.id, each) for each in kept)

    def keeps(self, voice: EnrolledVoice) -> _VoiceAsked:
        return _VoiceAsked(self._as_read.keeps(voice), is_asked_again=False)

    def forgets(self, voice_id: VoiceId) -> _VoiceAsked:
        return _VoiceAsked(self._as_read.forgets(voice_id), is_asked_again=False)

    def answered(
        self, asked: _VoiceAsked, answer: KeptVoice | VoiceForgotten | None
    ) -> _VoiceAsked | EnrolledVoice | VoiceForgotten | None:
        change = asked.change
        if answer is None:
            if isinstance(change, KeepVoice):
                self._unanswered.setdefault(change.voice_id, set()).add(change.voice)
            return None
        if isinstance(answer, KeptVoice) and not asked.is_asked_again and self._is_an_older_change(answer, change):
            return _VoiceAsked(based_on(answer, change), is_asked_again=True)
        self._unanswered.pop(change.voice_id, None)
        return self._as_read.reads(change.voice_id, answer)

    def _is_an_older_change(self, kept: KeptVoice, change: VoiceChange) -> bool:
        ours = self._unanswered.get(change.voice_id, set())
        is_only_repeated = isinstance(change, KeepVoice) and ours == {change.voice}
        return kept.voice in ours and not is_only_repeated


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

    async def _changed(self, asked: _VoiceAsked) -> EnrolledVoice | VoiceForgotten | None:
        while True:
            told = self._voices.answered(asked, await self._asked(asked.change, KeptVoice | VoiceForgotten))
            if not isinstance(told, _VoiceAsked):
                return told
            asked = told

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
