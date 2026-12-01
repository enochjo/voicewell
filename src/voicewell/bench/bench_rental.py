"""The Bench rental (ADR 45): every GPU the Bench rents for one job, rented, recorded on the Home shelf, priced and
always ended within the owner's limits, so a job that rents through it, as a remake does, follows the owner's money
rules without knowing them. It stays inside the Bench, as its limits and records are the Bench's own (ADRs 45, 51);
Renting keeps the RunPod port and the Card picker, which sessions share.

The Bench's own record of its rentals says which Bench run each GPU belongs to, until when that run holds its GPUs,
and what each GPU cost by its Card's price and the time the Bench measured. RunPod posts its billing hours late, so
straight after a rental RunPod's figures read low or nothing (#78, #81); this record is what a rental's cost and the
Day limit are reckoned from when RunPod's figure is lower. Several Bench runs may rent at once, as agents on two
branches do, so a rental ends only the GPUs of runs no longer holding them."""

import asyncio
import json
import logging
import signal
import threading
import uuid
from collections.abc import Awaitable, Callable, Coroutine, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any, NamedTuple

from voicewell.bench.home_shelf import HomeShelf
from voicewell.bench.stopped import Stopped
from voicewell.clock import Clock
from voicewell.renting import BenchJob, Card, RunPod, rent_on_the_cheapest_cards
from voicewell.renting.runpod import Ran

log = logging.getLogger(__name__)

# Where each run's record sits in the Bench's folder on the Home shelf, one file named for the run.
_RENTALS = "bench-rentals/"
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


# The owner sets these, the Price limit at the Front desk's value (spec #58), and changes them only in a pull request
# they merge.
OWNERS_LIMITS = Limits(price=Decimal("1.00"), rental=Decimal("5"), day=Decimal("10"))


class RentedGpu:
    """One GPU of a Bench rental, named `name` by RunPod, on `card`; the caller may use it from `since`, when it was
    asked for, as RunPod bills it, until `until`, when its share of the quote, `quote` dollars, is spent."""

    def __init__(
        self, rental: "_Rental", name: str, number: int, card: Card, since: datetime, seconds: Decimal
    ) -> None:
        self._rental = rental
        self.name = name
        self._number = number
        self.card = card
        self.since = since
        self.until = since + timedelta(seconds=float(seconds))
        self.quote = _cost(card, seconds)

    async def run(
        self, files: Mapping[str, bytes], command: str, secrets: Mapping[str, str], until: datetime
    ) -> Ran | None:
        """Runs `command` on the GPU, as Renting's RunPod port runs one, from a folder holding `files`, with `secrets`
        as its variables; None when it hasn't ended by `until`, the rental's receipt then saying it stopped at its
        quote."""
        for_at_most = (until - self._rental.clock.now()).total_seconds()
        ran = await self._rental.runpod.run(self.name, files, command, secrets, for_at_most)
        if ran is None:
            self._rental.stopped_at_its_quote = True
        return ran

    async def end(self, printed: str) -> None:
        """Ends the GPU, keeping in the rental's logs folder `printed`, what it printed, as `gpu-1.log` for the first
        GPU rented and on, and its Runpod log, read just before, as `gpu-1.runpod.log` and on. A GPU ended already
        stays ended."""
        self._rental.gpu_logs.keep_printed(self._number, printed)
        await self._rental.end(self.name, self._number)


