import asyncio
import hashlib
import json
from collections.abc import Callable, Sequence
from datetime import UTC
from pathlib import Path

import numpy as np
import numpy.typing as npt

from voicewell.benchmark.machine import Machine, Stopped
from voicewell.benchmark.machine.remembered import Queries, Remembered, written_whole
from voicewell.benchmark.stored_outputs.replay import (
    FORMAT,
    Replay,
    StoredModelOutputs,
    StoredModelOutputsMaker,
)
from voicewell.benchmark.test_set import Clip
from voicewell.played_table import Mic, Phone, Played, table
from voicewell.session import HowPlayed, Outside
from voicewell.session.bubbles import load_glotlid
from voicewell.session.bubbles.punctuator import WordsAsHeard
from voicewell.session.bubbles.translator import ToTranslate
from voicewell.session.config import Config, shipped_config
from voicewell.session.hearing import HeardWith, Listener, heard_with
from voicewell.session.hearing.build import BUILDS
from voicewell.session.transcript import SHIPPED_SCORERS, DecodedWord, NothingRemembered, RememberedDecoding, Scorers
from voicewell.shared.clock.stepped import SettlingLoop, SteppedClock
from voicewell.shared.desk_link import HaikuUse
from voicewell.shared.desk_link.fake import FakeFrontDesk
from voicewell.shared.home_shelf import HomeShelf

_STORED_OUTPUTS = "stored-model-outputs/"
_OUTPUTS = ".json.gz"
_HEARD_ON = ".heard-on.json"

_DECODED = Queries(
    make_table="CREATE TABLE IF NOT EXISTS decoded (key PRIMARY KEY, words NOT NULL)",
    recall="SELECT words FROM decoded WHERE key = ?",
    keep="INSERT OR IGNORE INTO decoded (key, words) VALUES (?, ?)",
)


class NothingTranslated:
    used = HaikuUse("nobody", 0, 0)

    async def translate(self, _request: ToTranslate) -> None:
        return None


def hear(shelf: HomeShelf, clip: Clip, listener: Listener) -> None:
    making = StoredModelOutputsMaker(listener)
    asyncio.run(
        _played(clip, making, shipped_config(), scorers=SHIPPED_SCORERS, decoding=NothingRemembered()),
        loop_factory=SettlingLoop,
    )
    outputs = StoredModelOutputs(heard_with(making.builds), clip.audio, making.kept())
    way = _way(clip, outputs.heard_with)
    name = f"{way}{_fingerprint([[beat.phone, beat.beat, beat.place] for beat in outputs.beats])}"
    if f"{name}{_HEARD_ON}" in shelf.names(way):
        return
    shelf.put(f"{name}{_OUTPUTS}", outputs.written())
    shelf.put(f"{name}{_HEARD_ON}", b"")


class _KeptDecoding:
    def __init__(self, machine: Machine) -> None:
        self._kept = Remembered(machine.remembered_decoding, _DECODED, kind=bytes)

    def words(self, key: Callable[[], str], decode: Callable[[], list[DecodedWord]]) -> list[DecodedWord]:
        asked = key()
        if (kept := self._kept.recall(asked)) is not None:
            return [DecodedWord(*word) for word in json.loads(kept)]
        words = decode()
        self._kept.keep(asked, json.dumps(words).encode())
        return words


class StoredModelOutputsOnShelf:
    def __init__(self, machine: Machine) -> None:
        self._machine = machine
        self._decoding = _KeptDecoding(machine)

    def copy_every(self, clips: Sequence[Clip]) -> None:
        self._copy(clips)
        if unheard := [clip for clip in clips if not self.copies(clip)]:
            names = [clip.name for clip in unheard]
            listed = names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"
            raise _needs_hearing(f"{listed} {'have' if len(names) > 1 else 'has'}", unheard[0])

    def replaying(self, clips: Sequence[Clip], config: Config) -> frozenset[str]:
        self._copy(clips)
        return frozenset(
            clip.name
            for clip in clips
            if asyncio.run(self._played_back(clip, config, SHIPPED_SCORERS), loop_factory=SettlingLoop) is not None
        )

    def copies(self, clip: Clip) -> list[Path]:
        return sorted(self._folder(clip).glob(f"*{_OUTPUTS}"))

    async def played(self, clip: Clip, config: Config, scorers: Scorers) -> Played:
        if (played := await self._played_back(clip, config, scorers)) is None:
            raise _needs_hearing(f"{clip.name} has", clip)
        return played

    async def _played_back(self, clip: Clip, config: Config, scorers: Scorers) -> Played | None:
        phones = {phone.name for phone in clip.phones}
        for copy in self.copies(clip):
            kept = StoredModelOutputs.read(copy.read_bytes())
            heard = tuple(beat for beat in kept.beats if beat.phone in phones)
            replaying = Replay(StoredModelOutputs(kept.heard_with, kept.audio, heard))
            played = await _played(clip, replaying, config, scorers=scorers, decoding=self._decoding)
            if replaying.replayed():
                return played
        return None

    def _copy(self, clips: Sequence[Clip]) -> None:
        for clip in clips:
            way = _way(clip, _heard_with_today())
            for name, at in self._machine.shelf.kept_at(way).items():
                if not name.endswith(_HEARD_ON):
                    continue
                kept = name.removesuffix(_HEARD_ON)
                copy = self._folder(clip) / f"{at.astimezone(UTC):%Y%m%dT%H%M%S%f}-{kept.removeprefix(way)}{_OUTPUTS}"
                if not copy.exists():
                    written_whole(copy, self._machine.shelf.get(f"{kept}{_OUTPUTS}"))

    def _folder(self, clip: Clip) -> Path:
        return self._machine.stored_outputs / _way(clip, _heard_with_today()).removeprefix(_STORED_OUTPUTS)


async def _played(
    clip: Clip, listener: Listener, config: Config, *, scorers: Scorers, decoding: RememberedDecoding
) -> Played:
    def outside(clock: SteppedClock) -> Outside:
        front_desk = FakeFrontDesk()
        return Outside(listener, NothingTranslated(), front_desk, clock, decoding, WordsAsHeard(), load_glotlid)

    async with table(outside, HowPlayed(config, scorers, frozenset({clip.language}))) as playing:
        phones: list[Phone] = []
        for each in clip.phones:
            key = playing.order.guest_key if phones else playing.order.host_key
            phone = await playing.arrive(each.name, key=key, simulated=each.simulated)
            await phone.choose(clip.language)
            await phone.tap(_recorded(clip.sound_of(each)), each.taps_at_own_clock)
            phones.append(phone)
        await playing.play_for(clip.seconds())
        for phone in phones:
            await phone.stop_recording()
        await playing.caught_up()
        return playing.played


def _recorded(sound: npt.NDArray[np.int16]) -> Mic:
    return lambda first, moments: sound[first : first + len(moments)]


def _needs_hearing(who: str, clip: Clip) -> Stopped:
    return Stopped(
        f"{who} no Stored model outputs that replay for today's models, so nothing was done: make them first with "
        f"scripts/bench make-stored-model-outputs {clip.language}."
    )


def _heard_with_today() -> HeardWith:
    return heard_with(BUILDS)


def _way(clip: Clip, heard_with: HeardWith) -> str:
    way = _fingerprint([heard_with.kept(), FORMAT])
    return f"{_STORED_OUTPUTS}{clip.language}/{clip.audio}/{way}/"


def _fingerprint(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()
