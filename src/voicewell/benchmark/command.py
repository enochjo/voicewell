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

import httpx2
import uvicorn
from starlette.types import ASGIApp

from voicewell.benchmark.fitting.shipped import fit_scorers
from voicewell.benchmark.machine import Machine, Stopped
from voicewell.benchmark.parts.diarization import DiarizationBenchmark
from voicewell.benchmark.parts.part import DIARIZATION, TRANSLATION, Benchmark, Figures, TranslationDirection
from voicewell.benchmark.parts.translation import SaysWhatItSends, TranslationBenchmark
from voicewell.benchmark.parts.translation.quality_estimator import QualityEstimator
from voicewell.benchmark.parts.translation.quality_estimator.adapter import MetricX
from voicewell.benchmark.run import PlayedConfig, PlayedOn, RunFolder, play
from voicewell.benchmark.stored_outputs.on_the_gpu import HomeShelfSettings, benchmarks_shelf
from voicewell.benchmark.stored_outputs.renting_gpus import Renting, hear_on_gpus
from voicewell.benchmark.test_set import MATERIAL, KeptTestSets
from voicewell.benchmark.test_set.making import make_clips
from voicewell.gpus import Gpus
from voicewell.gpus.runpod.adapter import RunPodAdapter
from voicewell.session.bubbles.translator.adapter import HaikuTranslator
from voicewell.session.config import TranslationSection
from voicewell.session.transcript import LEARNED_NUMBERS
from voicewell.shared.clock.adapter import SystemClock
from voicewell.shared.languages import LANGUAGES
from voicewell.shared.settings import as_environment, log_to_output, read_settings

_USAGE = (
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
    renting: Callable[[], Renting]
    code: Callable[[], PlayedOn]
    learned_numbers: Path
    show: Callable[[ASGIApp], None]

    @property
    def test_sets(self) -> KeptTestSets:
        return KeptTestSets(self.material, self.machine.shelf, self.machine.test_sets)


def bench(words: Sequence[str], outside: Outside) -> str:
    match words:
        case [word, *asked] if word in _COMMANDS:
            return _COMMANDS[word](asked, outside)
        case _:
            raise Stopped(_USAGE)


def _diarization(asked: Sequence[str], outside: Outside) -> str:
    if len(asked) > 1:
        raise Stopped(_USAGE)
    return _played(DiarizationBenchmark(), outside, config=_config(asked))


def _translation(asked: Sequence[str], outside: Outside) -> str:
    typed, config = "".join(asked[:1]), asked[1:]
    if len(config) > 1:
        raise Stopped(_USAGE)
    direction, played = _direction(typed, outside.test_sets), _config(config)
    translator = outside.translator(played.config.translation)
    return _played(TranslationBenchmark(direction, translator, outside.quality_estimator), outside, config=played)


def _played[Unfinished, F: Figures](
    benchmark: Benchmark[Unfinished, F], outside: Outside, *, config: PlayedConfig
) -> str:
    run = play(outside.machine, outside.test_sets, benchmark, code=outside.code(), config=config)
    return f"{run.comparison_said}\nView it: scripts/bench view {run.path.name}\nThe run is kept in {run.path}."


def _view(asked: Sequence[str], outside: Outside) -> str:
    match asked:
        case [named]:
            outside.show(RunFolder.named(named, outside.machine.runs).viewer_page())
            return ""
        case []:
            raise Stopped("Give scripts/bench view a run folder, or the name of a run.")
        case _:
            raise Stopped(_USAGE)


def _make_clips(asked: Sequence[str], outside: Outside) -> str:
    if asked:
        raise Stopped(_USAGE)
    return make_clips(outside.test_sets, outside.machine.benchmark_folder / "sources")


def _make_stored_model_outputs(asked: Sequence[str], outside: Outside) -> str:
    match asked:
        case [language] if language in LANGUAGES:
            renting = outside.renting()
            return hear_on_gpus(outside.machine, outside.test_sets.clips(language), renting)
        case _:
            raise Stopped(
                "Give scripts/bench make-stored-model-outputs the code of the Source language whose Test set it is for."
            )


def _fit_scorers(asked: Sequence[str], outside: Outside) -> str:
    if asked:
        raise Stopped(_USAGE)
    return fit_scorers(outside.machine, outside.test_sets, outside.learned_numbers)


_COMMANDS: Mapping[str, Callable[[Sequence[str], Outside], str]] = {
    DIARIZATION: _diarization,
    TRANSLATION: _translation,
    "view": _view,
    "make-clips": _make_clips,
    "make-stored-model-outputs": _make_stored_model_outputs,
    "fit-scorers": _fit_scorers,
}


def _config(asked: Sequence[str]) -> PlayedConfig:
    return PlayedConfig.read(Path(asked[0])) if asked else PlayedConfig.the_shipped()


def _direction(typed: str, test_sets: KeptTestSets) -> TranslationDirection:
    try:
        direction = TranslationDirection.written_as(typed)
    except ValueError as unread:
        raise Stopped("Give scripts/bench translation a Translation direction, such as eng_Latn→kor_Hang.") from unread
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


@dataclass(frozen=True)
class _BenchmarkSettings:
    home: HomeShelfSettings
    benchmark_folder_path: str


@dataclass(frozen=True)
class _Translating:
    anthropic_api_key: str


@dataclass(frozen=True)
class _RentingAccounts:
    runpod_api_key: str
    huggingface_token: str


def main() -> None:
    log_to_output(logging.WARNING)
    settings = read_settings(os.environ, _BenchmarkSettings)
    clock = SystemClock()

    def translator(entries: TranslationSection) -> HaikuTranslator:
        api_key = read_settings(os.environ, _Translating).anthropic_api_key
        return HaikuTranslator(api_key, clock, entries, made=httpx2.AsyncHTTPTransport)

    def renting() -> Renting:
        accounts = read_settings(os.environ, _RentingAccounts)
        gpus = Gpus(RunPodAdapter(accounts.runpod_api_key, httpx2.AsyncHTTPTransport), clock)
        return Renting(gpus, as_environment(settings.home) | {"HF_TOKEN": accounts.huggingface_token})

    outside = Outside(
        machine=Machine(benchmarks_shelf(settings.home), Path(settings.benchmark_folder_path), clock),
        material=MATERIAL,
        translator=translator,
        quality_estimator=MetricX(clock),
        renting=renting,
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
