"""What scripts/bench is asked (ADR 179): `diarization`, `translation <from>→<to>`, `view <run>` or
`make-stored-model-outputs <code> [training]`, and the side command a run asks of each side's code."""

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from voicewell import languages
from voicewell.benchmark.language_material import BenchmarkMaterial
from voicewell.benchmark.stopped import Stopped
from voicewell.benchmark.two_by_two import DiarizationBenchmark, TranslationBenchmark, TwoByTwo
from voicewell.benchmark.two_by_two.translating import TranslationDirection

_VIEW = "view"
_MAKE_STORED_MODEL_OUTPUTS = "make-stored-model-outputs"
_TRAINING = "training"
_SIDE = "side"
_COMMANDS = (
    "scripts/bench takes one of these commands:\n"
    "  scripts/bench diarization                                  the Diarization benchmark, before and after\n"
    "  scripts/bench translation <from>→<to>                      the Translation benchmark in that direction, "
    "such as eng_Latn→kor_Hang\n"
    "  scripts/bench view <run>                                   a run in the Viewer\n"
    "  scripts/bench make-stored-model-outputs <code> [training]  a language's Stored model outputs, on rented GPUs"
)
# The arrow between a direction's two codes, typed as "→" or "->".
_ARROW = re.compile(r"\s*(?:→|->)\s*")

type Part = DiarizationBenchmark | TranslationBenchmark


@dataclass(frozen=True)
class Play:
    """Play a run of the 2×2 before and after the change, as `part` of the Benchmark."""

    part: Part


@dataclass(frozen=True)
class PlaySide:
    """Play one side of a run into `folder`, as `part` of the Benchmark."""

    folder: Path
    part: Part


@dataclass(frozen=True)
class View:
    """Show the run `named`, a run folder or a run's name, in the Viewer."""

    named: str


@dataclass(frozen=True)
class MakeStoredModelOutputs:
    """Make the Stored model outputs of the Source language `source`'s Test set, and its Training set's if `training`."""

    source: str
    training: bool


type Command = Play | PlaySide | View | MakeStoredModelOutputs


def command_asked(
    asked: Sequence[str],
    material: BenchmarkMaterial,
    translation: Callable[[TranslationDirection], TranslationBenchmark],
) -> Command:
    """The command `asked`, as scripts/bench is given it, names, the Translation benchmark made by `translation`. Raises
    Stopped listing the commands for no command or an unknown one, and in one line for anything else it can't do."""
    match asked:
        case [str() as word] if word == DiarizationBenchmark.name:
            return Play(DiarizationBenchmark())
        case [str() as word, *direction] if word == TranslationBenchmark.name and len(direction) <= 1:
            return Play(translation(_direction(direction, material)))
        case [str() as word, *named] if word == _VIEW:
            if len(named) != 1:
                raise Stopped("Give scripts/bench view a run folder, or the name of a run.")
            return View(named[0])
        case [str() as word, *rest] if word == _MAKE_STORED_MODEL_OUTPUTS:
            return _make_stored_model_outputs(rest)
        case [str() as word, str() as plays, folder, *direction] if (
            word == _SIDE and plays == TwoByTwo.name and len(direction) <= 1
        ):
            part = translation(_direction(direction, material)) if direction else DiarizationBenchmark()
            return PlaySide(Path(folder), part)
        case _:
            raise Stopped(_COMMANDS)


def side_asked(folder: Path, part: Part) -> list[str]:
    """What a run asks scripts/bench, to play one side into `folder` as `part` of the Benchmark."""
    match part:
        case DiarizationBenchmark():
            return [_SIDE, TwoByTwo.name, str(folder)]
        case TranslationBenchmark(direction=direction):
            return [_SIDE, TwoByTwo.name, str(folder), str(direction)]


def _make_stored_model_outputs(asked: Sequence[str]) -> MakeStoredModelOutputs:
    """The Stored model outputs `asked` names as "<code> [training]". Raises Stopped, in one line, for a language
    Voicewell doesn't know or a word after it other than training."""
    if not asked or not languages.known(asked[0]):
        raise Stopped(
            f"Give scripts/bench {_MAKE_STORED_MODEL_OUTPUTS} the code of the Source language whose Test material it "
            "is for."
        )
    for word in asked[1:]:
        if word != _TRAINING:
            raise Stopped(f'"{word}" is nothing scripts/bench {_MAKE_STORED_MODEL_OUTPUTS} hears.')
    return MakeStoredModelOutputs(asked[0], _TRAINING in asked[1:])


def _direction(asked: Sequence[str], material: BenchmarkMaterial) -> TranslationDirection:
    """The one Translation direction `asked` names as "from→to". Raises Stopped, in one line, for none, an unknown
    code, a language into itself, or a Source language with no Clips."""
    codes = _ARROW.split(asked[0].strip()) if asked else []
    if len(codes) != 2:
        raise Stopped("Give scripts/bench translation a Translation direction, such as eng_Latn→kor_Hang.")
    for code in codes:
        if not languages.known(code):
            raise Stopped(
                f"scripts/bench doesn't know the language {code}: give a code from the languages table, such as zho_Hans."
            )
    direction = TranslationDirection(codes[0], codes[1])
    if direction.source == direction.target:
        raise Stopped(
            f"{direction.said()} isn't a Translation direction: name a language other than {direction.source}."
        )
    if not material.has_clips(direction.source):
        raise Stopped(
            f"{languages.english_name(direction.source)} has no Clips to translate from yet, so "
            f"{direction.said()} can't be played: make its Test set first."
        )
    return direction
