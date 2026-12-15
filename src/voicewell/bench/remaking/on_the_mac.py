"""The Mac half of the remaking command: choosing the Test clips to hear, splitting them across GPUs so each ends
before its 2-hour stop, and renting those GPUs with this checkout's code."""

import asyncio
import io
import math
import tarfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

from voicewell.bench.remaking.order import HearingOrder
from voicewell.bench.hearing import RecordedHearings, TestClip, kept_test_clips
from voicewell.bench.mac import Mac
from voicewell.bench.stopped import Stopped
from voicewell.candidates import TODAY
from voicewell.renting import LONGEST_RUN, BenchJob, Card, Refused, Renting

START_UP = (Path(__file__).parent / "job.sh").read_text()
# The GPU's name on RunPod, after Voicewell's mark for a Bench job: a label, not a setting.
_JOB = BenchJob("hear-test-clips")
_FOLDER = "VOICEWELL_HEARING_FOLDER"
_LOG = "VOICEWELL_HEARING_LOG"
_ENDS_BY = "VOICEWELL_HEARING_ENDS_BY"
_CODE = "code.tar.gz"
# Where each rental keeps its code and logs on the Home shelf, in a folder claimed in the Mac's Bench folder.
_RENTALS = "remakings"

_EVERY = "every"
_FITTING = "fitting"
# The first round heard this many of each situation, so plans can pick from every room (spec #807).
_FIRST_OF_EACH_SITUATION = 15
# Measured: the first round of 14 Dec heard about 62 Test clips on an RTX A4000 in the 7,000 s between installing and
# its 2-hour stop, about 112 s each (the 10 Dec remaking's 49 s a clip was not borne out).
_EACH_CLIP = timedelta(seconds=112)
# Guessed: a quarter more for a slower Card, and 15 minutes to rent, start, install and load the models, over twice
# the slowest start measured (docs/research/gpu-start-times.md).
_EACH_CLIP_AT_WORST = _EACH_CLIP * 1.25
_START = timedelta(minutes=15)
_CLIPS_PER_GPU = (LONGEST_RUN - _START) // _EACH_CLIP_AT_WORST
# A GPU ends this long before its 2-hour stop, to keep its log and exit, so RunPod deletes it: a GPU RunPod stops is
# only stopped, still billing for its disk until ended by hand. RunPod stops it usually within 90 s of the stop.
_ENDING = timedelta(minutes=5)


@dataclass(frozen=True)
class GpuHearing:
    """What the remaking command hears and how: a spoken language's Test clip set and its Fitting clip set, if any, the
    builds of today's models a Recorded hearing must have been heard with to count, Renting, the secrets only the GPU
    sees, and the checkout whose code the GPU runs."""

    test_clip_set: str
    fitting_clip_set: str | None
    builds: tuple[str, ...]
    renting: Renting
    gpu_secrets: Mapping[str, str]
    checkout: Path


def hear_on_gpus(asked: Sequence[str], mac: Mac, gpus: GpuHearing) -> str:
    """Rents the GPUs to hear what `asked` names, finding first, in the Mac's turn, which kept hearings still replay,
    and says what was rented; the GPUs do the work later. Raises Stopped, in one line, for a word it doesn't know."""
    for word in asked:
        if word not in (_EVERY, _FITTING):
            raise Stopped(f'"{word}" is nothing scripts/bench remake hears.')
    test_clips = kept_test_clips(gpus.test_clip_set, mac.shelf, mac.local_copies)
    sets = [(gpus.test_clip_set, test_clips if _EVERY in asked else _first_of_each_situation(test_clips))]
    if _FITTING in asked:
        if gpus.fitting_clip_set is None:
            raise Stopped("This language has no Fitting clips yet, so nothing was rented.")
        sets.append((gpus.fitting_clip_set, kept_test_clips(gpus.fitting_clip_set, mac.shelf, mac.local_copies)))
    hearings = RecordedHearings(mac.shelf, gpus.builds)
    with mac.turn("the remaking command"):
        to_hear = [
            (test_clip_set, clip.name)
            for test_clip_set, clips in sets
            for usable in [hearings.usable_of(clips, mac.recorded_hearings)]
            for clip in clips
            if clip.name not in usable
        ]
    if not to_hear:
        return "Every clip asked for already has a Recorded hearing that replays, so no GPU was rented."
    folder = (
        f"{_RENTALS}/{mac.new_folder(mac.bench_folder / _RENTALS, mac.clock.now().strftime('%Y-%m-%d-%H%M%S')).name}/"
    )
    mac.shelf.put(f"{folder}{_CODE}", _packed(gpus.checkout))
    rented: list[tuple[Card, int]] = []
    for number, share in enumerate(_shares(to_hear), start=1):
        ends_by = mac.clock.now() + LONGEST_RUN - _ENDING
        try:
            card = asyncio.run(_rent(gpus, share, ends_by, mac.shelf.address(folder), f"gpu-{number}.log"))
        except Stopped as stopped:
            if not rented:
                raise
            raise Stopped(f"{stopped} {_said(rented, folder)}") from None
        rented.append((card, len(share)))
    return _said(rented, folder)


