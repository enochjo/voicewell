"""Rentals: each session's GPU and the tunnel Phones reach it through, always rented, reached and ended as one."""

import logging
import secrets
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Literal

from voicewell.front_desk.renting.card_picker import CardPicker
from voicewell.front_desk.renting.cloudflare import Cloudflare
from voicewell.front_desk.renting.runpod import SESSION, GpuState, RunPod
from voicewell.front_desk.renting.session_gpus import SessionGpus
from voicewell.shared.clock import Clock
from voicewell.shared.front_desk_asks import FrontDeskAsk

if TYPE_CHECKING:
    from _typeshed import DataclassInstance

__all__ = ["Rental", "Rentals"]

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Rental:
    """One session's GPU, of the kind RunPod names `card`, rented at `rented_at`, and its tunnel, which leads the
    `session_address` to it. Every ask between it and the Front desk carries its `shared_secret`."""

    gpu: str
    card: str
    dollars_per_hour: Decimal
    rented_at: datetime
    tunnel: str
    session_address: str
    shared_secret: str


class Rentals:
    """Rents sessions' GPUs, each with `memory_gb` GB of memory or more, on the Card picker's choice of Card."""

    def __init__(self, runpod: RunPod, gpus: SessionGpus, cloudflare: Cloudflare, memory_gb: int, clock: Clock) -> None:
        self._runpod = runpod
        self._gpus = gpus
        self._cloudflare = cloudflare
        self._memory_gb = memory_gb
        self._clock = clock
        self._picker = CardPicker(runpod, clock)

    async def rent(self, group_name: str, too_dear: Callable[[Decimal], str | None]) -> Rental | str:
        """A GPU rented on the cheapest free Card, running a session of the Group `group_name`, or why there is none, in
        words for the Host. `too_dear` says why a Card's price an hour can't be paid, or None when it can."""
        shared_secret = secrets.token_hex(32)
        tunnel = await self._cloudflare.make_tunnel()
        rented_at = self._clock.now()
        why = "No GPU is free right now."
        async for card, stop_at in self._picker.to_try(self._memory_gb):
            # Cards are tried cheapest first, so once one is too dear, every other is.
            if (short := too_dear(card.dollars_per_hour)) is not None:
                why = short
                break
            gpu = await self._gpus.start(card, shared_secret, tunnel.token, stop_at, group_name)
            if gpu is not None:
                return Rental(
                    gpu, card.name, card.dollars_per_hour, rented_at, tunnel.name, tunnel.address, shared_secret
                )
        await self._cloudflare.remove_tunnel(tunnel.name)
        return why

    async def ask[Answer: DataclassInstance](self, rental: Rental, ask: FrontDeskAsk[Answer]) -> Answer | None:
        """What the session on `rental` answers `ask`, or None when it doesn't, such as while it is still starting."""
        return await self._gpus.ask(ask, rental.session_address, rental.shared_secret)

    async def state(self, rental: Rental) -> GpuState | Literal["gone", "unknown"]:
        """Where RunPod says `rental`'s GPU is: unknown while RunPod can't be reached."""
        try:
            rented = await self._runpod.rented()
        except Exception:
            log.exception("RunPod didn't say whether the GPU %s is still rented", rental.gpu)
            return "unknown"
        return next((gpu.state for gpu in rented if gpu.gpu == rental.gpu), "gone")

    async def log(self, rental: Rental) -> str | None:
        """What `rental`'s GPU has logged so far, or None when RunPod doesn't give it, as once the GPU is gone."""
        try:
            return await self._runpod.log(rental.gpu)
        except Exception:
            log.exception("RunPod didn't give the log of the GPU %s", rental.gpu)
            return None

    async def end(self, rental: Rental) -> None:
        """Ends `rental`'s GPU and removes its tunnel. Fails unless the GPU ended; ended again, it succeeds."""
        await self._runpod.end(rental.gpu)
        await self._cloudflare.remove_tunnel(rental.tunnel)

    async def end_all_but(self, kept: Iterable[Rental]) -> None:
        """Ends every session's GPU and removes every tunnel that is none of `kept`'s, as a crash leaves them."""
        kept = list(kept)
        gpus, tunnels = {rental.gpu for rental in kept}, {rental.tunnel for rental in kept}
        for left in await self._runpod.rented():
            if left.rented_for == SESSION and left.gpu not in gpus:
                await self._runpod.end(left.gpu)
        for name in await self._cloudflare.tunnel_names():
            if name not in tunnels:
                await self._cloudflare.remove_tunnel(name)
