"""The install trial: a one-off run by hand, never part of the checks, proving that the GPU listener's two models install
together on a real GPU on Python 3.12 (ADR 57), and measuring the two ways a GPU can get PyTorch (ADR 35).

Run it as scripts/try-gpu-install. It rents the cheapest free Card whose quote fits the Bench's Rental limit, installs
the GPU's group of libraries on it from the lock file both ways ADR 35 weighs, loads both models, prints the GPU's
report and what the rental cost, and always ends the GPU, on failure too.
"""

import asyncio
import os
import sys
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

from voicewell.bench import RENTAL_LIMIT
from voicewell.clock import Clock
from voicewell.clock.adapter import SystemClock
from voicewell.renting.runpod import Card, RunPod
from voicewell.renting.runpod.adapter import RunPodAdapter
from voicewell.settings import SettingsError, read_settings

# The longest the GPU is kept, and what its quote is for. A whole trial on a slow machine is about 10 minutes:
# up to 3.5 to start the machine, about 1 per install and 0.5 per load (docs/research/gpu-start-times.md).
TRIAL_LIMIT = timedelta(minutes=30)
HERE = Path(__file__).parent
REPOSITORY = HERE.parents[3]


@dataclass(frozen=True)
class InstallTrialSettings:
    """The install trial's settings, each read from the variable of its name in capitals, such as RUNPOD_API_KEY."""

    # The RunPod account's API key, which rents the GPU, runs the trial on it and ends it.
    runpod_api_key: str
    # The owner's read-only Hugging Face key, given only to the models' downloads (ADR 35).
    huggingface_token: str


def quote(card: Card) -> Decimal:
    """The most a trial on `card` can cost, in dollars: its price for the whole Trial limit."""
    return card.dollars_per_hour * Decimal(TRIAL_LIMIT.total_seconds()) / 3600


async def try_install(runpod: RunPod, clock: Clock, huggingface_token: str) -> bool:
    """Rents the cheapest free Card whose quote fits the Rental limit, runs the trial on it, prints its report and
    what the rental cost, and ends it. Returns whether every step on the GPU succeeded; False, too, when no Card
    within the Rental limit was free, or the trial outran the Trial limit."""
    cards = sorted((card for card in await runpod.cards() if quote(card) <= RENTAL_LIMIT), key=quote)
    # Timed from the first rental asked for, as RunPod may bill from then.
    began = clock.now()
    for card in cards:
        if gpu := await runpod.rent(card):
            break
    else:
        print(f"No Card quoted within the ${RENTAL_LIMIT} Rental limit is free right now. Nothing was rented.")
        return False
    print(f"Rented GPU {gpu} on {card.name} at ${card.dollars_per_hour}/h, quoted at ${quote(card):.2f} at most.")
    print("Installing and loading both models on it; this takes about 10 minutes, and the report comes at the end.")
    files = {name: (REPOSITORY / name).read_bytes() for name in ("pyproject.toml", "uv.lock")}
    files |= {name: (HERE / name).read_bytes() for name in ("on_gpu.sh", "load_models.py")}
    running = asyncio.ensure_future(runpod.run(gpu, files, "bash on_gpu.sh", {"HF_TOKEN": huggingface_token}))
    limit = asyncio.ensure_future(clock.sleep(TRIAL_LIMIT.total_seconds()))
    try:
        await asyncio.wait({running, limit}, return_when=asyncio.FIRST_COMPLETED)
        if not running.done():
            print(f"The trial didn't finish within {TRIAL_LIMIT}.")
            return False
        ran = running.result()
        print(ran.output)
        return ran.exit_code == 0
    finally:
        running.cancel()
        limit.cancel()
        # Every rented GPU is ended, even on failure (ADR 45).
        await runpod.end(gpu)
        hours = Decimal((clock.now() - began).total_seconds()) / 3600
        print(f"Ended GPU {gpu} after {hours * 60:.1f} min, about ${card.dollars_per_hour * hours:.2f} at its price.")


def main() -> None:
    """Reads both settings, stopping with each missing one named, then runs the trial, exiting 1 if it failed."""
    try:
        settings = read_settings(InstallTrialSettings, os.environ)
    except SettingsError as missing:
        sys.exit(str(missing))
    clock = SystemClock()
    runpod = RunPodAdapter(settings.runpod_api_key, clock)
    if not asyncio.run(try_install(runpod, clock, settings.huggingface_token)):
        sys.exit(1)
