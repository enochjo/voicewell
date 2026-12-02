"""Remaking stale Recorded hearings on GPUs rented from RunPod (ADRs 45, 46): the Mac's end, which estimates the
remake's GPU time, shares the Test clips among up to 4 GPUs of one Bench rental and hands each the code being played
and its share to hear; and a GPU's end, which hears them."""

import asyncio
import json
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from functools import partial
from pathlib import Path

from voicewell.bench.bench_rental import BenchRentals, Part, Receipt, RentedGpu, Start, Task
from voicewell.bench.home_shelf import HomeShelf
from voicewell.bench.replaying import (
    HeardOn,
    HearingsShelf,
    Recipe,
    TestClip,
    TestClipSet,
    open_test_clip_set,
)
from voicewell.bench.replaying.test_clip_set import PhoneNames
from voicewell.bench.said import counted
from voicewell.bench.stopped import Stopped
from voicewell.hearing import Listener, RecordedHearing, RecordingListener, heard_with
from voicewell.card import Card
from voicewell.renting import Ran


# The most GPUs one remake rents, so a full set is remade in about an hour rather than several (spec #58, story 57).
MOST_GPUS = 4
# A cautious quote's hearing speed and start: the full remake's GPUs on the 5-core Card sessions rent took 0.070 to
# about 0.075 GPU seconds per Phone second, start included, and one was stopped at a quote of 0.07, so 0.08
# (docs/research/the-full-remake-on-two-cards.md); and 2 to 3 minutes per start (docs/research/gpu-start-times.md).
GPU_SECONDS_PER_PHONE_SECOND = Decimal("0.08")
START_SECONDS = Decimal(180)
# What a GPU is told to remake, sent beside the code.
REMAKE_ORDER = "remake-order.json"
# The GPU's command, run from a folder holding the code as it is laid out in the checkout.
COMMAND = "bash src/voicewell/bench/on_a_rented_gpu.sh"


@dataclass(frozen=True)
class Order:
    """What one side of a Bench run asks a remake for: the Recorded hearings of `test_clips`, heard by `code`, each
    file at its path in the checkout, main's or a branch's (spec #58, story 60)."""

    code: Mapping[str, bytes]
    test_clips: list[TestClip]


@dataclass(frozen=True)
class Remade:
    """A remake that ended without failing: its rental's `receipt`; and, for each order in turn, the names of the Test
    clips whose Recorded hearings it `brought_home`, every one a GPU's run heard and kept before ending well. A clip of
    a GPU's run stopped at its quote isn't counted, though the GPU may have kept it before the stop, as the run's
    answer is lost with it."""

    receipt: Receipt
    brought_home: tuple[frozenset[str], ...]


class _Plan:
    """A remake's plan for `orders`: its `work`, each order's Test clips after a start of that order's code, each
    clip's GPU time cautiously quoted from its Phone seconds; and, for a GPU the rental shares the work over, each part
    of its share with its order's place among `orders` and the moment it must be done by."""

    def __init__(self, orders: Sequence[Order]) -> None:
        # Each order's code is started on a GPU before that GPU hears the order's clips.
        starts = [Start(START_SECONDS) for _ in orders]
        self._place_of = {start: place for place, start in enumerate(starts)}
        self.work = [
            Task(clip, GPU_SECONDS_PER_PHONE_SECOND * Decimal(sum(clip.phone_seconds())), start)
            for order, start in zip(orders, starts, strict=True)
            for clip in order.test_clips
        ]

    def parts(self, gpu: RentedGpu[TestClip]) -> Iterator[tuple[int, Part[TestClip], datetime]]:
        """Each part of `gpu`'s share, in turn, with the place of its order among the orders and when it must be
        done by: when the GPU's time since it was asked for, as RunPod bills it, buys at its Card's price the parts of
        its share of the quote up to this one."""
        until = gpu.since
        for part in gpu.share:
            until += timedelta(seconds=float(part.seconds))
            yield self._place_of[part.start], part, until


