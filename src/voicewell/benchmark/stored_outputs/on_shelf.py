"""Stored model outputs of Clips, kept on the Home shelf by the audio they heard and how they heard it: hearing a
Clip to keep one, copying them onto the Mac, and playing it back from the Mac's copy, free."""

import asyncio
import hashlib
import json
from collections.abc import Callable, Iterable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import UTC
from pathlib import Path

from voicewell.benchmark.stored_outputs.hand_offs import HandOffs, written_whole
from voicewell.benchmark.clips import Clip
from voicewell.benchmark.stopped import Stopped
from voicewell.bubbles.translator import Translator
from voicewell.candidates import TODAY
from voicewell.clock.stepped import SteppedClock
from voicewell.group_voices import GroupVoices
from voicewell.hearing import (
    STORED_OUTPUTS_FORMAT,
    Heard,
    HeardWith,
    Listener,
    StoredModelOutputs,
    StoredModelOutputsMaker,
    Replay,
    Replayed,
    heard_with,
)
from voicewell.hearing.timeline import hearing_times
from voicewell.home_shelf import HomeShelf
from voicewell.played_table import Dials, HandOff, KeepingHandOff, PlayedTable
from voicewell.settings import TranslationSection
from voicewell.settings import shipped_config
from voicewell.renting import Card

# Stored model outputs count as kept once their _HEARD_ON, written last, is.
_STORED_OUTPUTS = "stored-model-outputs/"
_OUTPUTS = ".json.gz"
_HEARD_ON = ".heard-on.json"


