import asyncio
import functools
from collections.abc import AsyncGenerator, Callable, Coroutine, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass

from voicewell.session.captions.writer import Writer
from voicewell.session.captions.writer.fake import FakeWriter
from voicewell.session.hearing.listener.fake import FakeListener, Said, sound_at
from voicewell.session.messages import NameVoice, ToPhone
from voicewell.shared.clock.fake import SettlingLoop, SteppedClock
from voicewell.shared.desk_link import FrontDesk
from voicewell.shared.desk_link.fake import FakeFrontDesk
from voicewell.shared.tasks import stopped
from voicewell.test_session.desk import Desk
from voicewell.test_session.played_table import Phone, Table

EVERY_PHONE = 0.1

MINUTE = 60.0

_THE_HOSTS_CLOCK, _A_GUESTS_CLOCK = 0.0, 55.0


def played[**P](situation: Callable[P, Coroutine[object, object, None]]) -> Callable[P, None]:

    @functools.wraps(situation)
    def test(*args: P.args, **kwargs: P.kwargs) -> None:
        asyncio.run(situation(*args, **kwargs), loop_factory=SettlingLoop)

    return test


@asynccontextmanager
async def a_session(
    heard: Sequence[Said] | FakeListener = (),
    *,
    front_desk: FrontDesk | None = None,
    writer: Callable[[SteppedClock], Writer] = lambda clock: FakeWriter(clock, 0.3),
) -> AsyncGenerator[Table, None]:
    listener, clock = FakeListener(heard) if isinstance(heard, Sequence) else heard, SteppedClock.settling()
    session = Table(listener, writer(clock), front_desk or FakeFrontDesk(), clock=clock)
    try:
        yield session
    finally:
        await stopped(session.tasks)


async def the_host(session: Table, reads: str = "eng_Latn", *, name: str = "host") -> Phone:
    phone = await session.arrive(name, key=session.order.host_key, clock_offset=_THE_HOSTS_CLOCK)
    await phone.choose(reads)
    return phone


async def a_guest(session: Table, reads: str = "eng_Latn", *, name: str = "guest") -> Phone:
    phone = await session.arrive(name, key=session.order.guest_key, clock_offset=_A_GUESTS_CLOCK)
    await phone.choose(reads)
    return phone


async def the_host_hearing(session: Table, script: Sequence[Said], *, seconds: float, reads: str = "eng_Latn") -> Phone:
    host = await the_host(session, reads)
    await host.tap(sound_at(script, "host"))
    await session.play_for(seconds)
    return host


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
    return phone.screen.ended


def names_kept(front_desk: FakeFrontDesk) -> list[str]:
    return sorted(voice.name for voice in front_desk.voices_kept.values())


@asynccontextmanager
async def ann_heard_by_the_host(desk: Desk) -> AsyncGenerator[tuple[Table, Phone], None]:
    script = [Said("Ann", 1.0, "shall we start", EVERY_PHONE)]
    async with a_session(script, front_desk=desk.reached_by_a_session()) as session:
        yield session, await the_host_hearing(session, script, seconds=7)
