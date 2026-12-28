import asyncio
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from voicewell.faked_voicewell.iphone import SHOWS_WITHIN_SECONDS, IPhone
from voicewell.faked_voicewell.moments import ANN, GROUP, KOREAN, copies_key, opens, signs_in
from voicewell.faked_voicewell.served import ServedVoicewell, served
from voicewell.played_phone import Phone
from voicewell.session.phones.messages import EndSession
from voicewell.shared.desk_link import GuestKey

PICTURES = Path("phone_page/pictures/session")
_GPU_GONE_WITHIN_SECONDS = 30
_MORNING, _HERE = "Good morning.", "We're here."
_MORNING_IN_KOREAN = "[kor_Hang] GOOD MORNING"
_HERE_IN_KOREAN = "[kor_Hang] WE'RE HERE"


@dataclass(frozen=True)
class Played:
    screens: Mapping[str, str]
    other_phone: Phone
    gpus_rented: int
    gpus_kept: int


class _Playing:
    def __init__(self, voicewell: ServedVoicewell, iphone: IPhone) -> None:
        self.voicewell = voicewell
        self.iphone = iphone
        self.screens: dict[str, str] = {}

    async def pictures(self, name: str) -> None:
        await self.iphone.pictured(PICTURES / f"{name}.png")
        shown = await self.voicewell.shown_on(ANN)
        self.screens[name] = "\n".join(thing["says"] for thing in shown.things)


async def played(whole: str, iphone: IPhone) -> Played:
    async with served(0, []) as voicewell:
        playing = _Playing(voicewell, iphone)
        other_phone = await SESSIONS[whole](playing)
        runpod = voicewell.runpod
        await asyncio.wait(runpod.programs.values(), timeout=_GPU_GONE_WITHIN_SECONDS)
        return Played(playing.screens, other_phone, len(runpod.gpus), len(runpod.still_rented))


async def _as_its_host(playing: _Playing) -> Phone:
    voicewell, iphone = playing.voicewell, playing.iphone
    voicewell.refuses_storage(ANN)
    await _starts_with_a_new_group(playing)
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
        await _ends_for_everyone(playing)
        await guests_phone.sees_it_end()
    await _reads_the_receipt(playing)
    return guests_phone


async def _starts_with_a_new_group(playing: _Playing) -> None:
    iphone = playing.iphone
    await signs_in(playing.voicewell, iphone)
    await playing.pictures("host-1-signed-in")
    await iphone.taps("a new Group")
    await iphone.types(GROUP)
    await playing.pictures("host-2-naming-a-group")
    await iphone.taps("Create")
    await iphone.taps("Start session")
    await iphone.taps("Join session")
    await playing.pictures("host-3-inviting")


async def _ends_for_everyone(playing: _Playing) -> None:
    await playing.iphone.taps("Menu")
    await playing.pictures("host-5-menu")
    await playing.iphone.taps("End session")
    await playing.iphone.taps("End for everyone")


async def _reads_the_receipt(playing: _Playing) -> None:
    await playing.iphone.sees("Here's your receipt.")
    await playing.iphone.sees("$5.00")
    await playing.pictures("host-6-receipt")
    await playing.iphone.swipes("down")
    await playing.pictures("host-7-reading-back")


async def _as_a_guest(playing: _Playing) -> Phone:
    voicewell, iphone = playing.voicewell, playing.iphone
    host = voicewell.someone("host")
    await host.signs_in()
    started = await host.starts(await host.makes(GROUP))
    async with host.joins(started.host_key, language=KOREAN) as hosts_phone:
        voicewell.blocks_google(ANN, blocked=True)
        await _joins_once_the_mic_is_allowed(playing, started.guest_key)
        voicewell.says("Ann", words=_MORNING)
        await iphone.sees(_MORNING)
        await hosts_phone.reads(_MORNING_IN_KOREAN)
        await playing.pictures("guest-2-talking")
        await _loses_the_session_and_comes_back(playing)

        ann = voicewell.someone(ANN)
        await ann.signs_in()
        await ann.becomes_a_member(started.guest_key)
        await hosts_phone.says(EndSession())
        await iphone.sees("The session has ended.")
        await playing.pictures("guest-4-ended")
        await hosts_phone.sees_it_end()
    await _signs_in_once_google_loads(playing)
    await _reloads(voicewell, iphone)
    await iphone.sees("Start a session with")
    await playing.pictures("guest-6-start")
    return hosts_phone


async def _joins_once_the_mic_is_allowed(playing: _Playing, guest_key: GuestKey) -> None:
    iphone = playing.iphone
    playing.voicewell.refuses_mic_once(ANN)
    await opens(playing.voicewell, iphone, f"/#key={guest_key}")
    await iphone.sees(GROUP)
    await playing.pictures("guest-1-invited")
    await iphone.taps("Join session")
    await iphone.sees("Turn on mic")
    await playing.pictures("guest-1-mic-refused")
    await iphone.taps("Turn on mic")


async def _loses_the_session_and_comes_back(playing: _Playing) -> None:
    voicewell, iphone = playing.voicewell, playing.iphone
    await voicewell.cut(ANN)
    await iphone.sees("Connection lost. Reconnecting.")
    await playing.pictures("guest-3-connection-lost")
    voicewell.mend(ANN)
    await iphone.taps("Turn on mic")
    voicewell.says("Bob", words=_HERE)
    await iphone.sees(_HERE)


async def _signs_in_once_google_loads(playing: _Playing) -> None:
    iphone = playing.iphone
    await iphone.taps("Go to Start")
    await iphone.sees("Try again")
    await playing.pictures("guest-5-google-blocked")
    playing.voicewell.blocks_google(ANN, blocked=False)
    await iphone.taps("Try again")
    await iphone.taps("Continue with a fake Google")
    await iphone.sees(GROUP)


async def _reloads(voicewell: ServedVoicewell, iphone: IPhone) -> None:
    before = await voicewell.shown_on(ANN)
    await iphone.reloads()
    async with asyncio.timeout(SHOWS_WITHIN_SECONDS):
        while (await voicewell.shown_on(ANN)).opened == before.opened:
            pass


SESSIONS: Mapping[str, Callable[[_Playing], Awaitable[Phone]]] = {
    "A whole session as its Host": _as_its_host,
    "A whole session as a Guest": _as_a_guest,
}
