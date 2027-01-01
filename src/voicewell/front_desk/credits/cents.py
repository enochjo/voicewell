from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import override

__all__ = ["NOTHING", "Cents"]


@dataclass(frozen=True, order=True)
class Cents:
    count: int

    @classmethod
    def rounded(cls, exact: Decimal, rounding: str) -> "Cents":
        return cls(int(exact.quantize(Decimal(1), rounding)))

    @classmethod
    def typed(cls, dollars: str) -> "Cents | None":
        try:
            exact = Decimal(dollars.removeprefix("$")) * 100
        except InvalidOperation:
            return None
        return cls(int(exact)) if exact.is_finite() and exact == exact.to_integral_value() else None

    def __add__(self, other: "Cents") -> "Cents":
        return Cents(self.count + other.count)

    def __sub__(self, other: "Cents") -> "Cents":
        return Cents(self.count - other.count)

    def __neg__(self) -> "Cents":
        return Cents(-self.count)

    @override
    def __str__(self) -> str:
        return f"{'-' * (self.count < 0)}${abs(self.count) // 100}.{abs(self.count) % 100:02d}"


NOTHING = Cents(0)
