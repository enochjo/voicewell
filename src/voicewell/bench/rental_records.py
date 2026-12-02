"""The Bench's own record of its rentals on the Home shelf (ADR 132), one record per Bench run: until when the run holds
its GPUs, and each GPU it rented, on which Card, when it was asked for and when it was ended. A run writes its own
record as it rents; any run reads every run's, to know which GPUs are still held and what the Bench's rentals have cost
today by price and time, as RunPod posts its billing late (#78, #81); and records that no longer count are cleared as a
step of their own."""

import json
import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from voicewell.bench.home_shelf import HomeShelf
from voicewell.clock import Clock
from voicewell.renting import Card

# Where each run's record sits in the Bench's folder on the Home shelf, one file named for the run.
_RENTALS = "bench-rentals/"


def cost(card: Card, seconds: Decimal) -> Decimal:
    """What a GPU on `card` costs for `seconds`, in dollars, at its Card's price, as RunPod bills it."""
    return card.dollars_per_hour * seconds / 3600


class RunsRentals:
    """One Bench run's record, kept on `shelf` each time it changes, timed on `clock`. Its `run` is a name no other run
    has, which each GPU it rents is rented under. Until it first notes a hold, it holds nothing."""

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
                            **gpu.card.written(),
                            "rented_at": gpu.rented_at.isoformat(),
                            "ended_at": None if gpu.ended_at is None else gpu.ended_at.isoformat(),
                        }
                        for name, gpu in self._gpus.items()
                    },
                }
            ).encode(),
        )


class RentalRecords:
    """Every Bench run's record, as read from the Home shelf at one moment."""

    def __init__(self, records: dict[str, "_Record"]) -> None:
        self._records = records

    def holds(self, run: str, now: datetime) -> bool:
        """Whether the Bench run named `run` still holds its GPUs at `now`; never, for a run with no record."""
        return run in self._records and now <= self._records[run].holds_until

    def spent_today(self, now: datetime) -> Decimal:
        """What every run's GPUs have cost since midnight UTC before `now`, in dollars, by each one's Card's price and
        the time the Bench measured, a GPU no run ended counting until its run stopped holding it."""
        midnight = _midnight(now)
        return sum(
            (
                gpu.cost_since(midnight, min(now, record.holds_until))
                for record in self._records.values()
                for gpu in record.gpus
            ),
            Decimal(0),
        )


def read_rental_records(shelf: HomeShelf) -> RentalRecords:
    """Every Bench run's record on `shelf`, changing nothing."""
    return RentalRecords(
        {name.removeprefix(_RENTALS).removesuffix(".json"): _read(shelf.get(name)) for name in shelf.names(_RENTALS)}
    )


def clear_old_rental_records(shelf: HomeShelf, now: datetime) -> None:
    """Deletes from `shelf` the record of each Bench run that stopped holding its GPUs before the day of `now`, which
    no longer counts for anything."""
    midnight = _midnight(now)
    for name in shelf.names(_RENTALS):
        if _read(shelf.get(name)).holds_until < midnight:
            shelf.delete(name)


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
        return cost(self.card, Decimal(max(((self.ended_at or now) - start).total_seconds(), 0)))


@dataclass(frozen=True)
class _Record:
    """One Bench run's record: until when it holds its GPUs, and its GPUs."""

    holds_until: datetime
    gpus: Iterable[_Gpu]


def _read(kept: bytes) -> _Record:
    """The record kept as `kept`, as `RunsRentals` keeps it."""
    record = json.loads(kept)
    return _Record(
        datetime.fromisoformat(record["holds_until"]),
        [
            _Gpu(
                Card.read(gpu),
                datetime.fromisoformat(gpu["rented_at"]),
                None if gpu["ended_at"] is None else datetime.fromisoformat(gpu["ended_at"]),
            )
            for gpu in record["gpus"].values()
        ],
    )


def _midnight(now: datetime) -> datetime:
    """Midnight UTC before `now`, where RunPod's billing day and the Day limit's begin."""
    return now.replace(hour=0, minute=0, second=0, microsecond=0)
