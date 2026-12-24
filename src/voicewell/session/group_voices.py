"""A Group's Enrolled voices, read at the Front desk as a session starts, and each change to them kept there. Who is who is
the Transcript's to decide. A change made elsewhere, such as forgetting a voice, wins over this session's."""

import asyncio
import logging
from collections.abc import Callable

from voicewell.session.transcript import TranscriptChange
from voicewell.shared.clock import Clock
from voicewell.shared.desk_link import EnrolledVoice, FrontDesk, VoiceForgotten

log = logging.getLogger(__name__)

# How long a change the Front desk didn't answer, as while it restarts, waits before it is tried again, in seconds. An
# unmeasured starting value.
SAVE_AGAIN_SECONDS = 5


class GroupVoices:
    """The Enrolled voices of a session's Group. Each change is saved in the background, the newest to a voice winning, and
    tried again until it is, so nobody waits for it. A voice found changed elsewhere is told to `changed_elsewhere`: its id,
    and it now, or None once forgotten."""

    def __init__(
        self,
        front_desk: FrontDesk,
        clock: Clock,
        changed_elsewhere: Callable[[str, EnrolledVoice | None], None],
    ) -> None:
        self._front_desk = front_desk
        self._clock = clock
        self._changed_elsewhere = changed_elsewhere
        # Whether they were read, as without that a change could overwrite what the Group remembers.
        self._read = False
        # Each change not yet saved, by the voice's id: the voice to keep, or None to forget it.
        self._unsaved: dict[str, EnrolledVoice | None] = {}
        # The save under way or, once done, the last.
        self._saving: asyncio.Task[None] | None = None

    async def read(self) -> tuple[EnrolledVoice, ...] | None:
        """Every Enrolled voice of the Group, as the session starts; or None if they can't be read, and then no change is
        saved, so that voices are known only for as long as the session runs."""
        voices = await self._front_desk.voices()
        if voices is None:
            log.error("The Group's Enrolled voices couldn't be read, so none is recognised or remembered")
        self._read = voices is not None
        return voices

    def follow(self, change: TranscriptChange) -> None:
        """Saves what the Transcript changed of them."""
        if not self._read:
            return
        self._unsaved |= {voice.id: voice for voice in change.keep}
        self._unsaved |= dict.fromkeys(change.forget)
        if self._unsaved and (self._saving is None or self._saving.done()):
            self._saving = asyncio.create_task(self._save())

    async def saved(self) -> None:
        """Returns once every change so far is saved, however many tries that takes."""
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
                # A newer change may have come meanwhile.
                self._unsaved.setdefault(voice_id, voice)
                await self._clock.sleep(SAVE_AGAIN_SECONDS)
            elif answer != asked:
                # What this session changed since was of the voice as it knew it.
                self._unsaved.pop(voice_id, None)
                self._changed_elsewhere(voice_id, None if isinstance(answer, VoiceForgotten) else answer)