def _shares[Clip](to_hear: Sequence[Clip]) -> list[tuple[Clip, ...]]:
    """`to_hear` split across as few GPUs as end before their 2-hour stop, as evenly as whole clips allow, the larger
    shares first."""
    gpus = math.ceil(len(to_hear) / _CLIPS_PER_GPU)
    each, larger = divmod(len(to_hear), gpus)
    shares: list[tuple[Clip, ...]] = []
    for number in range(gpus):
        start = sum(len(share) for share in shares)
        shares.append(tuple(to_hear[start : start + each + (number < larger)]))
    return shares


def _first_of_each_situation(clips: Sequence[TestClip]) -> list[TestClip]:
    """The first Test clips of each situation, in the set's order."""
    taken: dict[str, int] = {}
    chosen = []
    for clip in clips:
        taken[clip.situation] = taken.get(clip.situation, 0) + 1
        if taken[clip.situation] <= _FIRST_OF_EACH_SITUATION:
            chosen.append(clip)
    return chosen


async def _rent(gpus: GpuHearing, clips: tuple[tuple[str, str], ...], ends_by: datetime, folder: str, log: str) -> Card:
    """Rents one GPU to hear `clips`, ending by `ends_by`, keeping its log as `log` in `folder`. Raises Stopped when no
    Card the Card rule allows is free or RunPod refuses."""

    def settings(card: Card) -> dict[str, str]:
        order = HearingOrder(clips, card, ends_by).environment()
        return {**gpus.gpu_secrets, _FOLDER: folder, _LOG: log, _ENDS_BY: str(int(ends_by.timestamp())), **order}

    try:
        card = await gpus.renting.rent_bench_job(_JOB, TODAY.memory_gb, START_UP, settings, lambda _request: None)
    except Refused as refused:
        raise Stopped(f"RunPod refused to rent a GPU: {refused}.") from None
    if card is None:
        raise Stopped("No GPU the Card rule allows was free.")
    return card


def _said(rented: Sequence[tuple[Card, int]], folder: str) -> str:
    """What was rented, how long the hearing should take and cost, and where the logs are kept."""
    clips = sum(count for _, count in rented)
    each = [f"an {card.name} at ${card.dollars_per_hour:.2f} an hour for {_clips(count)}" for card, count in rented]
    hours = [(_START + _EACH_CLIP * count) / timedelta(hours=1) for _, count in rented]
    dollars = sum(Decimal(str(hour)) * card.dollars_per_hour for hour, (card, _) in zip(hours, rented, strict=True))
    return (
        f"Rented {len(rented)} GPU{'s' * (len(rented) != 1)} to hear {_clips(clips)}: {', and '.join(each)}. "
        f"The longest should take about {max(hours) * 60:.0f} minutes, about ${dollars:.2f} in all, and deletes itself once "
        f"done, or just before its 2-hour stop, keeping each hearing as it goes; a clip it had no time for is left for the "
        f"next scripts/bench remake. Its log is kept on the Home shelf in {folder}."
    )


def _clips(count: int) -> str:
    return f"{count} clip{'s' * (count != 1)}"


def _packed(checkout: Path) -> bytes:
    """What the GPU runs, the checkout's project files and code, as one .tar.gz for it to fetch."""
    files = [checkout / "pyproject.toml", checkout / "uv.lock"]
    files += sorted(
        path for path in (checkout / "src").rglob("*") if path.is_file() and "__pycache__" not in path.parts
    )
    archive = io.BytesIO()
    with tarfile.open(fileobj=archive, mode="w:gz") as tar:
        for path in files:
            tar.add(path, arcname=str(path.relative_to(checkout)))
    return archive.getvalue()
