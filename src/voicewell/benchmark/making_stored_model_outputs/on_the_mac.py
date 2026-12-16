"""The Mac half of the make-stored-model-outputs command: choosing the Clips to hear, splitting them across GPUs so each ends
before its 2-hour stop, and renting those GPUs with this checkout's code."""

import asyncio
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

from voicewell.benchmark.making_stored_model_outputs.order import StoredModelOutputsOrder
from voicewell.benchmark.diarization import StoredModelOutputsOnShelf, Clip, kept_clips
from voicewell.benchmark.mac import Mac
from voicewell.benchmark.stopped import Stopped
from voicewell.candidates import TODAY
from voicewell.renting import LONGEST_RUN, BenchmarkJob, Card, Refused, Renting
from voicewell.renting.code import packed_code

START_UP = (Path(__file__).parent / "job.sh").read_text()
# The GPU's name on RunPod, after Voicewell's mark for a Benchmark job: a label, not a setting.
_JOB = BenchmarkJob("make-model-outputs")
_FOLDER = "VOICEWELL_HEARING_FOLDER"
_LOG = "VOICEWELL_HEARING_LOG"
_ENDS_BY = "VOICEWELL_HEARING_ENDS_BY"
_CODE = "code.tar.gz"
# Where each rental keeps its code and logs on the Home shelf, in a folder claimed in the Mac's Benchmark folder.
_RENTALS = "model-outputs-rentals"

_TRAINING = "training"
# Measured: the first round of 14 Dec heard about 62 Clips on an RTX A4000 in the 7,000 s between installing and
# its 2-hour stop, about 112 s each (the 10 Dec rental's 49 s a clip was not borne out).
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
class MakingStoredModelOutputs:
    """What the make-stored-model-outputs command hears and how: a spoken language's Test set and Training set, each if any, the
    builds of today's models Stored model outputs must have been heard with to count, Renting, the secrets only the GPU
    sees, and the checkout whose code the GPU runs."""

    test_set: str | None
    training_set: str | None
    builds: tuple[str, ...]
    renting: Renting
    gpu_secrets: Mapping[str, str]
    checkout: Path


def hear_on_gpus(asked: Sequence[str], mac: Mac, gpus: MakingStoredModelOutputs) -> str:
    """Rents GPUs to hear every Clip of the Test set, and the Training set's if `asked`, not yet replaying; says what
    was rented. Raises Stopped, in one line, for a word it doesn't know or a language with no Test set yet."""
    for word in asked:
        if word != _TRAINING:
            raise Stopped(f'"{word}" is nothing scripts/bench make-stored-model-outputs hears.')
    sets: list[tuple[str, Sequence[Clip]]] = []
    if gpus.test_set is not None:
        sets.append((gpus.test_set, kept_clips(gpus.test_set, mac.shelf, mac.local_copies)))
    elif _TRAINING not in asked:
        raise Stopped("This language has no Test set yet, so nothing was rented.")
    if _TRAINING in asked:
        if gpus.training_set is None:
            raise Stopped("This language has no Training set yet, so nothing was rented.")
        sets.append((gpus.training_set, kept_clips(gpus.training_set, mac.shelf, mac.local_copies)))
    stored_outputs = StoredModelOutputsOnShelf(mac.shelf, gpus.builds)
    with mac.turn("the make-stored-model-outputs command"):
        to_hear = [
            (fingerprint, clip.name)
            for fingerprint, clips in sets
            for usable in [stored_outputs.usable_of(clips, mac.stored_outputs)]
            for clip in clips
            if clip.name not in usable
        ]
    if not to_hear:
        return "Every clip asked for already has Stored model outputs that replay, so no GPU was rented."
    folder = f"{_RENTALS}/{mac.new_folder(mac.benchmark_folder / _RENTALS, mac.clock.now().strftime('%Y-%m-%d-%H%M%S')).name}/"
    mac.shelf.put(f"{folder}{_CODE}", packed_code(gpus.checkout))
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


async def _rent(
    gpus: MakingStoredModelOutputs, clips: tuple[tuple[str, str], ...], ends_by: datetime, folder: str, log: str
) -> Card:
    """Rents one GPU to hear `clips`, ending by `ends_by`, keeping its log as `log` in `folder`. Raises Stopped when no
    Card the Card rule allows is free or RunPod refuses."""

    def settings(card: Card) -> dict[str, str]:
        order = StoredModelOutputsOrder(clips, card, ends_by).environment()
        return {**gpus.gpu_secrets, _FOLDER: folder, _LOG: log, _ENDS_BY: str(int(ends_by.timestamp())), **order}

    try:
        card = await gpus.renting.rent_benchmark_job(_JOB, TODAY.memory_gb, START_UP, settings, lambda _request: None)
    except Refused as refused:
        raise Stopped(f"RunPod refused to rent a GPU: {refused}.") from None
    if card is None:
        raise Stopped("No GPU the Card rule allows was free.")
    return card


def _said(rented: Sequence[tuple[Card, int]], folder: str) -> str:
    """What was rented, how long making them should take and cost, and where the logs are kept."""
    clips = sum(count for _, count in rented)
    each = [f"an {card.name} at ${card.dollars_per_hour:.2f} an hour for {_clips(count)}" for card, count in rented]
    hours = [(_START + _EACH_CLIP * count) / timedelta(hours=1) for _, count in rented]
    dollars = sum(Decimal(str(hour)) * card.dollars_per_hour for hour, (card, _) in zip(hours, rented, strict=True))
    return (
        f"Rented {len(rented)} GPU{'s' * (len(rented) != 1)} to hear {_clips(clips)}: {', and '.join(each)}. "
        f"The longest should take about {max(hours) * 60:.0f} minutes, about ${dollars:.2f} in all, and deletes itself once "
        f"done, or just before its 2-hour stop, keeping each Clip's Stored model outputs as it goes; a clip it had no time for is left for the "
        f"next scripts/bench make-stored-model-outputs. Its log is kept on the Home shelf in {folder}."
    )


def _clips(count: int) -> str:
    return f"{count} clip{'s' * (count != 1)}"
