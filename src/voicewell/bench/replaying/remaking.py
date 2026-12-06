"""Remaking stale Recorded hearings on a GPU rented from RunPod (ADR 141, spec #443). The GPU deletes itself when
done or an hour after it boots, whatever happens (ADR 144)."""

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

# The Bench's Price limit, set by the owner alone (spec #433, #531).
PRICE_LIMIT = Decimal("2.00")
DELETES_ITSELF_AFTER = timedelta(hours=1)
START_UP = (Path(__file__).parents[1] / "on_a_rented_gpu_at_boot.sh").read_text()
REMAKE_FOLDER = "VOICEWELL_REMAKE_FOLDER"
REMAKE_ORDER = "VOICEWELL_REMAKE_ORDER"
DELETE_AFTER_SECONDS = "VOICEWELL_DELETE_AFTER_SECONDS"
CODE = "code.tar.gz"
_JOB = BenchJob("remake")


@dataclass(frozen=True)
class GpuRenting:
    runpod: RunPod
    gpu_secrets: Mapping[str, str]


@dataclass(frozen=True)
class Order:
    code: Mapping[str, bytes]
    heard_as: list[tuple[Candidate, list[TestClip]]]


class Remaking:
    """`remake_folder` ends in `/`; the GPU keeps its log there too."""

    def __init__(self, renting: GpuRenting, shelf: HomeShelf, remake_folder: str) -> None:
        self._renting = renting
        self._shelf = shelf
        self.remake_folder = remake_folder

    def remake(self, test_clip_set: TestClipSet, order: Order) -> tuple[str, Card] | Stopped:
        """Rents the cheapest Card at PRICE_LIMIT or less and returns at once, never waiting on it; clips finished stay
        kept however the GPU's work ends. Stopped, keeping nothing, when no such Card is free."""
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
    """Keeps each clip's Recorded hearing as soon as it is heard."""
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
                    HeardOn(card),
                )


def on_a_rented_gpu(
    scenarios: Sequence[Recipe],
    shelf: HomeShelf,
    listener_for: Callable[[TestClip, Candidate], Listener],
) -> Callable[[Mapping[str, str]], None]:
    """A remake's GPU stood in for in this process (ADR 150), given the environment it was rented with."""

    def boot(environment: Mapping[str, str]) -> None:
        with tempfile.TemporaryDirectory() as folder:
            hear_on_this_gpu(environment[REMAKE_ORDER], Path(folder), scenarios, shelf, listener_for)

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


def _packed(code: Mapping[str, bytes]) -> bytes:
    archive = io.BytesIO()
    with tarfile.open(fileobj=archive, mode="w:gz") as tar:
        for path, content in code.items():
            entry = tarfile.TarInfo(path)
            entry.size = len(content)
            tar.addfile(entry, io.BytesIO(content))
    return archive.getvalue()
