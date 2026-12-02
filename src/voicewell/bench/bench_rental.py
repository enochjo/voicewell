"""The Bench rental (ADR 45): every GPU the Bench rents for one job, rented, recorded on the Home shelf, priced and
always ended within the owner's limits, so a job that rents through it, as a remake does, follows the owner's money
rules without knowing them. It stays inside the Bench, as its limits and records are the Bench's own (ADRs 45, 51);
Renting keeps the RunPod port and the Card picker, which sessions share.

A job hands the rental its work, each task with the GPU time it takes, and the rental shares the work over the GPUs
it rents. Its record, kept by the Bench's rental records, says which Bench run each GPU belongs to, until when that
run holds its GPUs, and what each GPU cost by its Card's price and the time the Bench measured. RunPod posts its
billing hours late, so straight after a rental RunPod's figures read low or nothing (#78, #81); the record is what a
rental's cost and the Day limit are reckoned from when RunPod's figure is lower. Several Bench runs may rent at once,
as agents on two branches do, so a rental ends only the GPUs of runs no longer holding them."""

import asyncio
import logging
import signal
import threading
from collections.abc import Awaitable, Callable, Coroutine, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from functools import partial
from pathlib import Path
from typing import Any

from voicewell.bench.home_shelf import HomeShelf
from voicewell.bench.rental_records import RunsRentals, clear_old_rental_records, cost, read_rental_records
from voicewell.bench.said import counted
from voicewell.bench.stopped import Stopped
from voicewell.clock import Clock
from voicewell.renting import BenchJob, Card, Ran, RunPod, rent_on_the_cheapest_cards

log = logging.getLogger(__name__)

# How long past a GPU's quoted time its run may still hold it, while ending it: an unmeasured starting value (ADR 61).
_ENDING = timedelta(minutes=5)


@dataclass(frozen=True)
class Limits:
    """The owner's limits on what the Bench rents, in dollars (ADR 45). `price` is the Bench's Price limit, the most a
    GPU it rents may cost an hour. `rental` is the Rental limit, the most one Bench rental may be quoted to cost and
    still start without the owner's yes. `day` is the Day limit, the most the account may have been charged today, by
    RunPod's billing day, the new quote included, for a Bench rental to start without the owner's yes."""

    price: Decimal
    rental: Decimal
    day: Decimal


# The owner sets these, the Bench's Price limit its own, apart from the Front desk's, and changes them only in a pull
# request they merge.
OWNERS_LIMITS = Limits(price=Decimal("1.00"), rental=Decimal("5"), day=Decimal("10"))


@dataclass(frozen=True, eq=False)
class Start:
    """What a GPU starts before some of a rental's tasks, as one side's code is started before it hears clips, taking
    `seconds` of GPU time. A GPU starts it again each time its share turns to tasks after it. Each is its own start,
    however long, so tasks after the same start are given the same one."""

    seconds: Decimal


@dataclass(frozen=True)
class Task[T]:
    """One task of a Bench rental's work: `what` it is, the job's own; the most GPU time it takes, `seconds`; and what
    a GPU starts before it, `after`."""

    what: T
    seconds: Decimal
    after: Start


@dataclass(frozen=True)
class Part[T]:
    """Part of one GPU's share of a rental's work: `what` each of its tasks is, in order, all after one `start`; and
    the GPU time it is quoted to take, `seconds`, that start's included."""

    start: Start
    tasks: tuple[T, ...]
    seconds: Decimal


@dataclass(frozen=True)
class _ChargedToday:
    """What the account has been charged today, by RunPod's billing day, in dollars: what RunPod has billed, and what
    every Bench run's own rentals have cost by price and time, which RunPod's bill may not show yet (#78, #81)."""

    by_runpod: Decimal
    by_the_benchs_own_rentals: Decimal


@dataclass(frozen=True)
class _AskTheOwner:
    """A Bench rental whose quote fits the owner's limits on no Card: `why`, in plain English, ending without a full
    stop; and the Cards it may rent on once the owner says yes, `cards`."""

    why: str
    cards: list[Card]


