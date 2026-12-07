"""Stage 2's command, the Mac half of a remake: finding which Recorded hearings don't replay, and asking RunPod for one
GPU to remake them when one is free, as the job file says (ADR 141, spec #443, ADR 153). The GPU deletes itself when
done or once the job file's time limit runs out, whatever happens (ADR 144); gpu/ holds what it runs."""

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

from voicewell.bench._shared.checkout import THIS_CHECKOUT, Checkout
from voicewell.bench._shared.command_line import ON_THE_MAC, parser
from voicewell.bench._shared.mac import Mac, TurnToPlay, folder_named, taking, when_said
from voicewell.bench._shared.replay import (
    AS_HEARD,
    BENCH,
    ROOM_PHONES,
    HearingsShelf,
    Here,
    PlayedBack,
    Unheard,
    replay,
    the_runs_group,
)
from voicewell.bench._shared.settings import HomeShelfSettings, MacBenchFolder, RentingSettings
from voicewell.bench._shared.stopped import Stopped
from voicewell.bench._shared.test_clip_set import Recipe
from voicewell.bench._shared.test_clip_set.scenarios import PLAYED_SCENARIOS, SCENARIOS, TEST_CLIP_SET, quick_look
from voicewell.bench._shared.test_clip_set.storage import TestClip, TestClipSet, open_test_clip_set
from voicewell.bench.stage2_remake_hearings import job
from voicewell.bench.stage2_remake_hearings.gpu.hear import REMAKE_ORDER
from voicewell.clock.adapter import SystemClock
from voicewell.hearing.candidates import CANDIDATES, TODAY, Candidate
from voicewell.hearing.listener.adapter import GpuModels
from voicewell.home_shelf import HomeShelf
from voicewell.home_shelf.adapter import TigrisHomeShelf
from voicewell.renting import BenchJob, Card, LineStatus, Refused, RunPod
from voicewell.renting.runpod.adapter import RunPodAdapter
from voicewell.settings import as_environment, read_settings
from voicewell.startups import log_to_output

START_UP = (Path(__file__).parent / "gpu" / "boot.sh").read_text()
REMAKE_FOLDER = "VOICEWELL_REMAKE_FOLDER"
DELETE_AFTER_SECONDS = "VOICEWELL_DELETE_AFTER_SECONDS"
CODE = "code.tar.gz"


def main() -> None:
    """scripts/bench remake-hearings: returns once RunPod accepts the request, without waiting on the GPU."""
    log_to_output(ON_THE_MAC)
    arguments = parser()
    arguments.add_argument("--candidate", choices=CANDIDATES, action="append", metavar="NAME", help=argparse.SUPPRESS)
    named = arguments.parse_args().candidate or [TODAY.name]
    home, bench_folder, renting = read_settings(os.environ, HomeShelfSettings, MacBenchFolder, RentingSettings)
    clock = SystemClock()
    mac = Mac(
        TigrisHomeShelf(home.tigris_home_bucket, home.tigris_home_key_id, home.tigris_home_secret),
        bench_folder.folder,
        bench_folder.local_copies(),
        clock,
    )
    # Only the GPU sees these: the Home shelf's settings, by the names it reads them from, and the Hugging
    # Face key as HF_TOKEN, the name the models' downloads read it from (ADR 130).
    gpu_secrets = as_environment(home) | {"HF_TOKEN": renting.huggingface_token}
    gpus = GpuRenting(RunPodAdapter(renting.runpod_api_key), gpu_secrets, renting.runpod_notify_email)
    to_remake = ToRemake(SCENARIOS, TEST_CLIP_SET, gpus, PLAYED_SCENARIOS, [CANDIDATES[name] for name in named])
    checkout = Checkout(THIS_CHECKOUT, lambda candidate: GpuModels.builds_of(candidate.speech_model))
    try:
        started = remake_hearings(mac, to_remake, checkout)
    except Stopped as stopped:
        sys.exit(str(stopped))
    print(started.said, end="")


