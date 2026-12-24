"""Stored model outputs of Clips, kept on the Home shelf by the audio they heard and how they heard it: hearing a Clip
to keep one, on a GPU; and, on the Mac, copying them there and playing Clips back from the copies, free."""

import asyncio
import hashlib
import json
from collections.abc import Iterable, Sequence
from dataclasses import asdict
from datetime import UTC
from pathlib import Path

import numpy as np

from voicewell.benchmark.mac import Mac, Stopped
from voicewell.benchmark.mac.remembered import Remembered, written_whole
from voicewell.benchmark.stored_outputs.replay import (
    FORMAT,
    Replay,
    StoredModelOutputs,
    StoredModelOutputsMaker,
)
from voicewell.benchmark.test_set import Clip
from voicewell.played_table import Mic, Phone, Played, table
from voicewell.session import HowPlayed
from voicewell.session.bubbles.translator import ToTranslate
from voicewell.session.config import Config, shipped_config
from voicewell.session.hearing import HeardWith, Listener, heard_with
from voicewell.session.hearing.build import BUILDS
from voicewell.session.transcript import SHIPPED_SCORERS, RememberedDecoding, Scorers
from voicewell.shared.desk_link import HaikuUse
from voicewell.shared.home_shelf import HomeShelf

# Stored model outputs count as kept once their _HEARD_ON, written last and only looked for by name, is.
_STORED_OUTPUTS = "stored-model-outputs/"
_OUTPUTS = ".json.gz"
_HEARD_ON = ".heard-on.json"


class NothingTranslated:
    """A translator never answering, for playing a Clip whose translations nobody reads."""

    used = HaikuUse("nobody", 0, 0)

    async def translate(self, request: ToTranslate) -> None:
        return None


def hear(shelf: HomeShelf, clip: Clip, listener: Listener) -> None:
    """Hears `clip` through `listener` and keeps its Stored model outputs on `shelf` at once; one already kept of the
    same audio, way and places, on any Card, is never replaced."""
    making = StoredModelOutputsMaker(listener)
    asyncio.run(_played(clip, making, shipped_config(), SHIPPED_SCORERS, None))
    outputs = StoredModelOutputs(heard_with(making.builds), clip.audio, making.kept())
    way = _way(clip, outputs.heard_with)
    name = f"{way}{_fingerprint([[beat.phone, beat.beat, beat.place] for beat in outputs.beats])}"
    if f"{name}{_HEARD_ON}" in shelf.names(way):
        return
    shelf.put(f"{name}{_OUTPUTS}", outputs.written())
    shelf.put(f"{name}{_HEARD_ON}", b"")


