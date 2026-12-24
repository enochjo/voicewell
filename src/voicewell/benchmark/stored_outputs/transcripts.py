"""What a session's Transcript tells of each Clip, played once from its Stored model outputs and kept on the Mac: all that
translating it and fitting the scorers to it need, so a change to either plays nothing again. Entries are safe to delete."""

import contextlib
import functools
import hashlib
import os
import pickle
from pathlib import Path, PurePath

import voicewell
from voicewell.benchmark.mac import Mac
from voicewell.benchmark.mac.remembered import written_whole
from voicewell.benchmark.stored_outputs.on_shelf import StoredModelOutputsOnShelf
from voicewell.benchmark.test_set import Clip
from voicewell.played_table import Happened
from voicewell.session.bubbles import BubbleEvent
from voicewell.session.config import SHIPPED_CONFIG, Config
from voicewell.session.transcript import SHIPPED_SCORERS, learned_numbers

# All of Voicewell's code that can change what a Transcript tells of a Clip, wider than it need be, so that an entry is made
# again more often than needed but never wrongly taken again; and what is left out, as labels hold what is played of it.
_CODE = Path(voicewell.__file__).parent
_CHANGES_IT = ("session", "shared", "played_table", "benchmark/test_set", "benchmark/stored_outputs")
_LEFT_OUT = ("session/bubbles", "benchmark/test_set/material")
_LABELLED = (SHIPPED_CONFIG, Path(learned_numbers.__file__))
# The libraries that code runs on, as locked.
_LOCKED = _CODE.parents[1] / "uv.lock"
# How many entries are kept of a Clip's play, the latest used: more than a sweep of Configs played at once, so that the sweep
# played again takes them all. About half a MB each. Guessed.
_KEPT_OF_A_PLAY = 16
_KEPT = ".pickle"


class Transcripts:
    """What each Clip's Transcript told, kept on `mac`, or else played from `stored_outputs` and kept."""

    def __init__(self, mac: Mac, stored_outputs: StoredModelOutputsOnShelf) -> None:
        self._mac = mac
        self._stored_outputs = stored_outputs

    async def of(self, clip: Clip, config: Config) -> tuple[Happened, ...]:
        """All that the Transcript told of `clip`, played by `config` and the shipped scorers, each change it made among why it
        made it, in order. Raises Stopped when none of its Stored model outputs replays."""
        kept = self._mac.transcripts / f"{clip.name}, {len(clip.phones)} phones" / f"{self._label(clip, config)}{_KEPT}"
        with contextlib.suppress(FileNotFoundError):
            # Pickled, as it reads back only what this Mac's Benchmark wrote, labelled by the very code reading it.
            told: tuple[Happened, ...] = pickle.loads(kept.read_bytes())
            # Marked used now, so no run lets it go while in use.
            os.utime(kept)
            return told
        played = await self._stored_outputs.played(clip, config, SHIPPED_SCORERS)
        told = tuple(each for each in played.happened if not isinstance(each.event, BubbleEvent.__value__))
        written_whole(kept, pickle.dumps(told))
        for old in sorted(kept.parent.glob(f"*{_KEPT}"), key=_last_used, reverse=True)[_KEPT_OF_A_PLAY:]:
            # Another run may let it go first.
            old.unlink(missing_ok=True)
        return told

    def _label(self, clip: Clip, config: Config) -> str:
        played_by = [_code_fingerprint(), config.transcript_fingerprint, repr(SHIPPED_SCORERS)]
        label = hashlib.sha256(repr([*played_by, clip.phones, clip.source_languages]).encode())
        for copy in self._stored_outputs.copies(clip):
            label.update(hashlib.sha256(copy.read_bytes()).digest())
        return label.hexdigest()


@functools.cache
def _code_fingerprint() -> str:
    """Changes when any file of the code that can change a Transcript, or a library locked for it, does."""

    def within(file: PurePath, folders: tuple[str, ...]) -> bool:
        return any(PurePath(folder) in file.parents for folder in folders)

    code = [
        file
        for file in _CODE.rglob("*")
        if file.is_file()
        and "__pycache__" not in file.parts
        and within(file.relative_to(_CODE), _CHANGES_IT)
        and not within(file.relative_to(_CODE), _LEFT_OUT)
        and file not in _LABELLED
    ]
    hashed = hashlib.sha256()
    for file in (*sorted(code), _LOCKED):
        hashed.update(f"{file.relative_to(_LOCKED.parent)}\n{hashlib.sha256(file.read_bytes()).hexdigest()}\n".encode())
    return hashed.hexdigest()


def _last_used(file: Path) -> float:
    """When `file` was last written or taken again, by the Mac's file times; the earliest of all if another run let it go."""
    try:
        return file.stat().st_mtime
    except FileNotFoundError:
        return float("-inf")
