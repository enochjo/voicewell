"""Remaking stale Recorded hearings on a GPU rented from RunPod (ADR 141, spec #443): the Mac's end, which rents one GPU
handed its whole job and returns; and a GPU's end, which hears the Test clips asked for. The GPU deletes itself, when
done or an hour after it boots, with a key for itself alone, as `on_a_rented_gpu_at_boot.sh` does (ADR 144)."""

import asyncio
import io
import json
import tarfile
import tempfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

from voicewell.bench.run_record import Stopped
from voicewell.home_shelf import HomeShelf
from voicewell.bench.replaying.hearings_shelf import HeardOn, HearingsShelf
from voicewell.bench.replaying.translating import AS_HEARD, ClipReading
from voicewell.bench.replaying.test_clip_set import Recipe, TestClip, TestClipSet, open_test_clip_set
from voicewell.group_voices import GroupVoices
from voicewell.hearing import Listener, RecordedHearing, RecordingListener, heard_with
from voicewell.hearing.candidates import CANDIDATES, Candidate
from voicewell.hearing.timeline import hearing_times
from voicewell.renting import BenchJob, Card, RunPod, rent_on_the_cheapest_cards

# The Bench's Price limit, the most a GPU it rents may cost an hour, apart from the Front desk's: the owner sets it,
# and raises it only by merging a pull request that changes it here (spec #433); $2 since 5 December 2026 (spec #531).
PRICE_LIMIT = Decimal("2.00")
# How long after it boots a remake's GPU deletes itself, whatever happens (spec #443).
DELETES_ITSELF_AFTER = timedelta(hours=1)
# The GPU's start-up command, which RunPod runs with bash as it boots, the variables below in its environment.
START_UP = (Path(__file__).parents[1] / "on_a_rented_gpu_at_boot.sh").read_text()
# The Home shelf's address of the remake's folder, which holds the code as CODE and the GPU's log as `gpu.log`; what
# the GPU is told to remake; and DELETES_ITSELF_AFTER, in seconds.
REMAKE_FOLDER = "VOICEWELL_REMAKE_FOLDER"
REMAKE_ORDER = "VOICEWELL_REMAKE_ORDER"
DELETE_AFTER_SECONDS = "VOICEWELL_DELETE_AFTER_SECONDS"
CODE = "code.tar.gz"
# Whom a remake's GPU is rented for, as RunPod's list of GPUs names it.
_JOB = BenchJob("remake")


@dataclass(frozen=True)
class GpuRenting:
    """How a remake rents its GPU: from `runpod`, its start-up sent `gpu_secrets`, the keys it needs (ADR 130)."""

    runpod: RunPod
    gpu_secrets: Mapping[str, str]


@dataclass(frozen=True)
class Order:
    """What a remake is asked for: the Recorded hearings of each candidate build's Test clips, `heard_as` lists them in
    the order they are heard, heard by `code`, each file at its path in the checkout."""

    code: Mapping[str, bytes]
    heard_as: list[tuple[Candidate, list[TestClip]]]


class Remaking:
    """Remakes Recorded hearings on one GPU rented as `renting` says, handed its job through `remake_folder`, a folder
    of the Bench's folder on the Home shelf `shelf`, ending in `/`, where the GPU also keeps its log. The GPU is given
    its renting's secrets, the keys it needs to the Home shelf and the models' downloads (ADR 130)."""

    def __init__(self, renting: GpuRenting, shelf: HomeShelf, remake_folder: str) -> None:
        self._renting = renting
        self._shelf = shelf
        self.remake_folder = remake_folder

    def remake(self, test_clip_set: TestClipSet, order: Order) -> tuple[str, Card] | Stopped:
        """Rents one GPU, on the cheapest Card free at PRICE_LIMIT an hour or less with the memory every candidate build
        `order` names needs, to remake the Recorded hearing of each Test clip it names, of `test_clip_set`, whole,
        every Phone in it (ADR 120), heard by the code it gives as each candidate hears, one candidate after another
        in its order, and answers its name and Card at once, never waiting on it. The GPU keeps each clip's hearing on the Home
        shelf as soon as it is heard, so the clips finished stay kept however its work ends.

        Stopped, renting nothing and keeping nothing on the Home shelf, when no such Card has a GPU free."""
        rented = asyncio.run(self._rented(test_clip_set, order.heard_as))
        if not isinstance(rented, Stopped):
            # Kept once rented, so a remake that rents nothing keeps nothing; the GPU takes far longer to boot.
            self._shelf.put(f"{self.remake_folder}{CODE}", _packed(order.code))
        return rented

    async def _rented(
        self, test_clip_set: TestClipSet, heard_as: Sequence[tuple[Candidate, list[TestClip]]]
    ) -> tuple[str, Card] | Stopped:
        runpod = self._renting.runpod
        memory_gb = max(candidate.memory_gb for candidate, _ in heard_as)

        async def rent(card: Card) -> str | None:
            environment = {
                **self._renting.gpu_secrets,
                REMAKE_FOLDER: self._shelf.address(self.remake_folder),
                REMAKE_ORDER: _order(test_clip_set, heard_as, card),
                DELETE_AFTER_SECONDS: str(int(DELETES_ITSELF_AFTER.total_seconds())),
            }
            return await runpod.rent_to_run(card, _JOB, START_UP, environment)

        fits = [card for card in await runpod.cards() if card.memory_gb >= memory_gb]
        rented = await anext(rent_on_the_cheapest_cards(rent, fits, PRICE_LIMIT), None)
        if rented is None:
            return Stopped(
                f"No GPU at ${PRICE_LIMIT} an hour or less with {memory_gb} GB or more is free on RunPod right now, so "
                "nothing was rented. Try again later."
            )
        return rented


