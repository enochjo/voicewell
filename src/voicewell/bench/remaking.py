"""Remaking stale Recorded hearings on GPUs rented from RunPod (ADRs 45, 46): the Mac's end, which quotes the remake,
rents up to 4 GPUs within the owner's limits, hands each the code being played and its share of the Test clips to
hear, and always ends them; and a GPU's end, which hears them."""

import asyncio
import json
import logging
import signal
import threading
from collections.abc import Callable, Coroutine, Mapping, Sequence
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

from voicewell.bench.home_shelf import HomeShelf
from voicewell.bench.recorded_hearings import record_hearings
from voicewell.bench.rentals import ENDING, RunsRentals, runs_holding_gpus, spent_today
from voicewell.bench.replaying import Recipe, Stopped, TestClip
from voicewell.clock import Clock
from voicewell.hearing import Listener
from voicewell.renting import Card, RunPod, rent_on_the_cheapest_cards
from voicewell.renting.runpod import Ran

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Limits:
    """The owner's limits on what the Bench rents, in dollars (ADR 45). `price` is the Bench's Price limit, the most a
    GPU it rents may cost an hour. `rental` is the Rental limit, the most one Bench rental may be quoted to cost and
    still start without the owner's yes. `day` is the Day limit, the most the account may have been charged today, by
    RunPod's billing day, the new quote included, for a Bench rental to start without the owner's yes."""

    price: Decimal
    rental: Decimal
    day: Decimal


# The owner sets these, the Price limit at the Front desk's value (spec #58), and changes them only in a pull request
# they merge.
OWNERS_LIMITS = Limits(price=Decimal("1.00"), rental=Decimal("5"), day=Decimal("10"))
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


@dataclass(frozen=True)
class Remade:
    """A remake that ran: what it was quoted, in dollars, and on how many GPUs; what it cost, each GPU's Card's
    price for the time the Bench measured from asking for it to ending it, and what RunPod had billed for it when
    asked straight after, which is often less, as RunPod posts its billing late (#78, #81); whether it heard every
    Test clip it was asked for, or stopped at its quote with the clips it finished kept; and the name of each GPU
    whose Runpod log couldn't be kept, as `gpu-2`."""

    quote: Decimal
    gpus: int
    cost: Decimal
    billed_so_far: Decimal
    stopped_at_its_quote: bool
    runpod_logs_not_kept: tuple[str, ...]


