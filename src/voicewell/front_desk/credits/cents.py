from dataclasses import dataclass
from decimal import Decimal
from typing import override

__all__ = ["NOTHING", "Cents"]


@dataclass(frozen=True, order=True)
class Cents:
    count: int

    @classmethod
    def rounded(cls, exact: Decimal, rounding: str) -> "Cents":
        return cls(int(exact.quantize(Decimal(1), rounding)))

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
