import asyncio
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from voicewell.faked_voicewell.iphone import SHOWS_WITHIN_SECONDS, IPhone
from voicewell.faked_voicewell.moments import ANN, GROUP, KOREAN, copies_key, opens, signs_in
from voicewell.faked_voicewell.served import ServedVoicewell, served
from voicewell.faked_voicewell.someone import InSession

PICTURES = Path("phone_page/pictures/session")
_GPU_GONE_WITHIN_SECONDS = 30
_MORNING, _HERE = "Good morning.", "We're here."
_MORNING_IN_KOREAN = "[kor_Hang] GOOD MORNING"
_HERE_IN_KOREAN = "[kor_Hang] WE'RE HERE"


@dataclass(frozen=True)
class Played:
    screens: Mapping[str, str]
    other_phone: InSession
    gpus_rented: int
    gpus_kept: int


@dataclass(frozen=True)
class _Playing:
    voicewell: ServedVoicewell
    iphone: IPhone
    screens: dict[str, str] = field(default_factory=dict)

    async def pictures(self, name: str) -> None:
        await self.iphone.pictured(PICTURES / f"{name}.png")
        shown = await self.voicewell.shown_on(ANN)
        self.screens[name] = "\n".join(thing["says"] for thing in shown.things)


async def played(whole: str, iphone: IPhone) -> Played:
    async with served(0, []) as voicewell:
        playing = _Playing(voicewell, iphone)
        other_phone = await SESSIONS[whole](playing)
        gpus = voicewell.runpod.gpus
        await asyncio.wait([gpu.task for gpu in gpus if gpu.task is not None], timeout=_GPU_GONE_WITHIN_SECONDS)
        return Played(playing.screens, other_phone, len(gpus), len(voicewell.runpod.still_rented))


async def _as_its_host(playing: _Playing) -> InSession:
    voicewell, iphone = playing.voicewell, playing.iphone
    voicewell.refuses_storage(ANN)
    await signs_in(voicewell, iphone)
    await playing.pictures("host-1-signed-in")
    await iphone.taps("a new Group")
    await iphone.types(GROUP)
    await playing.pictures("host-2-naming-a-group")
    await iphone.taps("Create")
    await iphone.taps("Start session")
    await iphone.taps("Join session")
    await playing.pictures("host-3-inviting")
    guest, key = voicewell.someone("guest"), await copies_key(voicewell, iphone)
    async with guest.joins(key, language=KOREAN) as guests_phone:
        await iphone.sees("Someone joined, speaking 한국어. It is now translated.")
        voicewell.says("Ann", words=_MORNING)
        await iphone.sees(_MORNING)
        await guests_phone.reads(_MORNING_IN_KOREAN)
    voicewell.says("Bob", words=_HERE)
    await iphone.sees(_HERE)
    await playing.pictures("host-4-talking")
    async with guest.joins(key, language=KOREAN) as guests_phone:
        await guests_phone.reads(_MORNING_IN_KOREAN)
        await guests_phone.reads(_HERE_IN_KOREAN)
        await iphone.taps("Menu")
        await playing.pictures("host-5-menu")
        await iphone.taps("End session")
        await iphone.taps("End for everyone")
        await guests_phone.sees_it_end()
    await iphone.sees("Here's your receipt.")
    await iphone.sees("$5.00")
    await playing.pictures("host-6-receipt")
    await iphone.swipes("down")
    await playing.pictures("host-7-reading-back")
    return guests_phone


async def _as_a_guest(playing: _Playing) -> InSession:
    voicewell, iphone = playing.voicewell, playing.iphone
    host = voicewell.someone("host")
    await host.signs_in()
    host_key, started = await host.starts(await host.makes(GROUP))
    async with host.joins(host_key, language=KOREAN) as hosts_phone:
        voicewell.refuses_mic_once(ANN)
        voicewell.blocks_google(ANN, blocked=True)
        await opens(voicewell, iphone, f"/#key={started.guest_key}")
        await iphone.sees(GROUP)
        await playing.pictures("guest-1-invited")
        await iphone.taps("Join session")
        await iphone.sees("Turn on mic")
        await playing.pictures("guest-1-mic-refused")
        await iphone.taps("Turn on mic")
        voicewell.says("Ann", words=_MORNING)
        await iphone.sees(_MORNING)
        await hosts_phone.reads(_MORNING_IN_KOREAN)
        await playing.pictures("guest-2-talking")

        await voicewell.cut(ANN)
        await iphone.sees("Connection lost. Reconnecting.")
        await playing.pictures("guest-3-connection-lost")
        voicewell.mend(ANN)
        await iphone.taps("Turn on mic")
        voicewell.says("Bob", words=_HERE)
        await iphone.sees(_HERE)

        ann = voicewell.someone(ANN)
        await ann.signs_in()
        await ann.becomes_a_member(started.guest_key)
        await hosts_phone.ends_it()
        await iphone.sees("The session has ended.")
        await playing.pictures("guest-4-ended")
        await hosts_phone.sees_it_end()
    await iphone.taps("Go to Start")
    await iphone.sees("Try again")
    await playing.pictures("guest-5-google-blocked")
    voicewell.blocks_google(ANN, blocked=False)
    await iphone.taps("Try again")
    await iphone.taps("Continue with a fake Google")
    await iphone.sees(GROUP)
    await _reloads(voicewell, iphone)
    await iphone.sees("Start a session with")
    await playing.pictures("guest-6-start")
    return hosts_phone


async def _reloads(voicewell: ServedVoicewell, iphone: IPhone) -> None:
    before = await voicewell.shown_on(ANN)
    await iphone.reloads()
    async with asyncio.timeout(SHOWS_WITHIN_SECONDS):
        while (await voicewell.shown_on(ANN)).opened == before.opened:
            pass


SESSIONS: Mapping[str, Callable[[_Playing], Awaitable[InSession]]] = {
    "A whole session as its Host": _as_its_host,
    "A whole session as a Guest": _as_a_guest,
}