class Remaking:
    """Remakes Recorded hearings on GPUs rented from `runpod` within the owner's `limits`, timed on `clock`, keeping
    its own record of each rental on the Home shelf, `shelf`. Each GPU is given the code being played and `secrets`:
    the keys its command needs, to the Bench's folder on the Home shelf and the models' downloads (ADR 35). When a
    remake's quote doesn't fit the owner's limits, the owner is asked through `owner_says_yes`, given the question in
    plain English, which answers whether they typed yes."""

    def __init__(
        self,
        runpod: RunPod,
        shelf: HomeShelf,
        clock: Clock,
        secrets: Mapping[str, str],
        limits: Limits,
        owner_says_yes: Callable[[str], bool],
    ) -> None:
        self._runpod = runpod
        self._shelf = shelf
        self._clock = clock
        self._secrets = secrets
        self._limits = limits
        self._owner_says_yes = owner_says_yes

    def remake(self, fingerprint: str, orders: Sequence[Order], card_kind: str | None, logs: Path) -> Remade | Stopped:
        """Remakes, for each of `orders`, the Recorded hearing of each Test clip it names, of the set kept under
        `fingerprint`, whole, every Phone in it (ADR 36), heard by the code it gives, each file at its path in the
        checkout: main's or a branch's (spec #58, story 60). Every order is heard in one rental of up to 4 GPUs, and
        no more GPUs than clips, sharing the clips among them; a GPU given clips of several orders hears each order's
        by its own code in turn. Each GPU keeps each clip's hearing on the Home shelf as soon as it is heard (story 58).

        First ends every Bench GPU still running whose run no longer holds it, as one left by a run killed outright,
        leaving those of runs remaking at the same time, which hold theirs no longer than their quotes allow. Then
        quotes the remake,
        cautiously, from the clips' Phone seconds, the Cards' prices and the slowest hearing speeds measured: a start
        of each order's code on each GPU, and each GPU's share of the clips, at its Card's price. Each GPU is on the
        cheapest Card free within the Price limit, of the kind named `card_kind` alone when it names one, picked by
        the Card picker sessions use, and on a Card at whose price the whole remake's quote fits the Rental limit and,
        with what the account has been charged today, the Day limit (ADR 45): what RunPod has charged it, or what
        every Bench run's own rentals today have cost by price and time when that is more, as RunPod bills late; the remake goes ahead on fewer GPUs
        when fewer are free. When no Card's quote fits, it asks the owner, naming the limits passed and the most it
        might cost, and only on their yes rents on any Card within the Price limit. Each GPU's work is stopped once
        its time since it was asked for, at its Card's price, reaches its share of the quote, each order's part in
        turn, and every GPU is ended on every way out, failure and cancelling included (ADR 45).

        As it ends each GPU it rented, it keeps in the folder `logs`, made if need be, `gpu-1.log` and on, what each
        printed, its App log entries among it (ADR 36), in the order they were rented, nothing from a run stopped at
        its quote or failed; and, read just before the GPU is ended, `gpu-1.runpod.log` and on, its Runpod log
        (spec #191). A GPU left by another run gets `left-over-<RunPod's name for it>.runpod.log`. A Runpod log that
        can't be read or kept never stops its GPU being ended, and its GPU is named in what the remake returns.

        Stopped, saying why, when nothing was rented, as RunPod offers no Card of the kind named, no such Card is
        free or the owner didn't say yes; or when any GPU's work failed, with what each such GPU printed last and
        what the rental cost; the clips finished stay kept. Either way, once any GPU has been ended, it says where
        its logs are, as `where_gpu_logs_are` does.

        Run on the main thread and stopped the usual way a background command is, by the terminate or hang-up
        signal, it stops as at Ctrl-C, ending every GPU it rented and raising KeyboardInterrupt (spec #125, story 50).
        """
        gpu_logs = _GpuLogs(self._runpod, logs)
        remade = asyncio.run(
            _stopped_as_at_ctrl_c(
                self._remake(fingerprint, [order for order in orders if order.test_clips], card_kind, gpu_logs)
            )
        )
        if isinstance(remade, Stopped) and gpu_logs.any_ended:
            return Stopped(f"{remade.reason} {where_gpu_logs_are(logs, gpu_logs.runpod_logs_not_kept)}")
        return remade

    async def _remake(
        self,
        fingerprint: str,
        orders: Sequence[Order],
        card_kind: str | None,
        gpu_logs: "_GpuLogs",
    ) -> Remade | Stopped:
        # RunPod's GPUs are listed before the runs' holds are read: a run records its hold before renting, so any GPU
        # listed here whose run is still at work is held in what is read after.
        runs_of_gpus = await self._runpod.rented_for_jobs()
        holding = runs_holding_gpus(self._shelf, self._clock.now())
        for leftover, run in runs_of_gpus.items():
            # A Bench run killed outright leaves its GPUs billing, and only a later run can end them.
            if run not in holding:
                await gpu_logs.end_keeping_runpod_log(leftover, None)
        cards = [card for card in await self._runpod.cards() if card_kind in (None, card.name)]
        if not cards:
            return Stopped(f"RunPod offers no Card named {card_kind}, so nothing was rented")
        # Every clip to hear, with the code of the order that names it.
        work = [(order.code, clip) for order in orders for clip in order.test_clips]
        most_gpus = min(MOST_GPUS, len(work))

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
                sum(phone.seconds() for clip in test_clips for phone in clip.phones)
            )

        def gpu_seconds(share: Sequence[Order]) -> Decimal:
            """A GPU's quoted time: each order's clips in its share, each with a start."""
            return sum((run_seconds(order.test_clips) for order in share), Decimal(0))

        def quote(cards: Sequence[Card]) -> Decimal:
            """The remake's quote on GPUs on `cards`, sharing the clips: each GPU's time at its Card's price."""
            return sum(
                (
                    card.dollars_per_hour * gpu_seconds(share) / 3600
                    for card, share in zip(cards, shares(len(cards)), strict=True)
                ),
                Decimal(0),
            )

        def quote_on(card: Card) -> Decimal:
            # The most the remake may cost on GPUs no dearer than `card`: fewer GPUs mean fewer starts.
            return quote([card] * most_gpus)

        cards = sorted((card for card in cards if card.dollars_per_hour <= self._limits.price), key=quote_on)
        runpods_charge = await self._runpod.charged_today()
        benchs_own = spent_today(self._shelf, self._clock.now())
        charged_today = max(runpods_charge, benchs_own)
        charged_by = (
            "RunPod has charged the account today"
            if runpods_charge >= benchs_own
            else "the Bench's own rentals have cost today by price × time, more than RunPod has billed so far"
        )

        def limits_passed(card: Card) -> list[str]:
            passed = []
            if quote_on(card) > self._limits.rental:
                passed.append(f"over the ${self._limits.rental} Rental limit")
            if charged_today + quote_on(card) > self._limits.day:
                passed.append(
                    f"which with the ${charged_today:.2f} {charged_by} passes the ${self._limits.day} Day limit"
                )
            return passed

        within_the_limits = [card for card in cards if not limits_passed(card)]
        if cards and not within_the_limits:
            cheapest = cards[0]
            on = f"{most_gpus} GPUs" if most_gpus > 1 else "a GPU"
            why = (
                f"A remake of {counted(len(work), 'Test clip')} is quoted at "
                f"${quote_on(cheapest):.2f} on {on} on the cheapest Card, a {cheapest.name}, "
                + ", and ".join(limits_passed(cheapest))
                # A yes lets it rent whichever Cards are free, so the owner is told the dearest it might cost.
                + f"; at most ${quote_on(cards[-1]):.2f}, on {cards[-1].name}s, if only those are free"
            )
            if not self._owner_says_yes(f"{why}. Rent it anyway?"):
                return Stopped(f"{why}, and the owner didn't type yes, so nothing was rented")
        else:
            cards = within_the_limits
        rentals = RunsRentals(self._shelf, self._clock)
        # Held, while renting, for the longest any GPU's share might be quoted to take.
        rentals.holds_until(self._clock.now() + timedelta(seconds=float(gpu_seconds(shares(1)[0]))) + ENDING)

        async def rent(card: Card) -> str | None:
            asked_at = self._clock.now()
            gpu = await self._runpod.rent_for_a_job(card, rentals.run)
            if gpu is not None:
                rentals.rented(gpu, card, asked_at)
            return gpu

        async def end(gpu: str, number: int) -> None:
            await gpu_logs.end_keeping_runpod_log(gpu, number)
            rentals.ended(gpu)

        gpus: list[tuple[str, Card]] = []
        try:
            async for rented in rent_on_the_cheapest_cards(rent, cards, self._limits.price):
                gpus.append(rented)
                if len(gpus) == most_gpus:
                    break
            if not gpus:
                return Stopped(
                    f"No {card_kind or 'Card'} the remake may rent, within the Bench's Price limit of "
                    f"${self._limits.price} an hour and quoted within the owner's limits or agreed to by the owner, "
                    "is free right now"
                )

            async def remake_share(gpu: str, number: int, card: Card, share: Sequence[Order]) -> Ran | None:
                """The run of the last order of `share` the GPU reached, None when that one hadn't ended by the end
                of the GPU's time or the share was empty."""
                ran = None
                printed = ""
                try:
                    # Its time, from when it was asked for, as RunPod bills it, is what its share of the quote buys
                    # at its Card's price, each order's share reached in turn.
                    until = rentals.rented_at(gpu)
                    for order in share:
                        until += timedelta(seconds=float(run_seconds(order.test_clips)))
                        ran = await self._runpod.run(
                            gpu,
                            {**order.code, ORDER: _order(fingerprint, order.test_clips, card)},
                            COMMAND,
                            self._secrets,
                            (until - self._clock.now()).total_seconds(),
                        )
                        if ran is None or ran.exit_code != 0:
                            break
                        printed += ran.output
                    return ran
                finally:
                    gpu_logs.keep_printed(gpu, number, printed)
                    # A GPU done with its share is ended at once, rather than billing while the others work.
                    await end(gpu, number)

            rentals.holds_until(
                max(
                    rentals.rented_at(gpu) + timedelta(seconds=float(gpu_seconds(share)))
                    for (gpu, _), share in zip(gpus, shares(len(gpus)), strict=True)
                )
                + ENDING
            )
            async with asyncio.TaskGroup() as group:
                runs = [
                    group.create_task(remake_share(gpu, number, card, share))
                    for number, ((gpu, card), share) in enumerate(zip(gpus, shares(len(gpus)), strict=True), start=1)
                ]
        finally:
            # Every rented GPU is ended, even on failure (ADR 45), each asked at once so one failing to end stops none.
            await asyncio.gather(*(end(gpu, number) for number, (gpu, _) in enumerate(gpus, start=1)))
            rentals.holds_until(self._clock.now())
        billed_so_far = sum([await self._runpod.spent(gpu) for gpu, _ in gpus], Decimal(0))
        rented_quote = quote([card for _, card in gpus])
        ran = [(card, run.result()) for (_, card), run in zip(gpus, runs, strict=True)]
        if failed := [(card, done) for card, done in ran if done is not None and done.exit_code != 0]:
            return Stopped(
                f"The remake stopped, and its {counted(len(gpus), 'GPU')} ended, about ${rentals.cost():.2f} spent by price × time. "
                + " ".join(
                    f"A GPU on a {card.name} failed; what it printed last:\n{done.output[-4000:]}"
                    for card, done in failed
                )
            )
        return Remade(
            rented_quote,
            len(gpus),
            rentals.cost(),
            billed_so_far,
            stopped_at_its_quote=any(done is None for _, done in ran),
            runpod_logs_not_kept=tuple(gpu_logs.runpod_logs_not_kept),
        )