@dataclass(frozen=True)
class Receipt:
    """What a Bench rental that rented cost and how it ended, from the rental to whoever reports it: what its `gpus`
    GPUs were quoted, in dollars, each for its time at its Card's price; what they cost, each GPU's Card's price for
    the time the Bench measured from asking for it to ending it, and what RunPod had billed for them when asked
    straight after, which is often less, as RunPod posts its billing late (#78, #81); whether any GPU's work was
    stopped at its share of the quote; and the folder `logs` its GPUs' logs are kept in, with the name of each GPU
    whose Runpod log couldn't be kept, as `gpu-2`. It says each of these itself in plain English, so whoever reports
    it needn't know how its logs are kept."""

    quote: Decimal
    gpus: int
    cost: Decimal
    billed_so_far: Decimal
    stopped_at_its_quote: bool
    logs: Path
    runpod_logs_not_kept: tuple[str, ...]

    def on_gpus(self) -> str:
        """How many GPUs it rented, as "1 rented GPU" or "3 rented GPUs"."""
        return f"{self.gpus} rented GPU{'s' if self.gpus > 1 else ''}"

    def what_it_cost(self) -> str:
        """What it cost, to the end of a sentence: by price and time, as RunPod bills late (ADR 45), and whether it
        stopped at its quote, as "about $0.12 by price × time, stopping at its $0.30 quote."."""
        return f"about ${self.cost:.2f} by price × time" + (
            f", stopping at {self.its_quote()}." if self.stopped_at_its_quote else "."
        )

    def spent(self) -> str:
        """What it cost by price and time, as "about $0.12 spent by price × time"."""
        return f"about ${self.cost:.2f} spent by price × time"

    def its_quote(self) -> str:
        """Its quote, as "its $0.30 quote"."""
        return f"its ${self.quote:.2f} quote"

    def where_logs_are(self) -> str:
        """Where its GPUs' logs are kept, and whose Runpod log couldn't be kept, a sentence or two."""
        return _where_logs_are(self.logs, self.runpod_logs_not_kept)

    def warnings(self) -> list[str]:
        """What the owner is warned of, a sentence each: that a Runpod log couldn't be kept, when one couldn't."""
        return [_runpod_logs_not_kept_said(self.runpod_logs_not_kept)] if self.runpod_logs_not_kept else []


class Interrupted(KeyboardInterrupt):
    """A Bench rental stopped as at Ctrl-C, every GPU it rented ended: where its GPUs' logs are kept, as its receipt
    would say it, `where_logs_are`, naming each GPU whose Runpod log couldn't be kept; None when it ended no GPU."""

    def __init__(self, where_logs_are: str | None) -> None:
        super().__init__()
        self.where_logs_are = where_logs_are


