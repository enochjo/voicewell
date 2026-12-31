import json
import re
from collections.abc import AsyncGenerator, Callable, Mapping, Sequence
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from voicewell.faked_voicewell.held_phone import PICTURES, FromTheTab, HeldPhone
from voicewell.faked_voicewell.on_phones import OnPhones, Shown
from voicewell.faked_voicewell.served import GIFT, ServedVoicewell, email_of, served
from voicewell.faked_voicewell.served_at_home import ServedAtHome, served_at_home
from voicewell.gpus import Card
from voicewell.hosting.groups import Group
from voicewell.shared.desk_link import GuestKey
from voicewell.shared.languages import LanguageCode

ANN = "ann"
GROUP = "Book club"
KOREAN: LanguageCode = "kor_Hang"
_ENGLISH: LanguageCode = "eng_Latn"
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
_STRIPES_FEE_CENTS = 59
_BOUGHT = Decimal("8.47")


async def opens(voicewell: OnPhones, phone: HeldPhone, page: str) -> None:
    await phone.opens(voicewell.opened_as(ANN, page=page))
    await voicewell.shown_on(ANN)


async def signs_in(voicewell: ServedVoicewell, phone: HeldPhone) -> None:
    await opens(voicewell, phone, "/")
    await phone.taps("Continue with a fake Google")
    await phone.sees("Start a session with")


async def copies_key(voicewell: OnPhones, phone: HeldPhone) -> GuestKey:
    await phone.taps("Copy link")
    await phone.sees("Copied")
    return GuestKey(voicewell.copied_on(ANN).partition("#key=")[2])


@asynccontextmanager
async def _start(voicewell: ServedVoicewell, phone: HeldPhone) -> AsyncGenerator[None, None]:
    await _has_groups(voicewell, GROUP)
    await signs_in(voicewell, phone)
    await phone.sees("Meta Omnilingual")
    yield


@asynccontextmanager
async def _models(voicewell: ServedVoicewell, phone: HeldPhone) -> AsyncGenerator[None, None]:
    async with _start(voicewell, phone):
        await phone.taps("Models Meta Omnilingual")
        await phone.sees("The cheapest available card is used.")
        yield


@asynccontextmanager
async def _models_with_cards(voicewell: ServedVoicewell, phone: HeldPhone) -> AsyncGenerator[None, None]:
    async with _models(voicewell, phone):
        await phone.taps("15 graphics cards from $0.24")
        await phone.sees("RTX PRO 5000")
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
    await opens(voicewell, phone, f"/#key={started.guest_key}")
    await phone.sees(GROUP)
    yield


@asynccontextmanager
async def _in_session(voicewell: ServedVoicewell, phone: HeldPhone) -> AsyncGenerator[None, None]:
    async with _start(voicewell, phone):
        await phone.taps("Start session")
        await phone.taps("Join session")
        key = await copies_key(voicewell, phone)
        async with voicewell.someone("bob").joins(key, language=KOREAN):
            await phone.sees("Someone joined")
            for speaker, words in _SAID:
                voicewell.says(speaker, words=words)
            await phone.sees(_SAID[-1][1])
            yield


@asynccontextmanager
async def _long_session(voicewell: ServedVoicewell, phone: HeldPhone) -> AsyncGenerator[None, None]:
    host = voicewell.someone("host")
    await host.signs_in()
    started = await host.starts(await host.makes(GROUP))
    async with host.joins(started.host_key, language=_ENGLISH) as hosts_phone:
        await voicewell.says_at_once(_SAID_AT_LENGTH, hosts_phone)
        await opens(voicewell, phone, f"/#key={started.guest_key}")
        await phone.taps("Join session")
        await phone.sees(_SAID_AT_LENGTH[-1][1])
        await phone.taps("Name Voice 1")
        await phone.taps("Their name")
        await phone.types("Ann")
        await phone.taps("Save")
        for speaker, words in _THEN_SAID:
            voicewell.says(speaker, words=words)
        await phone.sees(_THEN_SAID[-1][1])
        yield


@asynccontextmanager
async def _scrolled_up(voicewell: ServedVoicewell, phone: HeldPhone) -> AsyncGenerator[None, None]:
    async with _long_session(voicewell, phone):
        await phone.swipes_down()
        await phone.sees("Latest")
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
    await phone.taps(f"Account, ${GIFT}")
    await phone.sees("Voices")
    yield