def where_gpu_logs_are(logs: Path, runpod_logs_not_kept: Sequence[str]) -> str:
    """Where a remake kept its GPUs' logs, the folder `logs`, and each GPU named in `runpod_logs_not_kept`, whose
    Runpod log couldn't be kept, as a sentence or two."""
    return f"Each GPU's logs are kept in {logs}." + (
        f" {runpod_logs_not_kept_said(runpod_logs_not_kept)}" if runpod_logs_not_kept else ""
    )


def runpod_logs_not_kept_said(runpod_logs_not_kept: Sequence[str]) -> str:
    """A sentence telling the owner that the Runpod log of each GPU named in `runpod_logs_not_kept`, one or more as a
    remake names them, couldn't be kept, and why that can be."""
    return (
        f"The Runpod log of {', '.join(runpod_logs_not_kept)} couldn't be kept: RunPod didn't give it before the GPU "
        "was ended, or it couldn't be saved on this machine."
    )


class _GpuLogs:
    """What a remake keeps of each GPU it ends, in the folder `folder`, made if need be: what it printed and its
    Runpod log, read from `runpod` just before it is ended (spec #191). `runpod_logs_not_kept` names each GPU whose
    Runpod log couldn't be kept, in the order they were ended."""

    def __init__(self, runpod: RunPod, folder: Path) -> None:
        self._runpod = runpod
        self._folder = folder
        # Each GPU ended, by RunPod's name for it.
        self._ended: set[str] = set()
        self.runpod_logs_not_kept: list[str] = []

    @property
    def any_ended(self) -> bool:
        """Whether any GPU has been ended."""
        return bool(self._ended)

    def keep_printed(self, gpu: str, number: int, printed: str) -> None:
        """Keeps what the GPU `gpu`, the `number`th the remake rented, printed, as `gpu-<number>.log`."""
        self._kept(f"{_named(gpu, number)}.log", printed)

    async def end_keeping_runpod_log(self, gpu: str, number: int | None) -> None:
        """Ends the GPU `gpu`, the `number`th the remake rented or, when None, one another run left; the first time,
        keeping its Runpod log first, as `gpu-<number>.runpod.log` or `left-over-<gpu>.runpod.log`, or naming it in
        `runpod_logs_not_kept` when it can't be kept. A stop that comes while the log is read waits for the read,
        which takes a few seconds at most."""
        try:
            if gpu not in self._ended:
                self._ended.add(gpu)
                keeping = asyncio.create_task(self._keep_runpod_log(gpu, _named(gpu, number)))
                try:
                    await asyncio.shield(keeping)
                except asyncio.CancelledError:
                    # Its Runpod log is lost once it is ended, so a stopped run still keeps it (spec #191, story 5).
                    await keeping
                    raise
        finally:
            # Keeping its Runpod log never stops it being ended.
            await self._runpod.end(gpu)

    async def _keep_runpod_log(self, gpu: str, name: str) -> None:
        """Keeps the Runpod log of the GPU `gpu` as `name`.runpod.log, or names `name` as not kept."""
        runpod_log = await self._runpod.runpod_log(gpu)
        if runpod_log is None or not self._kept(f"{name}.runpod.log", runpod_log):
            self.runpod_logs_not_kept.append(name)

    def _kept(self, file: str, text: str) -> bool:
        """Whether `text` could be kept as `file`; a full or unwritable disk never stops a GPU being ended."""
        try:
            self._folder.mkdir(parents=True, exist_ok=True)
            (self._folder / file).write_text(text)
        except OSError:
            log.exception("Couldn't keep %s", file)
            return False
        return True