@dataclass(frozen=True)
class GpuRenting:
    runpod: RunPod
    gpu_secrets: Mapping[str, str]
    notify_email: str


@dataclass(frozen=True)
class ToRemake:
    """`candidates` are remade in CANDIDATES's order, whatever order they are given in (spec #531)."""

    scenarios: Sequence[Recipe]
    made: str
    renting: GpuRenting
    played: Sequence[Recipe]
    candidates: Sequence[Candidate] = (TODAY,)


@dataclass(frozen=True)
class HearingsRemade:
    said: str


def remake_hearings(mac: Mac, to_remake: ToRemake, checkout: Checkout) -> HearingsRemade:
    """Asks RunPod for one GPU to remake, in `checkout`, only the Recorded hearings of a Quick look's clips that don't
    replay, and returns once RunPod accepts, never waiting on it; the GPU keeps each hearing as soon as it is heard, so
    running it again carries on with what is still missing (spec #531). With nothing missing it rents nothing and says
    whether each candidate's Card keeps up (#528). Stops, with nothing rented, when the set can't be opened, or when
    RunPod can't be asked."""
    shelf, started = mac.shelf, mac.clock.now()
    branch = checkout.checked_out().branch
    test_clip_set = open_test_clip_set(to_remake.scenarios, to_remake.made, shelf, mac.local_copies)
    test_clips = [clip for clips in quick_look(test_clip_set, to_remake.played).values() for clip in clips]
    # In the spec's order whatever order they were named in, so an hour that runs out skips the last (spec #531).
    heres = [
        Here(checkout.builds(candidate), shelf, candidate)
        for candidate in sorted(to_remake.candidates, key=list(CANDIDATES.values()).index)
    ]
    remaking = Remaking(to_remake.renting, shelf, f"{folder_named(Path('remakes'), started, branch)}/", started)
    with taking(TurnToPlay(mac.bench_folder / "turn.lock", branch, when_said(started))):
        heard = [(here, _heard(test_clips, here)) for here in heres]
    unheard = [
        (here.candidate, {name: why for name, why in by_clip.items() if isinstance(why, Unheard)})
        for here, by_clip in heard
    ]
    missing = {f"{candidate.name} {name}": why for candidate, whys in unheard for name, why in whys.items()}
    if not missing:
        return HearingsRemade(
            "Every Test clip a Quick look plays has a Recorded hearing heard as this code hears, so nothing was "
            "rented.\n" + "".join(_keeps_up(here.candidate, by_clip) for here, by_clip in heard)
        )
    order = Order(
        checkout.code(),
        [(candidate, [clip for clip in test_clips if clip.name in whys]) for candidate, whys in unheard if whys],
    )
    try:
        queued = remaking.remake(test_clip_set, order)
    except Stopped as stopped:
        whys = "; ".join(unheard.why for unheard in missing.values())
        raise Stopped(f"{whys}. Remaking them stopped: {stopped}") from None
    if isinstance(queued, Waiting):
        return HearingsRemade(
            f"{len(missing)} of the Test clips a Quick look plays have no Recorded hearing heard as this code hears, "
            f"but the last remake is already waiting in line until {queued.until:%Y-%m-%d %H:%M} UTC, so nothing new "
            "was sent.\n"
        )
    gave_up = (
        ""
        if queued.gave_up is None
        else f"The last wait in line gave up at {queued.gave_up:%Y-%m-%d %H:%M} UTC with no Card free, so nothing was "
        "rented.\n"
    )
    # Each candidate's count, so a remake after one whose hour ran out says whose hearings it skipped (spec #531).
    counts = ", ".join(f"{candidate.name}: {len(clips)}" for candidate, clips in order.heard_as)
    each = (
        ""
        if [candidate for candidate, _ in order.heard_as] == [TODAY]
        else f", counting each candidate build's apart ({counts})"
    )
    hours = job.TIME / timedelta(hours=1)
    return HearingsRemade(
        f"{gave_up}{len(missing)} of the Test clips a Quick look plays have no Recorded hearing heard as this code "
        f"hears{each}. "
        f"Asked RunPod for one GPU to remake them, sending:\n{queued.request}\nIt is waiting in line for "
        f"{' or '.join(f'an {card.name}' for card in queued.cards)} until {queued.until:%Y-%m-%d %H:%M} UTC, and "
        f"starts as soon as one is free, at {' or '.join(f'${card.dollars_per_hour:.2f}' for card in queued.cards)} "
        f"an hour; it deletes itself when done, or {hours:g} hour{'s' * (hours != 1)} after it boots, whatever "
        f"happens. Its log is kept on the Home shelf in {remaking.remake_folder}. Run {BENCH} once it is done: it "
        "plays once every hearing is there.\n"
    )


