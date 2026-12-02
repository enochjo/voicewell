"""Remaking stale Recorded hearings on GPUs rented from RunPod (ADRs 45, 46): the Mac's end, which estimates the
remake's GPU time, shares the Test clips among up to 4 GPUs of one Bench rental and hands each the code being played
and its share to hear; and a GPU's end, which hears them."""

import asyncio
import json
import tempfile
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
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
    """What one side of a Bench run, the side named `side`, asks a remake for: the Recorded hearings of `test_clips`,
    heard by `code`, each file at its path in the checkout, main's or a branch's (spec #58, story 60)."""

    side: str
    code: Mapping[str, bytes]
    test_clips: list[TestClip]


@dataclass(frozen=True)
class Remade:
    """A remake that ended without failing: its rental's `receipt`; and, for each order in turn, the names of the Test
    clips whose Recorded hearings it `brought_home`, every one a GPU's run heard and kept before ending well. A clip of
    a GPU's run stopped at its quote isn't counted, though the GPU may have kept it before the stop, as the run's
    answer is lost with it. It says what it remade, and what came of it, itself, in plain English."""

    receipt: Receipt
    brought_home: tuple[frozenset[str], ...]

    def remade(self, test_clips: str) -> str:
        """That it remade `test_clips`, as "1 of 2 Test clips", on how many GPUs and at what cost, as its receipt says
        it, as "Remade 1 of 2 Test clips on 2 rented GPUs, about $0.12 by price × time, stopping at its $0.30
        quote."."""
        return f"Remade {test_clips} on {self._on_gpus()}, {self.receipt.what_it_cost()}"

    def remade_the_recorded_hearings_of(self, test_clips: str) -> str:
        """As `remade` says it, putting the GPUs first, for the Recorded hearings of `test_clips`, as "1 of 1 Test
        clips for try-it and 1 for main"."""
        return f"Remade on {self._on_gpus()} the Recorded hearings of {test_clips}, {self.receipt.what_it_cost()}"

    def yet_wont_replay(self, whys: str) -> str:
        """That Recorded hearings it brought home, and what it spent, still won't replay on this machine, `whys`
        saying why, and where its GPUs' logs are."""
        return (
            f"Recorded hearings just remade on rented GPUs, {self.receipt.spent()}, still won't replay on this "
            f"machine: {whys}. {self.receipt.where_logs_are()}"
        )

    def didnt_reach(self, test_clip: str) -> str:
        """That it stopped at its quote before reaching the Test clip named `test_clip`, which the next Bench run
        remakes, without a full stop."""
        return (
            f"{test_clip} wasn't reached by the remake, which stopped at its ${self.receipt.quote:.2f} quote; the "
            "next Bench run remakes it"
        )

    def _on_gpus(self) -> str:
        return counted(self.receipt.gpus, "rented GPU")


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
                    order = _order(test_clip_set, orders[place].side, part.tasks, gpu.card)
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
    sent: Path,
    scenarios: Sequence[Recipe],
    shelf: HomeShelf,
    listener_for: Callable[[str, TestClip], Listener],
) -> None:
    """The GPU's end of a remake, run from the folder `sent` holding what a Remaking sent: opens the set its order
    names against `scenarios`, from `shelf` into `sent`'s `test-clip-sets`, fetching only the Test clips it names, and
    plays each through a session that hears it through its own Listener from `listener_for`, given the name of the side
    the order is for and the clip, keeping what was heard as the clip's Recorded
    hearing on the Hearings shelf of `shelf` as soon as the clip is heard, one clip at a time, with the Card it names,
    at the price it gives, and how much of its GPU the hearing used, unless one like it is already kept, as
    `HearingsShelf.keep` keeps it, so the Card noise can be measured (spec #58, story 64)."""
    asked = json.loads((sent / REMAKE_ORDER).read_bytes())
    local_copies = sent / "test-clip-sets"
    local_copies.mkdir(exist_ok=True)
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
        # An order from older code on the Mac names no side, and this GPU's own code hears every side alike.
        side = asked.get("side", "")
        recording = RecordingListener(listener_for(side, clip))
        asyncio.run(clip.play(recording))
        hearings.keep(
            RecordedHearing(heard_with(recording.builds), clip.audio, recording.kept()),
            HeardOn(card, recording.gpu_seconds_per_phone_second()),
        )


def on_a_rented_gpu(
    scenarios: Sequence[Recipe],
    shelf: HomeShelf,
    sides: Mapping[str, Callable[[TestClip], Listener]],
    install_trial: Callable[[], str | None] = lambda: None,
) -> Callable[[Mapping[str, bytes], Mapping[str, str]], str | None]:
    """The GPU end of every job the Bench sends a GPU it rents, for a GPU stood in for in this process (ADR 70): given
    the files a job sent, each by its path, and its secrets, it runs the job as the GPU's command would and answers
    what it printed. A remake's is heard as `hear_on_this_gpu` hears it, from a folder of its own holding the remake's
    order, against `scenarios`, keeping each Recorded hearing on `shelf`, each side's Test clips heard by that side's
    own Listener from `sides`, by the side's name, as each side's own code would hear them; any other job, the Install
    trial's, runs as `install_trial` does, by default printing nothing."""

    def run(sent: Mapping[str, bytes], _secrets: Mapping[str, str]) -> str | None:
        if REMAKE_ORDER not in sent:
            return install_trial()
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / REMAKE_ORDER).write_bytes(sent[REMAKE_ORDER])
            hear_on_this_gpu(Path(folder), scenarios, shelf, lambda side, clip: sides[side](clip))
        return None

    return run


def _order(test_clip_set: TestClipSet, side: str, test_clips: Sequence[TestClip], card: Card) -> bytes:
    """What a GPU on `card` is told to remake for the side named `side`: `test_clips`, of `test_clip_set`. Older code
    on a GPU, main's, reads the same order and passes over the side's name."""
    return json.dumps(
        {
            "test_clip_set": test_clip_set.fingerprint,
            "side": side,
            "test_clips": [clip.name for clip in test_clips],
            **card.written(),
        }
    ).encode()
