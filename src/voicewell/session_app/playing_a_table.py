"""Playing a table: named Simulated Phones played by Stand-in Phones through a whole session, put together as every
session is, on the stepped clock, so the session tests and the Bench play Phones one way. Who heard what comes back
named by Phone. No program Voicewell deploys loads it."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from starlette.applications import Starlette

from voicewell.clock import SteppedClock
from voicewell.hearing import Listener
from voicewell.phone_link import phone_connections
from voicewell.phone_link.stand_in_phone import SimulatedPhone, StandInPhones
from voicewell.session_app import ENGLISH, SessionApp
from voicewell.transcript import SavedLine

__all__ = ["HeardWord", "PhoneNames", "Played", "PlayedLine", "play_table"]

# How a Listener at a played table names the Phone a window of Hearing's is of: given what Hearing calls it, its
# name at the table.
type PhoneNames = Callable[[int], str]


@dataclass(frozen=True)
class HeardWord:
    """One word of a played table's Transcript, as the Transcript's word, with the name of the Phone it was taken
    from."""

    text: str
    start: float
    end: float
    final: float
    phone: str


@dataclass(frozen=True)
class PlayedLine:
    """One Saved line of a played table's Transcript: the Temporary voice credited with it and its words."""

    voice: int
    words: tuple[HeardWord, ...]


@dataclass(frozen=True)
class Played[L]:
    """A played table: the session's Transcript at the end, the Transcript as it stood at each moment looked at, in
    order, and the Listener the session heard through."""

    transcript: tuple[PlayedLine, ...]
    looked: tuple[tuple[PlayedLine, ...], ...]
    listener: L


async def play_table[L: Listener](
    listener: Callable[[PhoneNames], L],
    phones: Mapping[str, SimulatedPhone],
    seconds: float,
    look_at: Sequence[float] = (),
    spoken_languages: frozenset[str] = ENGLISH,
) -> Played[L]:
    """Plays `phones`, each by its name, through a session held to `spoken_languages` that hears through the Listener
    `listener` makes, from the session's start until `seconds` after it, looking at the Transcript once played until
    each of `look_at`, in order.

    `listener` is handed how to name the Phone a window of Hearing's is of, for a Listener that hears Phones by name;
    it names only Phones that have tapped to record. The session's clock starts as the Phones are seated, so a
    Simulated Phone's moments are the session's. The first of `phones` is the Host's Phone, the rest Guests' Phones that
    arrive with its invite. Every Phone that hasn't left leaves at the end."""
    clock = SteppedClock()
    names = list(phones)
    # Each Phone's place in `phones`, in the order they tapped to record: the order Hearing numbers them in, from 1.
    tapped: list[int] = []

    def named(number: int) -> str:
        return names[tapped[number - 1]]

    hearing = listener(named)
    session = SessionApp(hearing, clock, spoken_languages)

    async def transcript() -> tuple[PlayedLine, ...]:
        return tuple(_named(line, named) for line in await session.transcript_so_far())

    looked = []
    async with StandInPhones(Starlette(routes=phone_connections(session))) as stand_ins:
        table = await stand_ins.seat_simulated(
            await session.give_host_pass(), list(phones.values()), clock, tapped.append
        )
        for moment in look_at:
            await table.play_until(moment)
            looked.append(await transcript())
        await table.play_until(seconds)
    return Played(await transcript(), tuple(looked), hearing)


def _named(line: SavedLine, named: PhoneNames) -> PlayedLine:
    return PlayedLine(
        line.voice,
        tuple(HeardWord(word.text, word.start, word.end, word.final, named(word.phone)) for word in line.words),
    )
