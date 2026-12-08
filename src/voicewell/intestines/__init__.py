"""The Intestines' port: the key moments inside a session, each said where it happens by the module that decides it,
to the one Recorder the session is handed, as it is handed its clock. A Bench run hands in one that keeps them, for
Watching; a real session's startup hands in KEEPS_NOTHING (spec #625)."""

from dataclasses import dataclass, field
from typing import Literal, Protocol

__all__ = ["KEEPS_NOTHING", "Lane", "Moment", "Recorder", "Saying"]

# The lanes Watching draws a session's moments in, but Sent to Phone, which it draws from what each Phone received.
type Lane = Literal["Hearing", "Who said it", "Lines", "Cleanup", "Translation"]


@dataclass(frozen=True)
class Saying:
    """What a module says of a key moment as it happens: in `lane`; of the Phone named `phone`, or None for the whole
    session; `label` a few words, `explanation` what happened and why, in plain words, with any score that decided it
    beside the line it was held to; and, for a Hearing moment of words heard, the Live line they fed, `live_line`, else
    None."""

    lane: Lane
    phone: str | None
    label: str
    explanation: str
    live_line: int | None = None


@dataclass(frozen=True)
class Moment(Saying):
    """A key moment, as it was said, `at` seconds on the session's clock, as a Phone's Received times are."""

    at: float = field(kw_only=True)


class Recorder(Protocol):
    """Hears each key moment as it happens, and times it on the session's clock itself. A module asks `keeps` before
    any work done only to say a moment, so a Recorder that keeps nothing costs a session nothing (ADR 160)."""

    @property
    def keeps(self) -> bool: ...

    def said(self, saying: Saying) -> None: ...


class _KeepsNothing:
    keeps = False

    def said(self, saying: Saying) -> None:
        pass


# The Recorder a real session is handed: it keeps nothing, so the Intestines never slow or change the product.
KEEPS_NOTHING: Recorder = _KeepsNothing()
