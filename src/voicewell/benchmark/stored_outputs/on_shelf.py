"""Stored model outputs of Clips, kept on the Home shelf by the audio they heard and how they heard it: hearing a Clip
to keep one, on a GPU; and, on the Mac, copying them there and playing Clips back from the copies, free."""

import asyncio
import hashlib
import json
from collections.abc import Callable, Iterable, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC
from pathlib import Path

from voicewell.benchmark.clips import Clip
from voicewell.benchmark.mac import Mac
from voicewell.benchmark.stopped import Stopped
from voicewell.benchmark.stored_outputs.hand_offs import HandOffs, written_whole
from voicewell.front_desk.renting import Card
from voicewell.played_table import Dials, HandOff, HeardThrough, KeepingHandOff, PlayedTable
from voicewell.session.bubbles.translator import Translator
from voicewell.session.config import TranslationSection, shipped_config
from voicewell.session.hearing import (
    STORED_OUTPUTS_FORMAT,
    Heard,
    HeardWith,
    Listener,
    Replay,
    Replayed,
    StoredModelOutputs,
    StoredModelOutputsMaker,
    heard_with,
)
from voicewell.shared.candidates import TODAY
from voicewell.shared.clock.stepped import SteppedClock
from voicewell.shared.home_shelf import HomeShelf

# Stored model outputs count as kept once their _HEARD_ON, written last, is.
_STORED_OUTPUTS = "stored-model-outputs/"
_OUTPUTS = ".json.gz"
_HEARD_ON = ".heard-on.json"


class _NeverAsked:
    """A translator never answering, so nothing is translated: for hearing a Clip to keep its Stored model outputs, as
    Hearing never reads what is shown, and for the Diarization benchmark, which never translates."""

    async def translate(self, request: object) -> None:
        return None


NEVER_ASKED: Translator = _NeverAsked()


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


def hear(shelf: HomeShelf, clip: Clip, listener: Listener, heard_on: Card) -> None:
    """Hears `clip` through `listener` and keeps its Stored model outputs on `shelf` at once; one already kept of the
    same audio, way and places, on any Card, is never replaced."""
    recording = StoredModelOutputsMaker(listener)
    # Not translating changes nothing Hearing asks.
    asyncio.run(clip.play(HeardThrough(recording), lambda _: NEVER_ASKED, *_as_shipped()))
    outputs = StoredModelOutputs(heard_with(recording.builds, TODAY.times_heard), clip.audio, recording.kept())
    way = _way(clip, outputs.heard_with)
    name = f"{way}{_fingerprint([[beat.phone, beat.beat, beat.place] for beat in outputs.beats])}"
    if f"{name}{_HEARD_ON}" in shelf.names(way):
        return
    shelf.put(f"{name}{_OUTPUTS}", outputs.written())
    shelf.put(f"{name}{_HEARD_ON}", json.dumps(heard_on.written()).encode())


