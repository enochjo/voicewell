"""The RunPod port's one fake, for tests (ADR 39)."""

import itertools

from voicewell.renting.runpod import Card


class FakeRunPod:
    """A RunPod that offers the Cards it is given, always has each free, and rents in no time.

    It names its GPUs gpu-1, gpu-2 and so on, in the order they were rented. `running` holds every GPU rented
    and not yet ended, by its name, with the Card it is on.
    """

    def __init__(self, cards: list[Card]) -> None:
        self._cards = cards
        self._names = (f"gpu-{number}" for number in itertools.count(1))
        self.running: dict[str, Card] = {}

    async def cards(self) -> list[Card]:
        return list(self._cards)

    async def rent(self, card: Card) -> str | None:
        gpu = next(self._names)
        self.running[gpu] = card
        return gpu

    async def end(self, gpu: str) -> None:
        self.running.pop(gpu, None)
