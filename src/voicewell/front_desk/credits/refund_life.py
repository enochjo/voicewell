from dataclasses import dataclass
from datetime import datetime
from typing import NewType

RefundKey = NewType("RefundKey", str)


@dataclass(frozen=True)
class Refund:
    key: RefundKey
    payment: str
    cents: int
    taken_at: datetime


@dataclass(frozen=True)
class Taken:
    refund: Refund


type RefundNow = Taken


@dataclass(frozen=True)
class MadeByStripe:
    pass


type RefundHappening = MadeByStripe


def begun(refund: Refund) -> Taken:
    return Taken(refund)


def after(refund: RefundNow, happened: RefundHappening) -> RefundNow | None:
    match refund, happened:
        case Taken(), MadeByStripe():
            return None
