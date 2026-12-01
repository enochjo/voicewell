"""Playing one Test clip through a whole session on the Mac (spec #58): the session put together as every session is,
on the stepped clock on the audio's own time, with each of the clip's Simulated Phones played by a Stand-in Phone,
which enters it through the Phone link exactly as Phones do."""

from starlette.applications import Starlette

from voicewell.bench.replaying.test_clip_set import TestClip
from voicewell.clock import SteppedClock
from voicewell.hearing import Listener
from voicewell.phone_link import phone_connections
from voicewell.phone_link.stand_in_phone import StandInPhones
from voicewell.session_app import ENGLISH, SessionApp
from voicewell.transcript import SavedLine


async def play(clip: TestClip, listener: Listener) -> tuple[tuple[SavedLine, ...], tuple[str, ...]]:
    """The Transcript of a session that hears `clip` through `listener`, from the clip's start to its end, and the
    names of the clip's Phones in the order they tapped to record.

    The session's clock runs on the clip's own time, as the first Phone hears it. The clip's Simulated Phones are
    seated as Stand-in Phones, the first as the Host's Phone, each playing it. Every Phone leaves at the clip's end.
    """
    clock = SteppedClock()
    session = SessionApp(listener, clock, ENGLISH)
    async with StandInPhones(Starlette(routes=phone_connections(session))) as stand_ins:
        table = await stand_ins.seat_simulated(await session.give_host_pass(), list(clip.phones.values()), clock)
        await table.play_until(clip.seconds())
    names = list(clip.phones)
    return await session.transcript_so_far(), tuple(names[place] for place in table.tapped)
