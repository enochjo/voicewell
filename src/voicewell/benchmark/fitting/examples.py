"""Clips' training examples, made by the app's own replay of each Clip's Stored model outputs, never by a copy of its
rules, and kept on the Mac beside those Stored model outputs. Each is labelled by the Stored model outputs it comes from
and the code that makes its Turns, so it is reused until either changes; the speaker scorer's numbers don't make Turns,
so a new fit reuses them. Entries are safe to delete; a missing one is remade."""

import hashlib
import pickle
import sys
from pathlib import Path, PurePath
from types import ModuleType

import voicewell
from voicewell import bubbles
from voicewell.benchmark import clips
from voicewell.benchmark.clips import Clip
from voicewell.benchmark.fitting.fit import TrainingExamples, examples_of
from voicewell.benchmark.stopped import Stopped
from voicewell.benchmark.stored_outputs import StoredModelOutputsOnShelf, code_fingerprint, on_shelf, written_whole
from voicewell.benchmark.stored_outputs.on_shelf import NEVER_ASKED
from voicewell.transcript import learned_numbers

# Each file's name starts so, apart from the Stored model outputs beside it, which are found by their own ending.
_FILE_START = "training-examples-"
_FILE_END = ".pickle"


def _within_the_code(module: ModuleType) -> PurePath:
    """Where `module`'s file is within Voicewell's code."""
    return Path(module.__file__ or "").relative_to(Path(voicewell.__file__ or "").parent)


# Of the Benchmark's own code, only these play a Clip back and keep what it asked, so only they make its Turns; the app's
# code makes them all, but for translation, which comes after, and the learned numbers, which only group them.
_REPLAYING = frozenset(_within_the_code(module) for module in (clips, on_shelf, sys.modules[__name__]))
_NOT_MAKING_TURNS = (_within_the_code(bubbles).parent, _within_the_code(learned_numbers))


class KeptTrainingExamples:
    """The training examples kept beside each Clip's Stored model outputs in `on_the_mac`, as `stored_outputs` replays
    them, by the code in the checkout `code`."""

    def __init__(self, stored_outputs: StoredModelOutputsOnShelf, on_the_mac: Path, code: Path) -> None:
        self._stored_outputs = stored_outputs
        self._on_the_mac = on_the_mac
        self._code = code_fingerprint(code, _makes_turns)

    def of(self, clip: Clip) -> tuple[TrainingExamples, bool]:
        """`clip`'s training examples, and whether they were made now rather than reused. Raises Stopped, naming it,
        when none of its Stored model outputs replays."""
        copies = self._stored_outputs.copies(clip, self._on_the_mac)
        if not copies:
            raise Stopped(_no_replay(clip))
        label = hashlib.sha256(self._code.encode())
        for each in [clip.name, *sorted(phone.name for phone in clip.phones)]:
            label.update(f"{each}\n".encode())
        for copy in copies:
            label.update(hashlib.sha256(copy.read_bytes()).digest())
        kept = copies[0].parent / f"{_FILE_START}{label.hexdigest()}{_FILE_END}"
        if kept.exists():
            # Pickled, as it reads back only what this Mac's Benchmark wrote, labelled by the very code reading it.
            reused: TrainingExamples = pickle.loads(kept.read_bytes())
            return reused, False
        played = self._stored_outputs.played_back(clip, self._on_the_mac, lambda _: NEVER_ASKED, clip.source_languages)
        if played is None:
            raise Stopped(_no_replay(clip))
        made = examples_of(clip.name, played.table.turns_asked, clip.reference)
        written_whole(kept, pickle.dumps(made))
        # Those of older Stored model outputs or code go.
        for old in kept.parent.glob(f"{_FILE_START}*{_FILE_END}"):
            if old != kept:
                old.unlink()
        return made, True


def _makes_turns(file: PurePath) -> bool:
    """Whether the file of Voicewell's code at `file`, within the code, can change a Clip's Turns as replayed."""
    if any(file == left or left in file.parents for left in _NOT_MAKING_TURNS):
        return False
    return _within_the_code(clips).parent not in file.parents or file in _REPLAYING


def _no_replay(clip: Clip) -> str:
    return (
        f"{clip.name} has no Stored model outputs that replay for today's models, so nothing was fitted: make them "
        f"again first with scripts/bench make-stored-model-outputs {clip.source_languages[0]}."
    )
