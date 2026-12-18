"""Clips' training examples, made by the app's own replay of each Clip's Stored model outputs, never by a copy of its
rules, and kept on the Mac beside them, labelled by those outputs, the code making Local speakers and weighing words,
the shipped Voice decision and the Config's entries that can change a Transcript, so reused until any changes. Spots are
lined up afresh at each fit, so a new word scorer reuses them. Entries are safe to delete."""

import contextlib
import hashlib
import os
import pickle
import sys
from pathlib import Path, PurePath
from types import ModuleType

import voicewell
from voicewell import bubbles
from voicewell.benchmark import clips
from voicewell.benchmark.clips import Clip
from voicewell.benchmark.fitting import fit
from voicewell.benchmark.fitting.fit import TrainingExamples, examples_of
from voicewell.benchmark.stopped import Stopped
from voicewell.benchmark.stored_outputs import StoredModelOutputsOnShelf, code_fingerprint, on_shelf, written_whole
from voicewell.benchmark.stored_outputs.on_shelf import NEVER_ASKED
from voicewell.played_table import Dials
from voicewell.settings import Config
from voicewell.transcript import learned_numbers

# Each file's name starts so, apart from the Stored model outputs beside it, which are found by their own ending.
_FILE_START = "training-examples-"
_FILE_END = ".pickle"
# How many of a Clip's training examples are kept, the latest used: more than a sweep of Configs played at once, so each
# run of one keeps its own, and the sweep played again reuses them all. A few hundred kB each. Guessed.
_KEPT_A_CLIP = 16


def _within_the_code(module: ModuleType) -> PurePath:
    """Where `module`'s file is within Voicewell's code."""
    return Path(module.__file__ or "").relative_to(Path(voicewell.__file__ or "").parent)


# Of the Benchmark's own code, only these replay a Clip and keep what it heard; the app's code makes Local speakers and
# weighs words, but for translation, which comes after, and the learned numbers' file, labelled by its Voice decision.
_REPLAYING = frozenset(_within_the_code(module) for module in (clips, fit, on_shelf, sys.modules[__name__]))
_NOT_MAKING_TURNS = (_within_the_code(bubbles).parent, _within_the_code(learned_numbers))


class KeptTrainingExamples:
    """The training examples kept beside each Clip's Stored model outputs in `on_the_mac`, as `stored_outputs` replays
    them, by the code in the checkout `code` playing `config`."""

    def __init__(self, stored_outputs: StoredModelOutputsOnShelf, on_the_mac: Path, code: Path, config: Config) -> None:
        self._stored_outputs = stored_outputs
        self._on_the_mac = on_the_mac
        self._code = code_fingerprint(code, _makes_turns)
        self._config = config

    def of(self, clip: Clip) -> tuple[TrainingExamples, bool]:
        """`clip`'s training examples, and whether they were made now rather than reused. Raises Stopped, naming it,
        when none of its Stored model outputs replays."""
        copies = self._stored_outputs.copies(clip, self._on_the_mac)
        if not copies:
            raise Stopped(_no_replay(clip))
        label = hashlib.sha256(self._code.encode())
        # The Voice decision decides when each row has a voice, so which words are weighed at each beat.
        decision = repr(learned_numbers.VOICE_DECISION)
        for each in [self._config.transcript_fingerprint, decision, clip.name, *sorted(p.name for p in clip.phones)]:
            label.update(f"{each}\n".encode())
        for copy in copies:
            label.update(hashlib.sha256(copy.read_bytes()).digest())
        kept = copies[0].parent / f"{_FILE_START}{label.hexdigest()}{_FILE_END}"
        with contextlib.suppress(FileNotFoundError):
            # Pickled, as it reads back only what this Mac's Benchmark wrote, labelled by the very code reading it.
            reused: TrainingExamples = pickle.loads(kept.read_bytes())
            # Marked used now, so no run lets it go while in use; one let go meanwhile is made again.
            os.utime(kept)
            return reused, False
        played = self._stored_outputs.played_back(
            clip,
            self._on_the_mac,
            lambda _: NEVER_ASKED,
            clip.source_languages,
            Dials(learned_numbers.VOICE_DECISION, self._config.words_and_lines),
            self._config.translation,
        )
        if played is None:
            raise Stopped(_no_replay(clip))
        made = examples_of(
            clip.name,
            played.table.local_speakers_asked,
            played.table.words_taken,
            clip.reference,
            clip.source_languages[0],
        )
        written_whole(kept, pickle.dumps(made))
        # Only the latest used are kept, so runs at once of different Configs keep each other's; another run may let
        # one go first.
        kept_here = sorted(kept.parent.glob(f"{_FILE_START}*{_FILE_END}"), key=_last_used, reverse=True)
        for old in kept_here[_KEPT_A_CLIP:]:
            old.unlink(missing_ok=True)
        return made, True


def _last_used(file: Path) -> float:
    """When `file` was last written or reused, by the Mac's file times; the earliest of all if another run let it go."""
    try:
        return file.stat().st_mtime
    except FileNotFoundError:
        return float("-inf")


def _makes_turns(file: PurePath) -> bool:
    """Whether the file of Voicewell's code at `file`, within the code, can change a Clip's Local speakers as replayed."""
    if any(file == left or left in file.parents for left in _NOT_MAKING_TURNS):
        return False
    return _within_the_code(clips).parent not in file.parents or file in _REPLAYING


def _no_replay(clip: Clip) -> str:
    return (
        f"{clip.name} has no Stored model outputs that replay for today's models, so nothing was fitted: make them "
        f"again first with scripts/bench make-stored-model-outputs {clip.source_languages[0]}."
    )