def _within_the_limits(
    quoted: str, cards: Sequence[Card], limits: Limits, charged: _ChargedToday, seconds_of_each_gpu: Sequence[Decimal]
) -> list[Card] | _AskTheOwner:
    """The owner's money rules for a Bench rental (ADR 45), of the work named `quoted`, as "A remake of 3 Test
    clips", on as many GPUs as `seconds_of_each_gpu` gives the GPU time of, from `cards`. Its quote on a Card is each
    GPU's time at that Card's price.

    Answers the Cards within the Price limit on which the quote fits the Rental limit and, with what the account has
    been charged today, `charged`, the more of RunPod's bill and the Bench's own rentals, the Day limit; none when no
    Card is within the Price limit. When Cards are within the Price limit but none's quote fits, answers the question
    for the owner: the quote on the cheapest Card, the limits it passes, and the most it might cost, on the dearest,
    as a yes lets it rent on whichever Cards within the Price limit are free."""

    def quote_on(card: Card) -> Decimal:
        return sum((cost(card, seconds) for seconds in seconds_of_each_gpu), Decimal(0))

    charged_today = max(charged.by_runpod, charged.by_the_benchs_own_rentals)
    charged_by = (
        "RunPod has charged the account today"
        if charged.by_runpod >= charged.by_the_benchs_own_rentals
        else "the Bench's own rentals have cost today by price × time, more than RunPod has billed so far"
    )

    def limits_passed(card: Card) -> list[str]:
        passed = []
        if quote_on(card) > limits.rental:
            passed.append(f"over the ${limits.rental} Rental limit")
        if charged_today + quote_on(card) > limits.day:
            passed.append(f"which with the ${charged_today:.2f} {charged_by} passes the ${limits.day} Day limit")
        return passed

    priced = sorted((card for card in cards if card.dollars_per_hour <= limits.price), key=quote_on)
    within = [card for card in priced if not limits_passed(card)]
    if within or not priced:
        return within
    cheapest, dearest = priced[0], priced[-1]
    gpus = len(seconds_of_each_gpu)
    on = f"{gpus} GPUs" if gpus > 1 else "a GPU"
    return _AskTheOwner(
        f"{quoted} is quoted at ${quote_on(cheapest):.2f} on {on} on the cheapest Card, a {cheapest.name}, "
        + ", and ".join(limits_passed(cheapest))
        + f"; at most ${quote_on(dearest):.2f}, on {dearest.name}s, if only those are free",
        priced,
    )


class RentedGpu[T]:
    """One GPU of a Bench rental, named `name` by RunPod, on `card`, given its `share` of the rental's work, in parts
    to do in order; the caller may use it from `since`, when it was asked for, as RunPod bills it, until `until`, when
    its share of the quote, `quote` dollars, is spent: the time of each part of its share in turn, at its Card's
    price."""

    def __init__(
        self,
        name: str,
        number: int,
        card: Card,
        since: datetime,
        share: Sequence[Part[T]],
        runpod: RunPod,
        clock: Clock,
        ending: "_Ending",
    ) -> None:
        self.name = name
        self.card = card
        self.since = since
        self.share = share
        seconds = _seconds(share)
        self.until = since + timedelta(seconds=float(seconds))
        self.quote = cost(card, seconds)
        self._number = number
        self._runpod = runpod
        self._clock = clock
        self._ending = ending
        self._stopped_at_its_quote = False

    async def run(
        self, files: Mapping[str, bytes], command: str, secrets: Mapping[str, str], until: datetime
    ) -> Ran | None:
        """Runs `command` on the GPU, as Renting's RunPod port runs one, from a folder holding `files`, with `secrets`
        as its variables; None when it hasn't ended by `until`, the rental's receipt then saying it stopped at its
        quote."""
        ran = await self._runpod.run(self.name, files, command, secrets, (until - self._clock.now()).total_seconds())
        if ran is None:
            self._stopped_at_its_quote = True
        return ran

    @property
    def stopped_at_its_quote(self) -> bool:
        """Whether a run on it didn't end by the time it was given."""
        return self._stopped_at_its_quote

    async def end(self, printed: str) -> None:
        """Ends the GPU, keeping in the rental's logs folder `printed`, what it printed, as `gpu-1.log` for the first
        GPU rented and on, and its Runpod log, read just before, as `gpu-1.runpod.log` and on. A GPU ended already
        stays ended."""
        self._ending.keep_printed(self._number, printed)
        await self._ending.end(self.name, self._number)