class Remaking:
    """Remakes Recorded hearings on GPUs of Bench rentals from `rentals`, within the owner's limits as it rents them.
    Each GPU is given the code being played and `secrets`: the keys its command needs, to the Bench's folder on the
    Home shelf and the models' downloads (ADR 35)."""

    def __init__(self, rentals: BenchRentals, secrets: Mapping[str, str]) -> None:
        self._rentals = rentals
        self._secrets = secrets

    def remake(
        self, test_clip_set: TestClipSet, orders: Sequence[Order], card_kind: str | None, logs: Path
    ) -> Remade | Stopped:
        """Remakes, for each of `orders`, the Recorded hearing of each Test clip it names, of `test_clip_set`, whole,
        every Phone in it (ADR 36), heard by the code it gives, each file at its path in the checkout: main's or a
        branch's (spec #58, story 60). Every order is heard in one Bench rental of up to 4
        GPUs, and no more GPUs than clips, sharing the clips among them; a GPU given clips of several orders hears
        each order's by its own code in turn. Each GPU keeps each clip's hearing on the Home shelf as soon as it is
        heard (story 58).

        The rental is quoted cautiously, from the clips' Phone seconds and the slowest hearing speeds measured: a
        start of each order's code on each GPU, and each GPU's share of the clips, at its Card's price; and it rents,
        asks the owner, records, ends and keeps logs in the folder `logs` as `BenchRentals.rent` promises, the owner
        asked about "A remake of <n> Test clips". Each GPU's work is stopped once its time since it was asked for, at
        its Card's price, reaches its share of the quote, each order's part in turn. As it ends each GPU, it keeps in
        `logs` `gpu-1.log` and on, what each printed, its App log entries among it (ADR 36), in the order they were
        rented, nothing from a run stopped at its quote or failed. Answers which clips of each order it brought home,
        and the rental's receipt, which says whether it stopped at its quote.

        Stopped, saying why, when the rental rented nothing, as `BenchRentals.rent` says; or when any GPU's work
        failed, with what each such GPU printed last and what the rental cost, and where its logs are, as the receipt
        says them; the clips finished stay kept. Stopped by the terminate or hang-up signal, it stops
        as at Ctrl-C, as `BenchRentals.rent` does.
        """
        plan = _Plan(orders)
        brought_home: list[set[str]] = [set() for _ in orders]

        async def remake_share(gpu: RentedGpu[TestClip]) -> Ran | None:
            """The run of the last part of the GPU's share it reached, None when that one hadn't ended by the end of
            the GPU's time or the share was empty."""
            ran = None
            printed = ""
            try:
                for place, part, until in plan.parts(gpu):
                    order = _order(test_clip_set, part.tasks, gpu.card)
                    ran = await gpu.run({**orders[place].code, REMAKE_ORDER: order}, COMMAND, self._secrets, until)
                    if ran is None or ran.exit_code != 0:
                        break
                    # A run that ended well heard and kept every clip it was given.
                    brought_home[place] |= {clip.name for clip in part.tasks}
                    printed += ran.output
                return ran
            finally:
                # A GPU done with its share is ended at once, rather than billing while the others work.
                await gpu.end(printed)

        async def remake_shares(gpus: Sequence[RentedGpu[TestClip]]) -> list[tuple[Card, Ran | None]]:
            async with asyncio.TaskGroup() as group:
                runs = [group.create_task(remake_share(gpu)) for gpu in gpus]
            return [(gpu.card, run.result()) for gpu, run in zip(gpus, runs, strict=True)]

        rental = self._rentals.rent(
            job="remake",
            quoted=f"A remake of {counted(len(plan.work), 'Test clip')}",
            most_gpus=MOST_GPUS,
            work=plan.work,
            card_kind=card_kind,
            logs=logs,
            use=remake_shares,
        )
        if isinstance(rental, Stopped):
            return rental
        if failed := [(card, done) for card, done in rental.used if done is not None and done.exit_code != 0]:
            receipt = rental.receipt
            return Stopped(
                f"{receipt.stopped()} "
                + " ".join(
                    f"A GPU on a {card.name} failed; what it printed last:\n{done.output[-4000:]}"
                    for card, done in failed
                )
                + f" {receipt.where_logs_are()}"
            )
        return Remade(rental.receipt, tuple(frozenset(names) for names in brought_home))


def hear_on_this_gpu(
    order: bytes,
    scenarios: Sequence[Recipe],
    shelf: HomeShelf,
    local_copies: Path,
    listener_for: Callable[[TestClip, PhoneNames], Listener],
) -> None:
    """The GPU's end of a remake, given the `order` a Remaking sent it: opens the set it names against `scenarios`,
    from `shelf` into `local_copies`, fetching only the Test clips it names, and plays each through a session that
    hears it through its own Listener from `listener_for`, given the clip and how to name the Phone a window is of,
    keeping what was heard as the clip's Recorded hearing on the
    Hearings shelf of `shelf` as soon as the clip is heard, one clip at a time, with the Card it names, at the price it
    gives, and how much of its GPU the hearing used, unless one like it is already kept, as `HearingsShelf.keep` keeps
    it, so the Card noise can be measured (spec #58, story 64)."""
    asked = json.loads(order)
    opened = open_test_clip_set(scenarios, asked["test_clip_set"], shelf, local_copies)
    # The Mac opened this very set from the Home shelf, with this very code, before renting.
    assert not isinstance(opened, Stopped), opened
    card = Card.read(asked)
    hearings = HearingsShelf(shelf)
    clips = list(opened.test_clips_named(asked["test_clips"]))
    while clips:
        # Each clip is let go of once kept, as its Phones keep the audio they read to be heard, 11.5 MB a Phone of a
        # 2-minute clip, rather than hold every clip's at once.
        clip = clips.pop(0)
        recording = asyncio.run(clip.play(partial(_recording, listener_for, clip))).listener
        hearings.keep(
            RecordedHearing(heard_with(recording.builds), clip.audio, recording.kept()),
            HeardOn(card, recording.gpu_seconds_per_phone_second()),
        )


def _recording(
    listener_for: Callable[[TestClip, PhoneNames], Listener], clip: TestClip, named: PhoneNames
) -> RecordingListener:
    """A Listener that records what `clip` is heard as through its Listener from `listener_for`."""
    return RecordingListener(listener_for(clip, named))


def _order(test_clip_set: TestClipSet, test_clips: Sequence[TestClip], card: Card) -> bytes:
    """What a GPU on `card` is told to remake: `test_clips`, of `test_clip_set`."""
    return json.dumps(
        {"test_clip_set": test_clip_set.fingerprint, "test_clips": [clip.name for clip in test_clips], **card.written()}
    ).encode()
