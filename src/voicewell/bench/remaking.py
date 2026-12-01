"""Remaking stale Recorded hearings on GPUs rented from RunPod (ADRs 45, 46): the Mac's end, which estimates the
remake's GPU time, shares the Test clips among up to 4 GPUs of one Bench rental and hands each the code being played
and its share to hear; and a GPU's end, which hears them."""

import asyncio
import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

from voicewell.bench.bench_rental import BenchRentals, Receipt, RentedGpu
from voicewell.bench.home_shelf import HomeShelf
from voicewell.bench.recorded_hearings import record_hearings
from voicewell.bench.replaying import Recipe, TestClip, TestClipSet, open_test_clip_set
from voicewell.bench.stopped import Stopped
from voicewell.hearing import Listener
from voicewell.renting import Card
from voicewell.renting.runpod import Ran


# The most GPUs one remake rents, so a full set is remade in about an hour rather than several (spec #58, story 57).
MOST_GPUS = 4
# A cautious quote's hearing speed and start: the full remake's GPUs on the 5-core Card sessions rent took 0.070 to
# about 0.075 GPU seconds per Phone second, start included, and one was stopped at a quote of 0.07, so 0.08
# (docs/research/the-full-remake-on-two-cards.md); and 2 to 3 minutes per start (docs/research/gpu-start-times.md).
GPU_SECONDS_PER_PHONE_SECOND = Decimal("0.08")
START_SECONDS = Decimal(180)
# The checkout the Bench runs from, whose code a GPU it rents runs for its side: main's or a branch's (ADR 35).
CHECKOUT = Path(__file__).parents[3]
# What a GPU is told to remake, sent beside the code.
ORDER = "remake-order.json"
# The GPU's command, run from a folder holding the code as it is laid out in the checkout.
COMMAND = "bash src/voicewell/bench/on_a_rented_gpu.sh"


@dataclass(frozen=True)
class Order:
    """What one side of a Bench run asks a remake for: the Recorded hearings of `test_clips`, heard by `code`, each
    file at its path in the checkout, main's or a branch's (spec #58, story 60)."""

    code: Mapping[str, bytes]
    test_clips: list[TestClip]


