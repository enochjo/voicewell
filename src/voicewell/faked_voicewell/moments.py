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
from voicewell.faked_voicewell.what_is_said import SAID, SAID_AT_LENGTH, THEN_SAID
from voicewell.gpus import Card
from voicewell.hosting.groups import Group
from voicewell.shared.desk_link import GuestKey
from voicewell.shared.languages import LanguageCode

ANN = "ann"
GROUP = "Book club"
KOREAN: LanguageCode = "kor_Hang"
_ENGLISH: LanguageCode = "eng_Latn"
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
_REMEMBERED: Mapping[str, Sequence[str]] = {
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
        await phone.sees("Cheapest of 15 cards")
        yield


@asynccontextmanager
async def _models_with_cards(voicewell: ServedVoicewell, phone: HeldPhone) -> AsyncGenerator[None, None]:
    async with _models(voicewell, phone):
        await phone.taps("Cheapest of 15 cards from $0.24/hr")
        await phone.sees("RTX PRO 5000")
        yield


@asynccontextmanager
async def _session_ready(voicewell: ServedVoicewell, phone: HeldPhone) -> AsyncGenerator[None, None]:
    async with _start(voicewell, phone):
        await phone.taps("Start session")
        await phone.sees("Join session")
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
        async with voicewell.someone("bob").joins(key, language=_ENGLISH) as bobs_phone:
            await voicewell.says_at_once(SAID, bobs_phone)
            await phone.sees(SAID[-1][1])
            yield


@asynccontextmanager
async def _long_session(voicewell: ServedVoicewell, phone: HeldPhone) -> AsyncGenerator[None, None]:
    host = voicewell.someone("host")
    await host.signs_in()
    started = await host.starts(await host.makes(GROUP))
    async with host.joins(started.host_key, language=_ENGLISH) as hosts_phone:
        await voicewell.says_at_once(SAID_AT_LENGTH, hosts_phone)
        await opens(voicewell, phone, f"/#key={started.guest_key}")
        await phone.taps("Join session")
        await phone.sees(SAID_AT_LENGTH[-1][1])
        await phone.taps("Name Voice 1")
        await phone.taps("Name")
        await phone.types("Ann")
        await phone.taps("Save")
        await voicewell.says_at_once(THEN_SAID, hosts_phone)
        await phone.sees(THEN_SAID[-1][1])
        yield


@asynccontextmanager
async def _scrolled_up(voicewell: ServedVoicewell, phone: HeldPhone) -> AsyncGenerator[None, None]:
    async with _long_session(voicewell, phone):
        await phone.swipes_down()
        await phone.sees("Latest")
        yield


@asynccontextmanager
async def _credits_low(voicewell: ServedVoicewell, phone: HeldPhone) -> AsyncGenerator[None, None]:
    voicewell.stripe.test_mode = False
    voicewell.runpod.offers(_CARD)
    async with _in_session(voicewell, phone):
        voicewell.owner_runs("take-back", email_of(ANN), str(GIFT - _LEFT), "to run low")
        await phone.sees_within(90, "Buy Credits")
        yield


@asynccontextmanager
async def _start_failed(voicewell: ServedVoicewell, phone: HeldPhone) -> AsyncGenerator[None, None]:
    voicewell.runpod.has_free(lambda _card: False)
    async with _start(voicewell, phone):
        await phone.taps("Start session")
        await phone.sees("No GPU available.")
        yield


@asynccontextmanager
async def _many_groups(voicewell: ServedVoicewell, phone: HeldPhone) -> AsyncGenerator[None, None]:
    await _has_groups(voicewell, *_MANY_GROUPS)
    await signs_in(voicewell, phone)
    await phone.taps(_MANY_GROUPS[0])
    await phone.sees("Create Group")
    yield


@asynccontextmanager
async def _group_panel(voicewell: ServedVoicewell, phone: HeldPhone) -> AsyncGenerator[None, None]:
    tennis, *_ = await _has_groups(voicewell, "Tennis", "Film night", GROUP, "Family", "Neighbours", "Choir")
    ann = voicewell.someone(ANN)
    await ann.signs_in()
    started = await ann.starts(tennis)
    for name in ("ida", "bob"):
        member = voicewell.someone(name)
        await member.signs_in()
        await member.becomes_a_member(started.guest_key)
    await signs_in(voicewell, phone)
    await phone.taps(tennis.name)
    await phone.sees("Switch to")
    await phone.sees("Remove ida")
    yield


@asynccontextmanager
async def _naming_a_group(voicewell: ServedVoicewell, phone: HeldPhone) -> AsyncGenerator[None, None]:
    async with _start(voicewell, phone):
        await phone.taps(GROUP)
        await phone.taps("Create Group")
        await phone.sees("Create a Group called")
        yield


@asynccontextmanager
async def _groups_remember(voicewell: ServedVoicewell, phone: HeldPhone, *groups: str) -> AsyncGenerator[None, None]:
    for group in await _has_groups(voicewell, *groups):
        voicewell.remembers(group, _REMEMBERED[group.name])
    await signs_in(voicewell, phone)
    await phone.taps(f"Account, ${GIFT}")
    yield


@asynccontextmanager
async def _remembered_people(voicewell: ServedVoicewell, phone: HeldPhone) -> AsyncGenerator[None, None]:
    async with _groups_remember(voicewell, phone, *_REMEMBERED):
        await phone.taps("Remembered people")
        await phone.sees("Delete Bob")
        yield


@asynccontextmanager
async def _which_one_is_you(voicewell: ServedVoicewell, phone: HeldPhone) -> AsyncGenerator[None, None]:
    async with _groups_remember(voicewell, phone, GROUP):
        await phone.taps("Delete Account")
        await phone.taps("Bob")
        yield


@asynccontextmanager
async def _which_ones_are_you(voicewell: ServedVoicewell, phone: HeldPhone) -> AsyncGenerator[None, None]:
    async with _groups_remember(voicewell, phone, *_REMEMBERED):
        await phone.taps("Delete Account")
        await phone.sees("Which one is you?")
        yield


@asynccontextmanager
async def _account(voicewell: ServedVoicewell, phone: HeldPhone) -> AsyncGenerator[None, None]:
    voicewell.stripe.test_mode = False
    ann = voicewell.someone(ANN)
    await ann.signs_in()
    started = await ann.starts(await ann.makes(GROUP))
    async with ann.joins(started.host_key, language=_ENGLISH):
        await ann.ends(started)
    await voicewell.is_paid_at(await ann.opens_checkout(1))
    await signs_in(voicewell, phone)
    await phone.taps(f"Account, ${GIFT + _BOUGHT}")
    await phone.sees("Latest receipt")
    yield


@asynccontextmanager
async def _credits_open(voicewell: ServedVoicewell, phone: HeldPhone) -> AsyncGenerator[None, None]:
    async with _account(voicewell, phone):
        await phone.taps(f"Credits ${GIFT + _BOUGHT}")
        await phone.sees(f"Refund ${_BOUGHT}")
        yield


@asynccontextmanager
async def _confirming_a_refund(voicewell: ServedVoicewell, phone: HeldPhone) -> AsyncGenerator[None, None]:
    async with _credits_open(voicewell, phone):
        await phone.taps(f"Refund ${_BOUGHT}")
        await phone.sees(f"Confirm refund of ${_BOUGHT}")
        yield


async def _has_groups(voicewell: ServedVoicewell, *names: str) -> list[Group]:
    ann = voicewell.someone(ANN)
    await ann.signs_in()
    return [await ann.makes(name) for name in names]


@asynccontextmanager
async def _start_at_home(voicewell: ServedAtHome, phone: HeldPhone) -> AsyncGenerator[None, None]:
    ann = voicewell.someone(ANN)
    ann.opens_the_host_link(voicewell.host_link)
    voicewell.remembers(await ann.makes(GROUP), _REMEMBERED[GROUP])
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
    "Start failed": _on_the_website(_start_failed),
    "Group panel": _on_the_website(_group_panel),
    "More Groups than fit": _on_the_website(_many_groups),
    "Naming a Group": _on_the_website(_naming_a_group),
    "Account": _on_the_website(_account),
    "Credits open": _on_the_website(_credits_open),
    "Confirming a refund": _on_the_website(_confirming_a_refund),
    "Remembered people": _on_the_website(_remembered_people),
    "Which one is you": _on_the_website(_which_one_is_you),
    "Which one is you, in two Groups": _on_the_website(_which_ones_are_you),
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
