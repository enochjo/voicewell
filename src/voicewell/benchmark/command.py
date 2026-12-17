"""The command scripts/bench, what it is asked and doing it, its outside services built from settings: `diarization`
and `translation <from>→<to>` play a benchmark on the 2×2, once by this checkout; `view <run>` shows a run;
`make-stored-model-outputs <code>` rents GPUs for Stored model outputs; and `fit-scorers <file>` fits the speaker
scorer on the Test set, writing its numbers into the learned numbers' file, as scripts/fit-scorers asks."""

import asyncio
import logging
import os
import socket
import subprocess
import sys
import webbrowser
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import uvicorn
from starlette.types import ASGIApp

from voicewell import languages
from voicewell.benchmark.clips import MATERIAL, BenchmarkMaterial
from voicewell.benchmark.comparison import comparison_said
from voicewell.benchmark.conditions import Conditions
from voicewell.benchmark.diarization import DIARIZATION, DiarizationBenchmark
from voicewell.benchmark.fitting import fit_scorers
from voicewell.benchmark.mac import Mac
from voicewell.benchmark.part import Benchmark
from voicewell.benchmark.run import PlayedConfig, PlayedOn, play
from voicewell.benchmark.stopped import Stopped
from voicewell.benchmark.stored_outputs import HomeShelfSettings, MakingStoredModelOutputs, hear_on_gpus
from voicewell.benchmark.translation import TranslationBenchmark, TranslationDirection
from voicewell.benchmark.translation.benchmark import TRANSLATION
from voicewell.benchmark.translation.quality_estimator.adapter import MetricX
from voicewell.benchmark.viewer.served import viewer_page
from voicewell.bubbles.translator.adapter import HaikuTranslator
from voicewell.candidates import TODAY
from voicewell.clock.adapter import SystemClock
from voicewell.hearing.listener.adapter import GpuModels
from voicewell.home_shelf.adapter import BENCHMARK_FOLDER, TigrisHomeShelf
from voicewell.renting import Renting
from voicewell.renting.runpod.adapter import RunPodAdapter
from voicewell.settings import Config, as_environment, read_settings
from voicewell.startups import log_to_output

_VIEW = "view"
_MAKE_STORED_MODEL_OUTPUTS = "make-stored-model-outputs"
_FIT_SCORERS = "fit-scorers"
_COMMANDS = (
    "scripts/bench takes one of these commands:\n"
    "  scripts/bench diarization [<config>]             the Diarization benchmark, playing the Config file given, "
    "else the shipped Config\n"
    "  scripts/bench translation <from>→<to> [<config>] the Translation benchmark in that direction, "
    "such as eng_Latn→kor_Hang, playing the Config file given, else the shipped Config\n"
    "  scripts/bench view <run>                         a run in the Viewer\n"
    "  scripts/bench make-stored-model-outputs <code>   a language's Stored model outputs, on rented GPUs\n"
    "  scripts/bench fit-scorers <file>                 the speaker scorer fitted on the Test set, its numbers "
    "written into the learned numbers' file, as scripts/fit-scorers asks"
)


@dataclass(frozen=True)
class Play:
    """Play a run of the 2×2 by the working copy and `config`, as `part` of the Benchmark, compared with the last kept
    run of that part."""

    part: Benchmark[Any]
    config: PlayedConfig


@dataclass(frozen=True)
class View:
    """Show the run `named`, a run folder or a run's name, in the Viewer."""

    named: str


@dataclass(frozen=True)
class MakeStoredModelOutputs:
    """Make the Stored model outputs of the Source language `source`'s Test set, the shipped Config being one that plays."""

    source: str


@dataclass(frozen=True)
class FitScorers:
    """Fit the speaker scorer on every Clip of the Test set by the shipped `config`, and write its numbers into the
    learned numbers' file `written_to`."""

    written_to: Path
    config: Config


type Command = Play | View | MakeStoredModelOutputs | FitScorers


