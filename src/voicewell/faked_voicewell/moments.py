import json
import re
from collections.abc import AsyncGenerator, Callable, Mapping, Sequence
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import asdict, dataclass
from decimal import Decimal
from pathlib import Path

from voicewell.faked_voicewell.iphone import FromTheTab, IPhone
from voicewell.faked_voicewell.served import GIFT, ServedVoicewell, Shown, email_of, served
from voicewell.front_desk.groups import Group
from voicewell.gpus import Card
from voicewell.shared.desk_link import GuestKey
from voicewell.shared.languages import Language
from voicewell.shared.money import dollars_of

_PICTURES = Path("phone_page/pictures")
ANN = "ann"
GROUP = "Book club"
KOREAN = Language("kor_Hang")
_ENGLISH = Language("eng_Latn")
_SAID = (
    ("Ann", "Good morning everyone, shall we start?"),
    ("Bob", "Yes, I think we are all here."),
    ("Ann", "The train was late again this morning."),
)
_SAID_AT_LENGTH = (
    ("Ann", "Good morning everyone, shall we start?"),
    ("Bob", "Yes, I think we are all here."),
    ("Cho", "Almost, Dana is parking the car."),
    ("Ann", "Then let us begin with the book."),
    ("Bob", "I finished it on the train yesterday."),
    (
        "Ann",
        (
            "Wonderful, because this chapter surprised me. Everything the grandmother remembered about the village "
            "turned out to belong to somebody else, and nobody had ever corrected her."
        ),
    ),
    (
        "Ann",
        (
            "Her daughter understood immediately, of course, but she waited until the funeral before saying anything "
            "to the neighbours."
        ),
    ),
    ("Ann", "That silence felt more honest than the apology."),
    ("Cho", "I cried at that part."),
    ("Bob", "Me too."),
    (
        "Cho",
        (
            "Although the translation sometimes sounded uncomfortable, especially whenever the brothers argued "
            "about their inheritance beside the harbour."
        ),
    ),
    ("Ann", "Which translation did you read?"),
    ("Cho", "The older one, from the library."),
    ("Bob", "Mine was the newer one."),
    (
        "Bob",
        (
            "Comparing them would be interesting, because the opening paragraph describes completely different "
            "weather, and afterwards the whole conversation seems friendlier."
        ),
    ),
    (
        "Bob",
        "Even the grandmother laughs there, which I never expected after reading your version of it.",
    ),
    ("Bob", "You will see, it changes everything about her."),
    ("Ann", "Let us compare them next week."),
    ("Cho", "Good idea."),
    ("Bob", "I can bring both."),
    ("Ann", "Perfect, thank you Bob."),
    ("Cho", "Who is choosing the next book?"),
)
_THEN_SAID = (
    ("Bob", "It is my turn, I believe."),
    ("Ann", "Then surprise us again."),
)
_MANY_GROUPS = (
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
_VOICES: Mapping[str, Sequence[str]] = {
    GROUP: ("Ann", "Bob", "Cho", "민준", "Alexandria Papadopoulos-Montgomery"),
    "Neighbours of the old harbour on Saturdays": (
        "Dana",
        "Eun-ji",
        "Femi",
        "Grandmother",
        "Hiro",
        "Ines",
        "Jonas",
        "Klara",
        "Lars",
        "Mum",
        "Noor",
        "Olu",
    ),
}
_CARD = Card("NVIDIA RTX A5000", Decimal("0.96"), 24, "NVIDIA")
_LEFT = Decimal("0.08")


async def opens_an_invite(voicewell: ServedVoicewell, iphone: IPhone, guest_key: GuestKey) -> None:
    place = f"/#key={guest_key}"
    await _opens(voicewell, iphone, place)


async def _opens(voicewell: ServedVoicewell, iphone: IPhone, page: str) -> None:
    await iphone.opens(voicewell.opened_as(ANN, page=page))
    await voicewell.shown_on(ANN)


async def signs_in(voicewell: ServedVoicewell, iphone: IPhone) -> None:
    await _opens(voicewell, iphone, "/")
    await iphone.taps("Continue with a fake Google")
    await iphone.sees("Start a session with")


async def copies_key(voicewell: ServedVoicewell, iphone: IPhone) -> GuestKey:
    await iphone.taps("Copy link")
    await iphone.sees("Copied")
    return GuestKey(voicewell.copied_on(ANN).partition("#key=")[2])


@asynccontextmanager
async def _start(voicewell: ServedVoicewell, iphone: IPhone) -> AsyncGenerator[None, None]:
    await _has_groups(voicewell, GROUP)
    await signs_in(voicewell, iphone)
    await iphone.sees(GROUP)
    yield


@asynccontextmanager
async def _session_ready(voicewell: ServedVoicewell, iphone: IPhone) -> AsyncGenerator[None, None]:
    async with _start(voicewell, iphone):
        await iphone.taps("Start session")
        await iphone.sees("Join without mic")
        yield


@asynccontextmanager
async def _invited(voicewell: ServedVoicewell, iphone: IPhone) -> AsyncGenerator[None, None]:
    host = voicewell.someone("host")
    await host.signs_in()
    started = await host.starts(await host.makes(GROUP))
    await opens_an_invite(voicewell, iphone, started.guest_key)
    await iphone.sees(f"Join {GROUP}")
    yield


@asynccontextmanager
async def _in_session(voicewell: ServedVoicewell, iphone: IPhone) -> AsyncGenerator[None, None]:
    async with _start(voicewell, iphone):
        await iphone.taps("Start session")
        await iphone.taps("Join session")
        key = await copies_key(voicewell, iphone)
        async with voicewell.someone("bob").joins(key, language=KOREAN):
            await iphone.sees("Someone joined")
            for speaker, words in _SAID:
                voicewell.says(speaker, words=words)
            await iphone.sees(_SAID[-1][1])
            yield


@asynccontextmanager
async def _long_session(voicewell: ServedVoicewell, iphone: IPhone) -> AsyncGenerator[None, None]:
    host = voicewell.someone("host")
    await host.signs_in()
    started = await host.starts(await host.makes(GROUP))
    async with host.joins(started.host_key, language=_ENGLISH) as hosts_phone:
        await voicewell.says_at_once(_SAID_AT_LENGTH, hosts_phone)
        await opens_an_invite(voicewell, iphone, started.guest_key)
        await iphone.taps("Join session")
        await iphone.sees(_SAID_AT_LENGTH[-1][1])
        await iphone.taps("Name Voice 1")
        await iphone.taps("Their name")
        await iphone.types("Ann")
        await iphone.taps("Save")
        for speaker, words in _THEN_SAID:
            voicewell.says(speaker, words=words)
        await iphone.sees(_THEN_SAID[-1][1])
        yield


@asynccontextmanager
async def _credits_low(voicewell: ServedVoicewell, iphone: IPhone) -> AsyncGenerator[None, None]:
    voicewell.runpod.offers(_CARD)
    async with _in_session(voicewell, iphone):
        voicewell.owner_runs("take-back", email_of(ANN), str(GIFT - _LEFT), "to run low")
        await iphone.sees_within(90, "Credits are running low")
        yield


@asynccontextmanager
async def _all_rooms_busy(voicewell: ServedVoicewell, iphone: IPhone) -> AsyncGenerator[None, None]:
    bob = voicewell.someone("bob")
    await bob.signs_in()
    await bob.starts(await bob.makes("Work"))
    async with _start(voicewell, iphone):
        await iphone.taps("Start session")
        await iphone.sees("busy")
        yield


@asynccontextmanager
async def _start_failed(voicewell: ServedVoicewell, iphone: IPhone) -> AsyncGenerator[None, None]:
    voicewell.runpod.has_free(lambda _card: False)
    async with _start(voicewell, iphone):
        await iphone.taps("Start session")
        await iphone.sees("No GPU is free right now.")
        yield


@asynccontextmanager
async def _many_groups(voicewell: ServedVoicewell, iphone: IPhone) -> AsyncGenerator[None, None]:
    await _has_groups(voicewell, *_MANY_GROUPS)
    await signs_in(voicewell, iphone)
    await iphone.taps(_MANY_GROUPS[0])
    await iphone.sees("Create Group")
    yield


@asynccontextmanager
async def _voices(voicewell: ServedVoicewell, iphone: IPhone) -> AsyncGenerator[None, None]:
    for group in await _has_groups(voicewell, *_VOICES):
        voicewell.remembers(group, _VOICES[group.name])
    await signs_in(voicewell, iphone)
    await iphone.taps(f"Account, {dollars_of(GIFT)}")
    await iphone.sees("Voices")
    yield


async def _has_groups(voicewell: ServedVoicewell, *names: str) -> list[Group]:
    ann = voicewell.someone(ANN)
    await ann.signs_in()
    return [await ann.makes(name) for name in names]


MOMENTS: Mapping[str, Callable[[ServedVoicewell, IPhone], AbstractAsyncContextManager[None]]] = {
    "Start": _start,
    "Session ready": _session_ready,
    "You're invited": _invited,
    "In session": _in_session,
    "Long session": _long_session,
    "Credits low": _credits_low,
    "All rooms busy": _all_rooms_busy,
    "Start failed": _start_failed,
    "More Groups than fit": _many_groups,
    "Voices": _voices,
}


@dataclass(frozen=True)
class Scrolled:
    place: FromTheTab
    words: str


@dataclass(frozen=True)
class Pictured:
    picture: Path
    measurements: Path
    shown: Shown


async def pictured(
    moment: str, iphone: IPhone, *, taps: Sequence[str], scrolled: Sequence[Scrolled]
) -> Sequence[Pictured]:
    pictures: list[Pictured] = []

    async def picture(*names: str) -> None:
        file = _PICTURES / ("-".join(re.findall(r"\w+", " ".join([moment, *taps, *names]).lower())) + ".png")
        await iphone.pictured(file)
        shown = await voicewell.shown_on(ANN)
        measurements = file.with_suffix(".json")
        things = [{name: held for name, held in asdict(thing).items() if held is not None} for thing in shown.things]
        measurements.write_text(json.dumps(things, indent=1, ensure_ascii=False) + "\n")
        pictures.append(Pictured(file, measurements, shown))

    async with served(0, []) as voicewell, MOMENTS[moment](voicewell, iphone):
        for name in taps:
            await iphone.taps(name)
        for to in scrolled:
            await iphone.scrolls(to.words, to.place)
            await picture(to.place, to.words)
        if not scrolled:
            await picture()
    return pictures
