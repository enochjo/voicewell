"""A Card, the kind of GPU a GPU is rented on, and the one way a Card is written down wherever it is kept or sent; and
the one way a command is told a kind of Card, `--card <kind>` first among its arguments (`card_named`). Renting rents
on Cards and offers them to its callers."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

__all__ = ["Card", "card_named"]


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


def card_named(arguments: Sequence[str]) -> tuple[str | None, list[str]]:
    """The kind of Card, RunPod's own name for it, that `arguments` name first, as `--card <kind>`, and the arguments
    after it; None and all of `arguments` when they don't start so, a `--card` with no kind after it among them."""
    if arguments[:1] == ["--card"] and len(arguments) > 1:
        return arguments[1], list(arguments[2:])
    return None, list(arguments)
