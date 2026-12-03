"""The Played table: named Simulated Phones played by Stand-in Phones through a whole session, put together as every
session is, on the stepped clock, so the session tests and the Bench play Phones one way. What each Phone showed, and
when, comes back named by Phone, beside the Saved lines as the Session app saved them.

Like the startups, it sits outside the eleven modules and puts the app together (ADR 102). No program Voicewell deploys
loads it, and the Front desk's image leaves it out. It holds the Stand-in Phone and the Simulated Phone, in
stand_in_phone, and playing a table, here; this interface offers all of them."""

from collections.abc import Mapping
from dataclasses import dataclass

from starlette.applications import Starlette

from voicewell.clock.fake import SteppedClock
from voicewell.hearing import Listener
from voicewell.phone_link import LineSaved, LiveLine, phone_connections
from voicewell.played_table.stand_in_phone import ClosedAs, ClosedBySession, Shown, SimulatedPhone, StandInPhones
from voicewell.session_app import ENGLISH, SessionApp
from voicewell.transcript import TODAYS_DIALS, Dials, SavedLine, Transcript

# A played table's Saved lines, and the Saved lines and Live lines each Phone showed, are offered here so a session test
# needs nothing more of the Transcript or the Phone link.
__all__ = [
    "ClosedAs",
    "ClosedBySession",
    "LineSaved",
    "LiveLine",
    "PlayedTable",
    "SavedLine",
    "Shown",
    "SimulatedPhone",
    "StandInPhones",
    "play_table",
]


@dataclass(frozen=True)
class PlayedTable:
    """A played table: every Saved line, as the Session app saved them, in the order saved, each line's place its id
    in the lines Phones are sent; and, for each Phone by name, how the session closed each of its connections it
    closed, its text connection's first, and what it showed, and from when, on the session's clock, from when it was
    let in until the end, or until it left."""

    saved: tuple[SavedLine, ...]
    closed: Mapping[str, tuple[ClosedAs, ...]]
    shown: Mapping[str, tuple[Shown, ...]]


async def play_table(
    listener: Listener,
    phones: Mapping[str, SimulatedPhone],
    seconds: float,
    spoken_languages: frozenset[str] = ENGLISH,
    dials: Dials = TODAYS_DIALS,
) -> PlayedTable:
    """Plays `phones`, each by its name, through a session held to `spoken_languages` that hears through `listener`,
    its Transcript made by `dials`, today's unless given, from the session's start until `seconds` after it.

    Each Phone's Recording is heard by its name, so `listener` knows the Phone a window is of by it. The session's clock
    starts as the Phones are seated, so a Simulated Phone's moments are the session's. The first of `phones` is the
    Host's Phone, the rest Guests' Phones that arrive with its invite. At the end, every Phone that hasn't left stops
    recording, stays until the session has heard everything and sent it every Saved line, and then leaves."""
    clock = SteppedClock()
    session = SessionApp(listener, clock, Transcript(spoken_languages, dials))
    async with StandInPhones(Starlette(routes=phone_connections(session)), clock) as stand_ins:
        table = await stand_ins.seat_simulated(await session.give_host_pass(), phones)
        await table.play_until(seconds)
        # Every Phone stays until hearing has finished, so each Saved line is shown, and every word given its Final
        # (ADR 143).
        await table.stop_recording()
        await session.heard_everything()
        closed = dict(zip(phones, table.closed, strict=True))
        shown = dict(zip(phones, table.shown, strict=True))
    return PlayedTable(session.saved(), closed, shown)
