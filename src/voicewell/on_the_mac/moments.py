import asyncio
from collections.abc import AsyncIterator, Callable, Mapping
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from decimal import Decimal

from voicewell.gpus import Card
from voicewell.on_the_mac.iphone import SHOWS_WITHIN, IPhone
from voicewell.on_the_mac.served import GIFT, ServedVoicewell, email_of

ANN = "ann"
GROUP = "Book club"
KOREAN = "kor_Hang"
SAID = (
    ("Ann", "good morning everyone, shall we start?"),
    ("Bob", "yes, I think we are all here."),
    ("Ann", "the train was late again this morning."),
)
MANY_GROUPS = (
    "Family",
    "Work",
    "Neighbours",
    "Choir",
    "Running club",
    "Korean class",
    "Parents",
    "Old friends",
    "Climbing",
    "Volunteers",
    "Film night",
    "Cousins",
    "Garden",
    "Chess",
    "Book swap",
    "Cooking",
    "Hiking",
    "Football",
    "School run",
    "Band",
    "Study group",
    "Travel",
    "Flatmates",
    "Office",
)
CARD = Card("NVIDIA RTX A5000", Decimal("0.96"), 24, "NVIDIA")
LEFT = Decimal("0.08")


async def opens(voicewell: ServedVoicewell, iphone: IPhone, page: str = "/") -> None:
    await iphone.opens(voicewell.opened_as(ANN, page))
    async with asyncio.timeout(SHOWS_WITHIN):
        await voicewell.shown_on(ANN)


async def signs_in(voicewell: ServedVoicewell, iphone: IPhone) -> None:
    await opens(voicewell, iphone)
    await iphone.taps("Continue with a fake Google")
    await iphone.sees("Start a session with")


async def copies_key(voicewell: ServedVoicewell, iphone: IPhone) -> str:
    await iphone.taps("Copy link")
    await iphone.sees("Copied")
    return voicewell.copied_on(ANN).partition("#key=")[2]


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
        key = await copies_key(voicewell, iphone)
        async with voicewell.someone("bob").joins(key, KOREAN):
            await iphone.sees("Someone joined")
            for speaker, words in SAID:
                voicewell.says(speaker, words)
            await iphone.sees(SAID[-1][1])
            yield


@asynccontextmanager
async def _credits_low(voicewell: ServedVoicewell, iphone: IPhone) -> AsyncIterator[None]:
    voicewell.runpod.offers(CARD)
    async with _in_session(voicewell, iphone):
        voicewell.owner_runs("take-back", email_of(ANN), str(GIFT - LEFT), "to run low")
        await iphone.sees("Credits are running low", within=90)
        yield


@asynccontextmanager
async def _all_rooms_busy(voicewell: ServedVoicewell, iphone: IPhone) -> AsyncIterator[None]:
    bob = voicewell.someone("bob")
    await bob.signs_in()
    await bob.starts(await bob.makes("Work"))
    async with _start(voicewell, iphone):
        await iphone.taps("Start session")
        await iphone.sees("busy")
        yield


@asynccontextmanager
async def _start_failed(voicewell: ServedVoicewell, iphone: IPhone) -> AsyncIterator[None]:
    voicewell.runpod.has_free(lambda _card: False)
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
    ann = voicewell.someone(ANN)
    await ann.signs_in()
    for name in names:
        await ann.makes(name)


MOMENTS: Mapping[str, Callable[[ServedVoicewell, IPhone], AbstractAsyncContextManager[None]]] = {
    "Start": _start,
    "In session": _in_session,
    "Credits low": _credits_low,
    "All rooms busy": _all_rooms_busy,
    "Start failed": _start_failed,
    "More Groups than fit": _many_groups,
}