def _named(gpu: str, number: int | None) -> str:
    """The name the GPU `gpu`'s logs are kept under: `gpu-<number>` for the `number`th GPU a remake rented, or
    `left-over-<gpu>` for one another run left, `number` None."""
    return f"gpu-{number}" if number is not None else f"left-over-{gpu}"


async def _stopped_as_at_ctrl_c[T](work: Coroutine[Any, Any, T]) -> T:
    """`work`'s answer; or, when the terminate or hang-up signal comes first, `work` cancelled, as Ctrl-C cancels it,
    and KeyboardInterrupt raised once it has ended. Only the main thread can be sent a signal; elsewhere it is `work`
    alone."""
    if threading.current_thread() is not threading.main_thread():
        return await work
    loop = asyncio.get_running_loop()
    task = asyncio.create_task(work)
    stop_signals = (signal.SIGTERM, signal.SIGHUP)
    earlier_handlers = {stop_signal: signal.getsignal(stop_signal) for stop_signal in stop_signals}
    stopped = False

    def stop() -> None:
        # Cancelled once, so a second cancel never cuts short the ending of its GPUs: `uv run` passes on a stop its
        # process group was sent too, so one stop can come twice.
        nonlocal stopped
        if not stopped:
            stopped = True
            task.cancel()

    for stop_signal in stop_signals:
        loop.add_signal_handler(stop_signal, stop)
    try:
        return await task
    except asyncio.CancelledError:
        if stopped:
            raise KeyboardInterrupt from None
        raise
    finally:
        for stop_signal, handler in earlier_handlers.items():
            loop.remove_signal_handler(stop_signal)
            signal.signal(stop_signal, handler)


