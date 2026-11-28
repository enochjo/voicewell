"""GPU startup's Front desk asks, each defined once for both ends (ADR 42), and the Front desk's port to a session's GPU.

The port's adapter makes the asks from the Front desk; its fake answers them from a short script (ADR 39).
The GPU end, in `gpu_end`, answers them in the session's own program.
"""

import dataclasses
import hmac
from collections.abc import Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal, Protocol

if TYPE_CHECKING:
    from _typeshed import DataclassInstance

# The header every Front desk ask carries its Shared secret in (ADR 42).
SHARED_SECRET_HEADER = "Authorization"


@dataclass(frozen=True)
class FrontDeskAsk[Answer: DataclassInstance]:
    """One Front desk ask: where on a session's GPU it is asked, how, and the answer it gets."""

    method: Literal["POST"]
    # Where the ask is made, under the session's GPU's address.
    path: str
    # The answer, a dataclass of text fields, sent as one JSON object with the same field names.
    answer: type[Answer]

    def headers(self, shared_secret: str) -> dict[str, str]:
        """The headers the ask is made with, carrying `shared_secret`, the asked GPU's Shared secret."""
        return {SHARED_SECRET_HEADER: f"Bearer {shared_secret}"}

    def carries(self, shared_secret: str, headers: Mapping[str, str]) -> bool:
        """Whether an ask that arrived with `headers` carries `shared_secret`, and no other secret or none."""
        carried = headers.get(SHARED_SECRET_HEADER, "")
        return hmac.compare_digest(carried.encode(), self.headers(shared_secret)[SHARED_SECRET_HEADER].encode())

    def read(self, body: object) -> Answer:
        """The answer in `body`, JSON as received. Raises ValueError when `body` isn't exactly that answer."""
        names = [field.name for field in dataclasses.fields(self.answer)]
        if (
            not isinstance(body, dict)
            or sorted(body) != sorted(names)
            or not all(isinstance(body[n], str) for n in names)
        ):
            raise ValueError(f"not an answer to {self.method} {self.path}: {body!r}")
        return self.answer(**body)


@dataclass(frozen=True)
class HostPassAnswer:
    """The answer to the Host pass ask: a fresh Host pass, which works once."""

    host_pass: str


# The ask for a Host pass, to send the Host's Phone into the session.
HOST_PASS_ASK = FrontDeskAsk("POST", "/front-desk/host-pass", HostPassAnswer)


@dataclass(frozen=True)
class WayIn:
    """What sends the Host's Phone into a session: where it connects, and the pass it arrives with."""

    session_address: str
    host_pass: str


class SessionGpus(Protocol):
    """The Front desk's port to its sessions' GPUs: the Front desk asks, each made with one GPU's Shared secret.

    Every session's GPU is reached at the one Session address (ADR 27), and only the GPU named in an ask
    holds the Shared secret it carries, so no other GPU answers it.
    """

    async def ask_host_pass(self, gpu: str) -> WayIn | None:
        """Asks the session on the GPU named `gpu` for a Host pass, once, and returns the Host's Phone's way in.

        Returns None when that GPU gives no answer that reads as the Host pass ask's, such as while it is still
        starting, or when another GPU answers at the Session address.
        """
        ...
