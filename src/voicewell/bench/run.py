"""The command scripts/bench, its outside services built from settings: `<plan>` reads one plan on the Mac, playing each
side with `side`, `hear` rents GPUs to hear Test clips, `label` and `answer-sheet` label the Translation route's turns
by meaning and make its answer sheet, and `watch <run> before|after` shows one side of a run."""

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

from voicewell.bench.checkouts import Checkouts
from voicewell.bench.hear import GpuHearing, hear_on_gpus
from voicewell.bench.hearing import FITTING_CLIP_SET, TEST_CLIP_SET, Hearing
from voicewell.bench.mac import Mac
from voicewell.bench.reading import bench
from voicewell.bench.one_side import side
from voicewell.bench.stopped import Stopped
from voicewell.bench.translation import (
    MEANING_LABELS,
    TEST_MEETINGS,
    AnswerSheetMaking,
    Labelling,
    Translation,
    label_meetings,
    make_answer_sheet,
)
from voicewell.bench.watching import watching_page
from voicewell.bubbles.translator.adapter import HaikuTranslator
from voicewell.candidates import TODAY
from voicewell.claude_code import ClaudeCode
from voicewell.claude_code.adapter import CommandStarter
from voicewell.clock.adapter import SystemClock
from voicewell.hearing.listener.adapter import GpuModels
from voicewell.home_shelf.adapter import TigrisHomeShelf
from voicewell.renting import Renting
from voicewell.renting.runpod.adapter import RunPodAdapter
from voicewell.settings import as_environment, read_settings
from voicewell.startups import log_to_output

# The checkout this code runs from, whose code a rented GPU runs.
_THIS_CHECKOUT = Path(__file__).parents[3]
_HEAR = "hear"
_ANSWER_SHEET = "answer-sheet"
_LABEL = "label"
_SIDE = "side"
_WATCH = "watch"
# Real seconds the code before or after a change may take to play its side. Guessed: hours past the slowest side
# expected.
_SIDE_LIMIT_SECONDS = 3 * 3600


@dataclass(frozen=True)
class HomeShelfSettings:
    """The Home shelf's keys, read on the Mac and on a GPU the hearing command rents, which the Mac sends them."""

    tigris_home_bucket: str
    tigris_home_key_id: str
    tigris_home_secret: str


@dataclass(frozen=True)
class _MacBenchFolder:
    """The Mac's Bench folder, kept out of git and shared by every checkout."""

    mac_bench_folder: str


@dataclass(frozen=True)
class _Guessing:
    """The Anthropic key, for guessing each "…" and translating as the app does; the hearing command never reads it."""

    anthropic_api_key: str


@dataclass(frozen=True)
class _Renting:
    """Read only by the hearing command: RunPod's key stays on the Mac, and the Hugging Face key goes only to the
    GPU's model downloads."""

    runpod_api_key: str
    huggingface_token: str


def main() -> None:
    """scripts/bench <plan>, hear [every] [fitting], label, answer-sheet and watch each print what they did or serve, and side,
    which a reading runs, nothing; each exits 1 saying in one line why it couldn't."""
    log_to_output(logging.WARNING)
    asked = sys.argv[1:]
    home, folder = read_settings(os.environ, HomeShelfSettings, _MacBenchFolder)
    shelf = TigrisHomeShelf(home.tigris_home_bucket, home.tigris_home_key_id, home.tigris_home_secret)
    clock = SystemClock()
    mac = Mac(shelf, Path(folder.mac_bench_folder), clock)
    builds = GpuModels.builds_of(TODAY.speech_model)
    try:
        if asked[:1] == [_WATCH]:
            _served(watching_page(asked[1:], mac.runs))
            return
        if asked[:1] == [_HEAR]:
            renting = read_settings(os.environ, _Renting)
            # Only the GPU sees these: the Home shelf's keys, and the Hugging Face key as HF_TOKEN, the name the models'
            # downloads read it by.
            secrets = as_environment(home) | {"HF_TOKEN": renting.huggingface_token}
            runpod = Renting(RunPodAdapter(renting.runpod_api_key), clock)
            gpus = GpuHearing(TEST_CLIP_SET, FITTING_CLIP_SET, builds, runpod, secrets, _THIS_CHECKOUT)
            print(hear_on_gpus(asked[1:], mac, gpus))
            return
        if asked == [_LABEL]:
            # Claude Code drops every API key it is handed, so Opus is asked only through the subscription.
            claude_code = ClaudeCode(CommandStarter(), os.environ)
            print(label_meetings(mac, Labelling(TEST_MEETINGS, claude_code, MEANING_LABELS)))
            return
        if asked == [_ANSWER_SHEET]:
            claude_code = ClaudeCode(CommandStarter(), os.environ)
            print(make_answer_sheet(mac, AnswerSheetMaking(TEST_MEETINGS, claude_code, MEANING_LABELS)))
            return
        guessing = read_settings(os.environ, _Guessing)
        haiku = HaikuTranslator(guessing.anthropic_api_key)
        # Haiku translates with the API key, as in a session; the Judge is asked only through the subscription.
        routes = (
            Hearing(TEST_CLIP_SET, builds, haiku),
            Translation(TEST_MEETINGS, haiku, ClaudeCode(CommandStarter(), os.environ), MEANING_LABELS),
        )
        if asked[:1] == [_SIDE]:
            side(asked[1:], mac, routes)
            return
        if len(asked) != 1:
            sys.exit("Give scripts/bench one plan.")
        # After plays as a program of its own too, so it is held to the same time limit as before.
        folder_kept = bench(Path(asked[0]), mac, routes, Checkouts(_THIS_CHECKOUT, _played_in))
    except Stopped as stopped:
        sys.exit(str(stopped))
    print(f"The reading is kept in {folder_kept}.")


def _served(page: ASGIApp) -> None:
    """Serves `page` on the Mac alone and opens it in the browser, until stopped."""
    listening = socket.create_server(("127.0.0.1", 0))
    address = f"http://127.0.0.1:{listening.getsockname()[1]}/"
    print(f"Watching at {address}. Ctrl-C stops it.", flush=True)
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