class StoredModelOutputsOnShelf:
    """The Stored model outputs kept on `mac`'s Home shelf heard with today's models, played back from the Mac's copies."""

    def __init__(self, mac: Mac) -> None:
        self._mac = mac
        # Made once, before any process playing at once starts.
        self._decoding = Remembered[bytes](mac.remembered_decoding, "decoded", "key", "words")

    def copy_every(self, clips: Sequence[Clip]) -> None:
        """Copies onto the Mac the Stored model outputs of every one of `clips` that it lacks. Raises Stopped, naming each
        Clip with none heard with today's models."""
        self._copy(clips)
        if unheard := [clip for clip in clips if not self.copies(clip)]:
            names = [clip.name for clip in unheard]
            listed = names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"
            raise _needs_hearing(f"{listed} {'have' if len(names) > 1 else 'has'}", unheard[0])

    def replaying(self, clips: Iterable[Clip]) -> frozenset[str]:
        """The name of each of `clips` with Stored model outputs kept that replay for today's models; each kept one is copied
        onto the Mac and played back to find out, about 3 s a Clip."""
        clips = tuple(clips)
        self._copy(clips)
        config = shipped_config()
        return frozenset(
            clip.name for clip in clips if asyncio.run(self._played_back(clip, config, SHIPPED_SCORERS)) is not None
        )

    def copies(self, clip: Clip) -> list[Path]:
        """The Mac's copies of `clip`'s Stored model outputs, oldest first."""
        return sorted(self._folder(clip).glob(f"*{_OUTPUTS}"))

    async def played(self, clip: Clip, config: Config, scorers: Scorers) -> Played:
        """`clip` played through a whole session by `config` and `scorers`, translating nothing, from the oldest Stored model
        outputs that replay. Raises Stopped when none does."""
        if (played := await self._played_back(clip, config, scorers)) is None:
            raise _needs_hearing(f"{clip.name} has", clip)
        return played

    async def _played_back(self, clip: Clip, config: Config, scorers: Scorers) -> Played | None:
        phones = {phone.name for phone in clip.phones}
        for copy in self.copies(clip):
            kept = StoredModelOutputs.read(copy.read_bytes())
            heard = tuple(beat for beat in kept.beats if beat.phone in phones)
            replaying = Replay(StoredModelOutputs(kept.heard_with, kept.audio, heard))
            played = await _played(clip, replaying, config, scorers, self._decoding)
            if replaying.replayed():
                return played
        return None

    def _copy(self, clips: Iterable[Clip]) -> None:
        """Copies onto the Mac the Stored model outputs of `clips` heard with today's models that it lacks, one copied before
        never fetched again."""
        for clip in clips:
            way = _way(clip, _heard_with_today())
            for name, at in self._mac.shelf.kept_at(way).items():
                if not name.endswith(_HEARD_ON):
                    continue
                kept = name.removesuffix(_HEARD_ON)
                as_copied = f"{kept.removeprefix(way)}{_OUTPUTS}"
                # Found by its name after when it was kept, which Stored model outputs kept again change.
                folder = self._folder(clip)
                if any(folder.glob(f"*-{as_copied}")):
                    continue
                # Named first by when it was kept, so the Mac's copies sort as the Home shelf's do.
                copy = folder / f"{at.astimezone(UTC):%Y%m%dT%H%M%S%f}-{as_copied}"
                written_whole(copy, self._mac.shelf.get(f"{kept}{_OUTPUTS}"))

    def _folder(self, clip: Clip) -> Path:
        """Where the Mac keeps its copies of `clip`'s, whether it has any yet."""
        return self._mac.stored_outputs / _way(clip, _heard_with_today()).removeprefix(_STORED_OUTPUTS)


async def _played(
    clip: Clip, listener: Listener, config: Config, scorers: Scorers, decoding: RememberedDecoding | None
) -> Played:
    """`clip` played through a whole session hearing through `listener`, its first Phone the Host's, each reading as heard,
    until all is heard."""
    how = HowPlayed(config, scorers, frozenset(clip.source_languages))
    async with table(listener, NothingTranslated(), how, decoding=decoding) as playing:
        phones: list[Phone] = []
        for each in clip.phones:
            key = playing.order.guest_key if phones else playing.order.host_key
            phone = await playing.arrive(each.name, key, each.simulated)
            await phone.choose(clip.source_languages[0])
            await phone.tap(_recorded(clip.sound_of(each)), each.taps_at_own_clock)
            phones.append(phone)
        await playing.play_for(clip.seconds())
        for phone in phones:
            await phone.stop_recording()
        await playing.caught_up()
        return playing.played


def _recorded(sound: np.ndarray) -> Mic:
    """A mic that hears `sound`, sample for sample."""
    return lambda first, moments: sound[first : first + len(moments)]


def _needs_hearing(who: str, clip: Clip) -> Stopped:
    return Stopped(
        f"{who} no Stored model outputs that replay for today's models, so nothing was done: make them first with "
        f"scripts/bench make-stored-model-outputs {clip.source_languages[0]}."
    )


def _heard_with_today() -> HeardWith:
    return heard_with(BUILDS)


def _way(clip: Clip, heard_with: HeardWith) -> str:
    """Filed first by the Source languages `clip` was heard as, such as "eng_Latn+kor_Hang", so the same audio heard as
    another language is kept apart."""
    # Holds their format, so code keeping another format never reads or writes over these Stored model outputs.
    way = _fingerprint([asdict(heard_with), FORMAT])
    return f"{_STORED_OUTPUTS}{'+'.join(sorted(clip.source_languages))}/{clip.audio}/{way}/"


def _fingerprint(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()
