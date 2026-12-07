"""scripts/bench remake-hearings, on the Mac: finds the missing Recorded hearings and asks RunPod for one GPU to remake them
(ADR 141, ADR 155). job.py holds the settings; job.sh is what the GPU runs."""

import argparse
import asyncio
import io
import json
import os
import sys
import tarfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from voicewell.bench.checkout import THIS_CHECKOUT, Checkout
from voicewell.bench.command_line import ON_THE_MAC, parser
from voicewell.bench.mac import Mac, TurnToPlay, folder_named, taking, when_said
from voicewell.bench.hearings.hearings_shelf import HearingsShelf
from voicewell.bench.hearings.replaying import BENCH, Here, Unheard, replay, the_runs_group
from voicewell.bench.hearings.translating import AS_HEARD
from voicewell.bench.settings import HomeShelfSettings, MacBenchFolder, RentingSettings
from voicewell.bench.stopped import Stopped
from voicewell.bench.clip_set import Recipe
from voicewell.bench.clip_set import PLAYED_SCENARIOS, SCENARIOS, TEST_CLIP_SET, quick_look
from voicewell.bench.clip_set import TestClip, open_test_clip_set
from voicewell.bench.hearings import job
from voicewell.bench.hearings.hear import REMAKE_ORDER
from voicewell.clock.adapter import SystemClock
from voicewell.hearing.candidates import CANDIDATES, TODAY, Candidate
from voicewell.hearing.listener.adapter import GpuModels
from voicewell.home_shelf.adapter import TigrisHomeShelf
from voicewell.renting import BenchJob, Card, Refused, RunPod
from voicewell.renting.runpod.adapter import RunPodAdapter
from voicewell.settings import as_environment, read_settings
from voicewell.startups import log_to_output

START_UP = (Path(__file__).parent / "job.sh").read_text()
DELETE_AFTER_SECONDS = "VOICEWELL_DELETE_AFTER_SECONDS"
REMAKE_FOLDER = "VOICEWELL_REMAKE_FOLDER"
CODE = "code.tar.gz"


def main() -> None:
    """scripts/bench remake-hearings: sends the order to RunPod and finishes. The GPU does the work later, and RunPod
    emails the owner when the GPU starts, fails, or its wait runs out. Running it again before that GPU has put its
    hearings on the Home shelf asks for a second GPU: nothing looks for the earlier request."""
    log_to_output(ON_THE_MAC)
    arguments = parser()
    arguments.add_argument(
        "--candidate", choices=CANDIDATES, default=TODAY.name, metavar="NAME", help=argparse.SUPPRESS
    )
    named = arguments.parse_args().candidate
    home, bench_folder, renting = read_settings(os.environ, HomeShelfSettings, MacBenchFolder, RentingSettings)
    mac = Mac(
        TigrisHomeShelf(home.tigris_home_bucket, home.tigris_home_key_id, home.tigris_home_secret),
        bench_folder.folder,
        bench_folder.local_copies(),
        SystemClock(),
    )
    # Only the GPU sees these: the Home shelf's settings, by the names it reads them from, and the Hugging
    # Face key as HF_TOKEN, the name the models' downloads read it from (ADR 130).
    gpu_secrets = as_environment(home) | {"HF_TOKEN": renting.huggingface_token}
    gpus = GpuRenting(RunPodAdapter(renting.runpod_api_key), gpu_secrets, renting.runpod_notify_email)
    to_remake = ToRemake(SCENARIOS, TEST_CLIP_SET, gpus, PLAYED_SCENARIOS, CANDIDATES[named])
    checkout = Checkout(THIS_CHECKOUT, lambda candidate: GpuModels.builds_of(candidate.speech_model))
    try:
        sent = remake_hearings(mac, to_remake, checkout)
    except Stopped as stopped:
        sys.exit(str(stopped))
    print(sent.said, end="")


@dataclass(frozen=True)
class GpuRenting:
    """How to rent: RunPod, the secrets only the GPU sees, and where RunPod emails."""

    runpod: RunPod
    gpu_secrets: Mapping[str, str]
    notify_email: str


@dataclass(frozen=True)
class ToRemake:
    """What to remake for: the Test clip set, which Scenarios a Quick look plays, which candidate build, and how to
    rent the GPU."""

    scenarios: Sequence[Recipe]
    made: str
    renting: GpuRenting
    played: Sequence[Recipe]
    candidate: Candidate = TODAY


@dataclass(frozen=True)
class HearingsRemade:
    """What the command prints."""

    said: str


