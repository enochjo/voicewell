"""The command scripts/bench, its outside services built from settings: alone it runs the Diarization and Translation
benchmarks on the 2×2, in every run's Translation direction, and `<code>` or `<from>→<to>` in the directions it names
instead, playing each side with `side`; `make-stored-model-outputs <code>` rents GPUs for Stored model outputs;
`view <run>` shows a run."""

import asyncio
import logging
import os
import socket
import subprocess
import sys
import webbrowser
from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path

import uvicorn
from starlette.types import ASGIApp

from voicewell.benchmark.checkouts import Checkouts
from voicewell.benchmark.making_stored_model_outputs import MakingStoredModelOutputs, HomeShelfSettings, hear_on_gpus
from voicewell import languages
from voicewell.benchmark.two_by_two import TwoByTwo
from voicewell.benchmark.two_by_two.directions import directions_asked
from voicewell.benchmark.language_material import MATERIAL, BenchmarkMaterial
from voicewell.benchmark.mac import Mac
from voicewell.benchmark.two_by_two_run import run_two_by_two
from voicewell.benchmark.one_side import side
from voicewell.benchmark.run_folder import comparison_said
from voicewell.benchmark.stopped import Stopped
from voicewell.benchmark.two_by_two.quality_estimator.adapter import MetricX
from voicewell.benchmark.viewer import viewer_page
from voicewell.bubbles.translator.adapter import HaikuTranslator
from voicewell.candidates import TODAY
from voicewell.clock.adapter import SystemClock
from voicewell.hearing.listener.adapter import GpuModels
from voicewell.home_shelf.adapter import BENCHMARK_FOLDER, TigrisHomeShelf
from voicewell.renting import Renting
from voicewell.renting.runpod.adapter import RunPodAdapter
from voicewell.settings import as_environment, read_settings
from voicewell.startups import log_to_output

# The checkout this code runs from, whose code a rented GPU runs.
_THIS_CHECKOUT = Path(__file__).parents[3]
_MAKE_STORED_MODEL_OUTPUTS = "make-stored-model-outputs"
_SIDE = "side"
_VIEW = "view"
# Real seconds the code before or after a change may take to play its side. Guessed: hours past the slowest side
# expected.
_SIDE_LIMIT_SECONDS = 3 * 3600


@dataclass(frozen=True)
class _MacBenchmarkFolder:
    """The Mac's Benchmark folder, kept out of git and shared by every checkout."""

    mac_benchmark_folder: str


@dataclass(frozen=True)
class _Guessing:
    """The Anthropic key, for guessing each "…" and translating as the app does; making outputs never reads it."""

    anthropic_api_key: str


@dataclass(frozen=True)
class _Renting:
    """Read only by the make-stored-model-outputs command: RunPod's key stays on the Mac, and the Hugging Face key goes only to the
    GPU's model downloads."""

    runpod_api_key: str
    huggingface_token: str