@dataclass(frozen=True)
class Rented[T]:
    """A Bench rental that rented: its `receipt`, and what the caller's use of its GPUs returned."""

    receipt: Receipt
    used: T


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

    def rent[T](
        self,
        *,
        job: str,
        quoted: str,
        most_gpus: int,
        seconds_of_each_gpu: Callable[[int], Sequence[Decimal]],
        card_kind: str | None,
        logs: Path,
        use: Callable[[Sequence[RentedGpu]], Awaitable[T]],
    ) -> Rented[T] | Stopped:
        """Rents up to `most_gpus` GPUs for the job named `job`, as "remake", whose work needs, shared among any
        number of GPUs, the seconds `seconds_of_each_gpu` gives for each of them; hands them to `use` and, once it
        returns, ends every one, answering the rental's receipt with what `use` returned.

        First ends every Bench GPU still running whose run no longer holds it, as one left by a run killed outright,
        leaving those of runs renting at the same time, which hold theirs no longer than their quotes allow. Then
        quotes the rental: each GPU's seconds at its Card's price. Each GPU is on the cheapest Card free within the
        Price limit, of the kind named `card_kind` alone when it names one, picked by the Card picker sessions use, and
        rented as a Bench job, never as a session; and on a Card at whose price the quote on `most_gpus` GPUs fits the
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
        rental = _Rental(
            self._runpod, self._clock, _GpuLogs(self._runpod, logs), _RunsRentals(self._shelf, self._clock)
        )
        gpu_logs = rental.gpu_logs
        try:
            rented = asyncio.run(
                _stopped_as_at_ctrl_c(self._rent(rental, job, quoted, most_gpus, seconds_of_each_gpu, card_kind, use))
            )
        except KeyboardInterrupt as stop:
            where = _where_logs_are(logs, gpu_logs.runpod_logs_not_kept) if gpu_logs.any_ended else None
            raise Interrupted(where) from stop
        if isinstance(rented, Stopped) and gpu_logs.any_ended:
            return Stopped(f"{rented.reason} {_where_logs_are(logs, gpu_logs.runpod_logs_not_kept)}")
        return rented

    async def _rent[T](
        self,
        rental: "_Rental",
        job: str,
        quoted: str,
        most_gpus: int,
        seconds_of_each_gpu: Callable[[int], Sequence[Decimal]],
        card_kind: str | None,
        use: Callable[[Sequence[RentedGpu]], Awaitable[T]],
    ) -> Rented[T] | Stopped:
        # RunPod's GPUs are listed before the runs' holds are read: a run records its hold before renting, so any GPU
        # listed here whose run is still at work is held in what is read after.
        runs_of_gpus = {
            gpu: rented_for.name
            for gpu, rented_for in (await self._runpod.rented()).items()
            if isinstance(rented_for, BenchJob)
        }
        now = self._clock.now()
        records = _records(self._shelf, now)
        for leftover, run in runs_of_gpus.items():
            # A Bench run killed outright leaves its GPUs billing, and only a later run can end them.
            if run not in records or now > records[run].holds_until:
                await rental.gpu_logs.end_keeping_runpod_log(leftover, None)
        cards = [card for card in await self._runpod.cards() if card_kind in (None, card.name)]
        if not cards:
            return Stopped(f"RunPod offers no Card named {card_kind}, so nothing was rented")

        def quote(cards: Sequence[Card]) -> Decimal:
            """The quote on GPUs on `cards`, sharing the work: each GPU's time at its Card's price."""
            return sum(
                (_cost(card, seconds) for card, seconds in zip(cards, seconds_of_each_gpu(len(cards)), strict=True)),
                Decimal(0),
            )

        def quote_on(card: Card) -> Decimal:
            # The most the rental may cost on GPUs no dearer than `card`: fewer GPUs mean fewer starts.
            return quote([card] * most_gpus)

        cards = sorted((card for card in cards if card.dollars_per_hour <= self._limits.price), key=quote_on)
        runpods_charge = await self._runpod.charged_today()
        benchs_own = _spent_today(records.values(), self._clock.now())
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
                f"{quoted} is quoted at ${quote_on(cheapest):.2f} on {on} on the cheapest Card, a {cheapest.name}, "
                + ", and ".join(limits_passed(cheapest))
                # A yes lets it rent whichever Cards are free, so the owner is told the dearest it might cost.
                + f"; at most ${quote_on(cards[-1]):.2f}, on {cards[-1].name}s, if only those are free"
            )
            if not self._owner_says_yes(f"{why}. Rent it anyway?"):
                return Stopped(f"{why}, and the owner didn't type yes, so nothing was rented")
        else:
            cards = within_the_limits
        record = rental.record
        # Held, while renting, for the longest any GPU might be quoted to take.
        record.holds_until(self._clock.now() + timedelta(seconds=float(seconds_of_each_gpu(1)[0])) + _ENDING)

        async def rent(card: Card) -> str | None:
            asked_at = self._clock.now()
            gpu = await self._runpod.rent(card, BenchJob(record.run))
            if gpu is not None:
                record.rented(gpu, card, asked_at)
            return gpu

        gpus: list[tuple[str, Card]] = []
        try:
            async for rented in rent_on_the_cheapest_cards(rent, cards, self._limits.price):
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
                RentedGpu(rental, gpu, number, card, record.rented_at(gpu), seconds)
                for number, ((gpu, card), seconds) in enumerate(
                    zip(gpus, seconds_of_each_gpu(len(gpus)), strict=True), start=1
                )
            ]
            record.holds_until(max(gpu.until for gpu in rented_gpus) + _ENDING)
            used = await use(rented_gpus)
        finally:
            # Every rented GPU is ended, even on failure (ADR 45), each asked at once so one failing to end stops none.
            await asyncio.gather(*(rental.end(gpu, number) for number, (gpu, _) in enumerate(gpus, start=1)))
            record.holds_until(self._clock.now())
        billed_so_far = sum([await self._runpod.spent(gpu) for gpu, _ in gpus], Decimal(0))
        receipt = Receipt(
            quote([card for _, card in gpus]),
            len(gpus),
            record.cost(),
            billed_so_far,
            rental.stopped_at_its_quote,
            rental.gpu_logs.folder,
            tuple(rental.gpu_logs.runpod_logs_not_kept),
        )
        return Rented(receipt, used)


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


class _Rental:
    """One Bench rental while it runs: `runpod`, which it rents from, timed on `clock`; what it keeps of each GPU it
    ends, `gpu_logs`; and its `record` on the Home shelf."""

    def __init__(self, runpod: RunPod, clock: Clock, gpu_logs: "_GpuLogs", record: "_RunsRentals") -> None:
        self.runpod = runpod
        self.clock = clock
        self.gpu_logs = gpu_logs
        self.record = record
        # Set when a GPU runs out of its share of the quote, so the receipt can say the rental stopped at it.
        self.stopped_at_its_quote = False

    async def end(self, gpu: str, number: int) -> None:
        """Ends the GPU `gpu`, the `number`th rented, keeping its Runpod log, and records it ended."""
        await self.gpu_logs.end_keeping_runpod_log(gpu, number)
        self.record.ended(gpu)


def _cost(card: Card, seconds: Decimal) -> Decimal:
    """What a GPU on `card` costs for `seconds`, in dollars, at its Card's price, as RunPod bills it."""
    return card.dollars_per_hour * seconds / 3600


