"""Remaking stale Recorded hearings on a GPU RunPod rents when one is free, as the job file says (ADR 141, spec #443,
ADR 153). The GPU deletes itself when done or once the job file's time limit runs out, whatever happens (ADR 144)."""

import asyncio
import io
import json
import logging
import tarfile
import tempfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from voicewell.bench.run_record import Stopped
from voicewell.bench.stage2_remake_hearings import job
from voicewell.home_shelf import HomeShelf
from voicewell.bench.replay.hearings_shelf import HearingsShelf
from voicewell.bench.replay.translating import AS_HEARD, ClipReading
from voicewell.bench.replay.a_test_clip_set import Recipe, TestClip, TestClipSet, open_test_clip_set
from voicewell.group_voices import GroupVoices
from voicewell.hearing import Listener, RecordedHearing, RecordingListener, heard_with
from voicewell.hearing.candidates import CANDIDATES, Candidate
from voicewell.hearing.timeline import hearing_times
from voicewell.renting import BenchJob, Card, LineStatus, Refused, RunPod

START_UP = (Path(__file__).parent / "on_a_rented_gpu_at_boot.sh").read_text()
REMAKE_FOLDER = "VOICEWELL_REMAKE_FOLDER"
REMAKE_ORDER = "VOICEWELL_REMAKE_ORDER"
CODE = "code.tar.gz"

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class GpuRenting:
    runpod: RunPod
    gpu_secrets: Mapping[str, str]
    notify_email: str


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
        for card in (offered[name] for name in job.CARDS):
            environment = {
                **secrets,
                REMAKE_FOLDER: self._shelf.address(self.remake_folder),
                REMAKE_ORDER: _order(test_clip_set, heard_as, card),
            }
            try:
                waits = await job.queue(
                    runpod, card, self._now, START_UP, environment, self._renting.notify_email, show
                )
            except Refused as refused:
                raise Stopped(f"RunPod refused the request: {refused}") from None
            asked.append(card)
            # A GPU rented at once is the one GPU, so the later Cards aren't asked for.
            if not waits:
                break
        return Queued(asked, self._now + job.WAIT, "\n".join(shown), gave_up)


def hear_on_this_gpu(
    order: str,
    folder: Path,
    scenarios: Sequence[Recipe],
    shelf: HomeShelf,
    listener_for: Callable[[TestClip, Candidate], Listener],
    runpod: RunPod,
) -> None:
    """First cancels this job's requests still waiting in RunPod's line, so normally only this GPU runs, then keeps
    each clip's Recorded hearing as soon as it is heard. A cancel RunPod fails is logged and the hearing goes on."""
    try:
        asyncio.run(_cancel_the_others(runpod))
    # A second GPU costs at most its own time limit; stopping here would lose every hearing this GPU was rented for.
    except Exception:
        log.exception("Cancelling this job's other requests in RunPod's line failed; hearing anyway")
    asked = json.loads(order)
    local_copies = folder / "test-clip-sets"
    local_copies.mkdir(exist_ok=True)
    opened = open_test_clip_set(scenarios, asked["test_clip_set"], shelf, local_copies)
    card = Card.read(asked)
    hearings = HearingsShelf(shelf)
    for heard_as in asked["candidates"]:
        candidate = CANDIDATES[heard_as["candidate"]]
        clips = list(opened.test_clips_named(heard_as["test_clips"]))
        with hearing_times(candidate.times_heard):
            while clips:
                # Let go of once kept: its Phones hold 11.5 MB of audio each for a 2-minute clip.
                clip = clips.pop(0)
                recording = RecordingListener(listener_for(clip, candidate))
                # Neither translating nor the Group's Remembered voices change anything Hearing asks.
                asyncio.run(clip.play(recording, ClipReading(AS_HEARD), GroupVoices.kept_in_memory()))
                hearings.keep(
                    RecordedHearing(
                        heard_with(recording.builds, candidate.times_heard),
                        clip.audio,
                        recording.kept(),
                    ),
                    card,
                )


async def _cancel_the_others(runpod: RunPod) -> None:
    # shortcut: a Card freed before this runs, minutes after boot, starts a second GPU, capped by its own TIME (#573).
    for request in await runpod.in_line(BenchJob(job.NAME)):
        if request.status == LineStatus.QUEUED:
            await runpod.cancel(request.name)


def on_a_rented_gpu(
    scenarios: Sequence[Recipe],
    shelf: HomeShelf,
    listener_for: Callable[[TestClip, Candidate], Listener],
    runpod: RunPod,
) -> Callable[[Mapping[str, str]], None]:
    """A remake's GPU stood in for in this process (ADR 150), given the environment it was rented with, reaching
    `runpod` as it would with its own key."""

    def boot(environment: Mapping[str, str]) -> None:
        with tempfile.TemporaryDirectory() as folder:
            hear_on_this_gpu(environment[REMAKE_ORDER], Path(folder), scenarios, shelf, listener_for, runpod)

    return boot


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
        return f"<on_a_rented_gpu_at_boot.sh, {len(START_UP.splitlines())} lines>"
    return "<hidden>" if sent in secrets else sent


def _packed(code: Mapping[str, bytes]) -> bytes:
    archive = io.BytesIO()
    with tarfile.open(fileobj=archive, mode="w:gz") as tar:
        for path, content in code.items():
            entry = tarfile.TarInfo(path)
            entry.size = len(content)
            tar.addfile(entry, io.BytesIO(content))
    return archive.getvalue()