def main() -> None:
    """scripts/bench alone, <code>, <from>→<to>, make-stored-model-outputs <code> [training] and view print
    what they did or serve, and side, which a run asks for, nothing; each exits 1 saying in one line why it couldn't."""
    log_to_output(logging.WARNING)
    asked = sys.argv[1:]
    home, folder = read_settings(os.environ, HomeShelfSettings, _MacBenchmarkFolder)
    shelf = TigrisHomeShelf(home.tigris_home_bucket, BENCHMARK_FOLDER, home.tigris_home_key_id, home.tigris_home_secret)
    clock = SystemClock()
    mac = Mac(shelf, Path(folder.mac_benchmark_folder), clock)
    builds = GpuModels.builds_of(TODAY.speech_model)
    material = BenchmarkMaterial(MATERIAL)
    try:
        if asked[:1] == [_VIEW]:
            _served(viewer_page(asked[1:], mac.runs))
            return
        if asked[:1] == [_MAKE_STORED_MODEL_OUTPUTS]:
            source = _source_language(asked[1:], _MAKE_STORED_MODEL_OUTPUTS)
            renting = read_settings(os.environ, _Renting)
            # Only the GPU sees these: the Home shelf's keys, and the Hugging Face key as HF_TOKEN, the name the models'
            # downloads read it by.
            secrets = as_environment(home) | {"HF_TOKEN": renting.huggingface_token}
            runpod = Renting(RunPodAdapter(renting.runpod_api_key), clock)
            # A language with no Test set yet may still hear its Training set.
            test = material.test_set(source) if material.has_clips(source) else None
            training = material.training_set(source)
            gpus = MakingStoredModelOutputs(test, training, builds, runpod, secrets, _THIS_CHECKOUT)
            print(hear_on_gpus(asked[2:], mac, gpus))
            return
        guessing = read_settings(os.environ, _Guessing)
        haiku = HaikuTranslator(guessing.anthropic_api_key, clock)
        # Haiku translates with the API key, as in a session; MetricX gives Quality estimates on the Mac, loaded once if ever.
        metricx = MetricX()
        benchmark = TwoByTwo(material, builds, haiku, haiku.sent, metricx)
        if asked[:1] == [_SIDE]:
            side(asked[1:], mac, benchmark)
            return
        if len(asked) > 1:
            sys.exit(
                "Give scripts/bench one language or Translation direction, such as zho_Hans or eng_Latn→zho_Hans, or "
                "nothing for every run's."
            )
        # After plays as a program of its own too, so it is held to the same time limit as before.
        checkouts = Checkouts(_THIS_CHECKOUT, _played_in)
        folder_kept: Path | None = None
        directions = directions_asked(asked[0], material) if asked else (benchmark.direction,)
        # A run a direction, one after the other, each opening in the Viewer like any other.
        for direction in directions:
            if folder_kept is not None:
                _said_kept(folder_kept)
            folder_kept = run_two_by_two(mac, replace(benchmark, direction=direction), checkouts)
            # Each Condition and Clip side by side.
            print(comparison_said(folder_kept))
    except Stopped as stopped:
        sys.exit(str(stopped))
    assert folder_kept is not None
    _said_kept(folder_kept)


def _said_kept(folder_kept: Path) -> None:
    print(f"View it: scripts/bench view {folder_kept.name}")
    print(f"The run is kept in {folder_kept}.")


def _source_language(asked: Sequence[str], command: str) -> str:
    """The Source language `asked` names first, by its code, for scripts/bench `command`. Raises Stopped, in one line,
    when it names none Voicewell knows."""
    if not asked or not languages.known(asked[0]):
        raise Stopped(f"Give scripts/bench {command} the code of the Source language whose Test material it is for.")
    return asked[0]


def _served(page: ASGIApp) -> None:
    """Serves `page` on the Mac alone and opens it in the browser, until stopped."""
    listening = socket.create_server(("127.0.0.1", 0))
    address = f"http://127.0.0.1:{listening.getsockname()[1]}/"
    print(f"The Viewer is at {address}. Ctrl-C stops it.", flush=True)
    webbrowser.open(address)
    asyncio.run(uvicorn.Server(uvicorn.Config(page, lifespan="off", log_level="warning")).serve(sockets=[listening]))


def _played_in(checkout: Path, asked: Sequence[str]) -> None:
    """scripts/bench side `asked`, run by the code in `checkout` with its own locked libraries, which it installs the
    first time. Raises Stopped with the last line it said when it fails, or saying so when it runs past 3 hours."""
    # Its own libraries, not this checkout's, which uv would otherwise be pointed at.
    environment = {name: value for name, value in os.environ.items() if name != "VIRTUAL_ENV"}
    try:
        ran = subprocess.run(
            ["uv", "run", "--locked", "--quiet", "bench", _SIDE, *asked],
            cwd=checkout,
            env=environment,
            stderr=subprocess.PIPE,
            text=True,
            timeout=_SIDE_LIMIT_SECONDS,
        )
    except subprocess.TimeoutExpired as late:
        # What it said so far comes back undecoded, text or not.
        print((late.stderr or b"").decode(), end="", file=sys.stderr, flush=True)
        raise Stopped(
            f"The code in {checkout} was still playing its side after {_SIDE_LIMIT_SECONDS // 3600} hours, so it was "
            "stopped."
        ) from None
    print(ran.stderr, end="", file=sys.stderr, flush=True)
    if ran.returncode != 0:
        lines = ran.stderr.strip().splitlines() or ["it said nothing"]
        raise Stopped(f"The code in {checkout} couldn't play its side: {lines[-1]}")