def hear_on_this_gpu(
    order: str,
    folder: Path,
    scenarios: Sequence[Recipe],
    shelf: HomeShelf,
    listener_for: Callable[[TestClip, Candidate], Listener],
) -> None:
    """The GPU's end of a remake, told to remake `order`, as a Remaking wrote it: opens the set it names against the
    recipes of `scenarios`, from `shelf` into `folder`'s `test-clip-sets`,
    fetching only the Test clips it names, and, for each candidate build it names in turn, plays each of that
    candidate's clips through a session that hears it as the candidate hears, through its own Listener from
    `listener_for`, given the clip and the candidate, keeping what was heard as the clip's Recorded hearing on the Hearings shelf of
    `shelf` as soon as the clip is heard, one clip at a time, with the Card it names, at the price it gives, as
    `HearingsShelf.keep` keeps it."""
    asked = json.loads(order)
    local_copies = folder / "test-clip-sets"
    local_copies.mkdir(exist_ok=True)
    opened = open_test_clip_set(scenarios, asked["test_clip_set"], shelf, local_copies)
    # The Mac opened this very set from the Home shelf, with this very code, before renting.
    assert not isinstance(opened, Stopped), opened
    card = Card.read(asked)
    hearings = HearingsShelf(shelf)
    for heard_as in asked["candidates"]:
        candidate = CANDIDATES[heard_as["candidate"]]
        clips = list(opened.test_clips_named(heard_as["test_clips"]))
        with hearing_times(candidate.times_heard):
            while clips:
                # Each clip is let go of once kept, as its Phones keep the audio they read to be heard, 11.5 MB a Phone
                # of a 2-minute clip, rather than hold every clip's at once.
                clip = clips.pop(0)
                recording = RecordingListener(listener_for(clip, candidate))
                # A Recorded hearing is the same whether a run translates or not, and whoever the session's Group
                # remembers: neither changes anything Hearing asks. So each clip's Group remembers nobody.
                asyncio.run(clip.play(recording, ClipReading(AS_HEARD), GroupVoices.kept_in_memory()))
                hearings.keep(
                    RecordedHearing(
                        heard_with(recording.builds, candidate.times_heard, candidate.separating),
                        clip.audio,
                        recording.kept(),
                    ),
                    HeardOn(card),
                )


def on_a_rented_gpu(
    scenarios: Sequence[Recipe],
    shelf: HomeShelf,
    listener_for: Callable[[TestClip, Candidate], Listener],
) -> Callable[[Mapping[str, str]], None]:
    """The work of a remake's GPU, for a GPU stood in for in this process (ADR 150): given the environment its start-up
    command was rented with, it hears what the remake asked for as `hear_on_this_gpu` hears it, from a folder of its
    own, against `scenarios`, keeping each Recorded hearing on `shelf`, each Test clip heard by its own Listener from
    `listener_for`, as the code would hear it."""

    def boot(environment: Mapping[str, str]) -> None:
        with tempfile.TemporaryDirectory() as folder:
            hear_on_this_gpu(environment[REMAKE_ORDER], Path(folder), scenarios, shelf, listener_for)

    return boot


def _order(test_clip_set: TestClipSet, heard_as: Sequence[tuple[Candidate, list[TestClip]]], card: Card) -> str:
    """What a GPU on `card` is told to remake: each candidate's Test clips `heard_as` lists, of `test_clip_set`."""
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


def _packed(code: Mapping[str, bytes]) -> bytes:
    """`code`, each file at its relative path, as one gzipped tar archive."""
    archive = io.BytesIO()
    with tarfile.open(fileobj=archive, mode="w:gz") as tar:
        for path, content in code.items():
            entry = tarfile.TarInfo(path)
            entry.size = len(content)
            tar.addfile(entry, io.BytesIO(content))
    return archive.getvalue()