def _heard(test_clips: Sequence[TestClip], here: Here) -> dict[str, PlayedBack | Unheard]:
    hearings, voices = HearingsShelf(here.shelf), the_runs_group()
    return {clip.name: replay(clip, here.builds, here.candidate, hearings, AS_HEARD, voices) for clip in test_clips}


def _keeps_up(candidate: Candidate, by_clip: Mapping[str, PlayedBack | Unheard]) -> str:
    # Worked out as the cost is (ADR 120).
    played_back = [played for played in by_clip.values() if isinstance(played, PlayedBack)]
    busiest = max(played_back, key=lambda played: played.dollars_an_hour_for_a_room)
    busy = busiest.replayed.listening * ROOM_PHONES + busiest.replayed.transcribing
    keeps_up = "keeps up" if busy < 1 else "doesn't keep up"
    return (
        f"- {candidate.name}: heard on the {busiest.card}, a room of {ROOM_PHONES} Phones keeps its GPU busy "
        f"{busy:.2f} s for each second of audio, so that Card {keeps_up}.\n"
    )


@dataclass(frozen=True)
class Order:
    code: Mapping[str, bytes]
    heard_as: list[tuple[Candidate, list[TestClip]]]


@dataclass(frozen=True)
class Queued:
    """A remake's GPU asked of RunPod: on which Cards, waiting in line until when, and the requests as printed."""

    cards: list[Card]
    until: datetime
    request: str
    gave_up: datetime | None = None
    """When this job's last wait in line ran out with no Card free, if it did."""


@dataclass(frozen=True)
class Waiting:
    """This job's earlier requests still waiting in RunPod's line until `until`, so nothing new was asked for."""

    until: datetime


