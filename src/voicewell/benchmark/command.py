"""The command scripts/bench, its outside services built from settings: `diarization` plays the Diarization benchmark,
and `translation <from>→<to>` the Translation benchmark in that direction, on the 2×2, playing each side with `side`;
`view <run>` shows a run; `make-stored-model-outputs <code> [training]` rents GPUs for Stored model outputs."""

import asyncio
import logging
import os
import socket
import subprocess
import sys
import webbrowser
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import uvicorn
from starlette.types import ASGIApp

from voicewell.benchmark.asked import MakeStoredModelOutputs, Play, PlaySide, View, command_asked
from voicewell.benchmark.checkouts import Checkouts
from voicewell.benchmark.making_stored_model_outputs import MakingStoredModelOutputs, HomeShelfSettings, hear_on_gpus
from voicewell.benchmark.two_by_two.translating import TranslationDirection
from voicewell.benchmark.two_by_two import TranslationBenchmark, TwoByTwo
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
# Real seconds the code before or after a change may take to play its side. Guessed: hours past the slowest side
# expected.
_SIDE_LIMIT_SECONDS = 3 * 3600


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
    """scripts/bench diarization, translation <from>→<to>, make-stored-model-outputs <code> [training] and view print
    what they did or serve, and side, which a run asks for, nothing; each exits 1 saying why it couldn't."""
    log_to_output(logging.WARNING)
    home, folder = read_settings(os.environ, HomeShelfSettings, _MacBenchmarkFolder)
    shelf = TigrisHomeShelf(home.tigris_home_bucket, BENCHMARK_FOLDER, home.tigris_home_key_id, home.tigris_home_secret)
    clock = SystemClock()
    mac = Mac(shelf, Path(folder.mac_benchmark_folder), clock)
    builds = GpuModels.builds_of(TODAY.speech_model)
    material = BenchmarkMaterial(MATERIAL)
    try:
        match command_asked(sys.argv[1:], material, lambda direction: _translation(direction, clock)):
            case View(named):
                _served(viewer_page(named, mac.runs))
            case MakeStoredModelOutputs(source, training):
                renting = read_settings(os.environ, _Renting)
                # Only the GPU sees these: the Home shelf's keys, and the Hugging Face key as HF_TOKEN, the name the
                # models' downloads read it by.
                secrets = as_environment(home) | {"HF_TOKEN": renting.huggingface_token}
                runpod = Renting(RunPodAdapter(renting.runpod_api_key), clock)
                # A language with no Test set yet may still hear its Training set.
                test = material.test_set(source) if material.has_clips(source) else None
                gpus = MakingStoredModelOutputs(
                    test, material.training_set(source), builds, runpod, secrets, _THIS_CHECKOUT
                )
                print(hear_on_gpus(training, mac, gpus))
            case PlaySide(side_folder, part):
                side(side_folder, mac, TwoByTwo(material, builds, part, _THIS_CHECKOUT))
            case Play(part):
                # After plays as a program of its own too, so it is held to the same time limit as before.
                checkouts = Checkouts(_THIS_CHECKOUT, _played_in)
                folder_kept = run_two_by_two(mac, TwoByTwo(material, builds, part, _THIS_CHECKOUT), checkouts)
                # Each Condition and Clip side by side.
                print(comparison_said(folder_kept))
                print(f"View it: scripts/bench view {folder_kept.name}")
                print(f"The run is kept in {folder_kept}.")
    except Stopped as stopped:
        sys.exit(str(stopped))


def _translation(direction: TranslationDirection, clock: SystemClock) -> TranslationBenchmark:
    """The Translation benchmark in `direction`, Haiku translating with the Anthropic key, as in a session, and MetricX
    giving Quality estimates on the Mac."""
    guessing = read_settings(os.environ, _Guessing)
    haiku = HaikuTranslator(guessing.anthropic_api_key, clock)
    return TranslationBenchmark(direction, haiku, haiku.sent, MetricX())


def _served(page: ASGIApp) -> None:
    """Serves `page` on the Mac alone and opens it in the browser, until stopped."""
    listening = socket.create_server(("127.0.0.1", 0))
    address = f"http://127.0.0.1:{listening.getsockname()[1]}/"
    print(f"The Viewer is at {address}. Ctrl-C stops it.", flush=True)
    webbrowser.open(address)
    asyncio.run(uvicorn.Server(uvicorn.Config(page, lifespan="off", log_level="warning")).serve(sockets=[listening]))


def _played_in(checkout: Path, asked: Sequence[str]) -> None:
    """scripts/bench `asked`, a side command, run by the code in `checkout` with its own locked libraries, which it
    installs the first time. Raises Stopped with the last line it said when it fails, or saying so when it runs past 3 hours."""
    # Its own libraries, not this checkout's, which uv would otherwise be pointed at.
    environment = {name: value for name, value in os.environ.items() if name != "VIRTUAL_ENV"}
    try:
        ran = subprocess.run(
            ["uv", "run", "--locked", "--quiet", "bench", *asked],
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
