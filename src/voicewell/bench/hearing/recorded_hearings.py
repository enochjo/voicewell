"""Recorded hearings of Test clips, kept on the Home shelf by the audio they heard and how they heard it: hearing a
Test clip to keep one, copying them onto the Mac, and playing it back from the Mac's copy, free."""

import asyncio
import hashlib
import json
import os
from collections.abc import Callable, Iterable
from dataclasses import asdict
from datetime import UTC
from pathlib import Path

from voicewell.bench.hearing.clip_set import TestClip
from voicewell.bubbles.translator import Translator
from voicewell.candidates import TODAY
from voicewell.clock.stepped import SteppedClock
from voicewell.group_voices import GroupVoices
from voicewell.hearing import (
    RECORDED_HEARING_FORMAT,
    HeardWith,
    Listener,
    RecordedHearing,
    RecordingListener,
    Refused,
    Replay,
    Replayed,
    heard_with,
)
from voicewell.hearing.timeline import hearing_times
from voicewell.home_shelf import HomeShelf
from voicewell.played_table import PlayedTable
from voicewell.renting import Card

# A hearing counts as kept once its _HEARD_ON, written last, is.
_HEARINGS = "recorded-hearings/"
_HEARING = ".json.gz"
_HEARD_ON = ".heard-on.json"


class RecordedHearings:
    """The Recorded hearings kept on `shelf` heard as today's build hears with models at `builds`."""

    def __init__(self, shelf: HomeShelf, builds: tuple[str, ...]) -> None:
        self._shelf = shelf
        self._heard_with: HeardWith = heard_with(builds, TODAY.times_heard)

    def hear(self, clip: TestClip, listener: Listener, heard_on: Card) -> None:
        """Hears `clip` through `listener` and keeps its Recorded hearing at once; one already kept of the same audio,
        way and places, on any Card, is never replaced."""
        recording = RecordingListener(listener)
        with hearing_times(TODAY.times_heard):
            # Neither guessing nor the Group's Remembered voices change anything Hearing asks.
            asyncio.run(clip.play(recording, GroupVoices.kept_in_memory(), lambda _: _NEVER_ASKED))
        hearing = RecordedHearing(heard_with(recording.builds, TODAY.times_heard), clip.audio, recording.kept())
        way = _way(hearing.audio, hearing.heard_with)
        name = f"{way}{_fingerprint([[beat.phone, beat.beat, beat.place] for beat in hearing.beats])}"
        if f"{name}{_HEARD_ON}" in self._shelf.names(way):
            return
        self._shelf.put(f"{name}{_HEARING}", hearing.written())
        self._shelf.put(f"{name}{_HEARD_ON}", json.dumps(heard_on.written()).encode())

    def kept_of(self, clips: Iterable[TestClip]) -> frozenset[str]:
        """The name of each of `clips` with a Recorded hearing kept, heard as today's build hears; nothing is
        fetched."""
        kept = {name for name in self._shelf.names(_HEARINGS) if name.endswith(_HEARD_ON)}
        return frozenset(
            clip.name for clip in clips if any(name.startswith(_way(clip.audio, self._heard_with)) for name in kept)
        )

    def copied(self, clips: Iterable[TestClip], on_the_mac: Path) -> frozenset[str]:
        """Copies into `on_the_mac` each Recorded hearing of `clips` kept as today's build hears that it lacks, one
        copied before never fetched again; and the name of each of `clips` with one copied there."""
        clips = tuple(clips)
        for clip in clips:
            way = _way(clip.audio, self._heard_with)
            for name, at in self._shelf.kept_at(way).items():
                if not name.endswith(_HEARD_ON):
                    continue
                kept = name.removesuffix(_HEARD_ON)
                # Named first by when it was kept, so the Mac's copies sort as the Home shelf's do.
                copy = (
                    _on_the_mac(on_the_mac, way)
                    / f"{at.astimezone(UTC):%Y%m%dT%H%M%S%f}-{kept.removeprefix(way)}{_HEARING}"
                )
                if copy.exists():
                    continue
                copy.parent.mkdir(parents=True, exist_ok=True)
                # Written whole under another name first, so readings copying at once, or a crash, leave no half file.
                copying = copy.with_name(f"{copy.name}.copying-{os.getpid()}")
                copying.write_bytes(self._shelf.get(f"{kept}{_HEARING}"))
                copying.rename(copy)
        return frozenset(
            clip.name
            for clip in clips
            if any(_on_the_mac(on_the_mac, _way(clip.audio, self._heard_with)).glob(f"*{_HEARING}"))
        )

    def usable_of(self, clips: Iterable[TestClip], on_the_mac: Path) -> frozenset[str]:
        """The name of each of `clips` with a Recorded hearing kept, heard as today's build hears, that replays; each
        kept one is copied into `on_the_mac` and played back to find out, about 14 s a Test clip on the Mac."""
        clips = tuple(clips)
        kept = self.kept_of(clips)
        copied = self.copied((clip for clip in clips if clip.name in kept), on_the_mac)
        return frozenset(
            clip.name
            for clip in clips
            if clip.name in copied
            and self.played_back(clip, on_the_mac, GroupVoices.kept_in_memory(), lambda _: _NEVER_ASKED)
        )

    def played_back(
        self,
        clip: TestClip,
        on_the_mac: Path,
        voices: GroupVoices,
        translator: Callable[[SteppedClock], Translator],
    ) -> PlayedTable | None:
        """`clip` played back from the oldest hearing copied into `on_the_mac` that replays, so a reading plays the same
        Card's hearing as the readings before it, with each "…" guessed by `translator`; None when none replays."""
        copies = _on_the_mac(on_the_mac, _way(clip.audio, self._heard_with))
        remembered = voices.remembered()
        for copy in sorted(copies.glob(f"*{_HEARING}")):
            replaying = Replay(RecordedHearing.read(copy.read_bytes()))
            with hearing_times(TODAY.times_heard):
                played = asyncio.run(clip.play(replaying, voices, translator))
            match replaying.outcome():
                case Replayed():
                    return played
                case Refused():
                    # A play that refused to replay names nobody for the Group's later sessions.
                    voices.keep(remembered)
        return None


class _NeverAsked:
    """Hearing a Test clip to keep its hearing, nothing is translated and each "…" stays, as Hearing never reads
    what is shown."""

    async def translate(self, asked: object) -> None:
        raise AssertionError("Hearing a Test clip asked for a translation.")

    async def guess(self, asked: object) -> None:
        return None

    async def translate_guess(self, asked: object) -> None:
        raise AssertionError("Hearing a Test clip asked to put a guess into a Reading language.")


_NEVER_ASKED: Translator = _NeverAsked()


def _way(audio: str, heard_with: HeardWith) -> str:
    # Holds the hearing format, so code keeping another format never reads or writes over these hearings.
    return f"{_HEARINGS}{audio}/{_fingerprint([asdict(heard_with), RECORDED_HEARING_FORMAT])}/"


def _on_the_mac(on_the_mac: Path, way: str) -> Path:
    return on_the_mac / way.removeprefix(_HEARINGS)


def _fingerprint(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()
