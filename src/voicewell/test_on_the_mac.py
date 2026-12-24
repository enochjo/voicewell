"""Voicewell, played as its people would on the simulated iPhone: one of them on it, tapping what they see, and the other played
by code. It is the only test that a person's taps, the page, the Front desk and a real session work together."""

import asyncio
from collections.abc import Awaitable, Callable, Iterator
from pathlib import Path

import pytest

from voicewell.on_the_mac.iphone import IPhone, the_iphone
from voicewell.on_the_mac.moments import ANN, GROUP, KOREAN, copies_key, opens, reloads, signs_in
from voicewell.on_the_mac.served import ServedVoicewell, served
from voicewell.on_the_mac.someone import Someone

# What a run of these tests reserves of the Mac's memory budget, in MB: its most resident memory under /usr/bin/time -l, 385.
MEMORY_MB = 400

PICTURES = Path("phone_page/pictures/session")
# Short, as each word takes its time to say.
MORNING, HERE = "good morning.", "we're here."
# As the fake translator gives them to a Korean reader.
MORNING_IN_KOREAN = "[kor_Hang] GOOD MORNING."
HERE_IN_KOREAN = "[kor_Hang] WE'RE HERE."


type Session = Callable[[ServedVoicewell, IPhone], Awaitable[None]]


@pytest.fixture(scope="module")
def play() -> Iterator[Callable[[Session], None]]:
    """Plays a session on the iPhone, which must leave no GPU rented."""

    async def played(session: Session, iphone: IPhone) -> None:
        async with served(0) as voicewell:
            await session(voicewell, iphone)
            assert voicewell.runpod.gpus
            async with asyncio.timeout(30):
                while voicewell.runpod.still_rented:  # noqa: ASYNC110  # the Front desk ends it in its own time
                    await asyncio.sleep(0.2)

    with asyncio.Runner() as runner:
        turn = the_iphone()
        iphone = runner.run(turn.__aenter__())
        try:
            yield lambda session: runner.run(played(session, iphone))
        finally:
            runner.run(turn.__aexit__(None, None, None))


def test_a_host_whose_iphone_refuses_storage_holds_a_whole_session_with_a_guest(
    play: Callable[[Session], None],
) -> None:
    async def session(voicewell: ServedVoicewell, iphone: IPhone) -> None:
        async def pictured(name: str) -> None:
            await iphone.pictured(PICTURES / f"host-{name}.png")

        voicewell.refuses_storage(ANN)
        await signs_in(voicewell, iphone)
        await pictured("1-signed-in")
        await iphone.taps("a new Group")
        await iphone.types(GROUP)
        await pictured("2-naming-a-group")
        await iphone.taps("Create")
        await iphone.taps("Start session")
        await iphone.taps("Join session")
        await pictured("3-inviting")
        guest, key = Someone(voicewell.address, "guest"), await copies_key(iphone)
        async with guest.joins(key, KOREAN) as guests_phone:
            await iphone.sees("Someone joined, speaking 한국어. It is now translated.")
            voicewell.says("Ann", MORNING)
            await iphone.sees(MORNING)
            await guests_phone.reads(MORNING_IN_KOREAN)
        voicewell.says("Bob", HERE)
        await iphone.sees(HERE)
        await pictured("4-talking")
        async with guest.joins(key, KOREAN) as guests_phone:
            await guests_phone.reads(MORNING_IN_KOREAN)
            await guests_phone.reads(HERE_IN_KOREAN)
            await iphone.taps("Menu")
            await pictured("5-menu")
            await iphone.taps("End session")
            await iphone.taps("End for everyone")
            await guests_phone.sees_it_end()
        await iphone.sees("Here's your receipt.")
        await iphone.sees("$5.00")
        await pictured("6-receipt")
        await iphone.swipes("down")
        await pictured("7-reading-back")

    play(session)


def test_a_guest_on_the_iphone_joins_a_session_loses_it_gets_back_and_goes_on_to_start(
    play: Callable[[Session], None],
) -> None:
    async def session(voicewell: ServedVoicewell, iphone: IPhone) -> None:
        async def pictured(name: str) -> None:
            await iphone.pictured(PICTURES / f"guest-{name}.png")

        host = Someone(voicewell.address, "host")
        await host.signs_in()
        host_key, started = await host.starts(await host.makes(GROUP))
        async with host.joins(host_key, KOREAN) as hosts_phone:
            await opens(voicewell, iphone, f"/#key={started.guest_key}")
            await iphone.sees(GROUP)
            await pictured("1-invited")
            await iphone.taps("Join session")
            voicewell.says("Ann", MORNING)
            await iphone.sees(MORNING)
            await hosts_phone.reads(MORNING_IN_KOREAN)
            await pictured("2-talking")

            await voicewell.cut(ANN)
            await iphone.sees("Connection lost. Reconnecting.")
            await pictured("3-connection-lost")
            voicewell.mend(ANN)
            await iphone.sees("Turn on mic")
            await iphone.taps("Turn on mic")
            voicewell.says("Bob", HERE)
            await iphone.sees(HERE)

            await hosts_phone.ends_it()
            await iphone.sees("The session has ended.")
            await pictured("4-ended")
        await iphone.taps("Continue with a fake Google")
        await iphone.taps("Become a Member")
        await iphone.taps("Go to Start")
        await iphone.sees("Start a session with")
        await reloads(voicewell, iphone)
        await iphone.sees("Start a session with")

    play(session)
