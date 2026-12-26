from pathlib import Path

from voicewell.benchmark.fitting.fit import choices_in, fitted
from voicewell.benchmark.machine import Machine
from voicewell.benchmark.stored_outputs.transcripts import every_copied
from voicewell.benchmark.test_set import KeptTestSets
from voicewell.benchmark.test_set.making import SOURCE_LANGUAGE
from voicewell.session.config import shipped_config
from voicewell.shared.languages import LANGUAGES
from voicewell.shared.wire import written


def fit_scorers(machine: Machine, test_sets: KeptTestSets, written_to: Path) -> str:
    clips = test_sets.clips(SOURCE_LANGUAGE)
    transcripts = every_copied(machine, clips)
    with machine.turn("scripts/bench fit-scorers"):
        choices = choices_in(clips, transcripts, shipped_config())
    written_to.write_text(f"{written(fitted(choices.values()))}\n", encoding="utf-8")
    return (
        f"Fitted the Voice decision and the word scorer on {LANGUAGES[SOURCE_LANGUAGE].english_name}'s Test set's "
        f"{len(clips)} Clips, and wrote their numbers into {written_to}."
    )
