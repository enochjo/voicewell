import asyncio
import logging
from collections.abc import Callable, Sequence

from voicewell.session.transcript import TranscriptChange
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
        self._unsaved: dict[VoiceId, EnrolledVoice | None] = {}
        self._saving: asyncio.Task[None] | None = None

    async def read(self) -> Sequence[EnrolledVoice] | None:
        voices = await self._front_desk.voices()
        if voices is None:
            log.error("The Group's Enrolled voices couldn't be read, so none is recognised or remembered")
        self._read = voices is not None
        return voices

    def follow(self, change: TranscriptChange) -> None:
        if not self._read:
            return
        self._unsaved |= {voice.id: voice for voice in change.keep}
        self._unsaved |= dict.fromkeys(change.forget)
        if self._unsaved and (self._saving is None or self._saving.done()):
            self._saving = started(self._save())

    async def saved(self) -> None:
        if self._saving is not None:
            await self._saving

    async def _save(self) -> None:
        while self._unsaved:
            voice_id, voice = next(iter(self._unsaved.items()))
            del self._unsaved[voice_id]
            asked = VoiceForgotten() if voice is None else voice
            answer = await (
                self._front_desk.forget_voice(voice_id) if voice is None else self._front_desk.keep_voice(voice)
            )
            if answer is None:
                self._unsaved.setdefault(voice_id, voice)
                await self._clock.sleep(_SAVE_AGAIN_SECONDS)
            elif answer != asked:
                self._unsaved.pop(voice_id, None)
                self._changed_elsewhere(voice_id, None if isinstance(answer, VoiceForgotten) else answer)
