"""scripts/fit-scorers: the Voice decision and the word scorer fitted on every Clip of English's Test set, their numbers
written into the learned numbers' file as the app ships them. It makes no reading of its own: the Diarization benchmark
is the reading."""

import re
from dataclasses import asdict
from pathlib import Path

from voicewell.benchmark.clips import BenchmarkMaterial, kept_clips
from voicewell.benchmark.fitting.cross_validation import SOURCE_LANGUAGE, training_examples_said
from voicewell.benchmark.fitting.examples import training_set
from voicewell.benchmark.fitting.fit import choices_of, fitted
from voicewell.benchmark.mac import Mac
from voicewell.benchmark.stopped import Stopped
from voicewell.benchmark.stored_outputs import StoredModelOutputsOnShelf
from voicewell.session.config import Config
from voicewell.session.transcript.voice_decision import VoiceDecisionNumbers
from voicewell.session.transcript.word_scorer import WordScorerNumbers
from voicewell.shared import languages

# The names the learned numbers' file holds each scorer's numbers under.
_VOICE_DECISION = "VOICE_DECISION"
_WORD_SCORER = "WORD_SCORER"


def fit_scorers(
    mac: Mac, material: BenchmarkMaterial, builds: tuple[str, ...], code: Path, written_to: Path, config: Config
) -> str:
    """Fits the Voice decision and the word scorer on English's Test set, heard with models at `builds`, by `code`
    playing `config`; writes them into `written_to` and says so. Raises Stopped naming each Clip with no outputs."""
    clips = kept_clips(material.test_set(SOURCE_LANGUAGE), mac.shelf, mac.local_copies)
    stored_outputs = StoredModelOutputsOnShelf(mac, builds)
    stored_outputs.copied_every(clips)
    with mac.turn("scripts/fit-scorers"):
        learned_from = training_set(clips, stored_outputs, code, config)
    scorers = fitted([choices_of(each) for each in learned_from.examples])
    _write(_VOICE_DECISION, scorers.decision, written_to)
    _write(_WORD_SCORER, scorers.word_scorer, written_to)
    return (
        f"Fitted the Voice decision and the word scorer on {languages.english_name(SOURCE_LANGUAGE)}'s Test set's "
        f"{len(clips)} Clips, and wrote their numbers into {written_to}.\n"
        f"{training_examples_said(learned_from.made, learned_from.reused)}"
    )


def _write(name: str, numbers: VoiceDecisionNumbers | WordScorerNumbers, written_to: Path) -> None:
    """Replaces the numbers held under `name` in the learned numbers' file `written_to` with `numbers`, leaving all else
    as it is."""
    # Written as the formatter writes them, so the file stays as the Static checks want it.
    fields = "".join(f"    {field}={value!r},\n" for field, value in asdict(numbers).items())
    written = f"{name} = {type(numbers).__name__}(\n{fields})\n"
    kept, replaced = re.subn(
        rf"^{name} = \w+\(\n(?:    .*\n)*\)\n",
        written.replace("\\", r"\\"),
        written_to.read_text(),
        flags=re.M,
    )
    if replaced != 1:
        raise Stopped(f"{written_to} doesn't hold {name} once, so nothing was written.")
    written_to.write_text(kept)
