"""Clips' training examples, made by the app's own replay of each Clip's Stored model outputs, never by a copy of its
rules, and kept on the Mac beside them, labelled by all that makes them, so reused until any of it changes. Words are
cleaned up and spots lined up afresh at each fit, so a new word scorer reuses them. Entries are safe to delete."""

import bisect
import contextlib
import hashlib
import os
import pickle
import sys
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path, PurePath
from types import ModuleType

import numpy as np

import voicewell
from voicewell.benchmark import clips
from voicewell.benchmark.clips import Clip, Turn, Word
from voicewell.benchmark.mac.players import played_in_parallel
from voicewell.benchmark.stopped import Stopped
from voicewell.benchmark.stored_outputs import StoredModelOutputsOnShelf, code_fingerprint, on_shelf, written_whole
from voicewell.benchmark.stored_outputs.on_shelf import NEVER_ASKED
from voicewell.played_table import Dials, LocalSpeakerAsked, PlayedTable, WordsTaken
from voicewell.session import bubbles
from voicewell.session.bubbles.translator import Translator
from voicewell.session.config import Config
from voicewell.session.transcript import learned_numbers
from voicewell.session.transcript.voice_decision import Pooled
from voicewell.session.transcript.word_scorer import HeardWord

# Each file's name starts so, apart from the Stored model outputs beside it, which are found by their own ending.
_FILE_START = "training-examples-"
_FILE_END = ".pickle"
# How many of a Clip's training examples are kept, the latest used: more than a sweep of Configs played at once, so each
# run of one keeps its own, and the sweep played again reuses them all. A few hundred kB each. Guessed.
_KEPT_A_CLIP = 16


@dataclass(frozen=True)
class LocalSpeakerExample:
    """A Local speaker as one beat left it: the beat, counted from 0 in the order Who said it heard them; its Phone, by
    name, and its Diarizer speaker there; all its speech pooled so far; when each of its Turns so far was, on the
    session's clock; and who really said it, the Speaker who said most of its speech's words by the Reference over the
    whole Clip, None for nobody."""

    beat: int
    phone: str
    speaker: int
    pooled: Pooled
    stretches: tuple[tuple[float, float], ...]
    said_by: str | None


@dataclass(frozen=True)
class SpeakersRow:
    """One Speaker's row by the Reference: the words heard in their speech, from every Phone's Grid runs, that the app
    weighed to show, those weighed at each beat apart, as the app lines them up; and the words they said, in order."""

    weighed: tuple[tuple[HeardWord, ...], ...]
    said: tuple[Word, ...]


@dataclass(frozen=True)
class TrainingExamples:
    """The training examples of the Clip named `clip`, said in `language`: every Local speaker as each beat left it, in the
    order heard; and each Speaker's row."""

    clip: str
    language: str
    local_speakers: tuple[LocalSpeakerExample, ...]
    rows: tuple[SpeakersRow, ...]


@dataclass(frozen=True)
class TrainingSet:
    """Clips' training examples, in the Clips' order, and how many were made now rather than reused from the Mac."""

    examples: tuple[TrainingExamples, ...]
    made: int

    @property
    def reused(self) -> int:
        return len(self.examples) - self.made


def training_set(
    clips: Sequence[Clip], stored_outputs: StoredModelOutputsOnShelf, code: Path, config: Config
) -> TrainingSet:
    """The training examples of `clips`, as the code in the checkout `code`, playing `config`, replays `stored_outputs`.
    Raises Stopped, naming it, for a Clip of which none replays."""
    fingerprint = code_fingerprint(code, _makes_turns)
    by_name = {clip.name: clip for clip in clips}

    async def had(name: str, _: Translator) -> tuple[TrainingExamples, bool]:
        return await _reused_or_made(by_name[name], stored_outputs, fingerprint, config)

    every = played_in_parallel(list(by_name), config.how_a_run_plays.players, 1, NEVER_ASKED, had)
    return TrainingSet(tuple(examples for examples, _ in every), sum(made_now for _, made_now in every))