def command_asked(
    asked: Sequence[str],
    material: BenchmarkMaterial,
    translation: Callable[[TranslationDirection, Config], TranslationBenchmark],
) -> Command:
    """The command `asked` names, the Translation benchmark made by `translation` for its direction and Config. Raises
    Stopped listing the commands for no command or an unknown one, and in one line for anything else, a Config too."""
    match asked:
        case [str() as word, *config] if word == DIARIZATION and len(config) <= 1:
            # The Diarization benchmark refits the speaker scorer for each Clip it holds out.
            return Play(DiarizationBenchmark(), PlayedConfig.read(_file(config), refits=True))
        case [str() as word, *direction] if word == TRANSLATION and len(direction) <= 2:
            played = PlayedConfig.read(_file(direction[1:]), refits=False)
            return Play(translation(_direction(direction[:1], material), played.config), played)
        case [str() as word, *named] if word == _VIEW:
            if len(named) != 1:
                raise Stopped("Give scripts/bench view a run folder, or the name of a run.")
            return View(named[0])
        case [str() as word, *rest] if word == _MAKE_STORED_MODEL_OUTPUTS:
            asked_for = _make_stored_model_outputs(rest)
            # Stored model outputs are heard, and checked to replay, by the shipped Config, so it must play first.
            PlayedConfig.read(None, refits=False)
            return asked_for
        case [str() as word, *written_to] if word == _FIT_SCORERS:
            if len(written_to) != 1:
                raise Stopped(f"Give scripts/bench {_FIT_SCORERS} the learned numbers' file to write into.")
            # The fit is what makes the Coefficients weigh the Config's speaker scorer inputs, so they needn't yet.
            return FitScorers(Path(written_to[0]), PlayedConfig.read(None, refits=True).config)
        case _:
            raise Stopped(_COMMANDS)


def _file(asked: Sequence[str]) -> Path | None:
    """The Config file `asked` names, or None for the shipped Config."""
    return Path(asked[0]) if asked else None


def _make_stored_model_outputs(asked: Sequence[str]) -> MakeStoredModelOutputs:
    """The Stored model outputs `asked` names as "<code>". Raises Stopped, in one line, for a language Voicewell doesn't
    know or any word after it."""
    if not asked or not languages.known(asked[0]):
        raise Stopped(
            f"Give scripts/bench {_MAKE_STORED_MODEL_OUTPUTS} the code of the Source language whose Test set it is for."
        )
    for word in asked[1:]:
        raise Stopped(f'"{word}" is nothing scripts/bench {_MAKE_STORED_MODEL_OUTPUTS} hears.')
    return MakeStoredModelOutputs(asked[0])


def _direction(asked: Sequence[str], material: BenchmarkMaterial) -> TranslationDirection:
    """The one Translation direction `asked` names as "from→to". Raises Stopped, in one line, for none, an unknown
    code, a language into itself, or a Source language with no Clips."""
    direction = TranslationDirection.written_as(asked[0]) if asked else None
    if direction is None:
        raise Stopped("Give scripts/bench translation a Translation direction, such as eng_Latn→kor_Hang.")
    for code in (direction.source, direction.target):
        if not languages.known(code):
            raise Stopped(
                f"scripts/bench doesn't know the language {code}: give a code from the languages table, such as zho_Hans."
            )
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


# The checkout this code runs from, whose code a run plays and a rented GPU runs.
_THIS_CHECKOUT = Path(__file__).parents[3]
# Runs playing at once on the Mac, the fastest of nine Diarization runs that doesn't swap (2026-12-17): 1 at a time ~380 s
# dry; 2 at once 266 s, 3 at once 202-226 s and 8 at once 355 s all swapped 0.5-4 GB (#1001).
_RUNS_AT_ONCE = 1


@dataclass(frozen=True)
class _MacBenchmarkFolder:
    """The Mac's Benchmark folder, kept out of git and shared by every checkout."""

    mac_benchmark_folder: str