@dataclass(frozen=True)
class Receipt:
    """What a Bench rental that rented cost and how it ended, from the rental to whoever reports it: the `job` it was
    for, as "remake"; what its `gpus` GPUs were quoted, in dollars, each for its time at its Card's price; what they
    cost, each GPU's Card's price for the time the Bench measured from asking for it to ending it, and what RunPod had
    billed for them when asked straight after, which is often less, as RunPod posts its billing late (#78, #81);
    whether any GPU's work was stopped at its share of the quote; and the folder `logs` its GPUs' logs are kept in,
    with the name of each GPU whose Runpod log couldn't be kept, as `gpu-2`. It says each of these itself, in whole
    sentences of plain English, so whoever reports it needn't know how its logs are kept."""

    job: str
    quote: Decimal
    gpus: int
    cost: Decimal
    billed_so_far: Decimal
    stopped_at_its_quote: bool
    logs: Path
    runpod_logs_not_kept: tuple[str, ...]

    def remade(self, test_clips: str) -> str:
        """That it remade `test_clips`, as "1 of 2 Test clips", on how many GPUs and at what cost, by price and time
        as RunPod bills late (ADR 45), and whether it stopped at its quote, as "Remade 1 of 2 Test clips on 2 rented
        GPUs, about $0.12 by price × time, stopping at its $0.30 quote."."""
        return f"Remade {test_clips} on {self._on_gpus()}, {self._what_it_cost()}"

    def remade_the_recorded_hearings_of(self, test_clips: str) -> str:
        """As `remade` says it, putting the GPUs first, for the Recorded hearings of `test_clips`, as "1 of 1 Test
        clips for try-it and 1 for main"."""
        return f"Remade on {self._on_gpus()} the Recorded hearings of {test_clips}, {self._what_it_cost()}"

    def stopped(self) -> str:
        """That its job stopped and its GPUs were ended, and what it spent, as "The remake stopped, and its 2 GPUs
        ended, about $0.02 spent by price × time."."""
        return f"The {self.job} stopped, and its {counted(self.gpus, 'GPU')} ended, {self._spent()}."

    def remade_yet_wont_replay(self, whys: str) -> str:
        """That Recorded hearings it just remade, and what it spent, still won't replay on this machine, `whys` saying
        why, and where its GPUs' logs are."""
        return (
            f"Recorded hearings just remade on rented GPUs, {self._spent()}, still won't replay on this machine: "
            f"{whys}. {self.where_logs_are()}"
        )

    def didnt_reach(self, test_clip: str) -> str:
        """That it stopped at its quote before reaching the Test clip named `test_clip`, which the next Bench run
        remakes, without a full stop."""
        return (
            f"{test_clip} wasn't reached by the {self.job}, which stopped at its ${self.quote:.2f} quote; the next "
            "Bench run remakes it"
        )

    def where_logs_are(self) -> str:
        """Where its GPUs' logs are kept, and whose Runpod log couldn't be kept, a sentence or two."""
        return _where_logs_are(self.logs, self.runpod_logs_not_kept)

    def warnings(self) -> list[str]:
        """What the owner is warned of, a sentence each: that a Runpod log couldn't be kept, when one couldn't."""
        return [_runpod_logs_not_kept_said(self.runpod_logs_not_kept)] if self.runpod_logs_not_kept else []

    def _on_gpus(self) -> str:
        return counted(self.gpus, "rented GPU")

    def _what_it_cost(self) -> str:
        return f"about ${self.cost:.2f} by price × time" + (
            f", stopping at its ${self.quote:.2f} quote." if self.stopped_at_its_quote else "."
        )

    def _spent(self) -> str:
        return f"about ${self.cost:.2f} spent by price × time"


class Interrupted(KeyboardInterrupt):
    """A Bench rental stopped as at Ctrl-C, every GPU it rented ended: where its GPUs' logs are kept, as its receipt
    would say it, `where_logs_are`, naming each GPU whose Runpod log couldn't be kept; None when it ended no GPU."""

    def __init__(self, where_logs_are: str | None) -> None:
        super().__init__()
        self.where_logs_are = where_logs_are


