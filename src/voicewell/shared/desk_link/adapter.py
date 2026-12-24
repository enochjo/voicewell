"""A session's end of the link: the Front desk, reached over the web."""

import logging
from collections.abc import Callable
from typing import TYPE_CHECKING

import httpx2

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
    VoiceForgotten,
    VoicesKept,
    secret_header,
)
from voicewell.shared.wire import kind_of, read_any_version, written

if TYPE_CHECKING:
    from typing_extensions import TypeForm

log = logging.getLogger(__name__)

# How long the Front desk is given to answer, in seconds, before it counts as not answering. Guessed.
ANSWER_SECONDS = 10


class FrontDeskOverTheWeb:
    """The Front desk that gave a session its `order`, for that session alone. Each ask goes over a new transport `made`
    for it, so none depends on another: httpx2.AsyncHTTPTransport, but for one in a test that reaches it in memory."""

    def __init__(self, order: SessionOrder, made: Callable[[], httpx2.AsyncBaseTransport]) -> None:
        self._address = order.front_desk_address
        self._header = secret_header(order.session_secret)
        self._made = made
        # The version of each voice as last read or kept here, by its id.
        self._versions: dict[str, int] = {}
        # What each voice, by its id, was asked to be kept as with no answer since, any of which may be how it is kept.
        self._unanswered: dict[str, list[EnrolledVoice]] = {}

    async def call_in(self, now: SessionNow) -> Orders | None:
        return await self._asked(now, Orders)

    async def voices(self) -> tuple[EnrolledVoice, ...] | None:
        answer = await self._asked(ReadVoices(), VoicesKept)
        return None if answer is None else tuple(self._known(kept) for kept in answer.voices)

    async def keep_voice(self, voice: EnrolledVoice) -> EnrolledVoice | VoiceForgotten | None:
        answer = await self._changed(voice.id, lambda version: KeepVoice(voice, version))
        if answer is None:
            self._unanswered.setdefault(voice.id, []).append(voice)
        return answer

    async def forget_voice(self, voice_id: str) -> EnrolledVoice | VoiceForgotten | None:
        return await self._changed(voice_id, lambda version: ForgetVoice(voice_id, version))

    async def _changed(
        self, voice_id: str, change: Callable[[int | None], KeepVoice | ForgetVoice]
    ) -> EnrolledVoice | VoiceForgotten | None:
        answer = await self._asked(change(self._versions.get(voice_id)), KeptVoice | VoiceForgotten)
        if isinstance(answer, KeptVoice) and answer.voice in self._unanswered.get(voice_id, ()):
            # An older ask of this session's was heard, so nobody else changed it, and this change still stands.
            answer = await self._asked(change(answer.version), KeptVoice | VoiceForgotten)
        if answer is None:
            return None
        self._unanswered.pop(voice_id, None)
        return self._known(answer) if isinstance(answer, KeptVoice) else answer

    def _known(self, kept: KeptVoice) -> EnrolledVoice:
        self._versions[kept.voice.id] = kept.version
        return kept.voice

    async def _asked[Answer](self, said: FromSession, one_of: "TypeForm[Answer]") -> Answer | None:
        try:
            async with httpx2.AsyncClient(
                base_url=self._address, headers=self._header, transport=self._made(), timeout=ANSWER_SECONDS
            ) as client:
                answered = await client.post(SESSION_PATH, content=written(said))
            return read_any_version(answered.raise_for_status().text, one_of)
        except httpx2.TransportError:
            # It restarts at each deploy.
            return None
        except (httpx2.HTTPStatusError, ValueError) as wrong:
            log.warning("The Front desk didn't answer %s: %s", kind_of(type(said)), wrong)
            return None
