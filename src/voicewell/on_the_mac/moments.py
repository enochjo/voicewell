"""Moments the simulated iPhone can be opened in, by name. Each is the real app really in that state, held for as long as the
moment lasts. The iPhone is Ann's, and hers alone to sign in on."""

import asyncio
from collections.abc import AsyncIterator, Callable, Mapping
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from decimal import Decimal

from voicewell.gpus import Card
from voicewell.on_the_mac.iphone import SHOWS_WITHIN, IPhone
from voicewell.on_the_mac.served import GIFT, ServedVoicewell, email_of
from voicewell.on_the_mac.someone import Someone

ANN = "ann"
GROUP = "Book club"
KOREAN = "kor_Hang"
SAID = (
    ("Ann", "good morning everyone, shall we start?"),
    ("Bob", "yes, I think we are all here."),
    ("Ann", "the train was late again this morning."),
)
# More than fit in the list on Start without scrolling.
MANY_GROUPS = (
    "Family, Work, Neighbours, Choir, Running club, Korean class, Parents, Old friends, Climbing, Volunteers, Film night, "
    "Cousins, Garden, Chess, Book swap, Cooking, Hiking, Football, School run, Band, Study group, Travel, Flatmates, Office"
).split(", ")
# The Credits left of Ann's Gift when they are to run low: about 4 minutes of this Card.
CARD = Card("NVIDIA RTX A5000", Decimal("0.96"), 24, "NVIDIA")
LEFT = Decimal("0.08")


async def opens(voicewell: ServedVoicewell, iphone: IPhone, page: str = "/") -> None:
    """Opens `page` on the iPhone as Ann, in place of any an earlier run left there."""
    await iphone.opens(voicewell.opened_as(ANN, page))
    async with asyncio.timeout(SHOWS_WITHIN):
        await voicewell.shown_on(ANN)


async def reloads(voicewell: ServedVoicewell, iphone: IPhone) -> None:
    """Loads Ann's page again, until the new one shows."""
    before = await voicewell.shown_on(ANN)
    await iphone.reloads()
    async with asyncio.timeout(SHOWS_WITHIN):
        while (await voicewell.shown_on(ANN)).opened == before.opened:
            pass


async def signs_in(voicewell: ServedVoicewell, iphone: IPhone) -> None:
    """Opens Start on the iPhone, signed in as Ann."""
    await opens(voicewell, iphone)
    await iphone.taps("Continue with a fake Google")
    await iphone.sees("Start a session with")


async def copies_key(iphone: IPhone) -> str:
    """Copies the Invite link, and answers the key in it."""
    await iphone.taps("Copy link")
    # Until then, what an earlier run copied may still be there.
    await iphone.sees("Copied")
    return (await iphone.copied()).partition("#key=")[2]


@asynccontextmanager
async def _start(voicewell: ServedVoicewell, iphone: IPhone) -> AsyncIterator[None]:
    await _has_groups(voicewell, GROUP)
    await signs_in(voicewell, iphone)
    await iphone.sees(GROUP)
    yield


@asynccontextmanager
async def _in_session(voicewell: ServedVoicewell, iphone: IPhone) -> AsyncIterator[None]:
    async with _start(voicewell, iphone):
        await iphone.taps("Start session")
        await iphone.taps("Join session")
        key = await copies_key(iphone)
        async with Someone(voicewell.address, "bob").joins(key, KOREAN):
            await iphone.sees("Someone joined")
            for speaker, words in SAID:
                voicewell.says(speaker, words)
            await iphone.sees(SAID[-1][1])
            yield


@asynccontextmanager
async def _credits_low(voicewell: ServedVoicewell, iphone: IPhone) -> AsyncIterator[None]:
    voicewell.runpod.cards_offered = [CARD]
    async with _in_session(voicewell, iphone):
        voicewell.owner_runs("take-back", email_of(ANN), str(GIFT - LEFT), "to run low")
        await iphone.sees("Credits are running low", within=90)
        yield


@asynccontextmanager
async def _all_rooms_busy(voicewell: ServedVoicewell, iphone: IPhone) -> AsyncIterator[None]:
    bob = Someone(voicewell.address, "bob")
    await bob.signs_in()
    await bob.starts(await bob.makes("Work"))
    async with _start(voicewell, iphone):
        await iphone.taps("Start session")
        await iphone.sees("busy")
        yield


@asynccontextmanager
async def _start_failed(voicewell: ServedVoicewell, iphone: IPhone) -> AsyncIterator[None]:
    voicewell.runpod.has_free = lambda _card: False
    async with _start(voicewell, iphone):
        await iphone.taps("Start session")
        await iphone.sees("No GPU is free right now.")
        yield


@asynccontextmanager
async def _many_groups(voicewell: ServedVoicewell, iphone: IPhone) -> AsyncIterator[None]:
    await _has_groups(voicewell, *MANY_GROUPS)
    await signs_in(voicewell, iphone)
    await iphone.taps(MANY_GROUPS[0])
    await iphone.sees("Create Group")
    yield


async def _has_groups(voicewell: ServedVoicewell, *names: str) -> None:
    ann = Someone(voicewell.address, ANN)
    await ann.signs_in()
    for name in names:
        await ann.makes(name)


# Every moment, by the name it is asked for by.
MOMENTS: Mapping[str, Callable[[ServedVoicewell, IPhone], AbstractAsyncContextManager[None]]] = {
    "Start": _start,
    "In session": _in_session,
    "Credits low": _credits_low,
    "All rooms busy": _all_rooms_busy,
    "Start failed": _start_failed,
    "More Groups than fit": _many_groups,
}
