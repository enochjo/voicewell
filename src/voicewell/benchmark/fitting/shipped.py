"""scripts/fit-scorers: the speaker scorer fitted on every Clip of English's Test set, its numbers written into the
learned numbers' file as the app ships them. It makes no reading of its own: the Diarization benchmark is the reading."""

import re
from pathlib import Path

from voicewell import languages
from voicewell.benchmark.clips import BenchmarkMaterial, kept_clips
from voicewell.benchmark.fitting.cross_validation import SOURCE_LANGUAGE, training_examples_said
from voicewell.benchmark.fitting.examples import KeptTrainingExamples
from voicewell.benchmark.fitting.fit import fitted
from voicewell.benchmark.mac import Mac
from voicewell.benchmark.stopped import Stopped
from voicewell.benchmark.stored_outputs import StoredModelOutputsOnShelf
from voicewell.transcript.speaker_scorer import SpeakerScorerNumbers

_SPEAKER_SCORER = "SPEAKER_SCORER"


def fit_scorers(mac: Mac, material: BenchmarkMaterial, builds: tuple[str, ...], code: Path, written_to: Path) -> str:
    """Fits the speaker scorer on every Clip of English's Test set, heard with models at `builds`, by the code in `code`;
    writes it into `written_to` and says so. Raises Stopped, in one line, naming each Clip with no Stored model outputs."""
    clips = kept_clips(material.test_set(SOURCE_LANGUAGE), mac.shelf, mac.local_copies)
    stored_outputs = StoredModelOutputsOnShelf(mac.shelf, builds)
    stored_outputs.copied_every(clips, mac.stored_outputs)
    kept = KeptTrainingExamples(stored_outputs, mac.stored_outputs, code)
    with mac.turn("scripts/fit-scorers"):
        examples = [kept.of(clip) for clip in clips]
    decisions = fitted(each for each, _ in examples)
    _write(decisions.speaker_scorer, written_to)
    made = sum(made_now for _, made_now in examples)
    return (
        f"Fitted the speaker scorer on {languages.english_name(SOURCE_LANGUAGE)}'s Test set's {len(clips)} Clips, and "
        f"wrote its numbers into {written_to}.\n{training_examples_said(made, len(clips) - made)}"
    )


def _write(numbers: SpeakerScorerNumbers, written_to: Path) -> None:
    """Replaces the speaker scorer's numbers in the learned numbers' file `written_to`, leaving all else as it is."""
    fields = "".join(f"    {field}={getattr(numbers, field)!r},\n" for field in numbers.__dataclass_fields__)
    written = f"{_SPEAKER_SCORER} = {type(numbers).__name__}(\n{fields})\n"
    kept, replaced = re.subn(
        rf"^{_SPEAKER_SCORER} = \w+\(\n(?:    .*\n)*\)\n",
        written.replace("\\", r"\\"),
        written_to.read_text(),
        flags=re.M,
    )
    if replaced != 1:
        raise Stopped(f"{written_to} doesn't hold the speaker scorer's numbers once, so nothing was written.")
    written_to.write_text(kept)
