"""Recorded hearings of Test clips, kept on the Home shelf by the audio they heard and how they heard it: hearing a
Test clip to keep one, copying them onto the Mac, and playing it back from the Mac's copy, free."""

import asyncio
import contextlib
import hashlib
import json
import os
import re
from collections.abc import Callable, Iterable
from dataclasses import asdict
from datetime import UTC
from pathlib import Path

from voicewell.bench.language_material import HEARD_BEFORE_NAMED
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
            asyncio.run(
                clip.play(recording, GroupVoices.kept_in_memory(), lambda _: _NEVER_ASKED, clip.spoken_languages)
            )
        hearing = RecordedHearing(heard_with(recording.builds, TODAY.times_heard), clip.audio, recording.kept())
        way = _way(clip, hearing.heard_with)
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
            clip.name for clip in clips if any(name.startswith(_way(clip, self._heard_with)) for name in kept)
        )

    def copied(self, clips: Iterable[TestClip], on_the_mac: Path) -> frozenset[str]:
        """Copies into `on_the_mac` each Recorded hearing of `clips` kept as today's build hears that it lacks, one
        copied before never fetched again; and the name of each of `clips` with one copied there."""
        clips = tuple(clips)
        for clip in clips:
            way = _way(clip, self._heard_with)
            for name, at in self._shelf.kept_at(way).items():
                if not name.endswith(_HEARD_ON):
                    continue
                kept = name.removesuffix(_HEARD_ON)
                # Named first by when it was kept, so the Mac's copies sort as the Home shelf's do.
                copy = (
                    _on_the_mac(on_the_mac, way)
                    / f"{at.astimezone(UTC):%Y%m%dT%H%M%S%f}-{kept.removeprefix(way)}{_HEARING}"
                )
                # One copied before is found by its name after when it was kept, which a hearing kept again changes.
                if copy.exists() or any(copy.parent.glob(f"*-{kept.removeprefix(way)}{_HEARING}")):
                    continue
                copy.parent.mkdir(parents=True, exist_ok=True)
                # Written whole under another name first, so readings copying at once, or a crash, leave no half file.
                copying = copy.with_name(f"{copy.name}.copying-{os.getpid()}")
                copying.write_bytes(self._shelf.get(f"{kept}{_HEARING}").content)
                copying.rename(copy)
        return frozenset(
            clip.name
            for clip in clips
            if any(_on_the_mac(on_the_mac, _way(clip, self._heard_with)).glob(f"*{_HEARING}"))
        )

    def oldest_copied(self, clip: TestClip, on_the_mac: Path) -> RecordedHearing | None:
        """The oldest Recorded hearing of `clip` copied into `on_the_mac`, as the Bench would try first; None for
        none."""
        copies = sorted(_on_the_mac(on_the_mac, _way(clip, self._heard_with)).glob(f"*{_HEARING}"))
        return RecordedHearing.read(copies[0].read_bytes()) if copies else None

    def usable_of(self, clips: Iterable[TestClip], on_the_mac: Path) -> frozenset[str]:
        """The name of each of `clips` with a Recorded hearing kept, heard as today's build hears, that replays; each
        kept one is copied into `on_the_mac` and played back to find out, about 14 s a Test clip on the Mac."""
        clips = tuple(clips)
        kept = self.kept_of(clips)
        copied = self.copied((clip for clip in clips if clip.name in kept), on_the_mac)
        return frozenset(
            clip.name
            for clip in clips
            if clip.name in copied and self.played_back(clip, on_the_mac, lambda _: _NEVER_ASKED, clip.spoken_languages)
        )

    def played_back(
        self,
        clip: TestClip,
        on_the_mac: Path,
        translator: Callable[[SteppedClock], Translator],
        spoken: tuple[str, ...],
    ) -> PlayedTable | None:
        """`clip` played back, by a Group remembering nobody, from the oldest hearing copied into `on_the_mac` that
        replays, each "…" guessed by `translator`, with the Spoken languages `spoken`; None for none."""
        copies = _on_the_mac(on_the_mac, _way(clip, self._heard_with))
        for copy in sorted(copies.glob(f"*{_HEARING}")):
            replaying = Replay(RecordedHearing.read(copy.read_bytes()))
            with hearing_times(TODAY.times_heard):
                played = asyncio.run(clip.play(replaying, GroupVoices.kept_in_memory(), translator, spoken))
            if isinstance(replaying.outcome(), Replayed):
                return played
        return None


def filed_by_language(shelf: HomeShelf, on_the_mac: Path) -> tuple[int, int]:
    """Files each Recorded hearing kept on `shelf` and copied in `on_the_mac` before filing by spoken language, in what
    was heard then, by the same fingerprint; how many on each. Nothing is heard, nor one filed already touched."""
    # The shelf can't delete, so those kept before stay there, unread; kept in the same order, as the oldest hearing
    # that replays is played.
    filed_as = _filed_as(HEARD_BEFORE_NAMED)
    kept_at = shelf.kept_at(_HEARINGS)
    before = [name for name in kept_at if name.endswith(_HEARD_ON) and name.count("/") == 3]
    on_shelf = 0
    for name in sorted(before, key=lambda name: kept_at[name]):
        kept = name.removesuffix(_HEARD_ON)
        filed = f"{_HEARINGS}{filed_as}/{kept.removeprefix(_HEARINGS)}"
        if f"{filed}{_HEARD_ON}" in kept_at:
            continue
        # Its heard-on last, so filing cut short leaves no hearing that counts as kept.
        shelf.put(f"{filed}{_HEARING}", shelf.get(f"{kept}{_HEARING}").content)
        shelf.put(f"{filed}{_HEARD_ON}", shelf.get(name).content)
        on_shelf += 1
    on_mac = 0
    for audio in on_the_mac.iterdir() if on_the_mac.exists() else ():
        if not re.fullmatch(r"[0-9a-f]{64}", audio.name):
            continue
        for copy in audio.glob(f"*/*{_HEARING}"):
            moved = on_the_mac / filed_as / copy.relative_to(on_the_mac)
            moved.parent.mkdir(parents=True, exist_ok=True)
            copy.replace(moved)
            on_mac += 1
        for way in audio.iterdir():
            with contextlib.suppress(OSError):
                way.rmdir()
        with contextlib.suppress(OSError):
            audio.rmdir()
    return on_shelf, on_mac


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


def _way(clip: TestClip, heard_with: HeardWith) -> str:
    """Filed first by the spoken languages `clip` was heard as, so the same audio heard as another language is another
    hearing; the fingerprint after its audio is the one kept before hearings were filed by language."""
    # Holds the hearing format, so code keeping another format never reads or writes over these hearings.
    way = _fingerprint([asdict(heard_with), RECORDED_HEARING_FORMAT])
    return f"{_HEARINGS}{_filed_as(clip.spoken_languages)}/{clip.audio}/{way}/"


def _filed_as(spoken_languages: Iterable[str]) -> str:
    """The folder of hearings heard as `spoken_languages`, as a plan writes a set of them: "eng_Latn+kor_Hang"."""
    return "+".join(sorted(spoken_languages))


def _on_the_mac(on_the_mac: Path, way: str) -> Path:
    return on_the_mac / way.removeprefix(_HEARINGS)


def _fingerprint(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()