@dataclass(frozen=True)
class Rented[U]:
    """A Bench rental that rented: its `receipt`, and what the caller's use of its GPUs returned."""

    receipt: Receipt
    used: U


class BenchRentals:
    """Rents each Bench rental from `runpod` within the owner's `limits`, timed on `clock`, keeping its record on the
    Home shelf, `shelf`. When a rental's quote doesn't fit the owner's limits, the owner is asked through
    `owner_says_yes`, given the question in plain English, which answers whether they typed yes."""

    def __init__(
        self,
        runpod: RunPod,
        shelf: HomeShelf,
        clock: Clock,
        limits: Limits,
        owner_says_yes: Callable[[str], bool],
    ) -> None:
        self._runpod = runpod
        self._shelf = shelf
        self._clock = clock
        self._limits = limits
        self._owner_says_yes = owner_says_yes

    def rent[T, U](
        self,
        *,
        job: str,
        quoted: str,
        most_gpus: int,
        work: Sequence[Task[T]],
        card_kind: str | None,
        logs: Path,
        use: Callable[[Sequence[RentedGpu[T]]], Awaitable[U]],
    ) -> Rented[U] | Stopped:
        """Rents up to `most_gpus` GPUs, and no more than `work` has tasks, for the job named `job`, as "remake", to
        do `work`; shares the work over them, each GPU taking every so-manyth task from its place on, in order, in
        parts of consecutive tasks after one start, its time the GPU time of its share; hands them to `use` and, once
        it returns, ends every one, answering the rental's receipt with what `use` returned.

        First ends every Bench GPU still running whose run no longer holds it, as one left by a run killed outright,
        leaving those of runs renting at the same time, which hold theirs no longer than their quotes allow. Then
        quotes the rental: each GPU's time at its Card's price. Each GPU is on the cheapest Card free within the
        Price limit, of the kind named `card_kind` alone when it names one, picked by the Card picker sessions use, and
        rented as a Bench job, never as a session; and on a Card at whose price the quote on the most GPUs fits the
        Rental limit and, with what the account has been charged today, the Day limit (ADR 45): what RunPod has
        charged it, or what every Bench run's own rentals today have cost by price and time when that is more, as
        RunPod bills late. It goes ahead on fewer GPUs when fewer are free. When no Card's quote fits, it asks the
        owner, the question beginning with `quoted`, as "A remake of 3 Test clips", naming the limits passed and the
        most it might cost, and only on their yes rents on any Card within the Price limit. Each GPU may be used until
        its time since it was asked for, at its Card's price, reaches its share of the quote; and every GPU is ended
        on every way out, failure and cancelling included (ADR 45).

        As it ends each GPU it rented it keeps, in the folder `logs`, made if need be, read just before the GPU is
        ended, `gpu-1.runpod.log` and on, its Runpod log (spec #191), and what it printed as the caller hands it on
        ending it. A GPU left by another run gets `left-over-<RunPod's name for it>.runpod.log`. A Runpod log that
        can't be read or kept never stops its GPU being ended, and its GPU is named in its receipt.

        Stopped, saying why, when nothing was rented, as RunPod offers no Card of the kind named, no such Card is
        free or the owner didn't say yes; once any GPU has been ended, it says where its logs are, as a receipt's
        `where_logs_are` does.

        Stopped at Ctrl-C, or, run on the main thread, the usual way a background command is, by the terminate or
        hang-up signal, it ends every GPU it rented and raises Interrupted, a KeyboardInterrupt saying where its logs
        are once any GPU has been ended (spec #125, story 50).
        """
        gpu_logs = _GpuLogs(self._runpod, logs)
        try:
            rented = asyncio.run(
                _stopped_as_at_ctrl_c(
                    self._rent(job, quoted, min(most_gpus, len(work)), work, card_kind, gpu_logs, use)
                )
            )
        except KeyboardInterrupt as stop:
            where = _where_logs_are(logs, gpu_logs.runpod_logs_not_kept) if gpu_logs.any_ended else None
            raise Interrupted(where) from stop
        if isinstance(rented, Stopped) and gpu_logs.any_ended:
            return Stopped(f"{rented.reason} {_where_logs_are(logs, gpu_logs.runpod_logs_not_kept)}")
        return rented

    async def _rent[T, U](
        self,
        job: str,
        quoted: str,
        most_gpus: int,
        work: Sequence[Task[T]],
        card_kind: str | None,
        gpu_logs: "_GpuLogs",
        use: Callable[[Sequence[RentedGpu[T]]], Awaitable[U]],
    ) -> Rented[U] | Stopped:
        await self._end_left_overs(gpu_logs)
        cards = [card for card in await self._runpod.cards() if card_kind in (None, card.name)]
        if not cards:
            return Stopped(f"RunPod offers no Card named {card_kind}, so nothing was rented")
        charged = _ChargedToday(
            await self._runpod.charged_today(), read_rental_records(self._shelf).spent_today(self._clock.now())
        )
        seconds_of_each_gpu = [_seconds(share) for share in _shares(work, most_gpus)]
        within = _within_the_limits(quoted, cards, self._limits, charged, seconds_of_each_gpu)
        if isinstance(within, _AskTheOwner):
            if not self._owner_says_yes(f"{within.why}. Rent it anyway?"):
                return Stopped(f"{within.why}, and the owner didn't type yes, so nothing was rented")
            within = within.cards
        record = RunsRentals(self._shelf, self._clock)
        ending = _Ending(gpu_logs, record)
        # Held, while renting, for the longest any GPU might be quoted to take: the whole work on one.
        (whole_work,) = _shares(work, 1)
        record.holds_until(self._clock.now() + timedelta(seconds=float(_seconds(whole_work))) + _ENDING)
        gpus: list[tuple[str, Card]] = []
        rented_gpus: list[RentedGpu[T]] = []
        try:
            async for rented in rent_on_the_cheapest_cards(partial(self._rent_one, record), within, self._limits.price):
                gpus.append(rented)
                if len(gpus) == most_gpus:
                    break
            if not gpus:
                return Stopped(
                    f"No {card_kind or 'Card'} the {job} may rent, within the Bench's Price limit of "
                    f"${self._limits.price} an hour and quoted within the owner's limits or agreed to by the owner, "
                    "is free right now"
                )
            rented_gpus = [
                RentedGpu(gpu, number, card, record.rented_at(gpu), share, self._runpod, self._clock, ending)
                for number, ((gpu, card), share) in enumerate(zip(gpus, _shares(work, len(gpus)), strict=True), 1)
            ]
            record.holds_until(max(gpu.until for gpu in rented_gpus) + _ENDING)
            used = await use(rented_gpus)
        finally:
            # Every rented GPU is ended, even on failure (ADR 45), each asked at once so one failing to end stops none.
            await asyncio.gather(*(ending.end(gpu, number) for number, (gpu, _) in enumerate(gpus, start=1)))
            record.holds_until(self._clock.now())
        receipt = Receipt(
            job,
            sum((gpu.quote for gpu in rented_gpus), Decimal(0)),
            len(gpus),
            record.cost(),
            sum([await self._runpod.spent(gpu) for gpu, _ in gpus], Decimal(0)),
            any(gpu.stopped_at_its_quote for gpu in rented_gpus),
            gpu_logs.folder,
            tuple(gpu_logs.runpod_logs_not_kept),
        )
        return Rented(receipt, used)

    async def _end_left_overs(self, gpu_logs: "_GpuLogs") -> None:
        """Ends every Bench GPU still running whose run no longer holds it, keeping its Runpod log in `gpu_logs`, and
        clears the records that no longer count."""
        # RunPod's GPUs are listed before the runs' holds are read: a run records its hold before renting, so any GPU
        # listed here whose run is still at work is held in what is read after.
        runs_of_gpus = {
            gpu: rented_for.name
            for gpu, rented_for in (await self._runpod.rented()).items()
            if isinstance(rented_for, BenchJob)
        }
        now = self._clock.now()
        clear_old_rental_records(self._shelf, now)
        records = read_rental_records(self._shelf)
        for left_over, run in runs_of_gpus.items():
            # A Bench run killed outright leaves its GPUs billing, and only a later run can end them.
            if not records.holds(run, now):
                await gpu_logs.end_keeping_runpod_log(left_over, None)

    async def _rent_one(self, record: RunsRentals, card: Card) -> str | None:
        """A GPU on `card` rented for the run of `record`, noted in it once rented; None when none is free."""
        asked_at = self._clock.now()
        gpu = await self._runpod.rent(card, BenchJob(record.run))
        if gpu is not None:
            record.rented(gpu, card, asked_at)
        return gpu


