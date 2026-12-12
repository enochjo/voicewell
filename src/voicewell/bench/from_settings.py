"""The Home shelf and the Mac, as the Bench's commands build them from their settings, what their checkout holds, and
the candidate build a command was given."""

import subprocess
from collections.abc import Mapping
from pathlib import Path

from voicewell.bench.checkout import THIS_CHECKOUT, CheckedOut, Checkout
from voicewell.bench.mac import Mac
from voicewell.judge.adapter import OpusJudge
from voicewell.bench.settings import HomeShelfSettings, MacBenchFolder, TranslatingSettings
from voicewell.bubbles.translator.adapter import HaikuTranslator, OpusTranslator
from voicewell.clock.adapter import SystemClock
from voicewell.candidates import CANDIDATES, Candidate
from voicewell.claude_code import ClaudeCode
from voicewell.hearing.listener.adapter import GpuModels
from voicewell.home_shelf.adapter import TigrisHomeShelf
from voicewell.settings import read_settings


def home_shelf(environment: Mapping[str, str]) -> TigrisHomeShelf:
    """The Home shelf its settings in `environment` name, on the Mac or a GPU a remake rents."""
    return _shelf(read_settings(environment, HomeShelfSettings))


def mac_from_settings(environment: Mapping[str, str]) -> tuple[Mac, Checkout]:
    """This Mac, its Home shelf and Bench folder read from `environment`, and the checkout this code runs from."""
    home, bench_folder = read_settings(environment, HomeShelfSettings, MacBenchFolder)
    mac = Mac.in_folder(_shelf(home), Path(bench_folder.mac_bench_folder), SystemClock())
    return mac, Checkout(THIS_CHECKOUT)


def checked_out(checkout: Checkout) -> CheckedOut:
    """What `checkout` holds now, as git says it."""

    def git(*arguments: str) -> str:
        return subprocess.run(
            ["git", *arguments], cwd=checkout.folder, capture_output=True, text=True, check=True
        ).stdout.strip()

    return CheckedOut(
        git("rev-parse", "--abbrev-ref", "HEAD"), git("rev-parse", "HEAD"), bool(git("status", "--porcelain"))
    )


def claude_from_settings(
    environment: Mapping[str, str], claude_code: ClaudeCode
) -> tuple[HaikuTranslator, OpusTranslator, OpusJudge]:
    """A translated run's live translator, the only one with the Anthropic key in `environment`, and its reference
    translator and readers' judge, both through `claude_code`; none asks anything until used."""
    key = read_settings(environment, TranslatingSettings).anthropic_api_key
    return HaikuTranslator(key), OpusTranslator(claude_code), OpusJudge(claude_code)


def _shelf(home: HomeShelfSettings) -> TigrisHomeShelf:
    return TigrisHomeShelf(home.tigris_home_bucket, home.tigris_home_key_id, home.tigris_home_secret)


def candidate_named(name: str) -> tuple[Candidate, tuple[str, ...]]:
    """The candidate build `--candidate` named, and its Listener's models' builds."""
    candidate = CANDIDATES[name]
    return candidate, GpuModels.builds_of(candidate.speech_model)
