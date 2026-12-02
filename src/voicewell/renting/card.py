"""A Card, the kind of GPU a GPU is rented on, and the one way a Card is written down wherever it is kept or sent.
Renting rents on Cards and offers them to its callers."""

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

__all__ = ["Card"]


@dataclass(frozen=True)
class Card:
    """One kind of GPU on RunPod's own Secure machines."""

    # RunPod's own name for the kind, such as "NVIDIA RTX A4000".
    name: str
    # What a GPU on it costs an hour, in dollars, as RunPod charges, the disk it is rented with included.
    dollars_per_hour: Decimal

    def written(self) -> dict[str, str]:
        """The Card as it is written down wherever it is kept or sent, as fields that may sit beside others in one
        record, read back whole, to the cent, by `read`."""
        return {"card": self.name, "dollars_per_hour": str(self.dollars_per_hour)}

    @staticmethod
    def read(written: Mapping[str, Any]) -> "Card":
        """The Card `written` gives, as `Card.written` writes it, whatever else is written beside it."""
        return Card(written["card"], Decimal(written["dollars_per_hour"]))