class StoredModelOutputsOnShelf:
    """The Stored model outputs kept on `mac`'s Home shelf heard as today's build hears with models at `builds`, played
    back from the Mac's copies."""

    def __init__(self, mac: Mac, builds: tuple[str, ...]) -> None:
        self._mac = mac
        self._heard_with: HeardWith = heard_with(builds, TODAY.times_heard)

    def copied_every(self, clips: Sequence[Clip]) -> None:
        """Copies onto the Mac the Stored model outputs of every one of `clips` that it lacks. Raises Stopped, in one line,
        naming each Clip with none heard with today's models, so nothing was done."""
        self._copy(clips)
        if unheard := [clip for clip in clips if not self.copies(clip)]:
            names = [clip.name for clip in unheard]
            listed = names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"
            raise Stopped(
                f"{listed} {'have' if len(names) > 1 else 'has'} no Stored model outputs heard with today's models, so "
                f"nothing was done: make them first with scripts/bench make-stored-model-outputs "
                f"{unheard[0].source_languages[0]}."
            )

    def usable_of(self, clips: Iterable[Clip]) -> frozenset[str]:
        """The name of each of `clips` with Stored model outputs kept, heard as today's build hears, that replays; each
        kept one is copied onto the Mac and played back to find out, about 14 s a Clip."""
        names = [name for name in self._mac.shelf.names(_STORED_OUTPUTS) if name.endswith(_HEARD_ON)]
        kept = [clip for clip in clips if any(name.startswith(_way(clip, self._heard_with)) for name in names)]
        self._copy(kept)
        shipped = _as_shipped()
        return frozenset(clip.name for clip in kept if asyncio.run(self.played_back(clip, *shipped)) is not None)

    def copies(self, clip: Clip) -> list[Path]:
        """The Mac's copies of `clip`'s Stored model outputs, oldest first."""
        return sorted(self._folder(clip).glob(f"*{_OUTPUTS}"))

    async def played_back(self, clip: Clip, dials: Dials, translation: TranslationSection) -> PlayedBack | None:
        """`clip` played back, translating nothing, from the oldest Stored model outputs that replays, its Transcript made
        by `dials` and its Bubbles by `translation`; None when none does."""
        played = await self._played_whole(clip, lambda _: NEVER_ASKED, None, dials, translation)
        return None if played is None else played.back

    async def replayed(
        self,
        clip: Clip,
        translator: Callable[[SteppedClock], Translator],
        reader: tuple[str, str] | None,
        dials: Dials,
        translation: TranslationSection,
        hand_offs: HandOffs | None,
    ) -> PlayedBack:
        """As `played_back`, translated by `translator` and read by `reader`, who-spoke-when's hand-off taken from
        `hand_offs`, or else kept there, unless None. Raises Stopped, in one line, when no Stored model outputs replays."""
        # Who-spoke-when hears no reader, but its Transcript is made by `dials`.
        played_as = [
            clip.name,
            clip.audio,
            *sorted(phone.name for phone in clip.phones),
            *clip.source_languages,
            repr(dials),
        ]
        label = "" if hand_offs is None else hand_offs.label(played_as, self.copies(clip))
        if hand_offs is not None and (hand_off := hand_offs.reused(label)) is not None:
            return PlayedBack(await clip.play(hand_off, translator, dials, translation, reader), ())
        played = await self._played_whole(clip, translator, reader, dials, translation)
        if played is None:
            raise Stopped(
                f"{clip.name} has no Stored model outputs that replay for today's models; it needs hearing again."
            )
        if hand_offs is not None:
            hand_offs.keep(label, played.hand_off)
        return played.back

    async def _played_whole(
        self,
        clip: Clip,
        translator: Callable[[SteppedClock], Translator],
        reader: tuple[str, str] | None,
        dials: Dials,
        translation: TranslationSection,
    ) -> "_PlayedWhole | None":
        phones = {phone.name for phone in clip.phones}
        for copy in self.copies(clip):
            kept = StoredModelOutputs.read(copy.read_bytes())
            heard = tuple(beat for beat in kept.beats if beat.phone in phones)
            replaying = Replay(StoredModelOutputs(kept.heard_with, kept.audio, heard))
            keeping = KeepingHandOff(replaying)
            played = await clip.play(keeping, translator, dials, translation, reader)
            if isinstance(replaying.outcome(), Replayed):
                return _PlayedWhole(PlayedBack(played, tuple(beat.heard for beat in heard)), keeping.kept())
        return None

    def _copy(self, clips: Iterable[Clip]) -> None:
        """Copies onto the Mac the Stored model outputs of `clips` kept as today's build hears that it lacks, one copied
        before never fetched again."""
        for clip in clips:
            way = _way(clip, self._heard_with)
            for name, at in self._mac.shelf.kept_at(way).items():
                if not name.endswith(_HEARD_ON):
                    continue
                kept = name.removesuffix(_HEARD_ON)
                as_copied = f"{kept.removeprefix(way)}{_OUTPUTS}"
                # Found by its name after when it was kept, which Stored model outputs kept again change.
                folder = self._folder(clip)
                if any(folder.glob(f"*-{as_copied}")):
                    continue
                folder.mkdir(parents=True, exist_ok=True)
                # Named first by when it was kept, so the Mac's copies sort as the Home shelf's do.
                copy = folder / f"{at.astimezone(UTC):%Y%m%dT%H%M%S%f}-{as_copied}"
                written_whole(copy, self._mac.shelf.get(f"{kept}{_OUTPUTS}").content)

    def _folder(self, clip: Clip) -> Path:
        """Where the Mac keeps its copies of `clip`'s, whether it has any yet."""
        return self._mac.stored_outputs / _way(clip, self._heard_with).removeprefix(_STORED_OUTPUTS)


@dataclass(frozen=True)
class _PlayedWhole:
    """A Clip played back whole: as played, and who-spoke-when's hand-off as it played."""

    back: PlayedBack
    hand_off: HandOff


def _as_shipped() -> tuple[Dials, TranslationSection]:
    """The shipped Config's Dials and translation entries, which Stored model outputs are heard and checked by; the
    command making them checks it plays before any GPU is rented."""
    shipped = shipped_config()
    return Dials.of(shipped), shipped.translation


def _way(clip: Clip, heard_with: HeardWith) -> str:
    """Filed first by the Source languages `clip` was heard as, such as "eng_Latn+kor_Hang", so the same audio heard as
    another language is kept apart."""
    # Holds their format, so code keeping another format never reads or writes over these Stored model outputs.
    way = _fingerprint([asdict(heard_with), STORED_OUTPUTS_FORMAT])
    return f"{_STORED_OUTPUTS}{'+'.join(sorted(clip.source_languages))}/{clip.audio}/{way}/"


def _fingerprint(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()