class Remaking:
    """Remakes Recorded hearings on GPUs of Bench rentals from `rentals`, within the owner's limits as it rents them.
    Each GPU is given the code being played and `secrets`: the keys its command needs, to the Bench's folder on the
    Home shelf and the models' downloads (ADR 35)."""

    def __init__(self, rentals: BenchRentals, secrets: Mapping[str, str]) -> None:
        self._rentals = rentals
        self._secrets = secrets

    def remake(
        self, test_clip_set: TestClipSet, orders: Sequence[Order], card_kind: str | None, logs: Path
    ) -> Receipt | Stopped:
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
        rented, nothing from a run stopped at its quote or failed. Answers the rental's receipt, which says whether it
        stopped at its quote, the clips it finished kept.

        Stopped, saying why, when the rental rented nothing, as `BenchRentals.rent` says; or when any GPU's work
        failed, with what each such GPU printed last and what the rental cost, and where its logs are, as the receipt
        says them; the clips finished stay kept. Stopped by the terminate or hang-up signal, it stops
        as at Ctrl-C, as `BenchRentals.rent` does.
        """
        # Every clip to hear, with the code of the order that names it.
        work = [(order.code, clip) for order in orders for clip in order.test_clips]

        def shares(gpus: int) -> list[list[Order]]:
            """Each of `gpus` GPUs' share of the clips, by the code that hears them, in the orders' order."""
            shared = []
            for share in range(gpus):
                by_code: list[tuple[Mapping[str, bytes], list[TestClip]]] = []
                for code, clip in work[share::gpus]:
                    if by_code and by_code[-1][0] is code:
                        by_code[-1][1].append(clip)
                    else:
                        by_code.append((code, [clip]))
                shared.append([Order(code, clips) for code, clips in by_code])
            return shared

        def run_seconds(test_clips: Sequence[TestClip]) -> Decimal:
            """A GPU's quoted time for one order's clips: a start of its code, and hearing them."""
            return START_SECONDS + GPU_SECONDS_PER_PHONE_SECOND * Decimal(
                sum(seconds for clip in test_clips for seconds in clip.phone_seconds())
            )

        def gpu_seconds(share: Sequence[Order]) -> Decimal:
            """A GPU's quoted time: each order's clips in its share, each with a start."""
            return sum((run_seconds(order.test_clips) for order in share), Decimal(0))

        async def remake_share(gpu: RentedGpu, share: Sequence[Order]) -> Ran | None:
            """The run of the last order of `share` the GPU reached, None when that one hadn't ended by the end of
            the GPU's time or the share was empty."""
            ran = None
            printed = ""
            try:
                # Its time, from when it was asked for, as RunPod bills it, is what its share of the quote buys at
                # its Card's price, each order's share reached in turn.
                until = gpu.since
                for order in share:
                    until += timedelta(seconds=float(run_seconds(order.test_clips)))
                    ran = await gpu.run(
                        {**order.code, ORDER: _order(test_clip_set, order.test_clips, gpu.card)},
                        COMMAND,
                        self._secrets,
                        until,
                    )
                    if ran is None or ran.exit_code != 0:
                        break
                    printed += ran.output
                return ran
            finally:
                # A GPU done with its share is ended at once, rather than billing while the others work.
                await gpu.end(printed)

        async def remake_shares(gpus: Sequence[RentedGpu]) -> list[tuple[Card, Ran | None]]:
            async with asyncio.TaskGroup() as group:
                runs = [
                    group.create_task(remake_share(gpu, share))
                    for gpu, share in zip(gpus, shares(len(gpus)), strict=True)
                ]
            return [(gpu.card, run.result()) for gpu, run in zip(gpus, runs, strict=True)]

        rental = self._rentals.rent(
            job="remake",
            quoted=f"A remake of {counted(len(work), 'Test clip')}",
            most_gpus=min(MOST_GPUS, len(work)),
            seconds_of_each_gpu=lambda gpus: [gpu_seconds(share) for share in shares(gpus)],
            card_kind=card_kind,
            logs=logs,
            use=remake_shares,
        )
        if isinstance(rental, Stopped):
            return rental
        if failed := [(card, done) for card, done in rental.used if done is not None and done.exit_code != 0]:
            receipt = rental.receipt
            return Stopped(
                f"The remake stopped, and its {counted(receipt.gpus, 'GPU')} ended, {receipt.spent()}. "
                + " ".join(
                    f"A GPU on a {card.name} failed; what it printed last:\n{done.output[-4000:]}"
                    for card, done in failed
                )
                + f" {receipt.where_logs_are()}"
            )
        return rental.receipt


def hear_on_this_gpu(
    files: Mapping[str, bytes],
    scenarios: Sequence[Recipe],
    shelf: HomeShelf,
    local_copies: Path,
    listener_for: Callable[[TestClip], Listener],
) -> None:
    """The GPU's end of a remake, given the `files` a Remaking sent it: opens the set it names against `scenarios`,
    from `shelf` into `local_copies`, fetching only the Test clips it names, and hears each through its Listener from
    `listener_for`, keeping each clip's Recorded hearing on `shelf` as soon as it is heard, as made on the Card it
    names, at the price it gives."""
    order = json.loads(files[ORDER])
    opened = open_test_clip_set(scenarios, order["test_clip_set"], shelf, local_copies)
    # The Mac opened this very set from the Home shelf, with this very code, before renting.
    assert not isinstance(opened, Stopped), opened
    card = Card(order["card"], Decimal(order["dollars_per_hour"]))
    record_hearings(opened, order["test_clips"], shelf, listener_for, card)


def counted(number: int, thing: str) -> str:
    """`number` of `thing`, as the Bench's summaries say it, as "1 GPU" or "3 GPUs"."""
    return f"{number} {thing}{'s' if number > 1 else ''}"


def _order(test_clip_set: TestClipSet, test_clips: Sequence[TestClip], card: Card) -> bytes:
    """What a GPU on `card` is told to remake: `test_clips`, of `test_clip_set`."""
    return json.dumps(
        {
            "test_clip_set": test_clip_set.fingerprint,
            "test_clips": [clip.name for clip in test_clips],
            "card": card.name,
            "dollars_per_hour": str(card.dollars_per_hour),
        }
    ).encode()
