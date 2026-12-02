"""Playing a table: named Simulated Phones played by Stand-in Phones through a whole session, put together as every
session is, on the stepped clock, so the session tests and the Bench play Phones one way. Who heard what comes back
named by Phone. No program Voicewell deploys loads it."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from starlette.applications import Starlette

from voicewell.clock.fake import SteppedClock
from voicewell.hearing import Listener
from voicewell.phone_link import phone_connections
from voicewell.phone_link.stand_in_phone import ClosedAs, SimulatedPhone, StandInPhones
from voicewell.session_app import ENGLISH, SessionApp
from voicewell.transcript import SavedLine

# A played table's Transcript is made of Saved lines, offered here so a session test needs nothing more of the Transcript.
__all__ = ["Played", "SavedLine", "play_table"]


@dataclass(frozen=True)
class Played:
    """A played table: the session's Transcript at the end, the Transcript as it stood at each moment looked at, in
    order, and, for each Phone by name, how the session closed each of its connections it closed, its text
    connection's first."""

    transcript: tuple[SavedLine, ...]
    looked: tuple[tuple[SavedLine, ...], ...]
    closed: Mapping[str, tuple[ClosedAs, ...]]


async def play_table(
    listener: Listener,
    phones: Mapping[str, SimulatedPhone],
    seconds: float,
    look_at: Sequence[float] = (),
    spoken_languages: frozenset[str] = ENGLISH,
) -> Played:
    """Plays `phones`, each by its name, through a session held to `spoken_languages` that hears through `listener`,
    from the session's start until `seconds` after it, looking at the Transcript once played until each of `look_at`,
    in order.

    Each Phone's Recording is heard by its name, so `listener` knows the Phone a window is of by it. The session's clock
    starts as the Phones are seated, so a Simulated Phone's moments are the session's. The first of `phones` is the
    Host's Phone, the rest Guests' Phones that arrive with its invite. Every Phone that hasn't left leaves at the end."""
    clock = SteppedClock()
    session = SessionApp(listener, clock, spoken_languages)
    looked = []
    async with StandInPhones(Starlette(routes=phone_connections(session))) as stand_ins:
        table = await stand_ins.seat_simulated(await session.give_host_pass(), phones, clock)
        for moment in look_at:
            await table.play_until(moment)
            looked.append(await session.transcript_so_far())
        await table.play_until(seconds)
        closed = dict(zip(phones, table.closed, strict=True))
    return Played(await session.transcript_so_far(), tuple(looked), closed)
