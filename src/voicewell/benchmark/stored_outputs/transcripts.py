import functools
import hashlib
import os
import pickle
from collections.abc import Sequence
from pathlib import Path

import grimp

import voicewell
from voicewell.benchmark.machine import Machine
from voicewell.benchmark.machine.remembered import written_whole
from voicewell.benchmark.stored_outputs.on_shelf import StoredModelOutputsOnShelf
from voicewell.benchmark.test_set import Clip
from voicewell.played_table import Happened
from voicewell.session.bubbles import BubbleEvent
from voicewell.session.config import Config
from voicewell.session.transcript import SHIPPED_SCORERS

_CHANGES_NO_LINE = "voicewell.session.bubbles"
_SOURCE = Path(voicewell.__file__).parents[1]
_LOCKED = _SOURCE.parent / "uv.lock"
_KEPT_OF_A_PLAY = 16
_KEPT = ".pickle"


def every_copied(machine: Machine, clips: Sequence[Clip]) -> tuple[StoredModelOutputsOnShelf, "Transcripts"]:
    stored_outputs = StoredModelOutputsOnShelf(machine)
    stored_outputs.copy_every(clips)
    return stored_outputs, Transcripts(machine, stored_outputs)


class Transcripts:
    def __init__(self, machine: Machine, stored_outputs: StoredModelOutputsOnShelf) -> None:
        self._machine = machine
        self._stored_outputs = stored_outputs

    async def of(self, clip: Clip, config: Config) -> tuple[Happened, ...]:
        kept = (
            self._machine.transcripts
            / f"{clip.name}, {len(clip.phones)} phones"
            / f"{self._label(clip, config)}{_KEPT}"
        )
        if (remembered := _remembered(kept)) is not None:
            return remembered
        played = await self._stored_outputs.played(clip, config, SHIPPED_SCORERS)
        told = tuple(each for each in played.happened if not isinstance(each.event, BubbleEvent.__value__))
        written_whole(kept, pickle.dumps(told))
        for old in sorted(kept.parent.glob(f"*{_KEPT}"), key=_last_used, reverse=True)[_KEPT_OF_A_PLAY:]:
            old.unlink()
        return told

    def _label(self, clip: Clip, config: Config) -> str:
        played_by = [_code_fingerprint(), config.transcript_fingerprint, repr(SHIPPED_SCORERS)]
        label = hashlib.sha256(repr([*played_by, clip.phones, (clip.language,)]).encode())
        for copy in self._stored_outputs.copies(clip):
            label.update(hashlib.sha256(copy.read_bytes()).digest())
        return label.hexdigest()


def _remembered(kept: Path) -> tuple[Happened, ...] | None:
    try:
        told: tuple[Happened, ...] = pickle.loads(kept.read_bytes())
        os.utime(kept)
    except FileNotFoundError:
        return None
    return told


@functools.cache
def _code_fingerprint() -> str:
    imported = grimp.build_graph("voicewell", cache_dir=None).find_upstream_modules(__name__)
    hashed = hashlib.sha256(_LOCKED.read_bytes())
    for module in sorted({__name__, *imported}):
        if not module.startswith(_CHANGES_NO_LINE):
            named = _SOURCE.joinpath(*module.split("."))
            package = named / "__init__.py"
            file = package if package.is_file() else named.with_suffix(".py")
            hashed.update(f"{module}\n{hashlib.sha256(file.read_bytes()).hexdigest()}\n".encode())
    return hashed.hexdigest()


def _last_used(file: Path) -> float:
    return file.stat().st_mtime
