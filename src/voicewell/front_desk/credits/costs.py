import math
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from voicewell.shared.desk_link import HAIKU, HaikuUse
from voicewell.shared.money import cents_of, whole_cents

BILLED_UNIT = timedelta(minutes=1)


@dataclass(frozen=True)
class ModelPrice:
    name: str
    input_dollars: Decimal
    output_dollars: Decimal


PRICES: Mapping[str, ModelPrice] = {
    HAIKU: ModelPrice("Haiku 5.5", Decimal("0.10"), output_dollars=Decimal("0.50")),
}


@dataclass(frozen=True)
class SessionCost:
    card: str
    dollars_per_hour: Decimal
    rented_at: datetime
    ready_at: datetime | None
    haiku: HaikuUse | None


@dataclass(frozen=True)
class BillSoFar:
    cost: SessionCost


@dataclass(frozen=True)
class Bill:
    cost: SessionCost
    ended_at: datetime


@dataclass(frozen=True)
class NothingToPay:
    pass


@dataclass(frozen=True)
class Figures:
    start_up_minutes: int
    start_up_cents: int
    session_minutes: int
    session_cents: int
    haiku_cents: int

    @classmethod
    def of(cls, cost: SessionCost, minutes: int, haiku: HaikuUse) -> "Figures":
        minutes = start_up = max(1, minutes)
        if cost.ready_at is not None:
            start_up = min(minutes, max(1, math.ceil((cost.ready_at - cost.rented_at) / BILLED_UNIT)))
        start_up_cents = whole_cents(gpu_cents(cost.dollars_per_hour, start_up))
        session_cents = whole_cents(gpu_cents(cost.dollars_per_hour, minutes)) - start_up_cents
        price = PRICES[haiku.model]
        haiku_cents = whole_cents(
            cents_of(haiku.input_tokens * price.input_dollars + haiku.output_tokens * price.output_dollars) / 1_000_000
        )
        return cls(
            start_up,
            start_up_cents=start_up_cents,
            session_minutes=minutes - start_up,
            session_cents=session_cents,
            haiku_cents=haiku_cents,
        )

    @property
    def total_cents(self) -> int:
        return self.start_up_cents + self.session_cents + self.haiku_cents


def gpu_cents(dollars_per_hour: Decimal, minutes: int) -> Decimal:
    return cents_of(dollars_per_hour) * minutes / 60
