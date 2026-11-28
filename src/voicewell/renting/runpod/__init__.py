"""Renting's RunPod port: the one way the app rents and ends GPUs (ADR 39). Its adapter and its fake sit beside it."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol


@dataclass(frozen=True)
class Card:
    """One kind of GPU on RunPod's own Secure machines."""

    # RunPod's own name for the kind, such as "NVIDIA RTX A4000".
    name: str
    # What a GPU on it costs an hour, in dollars, as RunPod charges.
    dollars_per_hour: Decimal


class RunPod(Protocol):
    """RunPod, as Renting uses it. Every GPU it rents is on a Secure machine (ADR 49) and runs RunPod's template (ADR 35)."""

    async def cards(self) -> list[Card]:
        """Every Card RunPod offers now, with its price, in no particular order."""
        ...

    async def rent(self, card: Card) -> str | None:
        """Starts one GPU on `card` and returns the GPU's name, which no other GPU has had.

        Returns None when RunPod has no GPU of that Card free; nothing is then rented.
        """
        ...

    async def end(self, gpu: str) -> None:
        """Ends the GPU named `gpu`, so it is billed no more. Ending a GPU that has already ended succeeds."""
        ...
