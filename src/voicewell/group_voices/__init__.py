"""Group voices, one of the eleven modules (ADR 102): one Group's Remembered voices, kept as one file on the Home shelf
and given back (spec #470). It only stores: every rule about who is who is the Transcript's voices part's, and the
Session app hands the set between the two.

A Remembered voice is a Voice name and one pooled Voiceprint, and nothing else: no audio and no words. The Home shelf is
reached through its one port (ADR 150).
"""

import json
from collections.abc import Iterable
from dataclasses import dataclass

from voicewell.hearing import Voiceprint
from voicewell.home_shelf import HomeShelf

__all__ = ["GroupVoices", "RememberedVoice"]

# The Home shelf's folder of every Group's file of Remembered voices.
_FOLDER = "group-voices/"


@dataclass(frozen=True)
class RememberedVoice:
    """One person a Group remembers: their Voice name, and the Voiceprint pooled from their speech."""

    name: str
    voiceprint: Voiceprint


class GroupVoices:
    """One Group's Remembered voices, made by `on_the_home_shelf` or `kept_in_memory`."""

    def __init__(self, file: tuple[HomeShelf, str] | None) -> None:
        # The shelf and the name of the Group's file there, or None for a Group kept only in memory.
        self._file = file
        self._in_memory: tuple[RememberedVoice, ...] = ()

    @classmethod
    def on_the_home_shelf(cls, shelf: HomeShelf, group: str) -> "GroupVoices":
        """The Remembered voices of the Group named `group`, kept on `shelf` as one file of the Group's own."""
        return cls((shelf, f"{_FOLDER}{group}.json"))

    @classmethod
    def kept_in_memory(cls) -> "GroupVoices":
        """The Remembered voices of a Group kept only by whoever holds them, and gone with them: no other program
        reads them."""
        return cls(None)

    def remembered(self) -> tuple[RememberedVoice, ...]:
        """Every Remembered voice of the Group, as last kept, in the order kept; none before the Group's first keep."""
        if self._file is None:
            return self._in_memory
        shelf, file = self._file
        if file not in shelf.names(_FOLDER):
            return ()
        return tuple(
            RememberedVoice(voice["name"], Voiceprint(tuple(voice["voiceprint"])))
            for voice in json.loads(shelf.get(file))
        )

    def keep(self, voices: Iterable[RememberedVoice]) -> None:
        """Keeps `voices` as the Group's whole set of Remembered voices, in order, replacing the set kept before."""
        kept = tuple(voices)
        if self._file is None:
            self._in_memory = kept
            return
        shelf, file = self._file
        written = [{"name": voice.name, "voiceprint": list(voice.voiceprint.values)} for voice in kept]
        shelf.put(file, json.dumps(written).encode())
