import asyncio
import dataclasses
import functools
from collections.abc import AsyncGenerator, Callable, Coroutine, Mapping, Sequence
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass

from voicewell.session.hearing.listener.fake import FakeListener, Said, sound_at
from voicewell.session.phones.captions.writer import Writer
from voicewell.session.phones.captions.writer.fake import FakeWriter
from voicewell.session.phones.messages import NameVoice, SessionEnded, ToPhone
from voicewell.shared.clock.fake import SettlingLoop, SteppedClock
from voicewell.shared.desk_link import FrontDesk
from voicewell.shared.desk_link.fake import FakeFrontDesk
from voicewell.test_session.desk import Desk
from voicewell.test_session.played_table import IN_STEP, Phone, SimulatedPhone, Table, table

ROOM: Mapping[str, float] = {name: 0.1 for phone in ("host", "guest", "third") for name in (phone, f"{phone} 2")}

_ANOTHER_CLOCK = dataclasses.replace(IN_STEP, clock_offset=55.0)

MINUTE = 60.0


def played[**P](situation: Callable[P, Coroutine[object, object, None]]) -> Callable[P, None]:

    @functools.wraps(situation)
    def test(*args: P.args, **kwargs: P.kwargs) -> None:
        asyncio.run(situation(*args, **kwargs), loop_factory=SettlingLoop)

    return test


def a_session(
    heard: Sequence[Said] | FakeListener = (),
    *,
    front_desk: FrontDesk | None = None,
    writer: Callable[[SteppedClock], Writer] = lambda clock: FakeWriter(clock, 0.3),
) -> AbstractAsyncContextManager[Table]:
    listener, clock = FakeListener(heard) if isinstance(heard, Sequence) else heard, SteppedClock.settling()
    return table(listener, writer(clock), front_desk or FakeFrontDesk(), clock=clock)


async def the_host(session: Table, reads: str = "eng_Latn", *, name: str = "host") -> Phone:
    phone = await session.arrive(name, key=session.order.host_key, simulated=IN_STEP)
    await phone.choose(reads)
    return phone


async def a_guest(
    session: Table, reads: str = "eng_Latn", *, name: str = "guest", simulated: SimulatedPhone = _ANOTHER_CLOCK
) -> Phone:
    phone = await session.arrive(name, key=session.order.guest_key, simulated=simulated)
    await phone.choose(reads)
    return phone


@dataclass(frozen=True)
class Two:
    host: Phone
    guest: Phone


async def heard_by_two(session: Table, script: Sequence[Said], *, hiss: float = 0.0) -> Two:
    host, guest = await the_host(session), await a_guest(session)
    await host.tap(sound_at(script, "host"))
    await guest.tap(sound_at(script, "guest", background=hiss))
    return Two(host, guest)


def shown(phone: Phone) -> list[str]:
    return [
        " ".join(
            [
                *([bubble.caption] if bubble.caption else []),
                *(["…"] if bubble.speaking else []),
                *(["(not captioned)"] if bubble.not_captioned else []),
            ]
        )
        for bubble in phone.screen.bubbles
    ]


def who_said(phone: Phone) -> list[tuple[str, str]]:
    screen = phone.screen
    return [
        ("nobody yet" if bubble.voice is None else screen.names.get(bubble.voice, f"Voice {bubble.voice}"), words)
        for bubble, words in zip(screen.bubbles, shown(phone), strict=True)
    ]


def naming(phone: Phone, voice: int, name: str, *, remember: bool) -> NameVoice:
    bubble = next(bubble.id for bubble in phone.screen.bubbles if bubble.voice == voice)
    return NameVoice(bubble, name, remember)


def all_words(phone: Phone) -> str:
    return " ".join(shown(phone))


def told[Told: ToPhone](phone: Phone, kind: type[Told]) -> list[Told]:
    return [message for message in phone.received if isinstance(message, kind)]


def has_ended_on(phone: Phone) -> bool:
    return bool(told(phone, SessionEnded))


def names_kept(front_desk: FakeFrontDesk) -> list[str]:
    return sorted(voice.name for voice in front_desk.voices_kept.values())


@asynccontextmanager
async def ann_heard_by_the_host(desk: Desk) -> AsyncGenerator[tuple[Table, Phone], None]:
    script = [Said("Ann", 1.0, "shall we start", ROOM)]
    async with a_session(script, front_desk=desk.reached_by_a_session()) as session:
        host = await the_host(session)
        await host.tap(sound_at(script, "host"))
        await session.play_for(7)
        yield session, host