class StoredModelOutputsOnShelf:
    """The Stored model outputs kept on `shelf` heard as today's build hears with models at `builds`."""

    def __init__(self, shelf: HomeShelf, builds: tuple[str, ...]) -> None:
        self._shelf = shelf
        self._heard_with: HeardWith = heard_with(builds, TODAY.times_heard)

    def hear(self, clip: Clip, listener: Listener, heard_on: Card) -> None:
        """Hears `clip` through `listener` and keeps its Stored model outputs at once; one already kept of the same
        audio, way and places, on any Card, is never replaced."""
        recording = StoredModelOutputsMaker(listener)
        with hearing_times(TODAY.times_heard):
            # Neither guessing nor the Group's Enrolled voices change anything Hearing asks.
            asyncio.run(
                clip.play(
                    recording,
                    GroupVoices.kept_in_memory(),
                    lambda _: NEVER_ASKED,
                    clip.source_languages,
                    *_as_shipped(),
                )
            )
        outputs = StoredModelOutputs(heard_with(recording.builds, TODAY.times_heard), clip.audio, recording.kept())
        way = _way(clip, outputs.heard_with)
        name = f"{way}{_fingerprint([[beat.phone, beat.beat, beat.place] for beat in outputs.beats])}"
        if f"{name}{_HEARD_ON}" in self._shelf.names(way):
            return
        self._shelf.put(f"{name}{_OUTPUTS}", outputs.written())
        self._shelf.put(f"{name}{_HEARD_ON}", json.dumps(heard_on.written()).encode())

    def kept_of(self, clips: Iterable[Clip]) -> frozenset[str]:
        """The name of each of `clips` with Stored model outputs kept, heard as today's build hears; nothing is
        fetched."""
        kept = {name for name in self._shelf.names(_STORED_OUTPUTS) if name.endswith(_HEARD_ON)}
        return frozenset(
            clip.name for clip in clips if any(name.startswith(_way(clip, self._heard_with)) for name in kept)
        )

    def copied(self, clips: Iterable[Clip], on_the_mac: Path) -> frozenset[str]:
        """Copies into `on_the_mac` the Stored model outputs of `clips` kept as today's build hears that it lacks, one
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
                    / f"{at.astimezone(UTC):%Y%m%dT%H%M%S%f}-{kept.removeprefix(way)}{_OUTPUTS}"
                )
                # One copied before is found by its name after when it was kept, which Stored model outputs kept again change.
                if copy.exists() or any(copy.parent.glob(f"*-{kept.removeprefix(way)}{_OUTPUTS}")):
                    continue
                copy.parent.mkdir(parents=True, exist_ok=True)
                written_whole(copy, self._shelf.get(f"{kept}{_OUTPUTS}").content)
        return frozenset(
            clip.name
            for clip in clips
            if any(_on_the_mac(on_the_mac, _way(clip, self._heard_with)).glob(f"*{_OUTPUTS}"))
        )

    def copied_every(self, clips: Sequence[Clip], on_the_mac: Path) -> None:
        """Copies into `on_the_mac` the Stored model outputs of every one of `clips`, as `copied` does. Raises Stopped,
        in one line, naming each Clip with none heard with today's models, so nothing was done."""
        copied = self.copied(clips, on_the_mac)
        if unheard := [clip for clip in clips if clip.name not in copied]:
            names = [clip.name for clip in unheard]
            listed = names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"
            raise Stopped(
                f"{listed} {'have' if len(names) > 1 else 'has'} no Stored model outputs heard with today's models, so "
                f"nothing was done: make them first with scripts/bench make-stored-model-outputs "
                f"{unheard[0].source_languages[0]}."
            )

    def usable_of(self, clips: Iterable[Clip], on_the_mac: Path) -> frozenset[str]:
        """The name of each of `clips` with Stored model outputs kept, heard as today's build hears, that replays; each
        kept one is copied into `on_the_mac` and played back to find out, about 14 s a Clip on the Mac."""
        clips = tuple(clips)
        kept = self.kept_of(clips)
        copied = self.copied((clip for clip in clips if clip.name in kept), on_the_mac)
        shipped = _as_shipped()
        return frozenset(
            clip.name
            for clip in clips
            if clip.name in copied
            and self.played_back(clip, on_the_mac, lambda _: NEVER_ASKED, clip.source_languages, *shipped)
        )

    def played_back(
        self,
        clip: Clip,
        on_the_mac: Path,
        translator: Callable[[SteppedClock], Translator],
        source: tuple[str, ...],
        dials: Dials,
        translation: TranslationSection,
    ) -> "PlayedBack | None":
        """`clip` played back from the oldest Stored model outputs in `on_the_mac` that replays, as `Clip.play` plays it,
        by a Group remembering nobody, its Transcript made by `dials` and its Bubbles by `translation`; None for none."""
        with self.replaying():
            played = asyncio.run(self._played_whole(clip, on_the_mac, translator, source, None, dials, translation))
        return None if played is None else played.back

    @contextmanager
    def replaying(self) -> Iterator[None]:
        """Within it, `replayed` plays Clips back, in this process and in any it forks, several at once."""
        with hearing_times(TODAY.times_heard):
            yield

    async def replayed(
        self,
        clip: Clip,
        on_the_mac: Path,
        translator: Callable[[SteppedClock], Translator],
        source: tuple[str, ...],
        reader: tuple[str, str] | None,
        hand_offs: HandOffs,
        dials: Dials,
        translation: TranslationSection,
    ) -> "PlayedBack | None":
        """As `played_back` by `dials` and `translation`, on the running loop, beside other Clips at once; only within
        `replaying`. Who-spoke-when's hand-off is replayed from `hand_offs` if one may be, else kept if they reuse."""
        # Who-spoke-when hears no reader, but its Transcript is made by `dials`, which Cross-validation varies by Clip.
        played_as = [clip.name, clip.audio, *sorted(phone.name for phone in clip.phones), *source, repr(dials)]
        label = hand_offs.label(played_as, self.copies(clip, on_the_mac))
        if (hand_off := hand_offs.reused(label)) is not None:
            table = await clip.play(
                hand_off, GroupVoices.kept_in_memory(), translator, source, dials, translation, reader
            )
            return PlayedBack(table, ())
        played = await self._played_whole(clip, on_the_mac, translator, source, reader, dials, translation)
        if played is None:
            return None
        hand_offs.keep(label, played.hand_off)
        return played.back

    async def _played_whole(
        self,
        clip: Clip,
        on_the_mac: Path,
        translator: Callable[[SteppedClock], Translator],
        source: tuple[str, ...],
        reader: tuple[str, str] | None,
        dials: Dials,
        translation: TranslationSection,
    ) -> "_PlayedWhole | None":
        """As `played_back`, on the running loop, its Transcript made by `dials` and its Bubbles by `translation`, with
        who-spoke-when's hand-off as it played."""
        phones = {phone.name for phone in clip.phones}
        for copy in self.copies(clip, on_the_mac):
            kept = StoredModelOutputs.read(copy.read_bytes())
            heard = tuple(beat for beat in kept.beats if beat.phone in phones)
            replaying = Replay(StoredModelOutputs(kept.heard_with, kept.audio, heard))
            keeping = KeepingHandOff(replaying)
            played = await clip.play(
                keeping, GroupVoices.kept_in_memory(), translator, source, dials, translation, reader
            )
            if isinstance(replaying.outcome(), Replayed):
                return _PlayedWhole(PlayedBack(played, tuple(beat.heard for beat in heard)), keeping.kept())
        return None

    def copies(self, clip: Clip, on_the_mac: Path) -> list[Path]:
        """The Mac's copies of `clip`'s Stored model outputs in `on_the_mac`, oldest first."""
        return sorted(_on_the_mac(on_the_mac, _way(clip, self._heard_with)).glob(f"*{_OUTPUTS}"))


