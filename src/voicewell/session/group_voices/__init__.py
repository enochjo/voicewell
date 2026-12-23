"""Group voices: one Group's Enrolled voices, each kept as its own file in the Group's folder and given back. It only
stores; who is who is the Transcript's to decide. A Enrolled voice is a Voice name and one pooled Voiceprint, and
nothing else: no audio and no words. A change made elsewhere since a voice was read, such as forgetting it, wins over
this holder's, which follows it."""

import asyncio
import json
import logging
from collections.abc import Callable
from dataclasses import dataclass

from voicewell.session.hearing import Voiceprint
from voicewell.shared.clock import Clock
from voicewell.shared.home_shelf import Kept
from voicewell.shared.voice_files import VoiceFiles

__all__ = ["GroupVoices", "EnrolledVoice"]

log = logging.getLogger(__name__)

# How long a save that failed, as while the Front desk is unreachable, waits before it is tried again, in seconds. An
# unmeasured starting value.
SAVE_AGAIN_SECONDS = 5


@dataclass(frozen=True)
class EnrolledVoice:
    """One person a Group remembers, by the voice's own permanent `id`: their Voice name, and the Voiceprint pooled
    from their speech."""

    id: str
    name: str
    voiceprint: Voiceprint


class GroupVoices:
    """One Group's Enrolled voices, made by `kept_in` or `kept_in_memory`. Each change is saved in the background, the
    newest change to a voice winning, tried again until it is saved, so the holder never waits on the store."""

    def __init__(self, store: tuple[VoiceFiles, Clock] | None) -> None:
        # The Group's store, and the clock its failed saves wait on, or None for a Group kept only in memory.
        self._store = store
        self._in_memory: dict[str, EnrolledVoice] = {}
        # Each voice's file as last read or saved, by its id: the version of that keep.
        self._versions: dict[str, str] = {}
        # The voices forgotten elsewhere since read, which this holder no longer keeps.
        self._gone: set[str] = set()
        # Told of each voice a save finds changed elsewhere, once read.
        self._changed_elsewhere: Callable[[str, EnrolledVoice | None], None] = lambda _id, _voice: None
        # Each change not yet saved, by the voice's id: the voice to keep, or None to forget it.
        self._unsaved: dict[str, EnrolledVoice | None] = {}
        # The save under way or, once done, the last.
        self._saving: asyncio.Task[None] | None = None

    @classmethod
    def kept_in(cls, store: VoiceFiles, clock: Clock) -> "GroupVoices":
        """The Enrolled voices of the Group whose store is `store`, a failed save tried again after a wait on `clock`."""
        return cls((store, clock))

    @classmethod
    def kept_in_memory(cls) -> "GroupVoices":
        """The Enrolled voices of a Group kept only by whoever holds them, and gone with them: no other program
        reads them."""
        return cls(None)

    def read(self, changed_elsewhere: Callable[[str, EnrolledVoice | None], None]) -> tuple[EnrolledVoice, ...] | None:
        """Every Enrolled voice of the Group now, or None if they can't be read, then kept only in memory from none.
        Each voice a save later finds changed elsewhere is told to `changed_elsewhere`: its id, and it now or None."""
        self._changed_elsewhere = changed_elsewhere
        if self._store is None:
            return tuple(self._in_memory.values())
        store, _clock = self._store
        try:
            kept = store.every()
        except Exception:
            log.exception("The Group's Enrolled voices couldn't be read, so they are kept only in memory")
            self._store = None
            return None
        return tuple(self._noted(voice_id, each) for voice_id, each in kept.items())

    def keep(self, voice: EnrolledVoice) -> None:
        """Keeps `voice`, a new Enrolled voice or a change to one, by its id. Call it with an event loop running."""
        self._changed(voice.id, voice)

    def forget(self, voice_id: str) -> None:
        """Forgets the Enrolled voice whose id is `voice_id`. Call it with an event loop running."""
        self._changed(voice_id, None)

    async def saved(self) -> None:
        """Returns once every change so far is saved, however many tries that takes. Fails if saving the last did."""
        if self._saving is not None:
            await self._saving

    def _changed(self, voice_id: str, change: EnrolledVoice | None) -> None:
        if self._store is None:
            if change is None:
                self._in_memory.pop(voice_id, None)
            else:
                self._in_memory[voice_id] = change
            return
        self._unsaved[voice_id] = change
        if self._saving is None or self._saving.done():
            self._saving = asyncio.get_running_loop().create_task(self._save(*self._store))

    async def _save(self, store: VoiceFiles, clock: Clock) -> None:
        """Saves each unsaved change until none is left, waiting after each that fails, which stays unsaved."""
        while self._unsaved:
            voice_id, change = next(iter(self._unsaved.items()))
            del self._unsaved[voice_id]
            try:
                found = await asyncio.to_thread(self._save_one, store, voice_id, change)
            except Exception:
                log.exception("A change to a Enrolled voice couldn't be saved; it is tried again shortly")
                self._unsaved.setdefault(voice_id, change)
                await clock.sleep(SAVE_AGAIN_SECONDS)
                continue
            if found is not None:
                self._changed_elsewhere(voice_id, found.voice)

    def _save_one(self, store: VoiceFiles, voice_id: str, change: EnrolledVoice | None) -> "_FoundElsewhere | None":
        """Saves one voice's `change` in `store`, unless it was changed elsewhere since read: then the voice as found."""
        if voice_id in self._gone:
            return None
        version = self._versions.get(voice_id)
        if change is None:
            if version is not None:
                store.delete(voice_id, version)
                del self._versions[voice_id]
            return None
        content = json.dumps({"name": change.name, "voiceprint": list(change.voiceprint.values)}).encode()
        saved = store.create(voice_id, content) if version is None else store.replace(voice_id, content, version)
        if saved is not None:
            self._versions[voice_id] = saved
            return None
        found = store.every().get(voice_id)
        if found is None:
            self._gone.add(voice_id)
            return _FoundElsewhere(None)
        return _FoundElsewhere(self._noted(voice_id, found))

    def _noted(self, voice_id: str, kept: Kept) -> EnrolledVoice:
        """The Enrolled voice whose id is `voice_id`, as `kept`, noting the version read."""
        stored = json.loads(kept.content)
        self._versions[voice_id] = kept.version
        return EnrolledVoice(voice_id, stored["name"], Voiceprint(tuple(stored["voiceprint"])))


@dataclass(frozen=True)
class _FoundElsewhere:
    """A Enrolled voice as a refused save found it, changed elsewhere: `voice` now, or None once forgotten."""

    voice: EnrolledVoice | None