@asynccontextmanager
async def _account(voicewell: ServedVoicewell, phone: HeldPhone) -> AsyncGenerator[None, None]:
    voicewell.stripe.test_mode = False
    ann = voicewell.someone(ANN)
    await ann.signs_in()
    started = await ann.starts(await ann.makes(GROUP))
    async with ann.joins(started.host_key, language=_ENGLISH):
        await ann.ends(started)
    await voicewell.told_by_stripe(voicewell.stripe.pay(await ann.opens_checkout(1), _STRIPES_FEE_CENTS))
    await signs_in(voicewell, phone)
    await phone.taps(f"Account, ${GIFT + _BOUGHT}")
    await phone.sees("Latest receipt")
    yield


async def _has_groups(voicewell: ServedVoicewell, *names: str) -> list[Group]:
    ann = voicewell.someone(ANN)
    await ann.signs_in()
    return [await ann.makes(name) for name in names]


@asynccontextmanager
async def _start_at_home(voicewell: ServedAtHome, phone: HeldPhone) -> AsyncGenerator[None, None]:
    ann = voicewell.someone(ANN)
    ann.opens_the_host_link(voicewell.host_link)
    voicewell.remembers(await ann.makes(GROUP), _VOICES[GROUP])
    await opens(voicewell, phone, voicewell.host_link.removeprefix(voicewell.address))
    await phone.sees(GROUP)
    yield


@asynccontextmanager
async def _signed_out_at_home(voicewell: ServedAtHome, phone: HeldPhone) -> AsyncGenerator[None, None]:
    await opens(voicewell, phone, "/")
    await phone.sees("open the Host link")
    yield


@asynccontextmanager
async def _privacy_at_home(voicewell: ServedAtHome, phone: HeldPhone) -> AsyncGenerator[None, None]:
    await opens(voicewell, phone, "/about/")
    await phone.sees("someone's own computer")
    yield


type _Opened = Callable[[HeldPhone], AbstractAsyncContextManager[OnPhones]]


def _on_the_website(moment: Callable[[ServedVoicewell, HeldPhone], AbstractAsyncContextManager[None]]) -> _Opened:
    @asynccontextmanager
    async def opened(phone: HeldPhone) -> AsyncGenerator[OnPhones, None]:
        async with served(0, []) as voicewell, moment(voicewell, phone):
            yield voicewell

    return opened


def _at_home(moment: Callable[[ServedAtHome, HeldPhone], AbstractAsyncContextManager[None]]) -> _Opened:
    @asynccontextmanager
    async def opened(phone: HeldPhone) -> AsyncGenerator[OnPhones, None]:
        async with served_at_home(0, [], kept_in=None) as voicewell, moment(voicewell, phone):
            yield voicewell

    return opened


MOMENTS: Mapping[str, _Opened] = {
    "Start": _on_the_website(_start),
    "Models": _on_the_website(_models),
    "Models with its Cards": _on_the_website(_models_with_cards),
    "Session ready": _on_the_website(_session_ready),
    "You're invited": _on_the_website(_invited),
    "In session": _on_the_website(_in_session),
    "Long session": _on_the_website(_long_session),
    "Scrolled up": _on_the_website(_scrolled_up),
    "Credits low": _on_the_website(_credits_low),
    "All rooms busy": _on_the_website(_all_rooms_busy),
    "Start failed": _on_the_website(_start_failed),
    "More Groups than fit": _on_the_website(_many_groups),
    "Account": _on_the_website(_account),
    "Voices": _on_the_website(_voices),
    "Start at home": _at_home(_start_at_home),
    "Signed out at home": _at_home(_signed_out_at_home),
    "Privacy at home": _at_home(_privacy_at_home),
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
        file = (
            PICTURES / phone.kind / ("-".join(re.findall(r"\w+", " ".join([moment, *taps, *names]).lower())) + ".png")
        )
        await phone.pictured(file)
        shown = await voicewell.shown_on(ANN)
        measurements = file.with_suffix(".json")
        measurements.write_text(json.dumps(shown.things, indent=1, ensure_ascii=False) + "\n")
        pictures.append(Pictured(file, measurements, shown))

    async with MOMENTS[moment](phone) as voicewell:
        for name in taps:
            await phone.taps(name)
        for to in scrolled:
            await phone.scrolls(to.words, to.place)
            await picture(to.place, to.words)
        if not scrolled:
            await picture()
    return pictures
