import asyncio
import logging
import os
import socket
import subprocess
import sys
import webbrowser
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import uvicorn
from starlette.types import ASGIApp

from voicewell.benchmark.fitting.shipped import fit_scorers
from voicewell.benchmark.machine import Machine, Stopped
from voicewell.benchmark.parts.diarization import DIARIZATION, DiarizationBenchmark
from voicewell.benchmark.parts.part import TranslationDirection
from voicewell.benchmark.parts.translation import TRANSLATION, SaysWhatItSends, TranslationBenchmark
from voicewell.benchmark.parts.translation.quality_estimator import QualityEstimator
from voicewell.benchmark.parts.translation.quality_estimator.adapter import MetricX
from voicewell.benchmark.run import PlayedConfig, PlayedOn, RunFolder, play
from voicewell.benchmark.stored_outputs.on_the_gpu import HomeShelfSettings
from voicewell.benchmark.stored_outputs.renting_gpus import hear_on_gpus
from voicewell.benchmark.test_set import MATERIAL, KeptTestSets
from voicewell.gpus import Gpus
from voicewell.gpus.runpod.adapter import RunPodAdapter
from voicewell.session.bubbles.translator.adapter import HaikuTranslator
from voicewell.session.config import TranslationSection
from voicewell.session.transcript import LEARNED_NUMBERS
from voicewell.shared.clock.adapter import SystemClock
from voicewell.shared.home_shelf.adapter import BENCHMARK_FOLDER, TigrisHomeShelf
from voicewell.shared.languages import LANGUAGES
from voicewell.shared.settings import as_environment, log_to_output, read_settings

_VIEW = "view"
_MAKE_CLIPS = "make-clips"
_MAKE_STORED_MODEL_OUTPUTS = "make-stored-model-outputs"
_FIT_SCORERS = "fit-scorers"
_COMMANDS = (
    "scripts/bench takes one of these commands:\n"
    "  scripts/bench diarization [<config>]             the Diarization benchmark, playing the Config file given, "
    "else the shipped Config\n"
    "  scripts/bench translation <from>→<to> [<config>] the Translation benchmark in that direction, "
    "such as eng_Latn→kor_Hang, playing the Config file given, else the shipped Config\n"
    "  scripts/bench view <run>                         a run in the Viewer\n"
    "  scripts/bench make-clips                         English's Test set, from its Source meetings on this machine\n"
    "  scripts/bench make-stored-model-outputs <code>   a language's Stored model outputs, on rented GPUs\n"
    "  scripts/bench fit-scorers                        the Voice decision and word scorer fitted on the Test "
    "set, their numbers written into the learned numbers' file"
)


@dataclass(frozen=True)
class Outside:
    machine: Machine
    material: Path
    translator: Callable[[TranslationSection], SaysWhatItSends]
    quality_estimator: QualityEstimator
    gpus: Callable[[], tuple[Gpus, Mapping[str, str]]]
    code: Callable[[], PlayedOn]
    learned_numbers: Path
    show: Callable[[ASGIApp], None]


def bench(words: Sequence[str], outside: Outside) -> str:
    machine = outside.machine
    test_sets = KeptTestSets(outside.material, machine.shelf, machine.test_sets)
    match words:
        case [word, *config] if word == DIARIZATION and len(config) <= 1:
            return _run_said(play(machine, test_sets, DiarizationBenchmark(), outside.code(), _config(config)))
        case [word, *asked] if word == TRANSLATION and len(asked) <= 2:
            direction, played = _direction(asked[:1], test_sets), _config(asked[1:])
            translator = outside.translator(played.config.translation)
            benchmark = TranslationBenchmark(direction, translator, outside.quality_estimator)
            return _run_said(play(machine, test_sets, benchmark, outside.code(), played))
        case [word, named] if word == _VIEW:
            outside.show(RunFolder.named(named, machine.runs).viewer_page())
            return ""
        case [word] if word == _VIEW:
            raise Stopped("Give scripts/bench view a run folder, or the name of a run.")
        case [word] if word == _MAKE_CLIPS:
            from voicewell.benchmark.test_set.making import make_clips

            return make_clips(test_sets, machine.benchmark_folder / "sources")
        case [word, language] if word == _MAKE_STORED_MODEL_OUTPUTS and language in LANGUAGES:
            shipped = PlayedConfig.read(None).config
            gpus, secrets = outside.gpus()
            return hear_on_gpus(machine, test_sets.clips(language), shipped, gpus, secrets)
        case [word, *_] if word == _MAKE_STORED_MODEL_OUTPUTS:
            raise Stopped(f"Give scripts/bench {word} the code of the Source language whose Test set it is for.")
        case [word] if word == _FIT_SCORERS:
            return fit_scorers(machine, test_sets, PlayedConfig.read(None).config, outside.learned_numbers)
        case _:
            raise Stopped(_COMMANDS)


