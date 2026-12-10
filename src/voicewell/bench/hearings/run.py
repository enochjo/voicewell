"""scripts/bench remake-hearings, on the Mac: finds the missing Recorded hearings and rents one GPU through Renting to
remake them (ADR 141, ADR 155, ADR 161). job.py holds the settings; job.sh is what the GPU runs."""

import asyncio
import io
import json
import os
import sys
import tarfile
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Any

from voicewell.bench.checkout import Checkout
from voicewell.bench.command_line import ON_THE_MAC, parser_with_candidate, with_fitting
from voicewell.bench.from_settings import candidate_named, checked_out, mac_from_settings
from voicewell.bench.mac import Mac, folder_named, when_said
from voicewell.bench.hearings.replaying import BENCH, QuickLookHearings
from voicewell.bench.settings import HomeShelfSettings, RentingSettings
from voicewell.bench.stopped import Stopped
from voicewell.bench.clip_set import (
    FITTING_CLIP_SET,
    FITTING_SCENARIOS,
    SCENARIOS,
    TEST_CLIP_SET,
    EveryClip,
    QuickLook,
    open_test_clip_set,
)
from voicewell.bench.hearings import job
from voicewell.bench.hearings.hear import RemakeOrder
from voicewell.hearing.candidates import Candidate
from voicewell.renting import BenchJob, Card, Refused, Renting
from voicewell.renting.runpod.adapter import RunPodAdapter
from voicewell.settings import as_environment, read_settings
from voicewell.startups import log_to_output

START_UP = (Path(__file__).parent / "job.sh").read_text()
DELETE_AFTER_SECONDS = "VOICEWELL_DELETE_AFTER_SECONDS"
REMAKE_FOLDER = "VOICEWELL_REMAKE_FOLDER"
CODE = "code.tar.gz"


def main() -> None:
    """scripts/bench remake-hearings: rents the GPU, sends it the order and finishes. The GPU does the work later.
    Running it again before that GPU has put its hearings on the Home shelf rents a second GPU: nothing looks for the
    earlier one."""
    log_to_output(ON_THE_MAC)
    asked = with_fitting(parser_with_candidate()).parse_args()
    named = asked.candidate
    mac, checkout = mac_from_settings(os.environ)
    home, renting = read_settings(os.environ, HomeShelfSettings, RentingSettings)
    # Only the GPU sees these: the Home shelf's settings, by the names it reads them from, and the Hugging
    # Face key as HF_TOKEN, the name the models' downloads read it from (ADR 130).
    gpu_secrets = as_environment(home) | {"HF_TOKEN": renting.huggingface_token}
    gpus = GpuRenting(Renting(RunPodAdapter(renting.runpod_api_key), mac.clock), gpu_secrets)
    try:
        if asked.fitting:
            # Every Fitting clip, which the scorers are fitted on (map #674).
            if not FITTING_CLIP_SET:
                raise Stopped("No Fitting clip set is recorded: run scripts/bench remake --fitting first.")
            clips: QuickLook | EveryClip = EveryClip(
                open_test_clip_set(FITTING_SCENARIOS, FITTING_CLIP_SET, mac.shelf, mac.local_copies)
            )
        else:
            clips = QuickLook(open_test_clip_set(SCENARIOS, TEST_CLIP_SET, mac.shelf, mac.local_copies))
        candidate, builds = candidate_named(named)
        to_remake = ToRemake(clips, gpus, candidate, builds)
        sent = remake_hearings(mac, to_remake, checkout)
    except Stopped as stopped:
        sys.exit(str(stopped))
    print(sent, end="")


@dataclass(frozen=True)
class GpuRenting:
    """How to rent: through Renting, the Bench's only way to RunPod, and the secrets only the GPU sees."""

    renting: Renting
    gpu_secrets: Mapping[str, str]


@dataclass(frozen=True)
class ToRemake:
    """What to remake for: a Quick look's clips or every Fitting clip, how to rent the GPU, and which candidate build,
    its Listener's models at `builds`."""

    clips: QuickLook | EveryClip
    renting: GpuRenting
    candidate: Candidate
    builds: tuple[str, ...]


