import math
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from voicewell.shared.desk_link import HAIKU, HaikuUse

BILLED_UNIT = timedelta(minutes=1)


@dataclass(frozen=True)
class ModelPrice:
    name: str
    input_dollars: Decimal
    output_dollars: Decimal


PRICES: Mapping[str, ModelPrice] = {
    HAIKU: ModelPrice("Haiku 5.5", Decimal("0.10"), Decimal("0.50")),
}


@dataclass(frozen=True)
class SessionCost:
    card: str
    dollars_per_hour: Decimal
    rented_at: datetime
    ready_at: datetime | None
    haiku: HaikuUse | None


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
            (haiku.input_tokens * price.input_dollars + haiku.output_tokens * price.output_dollars) * 100 / 1_000_000
        )
        return cls(start_up, start_up_cents, minutes - start_up, session_cents, haiku_cents)

    @property
    def total_cents(self) -> int:
        return self.start_up_cents + self.session_cents + self.haiku_cents


def gpu_cents(dollars_per_hour: Decimal, minutes: int) -> Decimal:
    return dollars_per_hour * 100 * minutes / 60


def whole_cents(exact: Decimal) -> int:
    return int(exact.quantize(Decimal(1), ROUND_HALF_UP))