@dataclass
class _Gpu:
    """One GPU a run rented: its Card, and when it was rented and, once it has been, ended."""

    card: Card
    rented_at: datetime
    ended_at: datetime | None

    def cost_since(self, since: datetime, now: datetime) -> Decimal:
        """What the GPU cost from `since`, or its rental if later, to its end, or to `now` while it runs, in dollars,
        at its Card's price."""
        start = max(self.rented_at, since)
        return _cost(self.card, Decimal(max(((self.ended_at or now) - start).total_seconds(), 0)))


class _RunsRentals:
    """One Bench run's rentals, kept on `shelf` each time they change, timed on `clock`. Its `run` is a name no other
    run has, which each GPU it rents is rented under."""

    def __init__(self, shelf: HomeShelf, clock: Clock) -> None:
        self.run = uuid.uuid4().hex[:12]
        self._shelf = shelf
        self._clock = clock
        self._holds_until = clock.now()
        self._gpus: dict[str, _Gpu] = {}

    def holds_until(self, until: datetime) -> None:
        """Notes that this run holds its GPUs, those rented and those it is renting, until `until` at the latest; no
        other run ends them before then."""
        self._holds_until = until
        self._keep()

    def rented(self, gpu: str, card: Card, asked_at: datetime) -> None:
        """Notes that the GPU named `gpu` was rented on `card`, asked for at `asked_at`, when RunPod starts billing."""
        self._gpus[gpu] = _Gpu(card, asked_at, None)
        self._keep()

    def ended(self, gpu: str) -> None:
        """Notes that the GPU named `gpu` has just been ended, unless it already was."""
        if self._gpus[gpu].ended_at is None:
            self._gpus[gpu].ended_at = self._clock.now()
            self._keep()

    def rented_at(self, gpu: str) -> datetime:
        """When the GPU named `gpu` was asked for, from when RunPod bills it."""
        return self._gpus[gpu].rented_at

    def cost(self) -> Decimal:
        """What this run's GPUs have cost so far, in dollars: each one's Card's price for its time from being asked
        for to being ended, as the Bench measured it."""
        now = self._clock.now()
        return sum((gpu.cost_since(gpu.rented_at, now) for gpu in self._gpus.values()), Decimal(0))

    def _keep(self) -> None:
        self._shelf.put(
            f"{_RENTALS}{self.run}.json",
            json.dumps(
                {
                    "holds_until": self._holds_until.isoformat(),
                    "gpus": {
                        name: {
                            "card": gpu.card.name,
                            "dollars_per_hour": str(gpu.card.dollars_per_hour),
                            "rented_at": gpu.rented_at.isoformat(),
                            "ended_at": None if gpu.ended_at is None else gpu.ended_at.isoformat(),
                        }
                        for name, gpu in self._gpus.items()
                    },
                }
            ).encode(),
        )


class _Record(NamedTuple):
    """One Bench run's record: until when it holds its GPUs, and its GPUs."""

    holds_until: datetime
    gpus: list[_Gpu]


def _spent_today(records: Iterable[_Record], now: datetime) -> Decimal:
    """What the GPUs of every Bench run's record in `records` have cost since midnight UTC before `now`, by each one's
    Card's price and the time the Bench measured, a GPU no run ended counting until its run stopped holding it."""
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    return sum(
        (gpu.cost_since(midnight, min(now, holds_until)) for holds_until, gpus in records for gpu in gpus),
        Decimal(0),
    )


def _records(shelf: HomeShelf, now: datetime) -> dict[str, _Record]:
    """Each run's record on `shelf`, by the run's name; deleting the
    record of each run that stopped holding its GPUs before the day of `now`, which no longer counts for anything."""
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    records: dict[str, _Record] = {}
    for name in shelf.names(_RENTALS):
        kept = json.loads(shelf.get(name))
        holds_until = datetime.fromisoformat(kept["holds_until"])
        if holds_until < midnight:
            shelf.delete(name)
            continue
        records[name.removeprefix(_RENTALS).removesuffix(".json")] = _Record(
            holds_until,
            [
                _Gpu(
                    Card(gpu["card"], Decimal(gpu["dollars_per_hour"])),
                    datetime.fromisoformat(gpu["rented_at"]),
                    None if gpu["ended_at"] is None else datetime.fromisoformat(gpu["ended_at"]),
                )
                for gpu in kept["gpus"].values()
            ],
        )
    return records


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
