"""The command scripts/bench, its outside services built from settings: `<plan>` reads one plan on the Mac, playing each
side with `side`, `remake <code>` rents GPUs to hear a spoken language's Test clips, `label <code>` labels the turns of
its Test meetings by meaning, `watch <run>` shows both sides of a run, and `file-by-language` files what was kept
before languages were data. Every language's test material is read from the Bench material."""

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
from voicewell.bench.filing import filed_by_language
from voicewell.bench.remaking import GpuHearing, HomeShelfSettings, hear_on_gpus
from voicewell import languages
from voicewell.bench.hearing import Hearing
from voicewell.bench.language_material import MATERIAL, BenchMaterial
from voicewell.bench.mac import Mac
from voicewell.bench.reading import bench
from voicewell.bench.one_side import side
from voicewell.bench.stopped import Stopped
from voicewell.bench.translation import Labelling, Translation, label_meetings
from voicewell.bench.translation.meaning_scorer.adapter import MetricX
from voicewell.bench.watching import first_view_said, watching_page
from voicewell.bubbles.translator.adapter import HaikuTranslator
from voicewell.candidates import TODAY
from voicewell.claude_code import ClaudeCode
from voicewell.claude_code.adapter import CommandStarter
from voicewell.clock.adapter import SystemClock
from voicewell.hearing.listener.adapter import GpuModels
from voicewell.home_shelf.adapter import BENCH_FOLDER, TigrisHomeShelf
from voicewell.renting import Renting
from voicewell.renting.runpod.adapter import RunPodAdapter
from voicewell.settings import as_environment, read_settings
from voicewell.startups import log_to_output

# The checkout this code runs from, whose code a rented GPU runs.
_THIS_CHECKOUT = Path(__file__).parents[3]
_REMAKE = "remake"
_LABEL = "label"
_SIDE = "side"
_WATCH = "watch"
_FILE = "file-by-language"
# Real seconds the code before or after a change may take to play its side. Guessed: hours past the slowest side
# expected.
_SIDE_LIMIT_SECONDS = 3 * 3600


@dataclass(frozen=True)
class _MacBenchFolder:
    """The Mac's Bench folder, kept out of git and shared by every checkout."""

    mac_bench_folder: str


@dataclass(frozen=True)
class _Guessing:
    """The Anthropic key, for guessing each "…" and translating as the app does; the remaking command never reads it."""

    anthropic_api_key: str


@dataclass(frozen=True)
class _Renting:
    """Read only by the remaking command: RunPod's key stays on the Mac, and the Hugging Face key goes only to the
    GPU's model downloads."""

    runpod_api_key: str
    huggingface_token: str


def main() -> None:
    """scripts/bench <plan>, remake <code> [every] [fitting], label <code>, file-by-language and watch each print what they did or
    serve, and side, which a reading runs, nothing; each exits 1 saying in one line why it couldn't."""
    log_to_output(logging.WARNING)
    asked = sys.argv[1:]
    home, folder = read_settings(os.environ, HomeShelfSettings, _MacBenchFolder)
    shelf = TigrisHomeShelf(home.tigris_home_bucket, BENCH_FOLDER, home.tigris_home_key_id, home.tigris_home_secret)
    clock = SystemClock()
    mac = Mac(shelf, Path(folder.mac_bench_folder), clock)
    builds = GpuModels.builds_of(TODAY.speech_model)
    material = BenchMaterial(MATERIAL)
    try:
        if asked[:1] == [_WATCH]:
            _served(watching_page(asked[1:], mac.runs, material))
            return
        if asked == [_FILE]:
            print(filed_by_language(mac))
            return
        if asked[:1] == [_REMAKE]:
            spoken = _spoken(asked[1:], _REMAKE)
            renting = read_settings(os.environ, _Renting)
            # Only the GPU sees these: the Home shelf's keys, and the Hugging Face key as HF_TOKEN, the name the models'
            # downloads read it by.
            secrets = as_environment(home) | {"HF_TOKEN": renting.huggingface_token}
            runpod = Renting(RunPodAdapter(renting.runpod_api_key), clock)
            test, fitting = material.test_clip_set(spoken), material.fitting_clip_set(spoken)
            gpus = GpuHearing(test, fitting, builds, runpod, secrets, _THIS_CHECKOUT)
            print(hear_on_gpus(asked[2:], mac, gpus))
            return
        if asked[:1] == [_LABEL]:
            spoken = _spoken(asked[1:], _LABEL)
            if len(asked) != 2:
                raise Stopped("Give scripts/bench label one language's code and nothing more.")
            # Claude Code drops every API key it is handed, so Opus is asked only through the subscription.
            claude_code = ClaudeCode(CommandStarter(), os.environ)
            print(label_meetings(mac, Labelling(spoken, claude_code, material)))
            return
        guessing = read_settings(os.environ, _Guessing)
        haiku = HaikuTranslator(guessing.anthropic_api_key, clock)
        # Haiku translates with the API key, as in a session; MetricX scores by meaning on the Mac.
        routes = (
            Hearing(material, builds, haiku, haiku.sent),
            Translation(material, haiku, haiku.sent, MetricX()),
        )
        if asked[:1] == [_SIDE]:
            side(asked[1:], mac, routes)
            return
        if len(asked) != 1:
            sys.exit("Give scripts/bench one plan.")
        # After plays as a program of its own too, so it is held to the same time limit as before. The plan's path is
        # made whole because before plays from a checkout of its own, where a path from here would find nothing.
        folder_kept = bench(Path(asked[0]).resolve(), mac, routes, Checkouts(_THIS_CHECKOUT, _played_in))
        # The run's first view, the same as Watching opens with.
        print(first_view_said(folder_kept, material))
    except Stopped as stopped:
        sys.exit(str(stopped))
    print(f"Watch it: scripts/bench watch {folder_kept.name}")
    print(f"The reading is kept in {folder_kept}.")


def _spoken(asked: Sequence[str], command: str) -> str:
    """The spoken language `asked` names first, by its code, for scripts/bench `command`. Raises Stopped, in one line,
    when it names none Voicewell knows."""
    if not asked or not languages.known(asked[0]):
        raise Stopped(f"Give scripts/bench {command} the code of the spoken language whose Test material it is for.")
    return asked[0]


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
