import asyncio
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from voicewell.faked_voicewell.held_phone import PICTURES, SHOWS_WITHIN_SECONDS, HeldPhone
from voicewell.faked_voicewell.moments import ANN, GROUP, KOREAN, copies_key, opens_an_invite, signs_in
from voicewell.faked_voicewell.served import ServedVoicewell, served
from voicewell.played_phone import Phone
from voicewell.session.messages import EndSession
from voicewell.shared.desk_link import GuestKey

_GPU_GONE_WITHIN_SECONDS = 30
_MORNING, _HERE = "Good morning.", "We're here."
_MORNING_IN_KOREAN = "[kor_Hang] GOOD MORNING"
_HERE_IN_KOREAN = "[kor_Hang] WE'RE HERE"


@dataclass(frozen=True)
class Played:
    screens: Mapping[str, str]
    pictures: Sequence[Path]
    other_phone: Phone
    gpus_rented: int
    gpus_kept: int


class _Playing:
    def __init__(self, voicewell: ServedVoicewell, phone: HeldPhone) -> None:
        self.voicewell = voicewell
        self.phone = phone
        self.screens: dict[str, str] = {}
        self.pictures: list[Path] = []

    async def pictured(self, name: str) -> None:
        file = PICTURES / self.phone.kind / "session" / f"{name}.png"
        await self.phone.pictured(file)
        self.pictures.append(file)
        shown = await self.voicewell.shown_on(ANN)
        self.screens[name] = "\n".join(thing.says for thing in shown.things)


async def played(whole: str, phone: HeldPhone) -> Played:
    async with served(0, []) as voicewell:
        playing = _Playing(voicewell, phone)
        other_phone = await SESSIONS[whole](playing)
        runpod = voicewell.runpod
        await asyncio.wait(runpod.programs.values(), timeout=_GPU_GONE_WITHIN_SECONDS)
        return Played(
            playing.screens, playing.pictures, other_phone, len(runpod.gpus), gpus_kept=len(runpod.still_rented)
        )


async def _as_its_host(playing: _Playing) -> Phone:
    voicewell, phone = playing.voicewell, playing.phone
    voicewell.refuses_storage(ANN)
    await _starts_with_a_new_group(playing)
    guest, key = voicewell.someone("guest"), await copies_key(voicewell, phone)
    async with guest.joins(key, language=KOREAN) as guests_phone:
        await phone.sees("Someone joined, speaking 한국어.")
        voicewell.says("Ann", words=_MORNING)
        await phone.sees(_MORNING)
        await guests_phone.reads(_MORNING_IN_KOREAN)
    voicewell.says("Bob", words=_HERE)
    await phone.sees("Voice 2")
    await playing.pictured("host-4-talking")
    async with guest.joins(key, language=KOREAN) as guests_phone:
        await guests_phone.reads(_MORNING_IN_KOREAN)
        await guests_phone.reads(_HERE_IN_KOREAN)
        await _ends_for_everyone(playing)
        await guests_phone.sees_it_end()
    await _reads_the_receipt(playing)
    return guests_phone


async def _starts_with_a_new_group(playing: _Playing) -> None:
    phone = playing.phone
    await signs_in(playing.voicewell, phone)
    await playing.pictured("host-1-signed-in")
    await phone.taps("a new Group")
    await phone.types(GROUP)
    await playing.pictured("host-2-naming-a-group")
    await phone.taps("Create")
    await phone.taps("Start session")
    await phone.taps("Join session")
    await playing.pictured("host-3-inviting")


async def _ends_for_everyone(playing: _Playing) -> None:
    await playing.phone.taps("Menu")
    await playing.pictured("host-5-menu")
    await playing.phone.taps("End session")
    await playing.phone.taps("End for everyone")


async def _reads_the_receipt(playing: _Playing) -> None:
    await playing.phone.sees("Here's your receipt.")
    await playing.phone.sees("$5.00")
    await playing.pictured("host-6-receipt")
    await playing.phone.swipes_down()
    await playing.pictured("host-7-reading-back")


async def _as_a_guest(playing: _Playing) -> Phone:
    voicewell, phone = playing.voicewell, playing.phone
    host = voicewell.someone("host")
    await host.signs_in()
    started = await host.starts(await host.makes(GROUP))
    async with host.joins(started.host_key, language=KOREAN) as hosts_phone:
        voicewell.phone(ANN).loads_google = False
        await _joins_once_the_mic_is_allowed(playing, started.guest_key)
        voicewell.says("Ann", words=_MORNING)
        await phone.sees(_MORNING)
        await hosts_phone.reads(_MORNING_IN_KOREAN)
        await playing.pictured("guest-2-talking")
        await _loses_the_session_and_comes_back(playing)

        ann = voicewell.someone(ANN)
        await ann.signs_in()
        await ann.becomes_a_member(started.guest_key)
        await hosts_phone.says(EndSession())
        await phone.sees("The session has ended.")
        await playing.pictured("guest-4-ended")
        await hosts_phone.sees_it_end()
    await _signs_in_once_google_loads(playing)
    await _reloads(voicewell, phone)
    await phone.sees("Start a session with")
    await playing.pictured("guest-6-start")
    return hosts_phone


async def _joins_once_the_mic_is_allowed(playing: _Playing, guest_key: GuestKey) -> None:
    phone = playing.phone
    playing.voicewell.refuses_mic_once(ANN)
    await opens_an_invite(playing.voicewell, phone, guest_key)
    await phone.sees(GROUP)
    await playing.pictured("guest-1-invited")
    await phone.taps("Join session")
    await phone.sees("Turn on mic")
    await playing.pictured("guest-1-mic-refused")
    await phone.taps("Turn on mic")


async def _loses_the_session_and_comes_back(playing: _Playing) -> None:
    voicewell, phone = playing.voicewell, playing.phone
    await voicewell.cut(ANN)
    await phone.sees("Connection lost. Reconnecting.")
    await playing.pictured("guest-3-connection-lost")
    voicewell.mend(ANN)
    await phone.taps("Turn on mic")
    voicewell.says("Bob", words=_HERE)
    await phone.sees(_HERE)


async def _signs_in_once_google_loads(playing: _Playing) -> None:
    phone = playing.phone
    await phone.taps("Go to Start")
    await phone.sees("Try again")
    await playing.pictured("guest-5-google-blocked")
    playing.voicewell.phone(ANN).loads_google = True
    await phone.taps("Try again")
    await phone.taps("Continue with a fake Google")
    await phone.sees(GROUP)


async def _reloads(voicewell: ServedVoicewell, phone: HeldPhone) -> None:
    before = await voicewell.shown_on(ANN)
    await phone.reloads()
    async with asyncio.timeout(SHOWS_WITHIN_SECONDS):
        while (await voicewell.shown_on(ANN)).opened == before.opened:
            pass


SESSIONS: Mapping[str, Callable[[_Playing], Awaitable[Phone]]] = {
    "A whole session as its Host": _as_its_host,
    "A whole session as a Guest": _as_a_guest,
}
