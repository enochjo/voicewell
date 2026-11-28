"""The Bench's own record of its rentals, kept on the Home shelf (ADR 45): which Bench run each GPU it rents belongs to,
until when that run holds its GPUs, and what each GPU cost by its Card's price and the time the Bench measured.

RunPod posts its billing hours late, so straight after a remake RunPod's figures read low or nothing (#78, #81); this
record is what a run's cost and the Day limit are reckoned from when RunPod's figure is lower. Several Bench runs may
remake at once, as agents on two branches do, so a run ends only the GPUs of runs no longer holding them."""

import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from voicewell.bench.home_shelf import HomeShelf
from voicewell.clock import Clock
from voicewell.renting import Card

# Where each run's record sits in the Bench's folder on the Home shelf, one file named for the run.
RENTALS = "bench-rentals/"
# How long past a GPU's quoted time its run may still hold it, while ending it: an unmeasured starting value (ADR 61).
ENDING = timedelta(minutes=5)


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
        seconds = max(((self.ended_at or now) - start).total_seconds(), 0)
        return self.card.dollars_per_hour * Decimal(seconds) / 3600


class RunsRentals:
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
            f"{RENTALS}{self.run}.json",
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


def runs_holding_gpus(shelf: HomeShelf, now: datetime) -> set[str]:
    """The name of every Bench run whose record on `shelf` says it still holds its GPUs at `now`. Deletes from `shelf`
    the record of each run that stopped holding its GPUs before the day of `now`, which no longer counts for
    anything."""
    return {run for run, (holds_until, _) in _records(shelf, now).items() if now <= holds_until}


def spent_today(shelf: HomeShelf, now: datetime) -> Decimal:
    """What every Bench run's GPUs have cost since midnight UTC before `now`, by each one's Card's price and the time
    the Bench measured, a GPU no run ended counting until its run stopped holding it. Deletes from `shelf` the record
    of each run that stopped holding its GPUs before the day of `now`, as `runs_holding_gpus` does."""
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    return sum(
        (
            gpu.cost_since(midnight, min(now, holds_until))
            for holds_until, gpus in _records(shelf, now).values()
            for gpu in gpus
        ),
        Decimal(0),
    )


def _records(shelf: HomeShelf, now: datetime) -> dict[str, tuple[datetime, list[_Gpu]]]:
    """Each run's record on `shelf`, by the run's name: until when it holds its GPUs, and its GPUs; deleting the
    record of each run that stopped holding its GPUs before the day of `now`, which no longer counts for anything."""
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    records = {}
    for name in shelf.names(RENTALS):
        kept = json.loads(shelf.get(name))
        holds_until = datetime.fromisoformat(kept["holds_until"])
        if holds_until < midnight:
            shelf.delete(name)
            continue
        records[name.removeprefix(RENTALS).removesuffix(".json")] = (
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
