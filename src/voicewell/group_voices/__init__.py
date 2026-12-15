"""Group voices: one Group's Remembered voices, each kept as its own file on the Home shelf and given back. It only
stores; who is who is the Transcript's to decide. A Remembered voice is a Voice name and one pooled Voiceprint, and
nothing else: no audio and no words. A change made elsewhere since a voice was read, such as forgetting it, wins over
this holder's, which follows it."""

import asyncio
import json
import logging
from collections.abc import Callable
from dataclasses import dataclass

from voicewell.hearing import Voiceprint
from voicewell.home_shelf import HomeShelf

__all__ = ["GroupVoices", "RememberedVoice", "groups"]

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class RememberedVoice:
    """One person a Group remembers, by the voice's own permanent `id`: their Voice name, and the Voiceprint pooled
    from their speech."""

    id: str
    name: str
    voiceprint: Voiceprint


def groups(shelf: HomeShelf) -> list[str]:
    """The permanent id of every Group with a Remembered voice kept on `shelf`, sorted."""
    return sorted({name.split("/", 1)[0] for name in shelf.names("")})


class GroupVoices:
    """One Group's Remembered voices, made by `on_the_home_shelf` or `kept_in_memory`. Each change is saved in the
    background, the newest change to a voice winning, so the holder never waits on the Home shelf."""

    def __init__(self, folder: tuple[HomeShelf, str] | None) -> None:
        # The shelf and the Group's folder there, or None for a Group kept only in memory.
        self._folder = folder
        self._in_memory: dict[str, RememberedVoice] = {}
        # Each voice's file as last read or saved, by its id: the version of that keep.
        self._versions: dict[str, str] = {}
        # The voices forgotten elsewhere since read, which this holder no longer keeps.
        self._gone: set[str] = set()
        # Told of each voice a save finds changed elsewhere, once read.
        self._changed_elsewhere: Callable[[str, RememberedVoice | None], None] = lambda _id, _voice: None
        # Each change not yet saved, by the voice's id: the voice to keep, or None to forget it.
        self._unsaved: dict[str, RememberedVoice | None] = {}
        self._saving: asyncio.Task[None] | None = None

    @classmethod
    def on_the_home_shelf(cls, shelf: HomeShelf, group: str) -> "GroupVoices":
        """The Remembered voices of the Group whose permanent id is `group`, kept on `shelf` in a folder of its own."""
        return cls((shelf, f"{group}/"))

    @classmethod
    def kept_in_memory(cls) -> "GroupVoices":
        """The Remembered voices of a Group kept only by whoever holds them, and gone with them: no other program
        reads them."""
        return cls(None)

    def read(
        self, changed_elsewhere: Callable[[str, RememberedVoice | None], None]
    ) -> tuple[RememberedVoice, ...] | None:
        """Every Remembered voice of the Group now, or None if they can't be read, then kept only in memory from none.
        Each voice a save later finds changed elsewhere is told to `changed_elsewhere`: its id, and it now or None."""
        self._changed_elsewhere = changed_elsewhere
        if self._folder is None:
            return tuple(self._in_memory.values())
        shelf, folder = self._folder
        try:
            voices = tuple(self._read_one(shelf, folder, name.removeprefix(folder)) for name in shelf.names(folder))
        except Exception:
            log.exception("The Group's Remembered voices couldn't be read, so they are kept only in memory")
            self._folder = None
            return None
        return voices

    def keep(self, voice: RememberedVoice) -> None:
        """Keeps `voice`, a new Remembered voice or a change to one, by its id. Call it with an event loop running."""
        self._changed(voice.id, voice)

    def forget(self, voice_id: str) -> None:
        """Forgets the Remembered voice whose id is `voice_id`. Call it with an event loop running."""
        self._changed(voice_id, None)

    async def saved(self) -> None:
        """Returns once every change so far is saved, or failed to save and was logged, to be tried again with the
        next change."""
        while self._saving is not None:
            await self._saving

    def _changed(self, voice_id: str, change: RememberedVoice | None) -> None:
        if self._folder is None:
            if change is None:
                self._in_memory.pop(voice_id, None)
            else:
                self._in_memory[voice_id] = change
            return
        self._unsaved[voice_id] = change
        if self._saving is None:
            self._saving = asyncio.get_running_loop().create_task(self._save(*self._folder))

    async def _save(self, shelf: HomeShelf, folder: str) -> None:
        """Saves each unsaved change, until none is left or one fails, which stays unsaved."""
        try:
            while self._unsaved:
                voice_id, change = next(iter(self._unsaved.items()))
                del self._unsaved[voice_id]
                try:
                    found = await asyncio.to_thread(self._save_one, shelf, folder, voice_id, change)
                except Exception:
                    log.exception("A change to a Remembered voice couldn't be saved; the next change tries again")
                    self._unsaved.setdefault(voice_id, change)
                    return
                if found is not None:
                    self._changed_elsewhere(voice_id, found.voice)
        finally:
            self._saving = None

    def _save_one(
        self, shelf: HomeShelf, folder: str, voice_id: str, change: RememberedVoice | None
    ) -> "_FoundElsewhere | None":
        """Saves one voice's `change` in `folder`, unless it was changed elsewhere since read: then the voice as found."""
        if voice_id in self._gone:
            return None
        file = folder + voice_id
        version = self._versions.get(voice_id)
        if change is None:
            if version is not None:
                shelf.delete(file, version)
                del self._versions[voice_id]
            return None
        content = json.dumps({"name": change.name, "voiceprint": list(change.voiceprint.values)}).encode()
        saved = shelf.create(file, content) if version is None else shelf.replace(file, content, version)
        if saved is not None:
            self._versions[voice_id] = saved
            return None
        if file not in shelf.names(folder):
            self._gone.add(voice_id)
            return _FoundElsewhere(None)
        return _FoundElsewhere(self._read_one(shelf, folder, voice_id))

    def _read_one(self, shelf: HomeShelf, folder: str, voice_id: str) -> RememberedVoice:
        """The Remembered voice whose id is `voice_id`, as kept in `folder` now, noting the version read."""
        kept = shelf.get(folder + voice_id)
        stored = json.loads(kept.content)
        self._versions[voice_id] = kept.version
        return RememberedVoice(voice_id, stored["name"], Voiceprint(tuple(stored["voiceprint"])))


@dataclass(frozen=True)
class _FoundElsewhere:
    """A Remembered voice as a refused save found it, changed elsewhere: `voice` now, or None once forgotten."""

    voice: RememberedVoice | None