@dataclass(frozen=True)
class _Guessing:
    """The Anthropic key, for guessing each "…" and translating as the app does; read only by the Translation
    benchmark."""

    anthropic_api_key: str


@dataclass(frozen=True)
class _Renting:
    """Read only by the make-stored-model-outputs command: RunPod's key stays on the Mac, and the Hugging Face key goes only to the
    GPU's model downloads."""

    runpod_api_key: str
    huggingface_token: str


def main() -> None:
    """scripts/bench diarization, translation <from>→<to>, make-stored-model-outputs <code>, fit-scorers <file> and
    view print what they did or serve; each exits 1 saying why it couldn't."""
    log_to_output(logging.WARNING)
    home, folder = read_settings(os.environ, HomeShelfSettings, _MacBenchmarkFolder)
    shelf = TigrisHomeShelf(home.tigris_home_bucket, BENCHMARK_FOLDER, home.tigris_home_key_id, home.tigris_home_secret)
    clock = SystemClock()
    mac = Mac(shelf, Path(folder.mac_benchmark_folder), clock, _RUNS_AT_ONCE)
    builds = GpuModels.builds_of(TODAY.speech_model)
    material = BenchmarkMaterial(MATERIAL)
    try:
        match command_asked(sys.argv[1:], material, lambda direction, config: _translation(direction, config, clock)):
            case View(named):
                _served(viewer_page(named, mac.runs))
            case MakeStoredModelOutputs(source):
                renting = read_settings(os.environ, _Renting)
                # Only the GPU sees these: the Home shelf's keys, and the Hugging Face key as HF_TOKEN, the name the
                # models' downloads read it by.
                secrets = as_environment(home) | {"HF_TOKEN": renting.huggingface_token}
                runpod = Renting(RunPodAdapter(renting.runpod_api_key), clock)
                gpus = MakingStoredModelOutputs(material.test_set(source), builds, runpod, secrets, _THIS_CHECKOUT)
                print(hear_on_gpus(mac, gpus))
            case FitScorers(written_to, config):
                print(fit_scorers(mac, material, builds, _THIS_CHECKOUT, written_to, config))
            case Play(part, config):
                folder_kept = play(mac, Conditions(material, builds, _THIS_CHECKOUT), part, _played_on(), config)
                print(comparison_said(folder_kept))
                print(f"View it: scripts/bench view {folder_kept.name}")
                print(f"The run is kept in {folder_kept}.")
    except Stopped as stopped:
        sys.exit(str(stopped))


def _translation(direction: TranslationDirection, config: Config, clock: SystemClock) -> TranslationBenchmark:
    """The Translation benchmark in `direction`, translating as a session playing `config` does and estimating on the
    Mac."""
    guessing = read_settings(os.environ, _Guessing)
    haiku = HaikuTranslator(guessing.anthropic_api_key, clock, config.translation)
    return TranslationBenchmark(direction, haiku, haiku.sent, MetricX())


def _served(page: ASGIApp) -> None:
    """Serves `page` on the Mac alone and opens it in the browser, until stopped."""
    listening = socket.create_server(("127.0.0.1", 0))
    address = f"http://127.0.0.1:{listening.getsockname()[1]}/"
    print(f"The Viewer is at {address}. Ctrl-C stops it.", flush=True)
    webbrowser.open(address)
    asyncio.run(uvicorn.Server(uvicorn.Config(page, lifespan="off", log_level="warning")).serve(sockets=[listening]))


def _played_on() -> PlayedOn:
    """The commit this checkout is at, and whether it holds unsaved changes, untracked files included, which a run keeps
    so a later run can name it."""
    commit, status = (
        subprocess.run(["git", *asked], cwd=_THIS_CHECKOUT, capture_output=True, text=True, check=True).stdout.strip()
        for asked in (["rev-parse", "HEAD"], ["status", "--porcelain"])
    )
    return PlayedOn(commit, bool(status))