def remake_hearings(mac: Mac, to_remake: ToRemake, checkout: Checkout) -> str:
    """Rents one GPU to remake the Recorded hearings a Quick look's Test clips are missing, and returns once it is
    rented, saying what was sent; with none missing, it returns having rented nothing. Raises Stopped, renting and
    keeping nothing, when no Card the Card rule allows for the candidate build is free (ADR 161), or RunPod refuses,
    and the read's error when the code can't be read."""
    started = mac.clock.now()
    branch = checked_out(checkout).branch
    remake_folder = f"{folder_named(Path('remakes'), started, branch)}/"
    hearings = QuickLookHearings(to_remake.clips.test_clips, to_remake.candidate, to_remake.builds, mac.shelf)
    missing = hearings.missing(mac.turn(branch, when_said(started)))
    if missing is None:
        return (
            "Every Test clip a Quick look plays has a Recorded hearing heard as this code hears, so nothing was "
            "rented.\n"
        )
    # Read before renting, so code that can't be read stops here rather than leaving a GPU with nothing to run.
    code = _packed(checkout.code())
    try:
        card, request = asyncio.run(_rent(to_remake, tuple(missing.whys), mac.shelf.address(remake_folder)))
    except Stopped as stopped:
        raise Stopped(f"{missing.said}\nRemaking them stopped: {stopped}") from None
    # Kept once rented, so a remake that stops keeps nothing; the GPU takes far longer to boot.
    mac.shelf.put(f"{remake_folder}{CODE}", code)
    hours = job.TIME / timedelta(hours=1)
    return (
        f"{missing.said}\nRented one GPU to remake them, an {card.name}, at ${card.dollars_per_hour:.2f} an hour, "
        f"sending:\n{request}\n"
        f"It deletes itself when done, or {hours:g} hour{'s' * (hours != 1)} after it starts. "
        f"Its log is kept on the Home shelf in {remake_folder}. Run {BENCH} once it is done.\n"
    )


async def _rent(to_remake: ToRemake, test_clips: tuple[str, ...], remake_folder: str) -> tuple[Card, str]:
    """Rents one GPU, through Renting, to remake `test_clips`, and returns its Card and the request as sent, secrets
    hidden. Stops, renting nothing, when no Card the Card rule allows is free or RunPod refuses."""
    renting = to_remake.renting

    def settings(card: Card) -> dict[str, str]:
        return {
            **renting.gpu_secrets,
            REMAKE_FOLDER: remake_folder,
            # RunPod has no time limit of its own, so job.sh starts a timer with this that deletes the GPU.
            DELETE_AFTER_SECONDS: str(int(job.TIME.total_seconds())),
            **RemakeOrder(
                to_remake.clips.test_clip_set.fingerprint, to_remake.candidate, test_clips, card
            ).environment(),
        }

    shown: list[str] = []
    secrets = set(renting.gpu_secrets.values())
    try:
        card = await renting.renting.rent_bench_job(
            BenchJob(job.NAME),
            # The GPU holds the candidate build it hears.
            to_remake.candidate.memory_gb,
            START_UP,
            settings,
            lambda request: shown.append(json.dumps(_hidden(request, secrets), indent=2)),
        )
    except Refused as refused:
        raise Stopped(f"RunPod refused the request: {refused}") from None
    if card is None:
        raise Stopped("no GPU meeting the Card rule was free, so nothing was rented.")
    return card, "\n".join(shown)


def _hidden(sent: Any, secrets: set[str]) -> Any:
    """`sent`, a request as sent, with every secret in `secrets` hidden and job.sh cut to its name."""
    if isinstance(sent, Mapping):
        return {key: _hidden(value, secrets) for key, value in sent.items()}
    if isinstance(sent, list):
        return [_hidden(value, secrets) for value in sent]
    if sent == START_UP:
        return f"<job.sh, {len(START_UP.splitlines())} lines>"
    return "<hidden>" if sent in secrets else sent


def _packed(code: Mapping[str, bytes]) -> bytes:
    """`code`, each file by its path, as one .tar.gz for the GPU to fetch."""
    archive = io.BytesIO()
    with tarfile.open(fileobj=archive, mode="w:gz") as tar:
        for path, content in code.items():
            entry = tarfile.TarInfo(path)
            entry.size = len(content)
            tar.addfile(entry, io.BytesIO(content))
    return archive.getvalue()
