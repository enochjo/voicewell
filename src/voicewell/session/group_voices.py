import asyncio
import logging
from collections.abc import Callable, Mapping, Sequence

from voicewell.shared.clock import Clock
from voicewell.shared.desk_link import EnrolledVoice, FrontDesk, VoiceForgotten, VoiceId
from voicewell.shared.tasks import started

log = logging.getLogger(__name__)

_SAVE_AGAIN_SECONDS = 5


class GroupVoices:
    def __init__(
        self,
        front_desk: FrontDesk,
        clock: Clock,
        changed_elsewhere: Callable[[VoiceId, EnrolledVoice | None], None],
    ) -> None:
        self._front_desk = front_desk
        self._clock = clock
        self._changed_elsewhere = changed_elsewhere
        self._read = False
        self._remembered: dict[VoiceId, EnrolledVoice] = {}
        self._unsaved: set[VoiceId] = set()
        self._saving: asyncio.Task[None] | None = None

    async def read(self) -> Sequence[EnrolledVoice] | None:
        voices = await self._front_desk.voices()
        if voices is None:
            log.error("The Group's Enrolled voices couldn't be read, so none is recognised or remembered")
        else:
            self._read = True
            self._remembered = {voice.id: voice for voice in voices}
        return voices

    def follow(self, remembered: Mapping[VoiceId, EnrolledVoice]) -> None:
        if not self._read:
            return
        self._unsaved |= {voice_id for voice_id, _ in remembered.items() ^ self._remembered.items()}
        self._remembered = dict(remembered)
        if self._unsaved and (self._saving is None or self._saving.done()):
            self._saving = started(self._save())

    async def saved(self) -> None:
        if self._saving is not None:
            await self._saving

    async def _save(self) -> None:
        while self._unsaved:
            voice_id = self._unsaved.pop()
            voice = self._remembered.get(voice_id)
            asked = VoiceForgotten() if voice is None else voice
            answer = await (
                self._front_desk.forget_voice(voice_id) if voice is None else self._front_desk.keep_voice(voice)
            )
            if answer is None:
                self._unsaved.add(voice_id)
                await self._clock.sleep(_SAVE_AGAIN_SECONDS)
            elif answer != asked:
                self._unsaved.discard(voice_id)
                self._took_over(voice_id, None if isinstance(answer, VoiceForgotten) else answer)

    def _took_over(self, voice_id: VoiceId, voice: EnrolledVoice | None) -> None:
        self._remembered.pop(voice_id, None)
        if voice is not None:
            self._remembered[voice_id] = voice
        self._changed_elsewhere(voice_id, voice)