def _shares[T](work: Sequence[Task[T]], gpus: int) -> list[list[Part[T]]]:
    """Each of `gpus` GPUs' share of `work`: every `gpus`th task from the GPU's place on, in order, in parts of
    consecutive tasks after one start, each part's time its start's and its tasks'."""
    shares = []
    for place in range(gpus):
        parts: list[tuple[Start, list[Task[T]]]] = []
        for task in work[place::gpus]:
            if parts and parts[-1][0] is task.after:
                parts[-1][1].append(task)
            else:
                parts.append((task.after, [task]))
        shares.append(
            [
                Part(
                    start,
                    tuple(task.what for task in tasks),
                    start.seconds + sum((task.seconds for task in tasks), Decimal(0)),
                )
                for start, tasks in parts
            ]
        )
    return shares


def _seconds[T](share: Sequence[Part[T]]) -> Decimal:
    """The GPU time of a GPU's `share` of the work."""
    return sum((part.seconds for part in share), Decimal(0))


class _Ending:
    """How a Bench rental ends each GPU it rented: keeping its logs in `logs` and noting it ended in `record`."""

    def __init__(self, logs: "_GpuLogs", record: RunsRentals) -> None:
        self._logs = logs
        self._record = record

    def keep_printed(self, number: int, printed: str) -> None:
        """Keeps what the `number`th GPU rented `printed`."""
        self._logs.keep_printed(number, printed)

    async def end(self, gpu: str, number: int) -> None:
        """Ends the GPU `gpu`, the `number`th rented, keeping its Runpod log, and records it ended."""
        await self._logs.end_keeping_runpod_log(gpu, number)
        self._record.ended(gpu)


