import asyncio
import functools
from collections.abc import AsyncGenerator, Callable, Coroutine, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass

from voicewell.session.ids import VoiceNumber
from voicewell.session.listener.fake import FakeListener, Said, sound_at
from voicewell.session.messages import NameVoice, ToPhone
from voicewell.session.writer import Writer
from voicewell.session.writer.fake import FakeWriter
from voicewell.shared.clock.fake import SettlingLoop, SteppedClock
from voicewell.shared.desk_link.fake import FakeFrontDesk
from voicewell.shared.languages import Language
from voicewell.shared.tasks import stopped
from voicewell.test_session.played_table import HeldPhone, Table

EVERY_PHONE = 0.1

MINUTE = 60.0

ENGLISH, KOREAN, KHMER = Language("eng_Latn"), Language("kor_Hang"), Language("khm_Khmr")
SPANISH, GERMAN = Language("spa_Latn"), Language("deu_Latn")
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
    front_desk: FakeFrontDesk | None = None,
    writer: Callable[[SteppedClock], Writer] = lambda clock: FakeWriter(clock, 0.3),
) -> AsyncGenerator[Table, None]:
    listener, clock = FakeListener(heard) if isinstance(heard, Sequence) else heard, SteppedClock()
    session = Table(listener, writer(clock), front_desk or FakeFrontDesk(), clock=clock)
    try:
        yield session
    finally:
        await stopped(session.tasks)


async def the_host(session: Table, reads: Language = ENGLISH, *, name: str = "host") -> HeldPhone:
    return await session.arrive(name, key=session.order.host_key, language=reads, clock_offset=_THE_HOSTS_CLOCK)


async def a_guest(session: Table, reads: Language = ENGLISH, *, name: str = "guest") -> HeldPhone:
    return await session.arrive(name, key=session.order.guest_key, language=reads, clock_offset=_A_GUESTS_CLOCK)


async def the_host_hearing(
    session: Table, script: Sequence[Said], *, seconds: float, reads: Language = ENGLISH
) -> HeldPhone:
    host = await the_host(session, reads)
    await host.tap(sound_at(script, "host"))
    await session.play_for(seconds)
    return host


@dataclass(frozen=True)
class Two:
    host: HeldPhone
    guest: HeldPhone


async def heard_by_two(session: Table, script: Sequence[Said], *, hiss: float = 0.0) -> Two:
    host, guest = await the_host(session), await a_guest(session)
    await host.tap(sound_at(script, "host"))
    await guest.tap(sound_at(script, "guest", background=hiss))
    return Two(host, guest)


def shown(phone: HeldPhone) -> list[str]:
    return [
        " ".join(
            [
                *([bubble.caption] if bubble.caption else []),
                *(["…"] if bubble.progress == "on_its_way" else []),
                *(["(not captioned)"] if bubble.progress == "not_captioned" else []),
            ]
        )
        for bubble in phone.screen.bubbles
    ]


def who_said(phone: HeldPhone) -> list[tuple[str, str]]:
    return [
        (name_of(phone.screen.said_by.get(bubble.id), phone), words)
        for bubble, words in zip(phone.screen.bubbles, shown(phone), strict=True)
    ]


def name_of(voice: VoiceNumber | None, phone: HeldPhone) -> str:
    return "nobody yet" if voice is None else phone.screen.names.get(voice, f"Voice {voice}")


def naming(phone: HeldPhone, voice: int, name: str, *, remember: bool) -> NameVoice:
    bubble = next(bubble.id for bubble in phone.screen.bubbles if phone.screen.said_by[bubble.id] == voice)
    return NameVoice(bubble, name, remember)


def all_words(phone: HeldPhone) -> str:
    return " ".join(shown(phone))


def told[Told: ToPhone](phone: HeldPhone, kind: type[Told]) -> list[Told]:
    return [message for message in phone.received if isinstance(message, kind)]


def has_ended_on(phone: HeldPhone) -> bool:
    return phone.screen.ended


def names_kept(front_desk: FakeFrontDesk) -> list[str]:
    return sorted(voice.name for voice in front_desk.voices_kept)


@asynccontextmanager
async def ann_heard_by_the_host(front_desk: FakeFrontDesk) -> AsyncGenerator[tuple[Table, HeldPhone], None]:
    script = [Said("Ann", 1.0, "shall we start", EVERY_PHONE)]
    async with a_session(script, front_desk=front_desk) as session:
        yield session, await the_host_hearing(session, script, seconds=7)