async def _reused_or_made(
    clip: Clip, stored_outputs: StoredModelOutputsOnShelf, code: str, config: Config
) -> tuple[TrainingExamples, bool]:
    """`clip`'s training examples, and whether they were made now, by the code fingerprinted `code`."""
    copies = stored_outputs.copies(clip)
    if not copies:
        raise Stopped(_no_replay(clip))
    label = hashlib.sha256(code.encode())
    # The Voice decision decides when each row has a voice, so which words are weighed at each beat.
    decision = repr(learned_numbers.VOICE_DECISION)
    for each in [config.transcript_fingerprint, decision, clip.name, *sorted(phone.name for phone in clip.phones)]:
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
    dials = Dials(learned_numbers.VOICE_DECISION, config.words_and_lines)
    played = await stored_outputs.played_back(clip, dials, config.translation)
    if played is None:
        raise Stopped(_no_replay(clip))
    made = _examples_of(clip, played.table)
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


def _within_the_code(module: ModuleType) -> PurePath:
    """Where `module`'s file is within Voicewell's code."""
    return Path(module.__file__ or "").relative_to(Path(voicewell.__file__ or "").parent)


# Of the Benchmark's own code, only these replay a Clip and keep what it heard; the app's code makes Local speakers and
# weighs words, but for translation, which comes after, and the learned numbers' file, labelled by its Voice decision.
_REPLAYING = frozenset(_within_the_code(module) for module in (clips, on_shelf, sys.modules[__name__]))
_NOT_MAKING_TURNS = (_within_the_code(bubbles).parent, _within_the_code(learned_numbers))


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


def _examples_of(clip: Clip, played: PlayedTable) -> TrainingExamples:
    """What the app's replay of `clip`, `played`, asked and weighed at each beat, each Local speaker and word given to its
    Speaker by the Reference."""
    reference = clip.reference
    stretches: dict[tuple[str, int], dict[float, float]] = defaultdict(dict)
    so_far: list[tuple[int, LocalSpeakerAsked, tuple[tuple[float, float], ...]]] = []
    for beat, local_speakers in enumerate(played.local_speakers_asked):
        for one in local_speakers:
            heard = stretches[one.phone, one.speaker]
            heard[one.start] = one.end
            so_far.append((beat, one, tuple(sorted(heard.items()))))
    said_by = {local: _said_by(sorted(heard.items()), reference) for local, heard in stretches.items()}
    return TrainingExamples(
        clip.name,
        clip.source_languages[0],
        tuple(
            LocalSpeakerExample(
                beat,
                one.phone,
                one.speaker,
                Pooled(np.array(one.summed), one.seconds),
                heard,
                said_by[one.phone, one.speaker],
            )
            for beat, one, heard in so_far
        ),
        _rows_of(played.words_taken, reference),
    )


def _rows_of(taken: Sequence[WordsTaken], reference: Sequence[Turn]) -> tuple[SpeakersRow, ...]:
    """Each Speaker's row of the words `taken`, each beat's apart: a word goes to whoever said most of `reference`'s
    words over it, else to who said the nearest."""
    said = sorted(((turn.speaker, word) for turn in reference for word in turn.words), key=lambda said: said[1].start_s)
    starts = [word.start_s for _, word in said]

    def whose(word: HeardWord) -> str:
        if (speaker := _said_by([(word.start, word.end)], reference)) is not None:
            return speaker
        place = bisect.bisect_left(starts, word.middle)
        near = [said[i] for i in (place - 1, place) if 0 <= i < len(said)]
        return min(near, key=lambda one: abs((one[1].start_s + one[1].end_s) / 2 - word.middle))[0]

    rows: dict[str, list[list[HeardWord]]] = defaultdict(list)
    if said:
        for beat in taken:
            theirs: dict[str, list[HeardWord]] = defaultdict(list)
            for word in beat.words:
                theirs[whose(word)].append(word)
            for speaker, words in theirs.items():
                rows[speaker].append(words)
    return tuple(
        SpeakersRow(
            tuple(tuple(words) for words in weighed),
            tuple(word for who, word in said if who == speaker),
        )
        for speaker, weighed in sorted(rows.items())
    )


def _said_by(stretches: Sequence[tuple[float, float]], reference: Sequence[Turn]) -> str | None:
    """The Speaker who said most of the words, by `reference`, within `stretches`; None for no word then."""
    said: dict[str, float] = defaultdict(float)
    for turn in reference:
        for word in turn.words:
            for start, end in stretches:
                overlap = min(end, word.end_s) - max(start, word.start_s)
                if overlap > 0:
                    said[turn.speaker] += overlap
    return max(said, key=lambda speaker: said[speaker]) if said else None