@dataclass(frozen=True)
class PlayedBack:
    """A Clip played back: the table as played, and all the Listener heard of its Phones, beat by beat, none if
    who-spoke-when's hand-off was reused."""

    table: PlayedTable
    heard: tuple[Heard, ...]

    @property
    def reused(self) -> bool:
        """Whether who-spoke-when's hand-off was replayed from the Mac's cache, so nothing was heard."""
        return not self.heard


@dataclass(frozen=True)
class _PlayedWhole:
    """A Clip played back whole: as played, and who-spoke-when's hand-off as it played."""

    back: PlayedBack
    hand_off: HandOff


class _NeverAsked:
    """A translator never answering, so nothing is translated and each "…" stays: for hearing a Clip to keep its Stored
    model outputs, as Hearing never reads what is shown, and for the Diarization benchmark, which never translates."""

    async def translate(self, request: object) -> None:
        return None

    async def guess(self, request: object) -> None:
        return None

    async def translate_guess(self, request: object) -> None:
        return None


NEVER_ASKED: Translator = _NeverAsked()


def _as_shipped() -> tuple[Dials, TranslationSection]:
    """The shipped Config's Dials and translation entries, which Stored model outputs are heard and checked by; the
    command making them checks it plays before any GPU is rented."""
    shipped = shipped_config()
    return Dials.of(shipped), shipped.translation


def _way(clip: Clip, heard_with: HeardWith) -> str:
    """Filed first by the Source languages `clip` was heard as, so the same audio heard as another language is kept
    apart."""
    # Holds their format, so code keeping another format never reads or writes over these Stored model outputs.
    way = _fingerprint([asdict(heard_with), STORED_OUTPUTS_FORMAT])
    return f"{_STORED_OUTPUTS}{_filed_as(clip.source_languages)}/{clip.audio}/{way}/"


def _filed_as(source_languages: Iterable[str]) -> str:
    """The folder of Stored model outputs heard as `source_languages`, each set written as "eng_Latn+kor_Hang"."""
    return "+".join(sorted(source_languages))


def _on_the_mac(on_the_mac: Path, way: str) -> Path:
    return on_the_mac / way.removeprefix(_STORED_OUTPUTS)


def _fingerprint(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()