def hear_on_this_gpu(
    files: Mapping[str, bytes],
    scenarios: Sequence[Recipe],
    shelf: HomeShelf,
    local_copies: Path,
    listener_for: Callable[[TestClip], Listener],
) -> None:
    """The GPU's end of a remake, given the `files` a Remaking sent it: fetches the set it names, of `scenarios`,
    from `shelf` into `local_copies`, and hears each Test clip it names through its Listener from `listener_for`,
    keeping each clip's Recorded hearing on `shelf` as soon as it is heard, as made on the Card it names."""
    order = json.loads(files[ORDER])
    outcome = record_hearings(
        scenarios, order["test_clip_set"], order["test_clips"], shelf, local_copies, listener_for, order["card"]
    )
    # The Mac opened this very set from the Home shelf, with this very code, before renting.
    assert outcome is None, outcome


def counted(number: int, thing: str) -> str:
    """`number` of `thing`, as the Bench's summaries say it, as "1 GPU" or "3 GPUs"."""
    return f"{number} {thing}{'s' if number > 1 else ''}"


def _order(fingerprint: str, test_clips: Sequence[TestClip], card: Card) -> bytes:
    """What a GPU on `card` is told to remake: `test_clips`, of the set kept under `fingerprint`."""
    return json.dumps(
        {"test_clip_set": fingerprint, "test_clips": [clip.name for clip in test_clips], "card": card.name}
    ).encode()


def code_of(checkout: Path) -> dict[str, bytes]:
    """The code a GPU is sent from `checkout`, each file at its path there: the Python project and its lock file."""
    files = {name: (checkout / name).read_bytes() for name in ("pyproject.toml", "uv.lock")}
    for path in (checkout / "src").rglob("*"):
        if path.is_file() and "__pycache__" not in path.parts:
            files[str(path.relative_to(checkout))] = path.read_bytes()
    return files
