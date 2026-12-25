import asyncio
import json
import re
from collections.abc import AsyncIterator, Callable, Mapping, Sequence
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from voicewell.gpus import Card
from voicewell.on_the_mac.iphone import SHOWS_WITHIN, FromTheTab, IPhone
from voicewell.on_the_mac.served import GIFT, ServedVoicewell, Shown, email_of, served

PICTURES = Path("phone_page/pictures")
ANN = "ann"
GROUP = "Book club"
KOREAN = "kor_Hang"
ENGLISH = "eng_Latn"
SAID = (
    ("Ann", "good morning everyone, shall we start?"),
    ("Bob", "yes, I think we are all here."),
    ("Ann", "the train was late again this morning."),
)
SAID_AT_LENGTH = (
    ("Ann", "good morning everyone, shall we start?"),
    ("Bob", "yes, I think we are all here."),
    ("Cho", "almost, Dana is parking the car."),
    ("Ann", "then let us begin with the book."),
    ("Bob", "I finished it on the train yesterday."),
    (
        "Ann",
        (
            "wonderful, because this chapter surprised me: everything the grandmother remembered about the village "
            "turned out to belong to somebody else, and nobody had ever corrected her."
        ),
    ),
    (
        "Ann",
        (
            "her daughter understood immediately, of course, but she waited until the funeral before saying anything "
            "to the neighbours."
        ),
    ),
    ("Ann", "that silence felt more honest than the apology."),
    ("Cho", "I cried at that part."),
    ("Bob", "me too."),
    (
        "Cho",
        (
            "although the translation sometimes sounded uncomfortable, especially whenever the brothers argued "
            "about their inheritance beside the harbour."
        ),
    ),
    ("Ann", "which translation did you read?"),
    ("Cho", "the older one, from the library."),
    ("Bob", "mine was the newer one."),
    (
        "Bob",
        (
            "comparing them would be interesting, because the opening paragraph describes completely different "
            "weather, and afterwards the whole conversation seems friendlier."
        ),
    ),
    (
        "Bob",
        "even the grandmother laughs there, which I never expected after reading your version of it.",
    ),
    ("Bob", "you will see, it changes everything about her."),
    ("Ann", "let us compare them next week."),
    ("Cho", "good idea."),
    ("Bob", "I can bring both."),
    ("Ann", "perfect, thank you Bob."),
    ("Cho", "who is choosing the next book?"),
)
THEN_SAID = (
    ("Bob", "it is my turn, I believe."),
    ("Ann", "then surprise us again."),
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
async def _long_session(voicewell: ServedVoicewell, iphone: IPhone) -> AsyncIterator[None]:
    host = voicewell.someone("host")
    await host.signs_in()
    host_key, started = await host.starts(await host.makes(GROUP))
    async with host.joins(host_key, ENGLISH) as hosts_phone:
        await voicewell.says_at_once(SAID_AT_LENGTH, hosts_phone)
        await opens(voicewell, iphone, f"/#key={started.guest_key}")
        await iphone.taps("Join session")
        await iphone.sees(SAID_AT_LENGTH[-1][1])
        await iphone.taps("Name Voice 1")
        await iphone.taps("Their name")
        await iphone.types("Ann")
        await iphone.taps("Save")
        for speaker, words in THEN_SAID:
            voicewell.says(speaker, words)
        await iphone.sees(THEN_SAID[-1][1])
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
    "Long session": _long_session,
    "Credits low": _credits_low,
    "All rooms busy": _all_rooms_busy,
    "Start failed": _start_failed,
    "More Groups than fit": _many_groups,
}


@dataclass(frozen=True)
class Pictured:
    picture: Path
    measurements: Path
    shown: Shown


async def pictured(
    moment: str, iphone: IPhone, taps: Sequence[str], scrolled: Sequence[tuple[FromTheTab, str]]
) -> Sequence[Pictured]:
    pictures: list[Pictured] = []

    async def picture(*names: str) -> None:
        file = PICTURES / ("-".join(re.findall(r"\w+", " ".join([moment, *taps, *names]).lower())) + ".png")
        await iphone.pictured(file)
        shown = await voicewell.shown_on(ANN)
        measurements = file.with_suffix(".json")
        measurements.write_text(json.dumps(shown.things, indent=1, ensure_ascii=False) + "\n")
        pictures.append(Pictured(file, measurements, shown))

    async with served(0) as voicewell, MOMENTS[moment](voicewell, iphone):
        for name in taps:
            await iphone.taps(name)
        for place, words in scrolled:
            await iphone.scrolls(words, place)
            await picture(place, words)
        if not scrolled:
            await picture()
    return pictures
