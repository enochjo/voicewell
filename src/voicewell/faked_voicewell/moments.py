import json
import re
from collections.abc import AsyncGenerator, Callable, Mapping, Sequence
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import asdict, dataclass
from decimal import Decimal
from pathlib import Path

from voicewell.faked_voicewell.held_phone import PICTURES, FromTheTab, HeldPhone
from voicewell.faked_voicewell.served import GIFT, Saying, ServedVoicewell, Shown, email_of, served
from voicewell.front_desk.groups import Group
from voicewell.gpus import Card
from voicewell.shared.desk_link import GuestKey
from voicewell.shared.languages import Language
from voicewell.shared.money import dollars_of

ANN = "ann"
GROUP = "Book club"
KOREAN = Language("kor_Hang")
_ENGLISH = Language("eng_Latn")
_SAID = (
    Saying("Ann", words="Good morning everyone, shall we start?"),
    Saying("Bob", words="Yes, I think we are all here."),
    Saying("Ann", words="The train was late again this morning."),
)
_SAID_AT_LENGTH = (
    Saying("Ann", words="Good morning everyone, shall we start?"),
    Saying("Bob", words="Yes, I think we are all here."),
    Saying("Cho", words="Almost, Dana is parking the car."),
    Saying("Ann", words="Then let us begin with the book."),
    Saying("Bob", words="I finished it on the train yesterday."),
    Saying(
        "Ann",
        words=(
            "Wonderful, because this chapter surprised me. Everything the grandmother remembered about the village "
            "turned out to belong to somebody else, and nobody had ever corrected her."
        ),
    ),
    Saying(
        "Ann",
        words=(
            "Her daughter understood immediately, of course, but she waited until the funeral before saying anything "
            "to the neighbours."
        ),
    ),
    Saying("Ann", words="That silence felt more honest than the apology."),
    Saying("Cho", words="I cried at that part."),
    Saying("Bob", words="Me too."),
    Saying(
        "Cho",
        words=(
            "Although the translation sometimes sounded uncomfortable, especially whenever the brothers argued "
            "about their inheritance beside the harbour."
        ),
    ),
    Saying("Ann", words="Which translation did you read?"),
    Saying("Cho", words="The older one, from the library."),
    Saying("Bob", words="Mine was the newer one."),
    Saying(
        "Bob",
        words=(
            "Comparing them would be interesting, because the opening paragraph describes completely different "
            "weather, and afterwards the whole conversation seems friendlier."
        ),
    ),
    Saying(
        "Bob",
        words="Even the grandmother laughs there, which I never expected after reading your version of it.",
    ),
    Saying("Bob", words="You will see, it changes everything about her."),
    Saying("Ann", words="Let us compare them next week."),
    Saying("Cho", words="Good idea."),
    Saying("Bob", words="I can bring both."),
    Saying("Ann", words="Perfect, thank you Bob."),
    Saying("Cho", words="Who is choosing the next book?"),
)
_THEN_SAID = (
    Saying("Bob", words="It is my turn, I believe."),
    Saying("Ann", words="Then surprise us again."),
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


async def opens_an_invite(voicewell: ServedVoicewell, phone: HeldPhone, guest_key: GuestKey) -> None:
    place = f"/#key={guest_key}"
    await _opens(voicewell, phone, place)


async def _opens(voicewell: ServedVoicewell, phone: HeldPhone, page: str) -> None:
    await phone.opens(voicewell.opened_as(ANN, page=page))
    await voicewell.shown_on(ANN)


async def signs_in(voicewell: ServedVoicewell, phone: HeldPhone) -> None:
    await _opens(voicewell, phone, "/")
    await phone.taps("Continue with a fake Google")
    await phone.sees("Start a session with")


async def copies_key(voicewell: ServedVoicewell, phone: HeldPhone) -> GuestKey:
    await phone.taps("Copy link")
    await phone.sees("Copied")
    return GuestKey(voicewell.copied_on(ANN).partition("#key=")[2])


@asynccontextmanager
async def _start(voicewell: ServedVoicewell, phone: HeldPhone) -> AsyncGenerator[None, None]:
    await _has_groups(voicewell, GROUP)
    await signs_in(voicewell, phone)
    await phone.sees(GROUP)
    yield


@asynccontextmanager
async def _session_ready(voicewell: ServedVoicewell, phone: HeldPhone) -> AsyncGenerator[None, None]:
    async with _start(voicewell, phone):
        await phone.taps("Start session")
        await phone.sees("Join without mic")
        yield


@asynccontextmanager
async def _invited(voicewell: ServedVoicewell, phone: HeldPhone) -> AsyncGenerator[None, None]:
    host = voicewell.someone("host")
    await host.signs_in()
    started = await host.starts(await host.makes(GROUP))
    await opens_an_invite(voicewell, phone, started.guest_key)
    await phone.sees(f"Join {GROUP}")
    yield


@asynccontextmanager
async def _in_session(voicewell: ServedVoicewell, phone: HeldPhone) -> AsyncGenerator[None, None]:
    async with _start(voicewell, phone):
        await phone.taps("Start session")
        await phone.taps("Join session")
        key = await copies_key(voicewell, phone)
        async with voicewell.someone("bob").joins(key, language=KOREAN):
            await phone.sees("Someone joined")
            for saying in _SAID:
                voicewell.says(saying.speaker, words=saying.words)
            await phone.sees(_SAID[-1].words)
            yield


@asynccontextmanager
async def _long_session(voicewell: ServedVoicewell, phone: HeldPhone) -> AsyncGenerator[None, None]:
    host = voicewell.someone("host")
    await host.signs_in()
    started = await host.starts(await host.makes(GROUP))
    async with host.joins(started.host_key, language=_ENGLISH) as hosts_phone:
        await voicewell.says_at_once(_SAID_AT_LENGTH, hosts_phone)
        await opens_an_invite(voicewell, phone, started.guest_key)
        await phone.taps("Join session")
        await phone.sees(_SAID_AT_LENGTH[-1].words)
        await phone.taps("Name Voice 1")
        await phone.taps("Their name")
        await phone.types("Ann")
        await phone.taps("Save")
        for saying in _THEN_SAID:
            voicewell.says(saying.speaker, words=saying.words)
        await phone.sees(_THEN_SAID[-1].words)
        yield


@asynccontextmanager
async def _credits_low(voicewell: ServedVoicewell, phone: HeldPhone) -> AsyncGenerator[None, None]:
    voicewell.runpod.offers(_CARD)
    async with _in_session(voicewell, phone):
        voicewell.owner_runs("take-back", email_of(ANN), str(GIFT - _LEFT), "to run low")
        await phone.sees_within(90, "Credits are running low")
        yield


@asynccontextmanager
async def _all_rooms_busy(voicewell: ServedVoicewell, phone: HeldPhone) -> AsyncGenerator[None, None]:
    bob = voicewell.someone("bob")
    await bob.signs_in()
    await bob.starts(await bob.makes("Work"))
    async with _start(voicewell, phone):
        await phone.taps("Start session")
        await phone.sees("busy")
        yield


@asynccontextmanager
async def _start_failed(voicewell: ServedVoicewell, phone: HeldPhone) -> AsyncGenerator[None, None]:
    voicewell.runpod.has_free(lambda _card: False)
    async with _start(voicewell, phone):
        await phone.taps("Start session")
        await phone.sees("No GPU is free right now.")
        yield


@asynccontextmanager
async def _many_groups(voicewell: ServedVoicewell, phone: HeldPhone) -> AsyncGenerator[None, None]:
    await _has_groups(voicewell, *_MANY_GROUPS)
    await signs_in(voicewell, phone)
    await phone.taps(_MANY_GROUPS[0])
    await phone.sees("Create Group")
    yield


@asynccontextmanager
async def _voices(voicewell: ServedVoicewell, phone: HeldPhone) -> AsyncGenerator[None, None]:
    for group in await _has_groups(voicewell, *_VOICES):
        voicewell.remembers(group, _VOICES[group.name])
    await signs_in(voicewell, phone)
    await phone.taps(f"Account, {dollars_of(GIFT)}")
    await phone.sees("Voices")
    yield


async def _has_groups(voicewell: ServedVoicewell, *names: str) -> list[Group]:
    ann = voicewell.someone(ANN)
    await ann.signs_in()
    return [await ann.makes(name) for name in names]


MOMENTS: Mapping[str, Callable[[ServedVoicewell, HeldPhone], AbstractAsyncContextManager[None]]] = {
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
    moment: str, phone: HeldPhone, *, taps: Sequence[str], scrolled: Sequence[Scrolled]
) -> Sequence[Pictured]:
    pictures: list[Pictured] = []

    async def picture(*names: str) -> None:
        name = "-".join(re.findall(r"\w+", " ".join([moment, *taps, *names]).lower()))
        file = PICTURES / phone.kind / f"{name}.png"
        await phone.pictured(file)
        shown = await voicewell.shown_on(ANN)
        measurements = file.with_suffix(".json")
        things = [{name: held for name, held in asdict(thing).items() if held is not None} for thing in shown.things]
        measurements.write_text(json.dumps(things, indent=1, ensure_ascii=False) + "\n")
        pictures.append(Pictured(file, measurements=measurements, shown=shown))

    async with served(0, []) as voicewell, MOMENTS[moment](voicewell, phone):
        for name in taps:
            await phone.taps(name)
        for to in scrolled:
            await phone.scrolls(to.words, to.place)
            await picture(to.place, to.words)
        if not scrolled:
            await picture()
    return pictures