class Remaking:
    """`remake_folder` ends in `/`; the GPU keeps its log there too."""

    def __init__(self, renting: GpuRenting, shelf: HomeShelf, remake_folder: str, now: datetime) -> None:
        self._renting = renting
        self._shelf = shelf
        self.remake_folder = remake_folder
        self._now = now

    def remake(self, test_clip_set: TestClipSet, order: Order) -> Queued | Waiting:
        """Asks RunPod, as the job file says, for one GPU on any Card it names, and returns at once, never waiting on it;
        clips finished stay kept however the GPU's work ends. Asks nothing, keeping nothing, while this job's earlier
        requests still wait in line, so running it twice can't queue two GPUs. Stops, keeping nothing, when RunPod
        refuses."""
        queued = asyncio.run(self._queued(test_clip_set, order.heard_as))
        if isinstance(queued, Waiting):
            return queued
        # Kept once RunPod accepts, so a remake it refuses keeps nothing; the GPU takes far longer to boot.
        self._shelf.put(f"{self.remake_folder}{CODE}", _packed(order.code))
        return queued

    async def _queued(
        self, test_clip_set: TestClipSet, heard_as: Sequence[tuple[Candidate, list[TestClip]]]
    ) -> Queued | Waiting:
        runpod, secrets = self._renting.runpod, self._renting.gpu_secrets
        earlier = await runpod.in_line(BenchJob(job.NAME))
        if waiting := [request for request in earlier if request.status == LineStatus.QUEUED]:
            return Waiting(max(request.expires_at for request in waiting))
        # One submit's requests share one expiry, so the newest's picks out the last submit.
        last = [request for request in earlier if request.expires_at == earlier[0].expires_at]
        gave_up = last[0].expires_at if last and all(request.status == LineStatus.EXPIRED for request in last) else None
        offered = {card.name: card for card in await runpod.cards()}
        if missing := [name for name in job.CARDS if name not in offered]:
            raise Stopped(
                f"RunPod doesn't offer the {', '.join(missing)} the job file names, so nothing was asked for."
            )
        shown: list[str] = []

        def show(request: Mapping[str, Any]) -> None:
            shown.append(json.dumps(_hidden(request, set(secrets.values())), indent=2))

        asked: list[Card] = []
        # One request per Card in the job file, in order, because RunPod's line takes one Card per request; the first
        # GPU to start hearing cancels the others still waiting.
        for card in (offered[name] for name in job.CARDS):
            environment = {
                **secrets,
                REMAKE_FOLDER: self._shelf.address(self.remake_folder),
                REMAKE_ORDER: _order(test_clip_set, heard_as, card),
                # RunPod has no time limit of its own, so the job file's TIME goes to the GPU as seconds; its boot
                # script starts a timer with it that deletes the GPU.
                DELETE_AFTER_SECONDS: str(int(job.TIME.total_seconds())),
            }
            try:
                waits = await runpod.queue_to_run(
                    card,
                    # The GPU's name on RunPod's website, after "voicewell-bench-", so you can spot it there.
                    BenchJob(job.NAME),
                    # Fixed, not a setting: the boot script, gpu/boot.sh. The image, Secure cloud and disk are the same
                    # as every GPU the app rents, so they sit in the RunPod adapter, which sessions share.
                    START_UP,
                    environment,
                    # The job file's WAIT as a clock time; RunPod keeps our place in line until then, with the Mac off.
                    self._now + job.WAIT,
                    # RunPod emails the owner when the GPU starts, fails, or the wait runs out, so they hear back with
                    # the Mac off. The address is the Bench's RUNPOD_NOTIFY_EMAIL setting, one on the RunPod account.
                    self._renting.notify_email,
                    show,
                )
            except Refused as refused:
                raise Stopped(f"RunPod refused the request: {refused}") from None
            asked.append(card)
            # A GPU rented at once is the one GPU, so the later Cards aren't asked for.
            if not waits:
                break
        return Queued(asked, self._now + job.WAIT, "\n".join(shown), gave_up)


def _order(test_clip_set: TestClipSet, heard_as: Sequence[tuple[Candidate, list[TestClip]]], card: Card) -> str:
    return json.dumps(
        {
            "test_clip_set": test_clip_set.fingerprint,
            "candidates": [
                {"candidate": candidate.name, "test_clips": [clip.name for clip in clips]}
                for candidate, clips in heard_as
            ],
            **card.written(),
        }
    )


def _hidden(sent: Any, secrets: set[str]) -> Any:
    """`sent`, a request as sent, with every secret in `secrets` hidden and the boot script cut to its name."""
    if isinstance(sent, Mapping):
        return {key: _hidden(value, secrets) for key, value in sent.items()}
    if isinstance(sent, list):
        return [_hidden(value, secrets) for value in sent]
    if sent == START_UP:
        return f"<gpu/boot.sh, {len(START_UP.splitlines())} lines>"
    return "<hidden>" if sent in secrets else sent


def _packed(code: Mapping[str, bytes]) -> bytes:
    archive = io.BytesIO()
    with tarfile.open(fileobj=archive, mode="w:gz") as tar:
        for path, content in code.items():
            entry = tarfile.TarInfo(path)
            entry.size = len(content)
            tar.addfile(entry, io.BytesIO(content))
    return archive.getvalue()