def _config(asked: Sequence[str]) -> PlayedConfig:
    return PlayedConfig.read(Path(asked[0]) if asked else None)


def _direction(asked: Sequence[str], test_sets: KeptTestSets) -> TranslationDirection:
    direction = TranslationDirection.written_as(asked[0]) if asked else None
    if direction is None:
        raise Stopped("Give scripts/bench translation a Translation direction, such as eng_Latn→kor_Hang.")
    for code in (direction.source, direction.target):
        if code not in LANGUAGES:
            raise Stopped(
                f"scripts/bench doesn't know the language {code}: give a code from the languages table, such as zho_Hans."
            )
    if direction.source == direction.target:
        raise Stopped(
            f"{direction.said()} isn't a Translation direction: name a language other than {direction.source}."
        )
    if not test_sets.has(direction.source):
        raise Stopped(
            f"{LANGUAGES[direction.source].english_name} has no Clips to translate from yet, so "
            f"{direction.said()} can't be played: make its Test set first."
        )
    return direction


def _run_said(run: RunFolder) -> str:
    return f"{run.comparison_said}\nView it: scripts/bench view {run.path.name}\nThe run is kept in {run.path}."


@dataclass(frozen=True)
class _BenchmarkFolderPath:
    benchmark_folder_path: str


@dataclass(frozen=True)
class _Translating:
    anthropic_api_key: str


@dataclass(frozen=True)
class _Renting:
    runpod_api_key: str
    huggingface_token: str


def main() -> None:
    log_to_output(logging.WARNING)
    home, folder = read_settings(os.environ, HomeShelfSettings, _BenchmarkFolderPath)
    shelf = TigrisHomeShelf(
        home.tigris_home_bucket, folder=BENCHMARK_FOLDER, key_id=home.tigris_home_key_id, secret=home.tigris_home_secret
    )
    clock = SystemClock()

    def translator(entries: TranslationSection) -> HaikuTranslator:
        return HaikuTranslator(read_settings(os.environ, _Translating).anthropic_api_key, clock, entries)

    def gpus() -> tuple[Gpus, Mapping[str, str]]:
        renting = read_settings(os.environ, _Renting)
        secrets = as_environment(home) | {"HF_TOKEN": renting.huggingface_token}
        return Gpus(RunPodAdapter(renting.runpod_api_key), clock), secrets

    outside = Outside(
        machine=Machine(shelf, Path(folder.benchmark_folder_path), clock),
        material=MATERIAL,
        translator=translator,
        quality_estimator=MetricX(),
        gpus=gpus,
        code=_this_checkout,
        learned_numbers=LEARNED_NUMBERS,
        show=_shown_in_the_browser,
    )
    try:
        print(bench(sys.argv[1:], outside))
    except Stopped as stopped:
        sys.exit(str(stopped))


def _shown_in_the_browser(page: ASGIApp) -> None:
    listening = socket.create_server(("127.0.0.1", 0))
    address = f"http://127.0.0.1:{listening.getsockname()[1]}/"
    print(f"The Viewer is at {address}. Ctrl-C stops it.", flush=True)
    webbrowser.open(address)
    asyncio.run(uvicorn.Server(uvicorn.Config(page, lifespan="off", log_level="warning")).serve(sockets=[listening]))


def _this_checkout() -> PlayedOn:
    commit, status = (
        subprocess.run(
            ["git", *asked], cwd=Path(__file__).parent, capture_output=True, text=True, check=True
        ).stdout.strip()
        for asked in (["rev-parse", "HEAD"], ["status", "--porcelain"])
    )
    return PlayedOn(commit, bool(status))
