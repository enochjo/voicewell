"""scripts/bench, the Benchmark's one command: it plays either benchmark, shows a run, makes the Test set and its Stored model
outputs, and fits the scorers. `bench` does what its words ask on the outside systems it is handed; `main` hands it the real ones."""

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
from voicewell.benchmark.mac import Mac, Stopped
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
from voicewell.session.transcript import learned_numbers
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
    "  scripts/bench make-clips                         English's Test set, from its Source meetings on this Mac\n"
    "  scripts/bench make-stored-model-outputs <code>   a language's Stored model outputs, on rented GPUs\n"
    "  scripts/bench fit-scorers                        the Voice decision and word scorer fitted on the Test "
    "set, their numbers written into the learned numbers' file"
)


@dataclass(frozen=True)
class Outside:
    """All that lies outside the Benchmark. What costs money, or needs a key, is made only when it is asked for."""

    # The Mac: its Home shelf, its Benchmark folder and its clock.
    mac: Mac
    # The folder naming each Source language's Test set.
    material: Path
    # Translates as a session playing these entries does.
    translator: Callable[[TranslationSection], SaysWhatItSends]
    quality_estimator: QualityEstimator
    # The GPUs to rent, and the secrets that go to them alone, as environment variables.
    gpus: Callable[[], tuple[Gpus, Mapping[str, str]]]
    # What the checkout this code runs from holds.
    code: Callable[[], PlayedOn]
    # Where the numbers the app ships are written.
    learned_numbers: Path
    # Shows a web page to whoever asked, until they stop it.
    show: Callable[[ASGIApp], None]


def bench(words: Sequence[str], outside: Outside) -> str:
    """Does what `words` ask, and gives what it did, as said for the owner. Raises Stopped, with nothing kept, when it can't,
    listing the commands for no command or an unknown one."""
    mac, test_sets = outside.mac, KeptTestSets(outside.material, outside.mac.shelf, outside.mac.test_sets)
    match words:
        case [word, *config] if word == DIARIZATION and len(config) <= 1:
            return _run_said(play(mac, test_sets, DiarizationBenchmark(), outside.code(), _config(config)))
        case [word, *asked] if word == TRANSLATION and len(asked) <= 2:
            direction, played = _direction(asked[:1], test_sets), _config(asked[1:])
            translator = outside.translator(played.config.translation)
            benchmark = TranslationBenchmark(direction, translator, outside.quality_estimator)
            return _run_said(play(mac, test_sets, benchmark, outside.code(), played))
        case [word, named] if word == _VIEW:
            outside.show(RunFolder.named(named, mac.runs).viewer_page())
            return ""
        case [word] if word == _VIEW:
            raise Stopped("Give scripts/bench view a run folder, or the name of a run.")
        case [word] if word == _MAKE_CLIPS:
            # Only here, as nothing else simulates a room.
            from voicewell.benchmark.test_set.making import make_clips

            return make_clips(test_sets, mac.benchmark_folder / "sources")
        case [word, language] if word == _MAKE_STORED_MODEL_OUTPUTS and language in LANGUAGES:
            # They are heard, and checked to replay, by the shipped Config, so it must play before any GPU is rented.
            PlayedConfig.read(None)
            gpus, secrets = outside.gpus()
            return hear_on_gpus(mac, test_sets, language, gpus, secrets)
        case [word, *_] if word == _MAKE_STORED_MODEL_OUTPUTS:
            raise Stopped(f"Give scripts/bench {word} the code of the Source language whose Test set it is for.")
        case [word] if word == _FIT_SCORERS:
            return fit_scorers(mac, test_sets, PlayedConfig.read(None).config, outside.learned_numbers)
        case _:
            raise Stopped(_COMMANDS)


def _config(asked: Sequence[str]) -> PlayedConfig:
    """The Config in the file `asked` names, or the shipped one."""
    return PlayedConfig.read(Path(asked[0]) if asked else None)


def _direction(asked: Sequence[str], test_sets: KeptTestSets) -> TranslationDirection:
    """The one Translation direction `asked` names as "from→to". Raises Stopped, in one line, for none, an unknown
    code, a language into itself, or a Source language with no Clips."""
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
class _MacBenchmarkFolder:
    """The Mac's Benchmark folder, kept out of git and shared by every checkout."""

    mac_benchmark_folder: str


@dataclass(frozen=True)
class _Translating:
    """The Anthropic key, for translating as the app does; read only by the Translation benchmark."""

    anthropic_api_key: str


@dataclass(frozen=True)
class _Renting:
    """Read only to rent GPUs: RunPod's key stays on the Mac, and the Hugging Face key goes only to the GPUs' model
    downloads."""

    runpod_api_key: str
    huggingface_token: str


def main() -> None:
    """scripts/bench: prints what `bench` did, or exits 1 saying why it couldn't. Each setting is an environment variable."""
    log_to_output(logging.WARNING)
    home, folder = read_settings(os.environ, HomeShelfSettings, _MacBenchmarkFolder)
    shelf = TigrisHomeShelf(home.tigris_home_bucket, BENCHMARK_FOLDER, home.tigris_home_key_id, home.tigris_home_secret)
    clock = SystemClock()

    def translator(entries: TranslationSection) -> HaikuTranslator:
        return HaikuTranslator(read_settings(os.environ, _Translating).anthropic_api_key, clock, entries)

    def gpus() -> tuple[Gpus, Mapping[str, str]]:
        renting = read_settings(os.environ, _Renting)
        # The Hugging Face key goes as HF_TOKEN, the name the models' downloads read it by.
        secrets = as_environment(home) | {"HF_TOKEN": renting.huggingface_token}
        return Gpus(RunPodAdapter(renting.runpod_api_key), clock), secrets

    outside = Outside(
        mac=Mac(shelf, Path(folder.mac_benchmark_folder), clock),
        material=MATERIAL,
        translator=translator,
        quality_estimator=MetricX(),
        gpus=gpus,
        code=_this_checkout,
        learned_numbers=Path(learned_numbers.__file__),
        show=_shown_in_the_browser,
    )
    try:
        print(bench(sys.argv[1:], outside))
    except Stopped as stopped:
        sys.exit(str(stopped))


def _shown_in_the_browser(page: ASGIApp) -> None:
    """Serves `page` on the Mac alone and opens it in the browser, until stopped."""
    listening = socket.create_server(("127.0.0.1", 0))
    address = f"http://127.0.0.1:{listening.getsockname()[1]}/"
    print(f"The Viewer is at {address}. Ctrl-C stops it.", flush=True)
    webbrowser.open(address)
    asyncio.run(uvicorn.Server(uvicorn.Config(page, lifespan="off", log_level="warning")).serve(sockets=[listening]))


def _this_checkout() -> PlayedOn:
    """The commit this checkout is at, and whether it holds unsaved changes, untracked files included, which a run keeps
    so a later run can name it."""
    commit, status = (
        subprocess.run(
            ["git", *asked], cwd=Path(__file__).parent, capture_output=True, text=True, check=True
        ).stdout.strip()
        for asked in (["rev-parse", "HEAD"], ["status", "--porcelain"])
    )
    return PlayedOn(commit, bool(status))