def _where_logs_are(logs: Path, runpod_logs_not_kept: Sequence[str]) -> str:
    """Where a Bench rental kept its GPUs' logs, the folder `logs`, and each GPU named in `runpod_logs_not_kept`,
    whose Runpod log couldn't be kept, as a sentence or two."""
    return f"Each GPU's logs are kept in {logs}." + (
        f" {_runpod_logs_not_kept_said(runpod_logs_not_kept)}" if runpod_logs_not_kept else ""
    )


def _runpod_logs_not_kept_said(runpod_logs_not_kept: Sequence[str]) -> str:
    """A sentence telling the owner that the Runpod log of each GPU named in `runpod_logs_not_kept`, one or more as a
    Bench rental names them, couldn't be kept, and why that can be."""
    return (
        f"The Runpod log of {', '.join(runpod_logs_not_kept)} couldn't be kept: RunPod didn't give it before the GPU "
        "was ended, or it couldn't be saved on this machine."
    )


class _GpuLogs:
    """What a Bench rental keeps of each GPU it ends, in the folder `folder`, made if need be: what it printed and its
    Runpod log, read from `runpod` just before it is ended (spec #191). `runpod_logs_not_kept` names each GPU whose
    Runpod log couldn't be kept, in the order they were ended."""

    def __init__(self, runpod: RunPod, folder: Path) -> None:
        self._runpod = runpod
        self.folder = folder
        # Each GPU ended, by RunPod's name for it.
        self._ended: set[str] = set()
        self.runpod_logs_not_kept: list[str] = []

    @property
    def any_ended(self) -> bool:
        """Whether any GPU has been ended."""
        return bool(self._ended)

    def keep_printed(self, number: int, printed: str) -> None:
        """Keeps what the `number`th GPU the rental rented printed, as `gpu-<number>.log`."""
        self._kept(f"gpu-{number}.log", printed)

    async def end_keeping_runpod_log(self, gpu: str, number: int | None) -> None:
        """Ends the GPU `gpu`, the `number`th the rental rented or, when None, one another run left; the first time,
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
            self.folder.mkdir(parents=True, exist_ok=True)
            (self.folder / file).write_text(text)
        except OSError:
            log.exception("Couldn't keep %s", file)
            return False
        return True


def _named(gpu: str, number: int | None) -> str:
    """The name the GPU `gpu`'s logs are kept under: `gpu-<number>` for the `number`th GPU a rental rented, or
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