def remake_hearings(mac: Mac, to_remake: ToRemake, checkout: Checkout) -> HearingsRemade:
    """Asks RunPod for one GPU to remake the Recorded hearings a Quick look's Test clips are missing, and returns once
    RunPod accepts; with none missing, it returns having rented nothing. Raises Stopped, renting nothing, when the clip
    set can't be opened, RunPod doesn't offer job.py's Card, or RunPod refuses, and the read's error when the code
    can't be read."""
    started = mac.clock.now()
    branch = checkout.checked_out().branch
    remake_folder = f"{folder_named(Path('remakes'), started, branch)}/"
    test_clip_set = open_test_clip_set(to_remake.scenarios, to_remake.made, mac.shelf, mac.local_copies)
    here = Here(checkout.builds(to_remake.candidate), mac.shelf, to_remake.candidate)
    with taking(TurnToPlay(mac.bench_folder / "turn.lock", branch, when_said(started))):
        missing = _missing(quick_look(test_clip_set, to_remake.played), here)
    if not missing:
        return HearingsRemade(
            "Every Test clip a Quick look plays has a Recorded hearing heard as this code hears, so nothing was "
            "rented.\n"
        )
    # Read before asking, so code that can't be read stops here rather than leaving a GPU in line with nothing to run.
    code = _packed(checkout.code())
    order = {
        "test_clip_set": test_clip_set.fingerprint,
        "candidate": to_remake.candidate.name,
        "test_clips": [*missing],
    }
    until = started + job.WAIT
    try:
        card, request = asyncio.run(_ask_runpod(to_remake.renting, mac.shelf.address(remake_folder), order, until))
    except Stopped as stopped:
        whys = "; ".join(unheard.why for unheard in missing.values())
        raise Stopped(f"{whys}. Remaking them stopped: {stopped}") from None
    # Kept once RunPod accepts, so a request it refuses keeps nothing; the GPU takes far longer to boot.
    mac.shelf.put(f"{remake_folder}{CODE}", code)
    hours = job.TIME / timedelta(hours=1)
    return HearingsRemade(
        f"{len(missing)} of the Test clips a Quick look plays have no Recorded hearing heard as this code hears, as "
        f"{to_remake.candidate.name}. Asked RunPod for one GPU to remake them, sending:\n{request}\n"
        f"It is waiting in line for an {card.name} until {until:%Y-%m-%d %H:%M} UTC, at "
        f"${card.dollars_per_hour:.2f} an hour, and RunPod emails you when it starts.\n"
        f"It deletes itself when done, or {hours:g} hour{'s' * (hours != 1)} after it starts. "
        f"Its log is kept on the Home shelf in {remake_folder}. Run {BENCH} once it is done.\n"
    )


def _missing(clips_by_scenario: Mapping[str, Sequence[TestClip]], here: Here) -> dict[str, Unheard]:
    """Each clip with no Recorded hearing heard as this code hears, by name, with why."""
    hearings, voices = HearingsShelf(here.shelf), the_runs_group()
    played = {
        clip.name: replay(clip, here.builds, here.candidate, hearings, AS_HEARD, voices)
        for clips in clips_by_scenario.values()
        for clip in clips
    }
    return {name: unheard for name, unheard in played.items() if isinstance(unheard, Unheard)}


async def _ask_runpod(
    renting: GpuRenting, remake_folder: str, order: Mapping[str, Any], until: datetime
) -> tuple[Card, str]:
    """Asks for one GPU on job.py's Card, waiting in RunPod's line until `until`, and returns the Card and the request
    as sent, secrets hidden. Stops, asking nothing, when RunPod doesn't offer the Card or refuses."""
    offered = {card.name: card for card in await renting.runpod.cards()}
    if job.CARD not in offered:
        raise Stopped(f"RunPod doesn't offer the {job.CARD} that job.py names, so nothing was asked for.")
    card = offered[job.CARD]
    environment = {
        **renting.gpu_secrets,
        REMAKE_FOLDER: remake_folder,
        # RunPod has no time limit of its own, so job.sh starts a timer with this that deletes the GPU.
        DELETE_AFTER_SECONDS: str(int(job.TIME.total_seconds())),
        REMAKE_ORDER: json.dumps({**order, **card.written()}),
    }
    shown: list[str] = []
    secrets = set(renting.gpu_secrets.values())
    try:
        await renting.runpod.queue_to_run(
            card,
            BenchJob(job.NAME),
            START_UP,
            environment,
            until,
            renting.notify_email,
            lambda request: shown.append(json.dumps(_hidden(request, secrets), indent=2)),
        )
    except Refused as refused:
        raise Stopped(f"RunPod refused the request: {refused}") from None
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
