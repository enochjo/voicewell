import asyncio
import functools
import html
from base64 import b64encode
from collections.abc import Callable, Coroutine
from dataclasses import replace
from pathlib import Path

import httpx2

from voicewell.faked_voicewell.moments import KOREAN
from voicewell.faked_voicewell.served_at_home import ServedAtHome, served_at_home
from voicewell.faked_voicewell.someone import Someone, Started
from voicewell.hosting.groups import AccountId
from voicewell.hosting.page_asks import (
    FOLLOW_START,
    KEY_BYTES,
    MAKE_GROUP,
    SEE_ACCOUNT,
    START_SESSION,
    AccountShown,
    AllRoomsBusy,
    Ask,
    ByHostLink,
    FollowStart,
    Hosting,
    MakeGroup,
    Ready,
    Record,
    SeeAccount,
    SignedOut,
    SignInMark,
    StartSession,
)
from voicewell.own_machine.command import withdraw_the_host_link
from voicewell.own_machine.main import Outside, assembled
from voicewell.own_machine.network.fake import FakeNetwork
from voicewell.own_machine.reached import OnTheWifi
from voicewell.own_machine.terminal.fake import FakeTerminal
from voicewell.played_phone import Phone
from voicewell.session.listener.fake import FakeListener
from voicewell.session.messages import EndSession, NameVoice
from voicewell.shared.clock.adapter import SystemClock
from voicewell.shared.desk_link import HostKey, KeepVoice
from voicewell.shared.languages import LanguageCode
from voicewell.shared.translator import Haiku, NoTranslator, OpenAiCompatible, TranslatorChoice
from voicewell.shared.wire import read_exactly, written

_HOSTS_LANGUAGE: LanguageCode = "eng_Latn"
_MORNING = (("Ann", "good morning everyone"), ("Ann", "shall we start"))


def at_home(test: Callable[[Path], Coroutine[object, object, None]]) -> Callable[[Path], None]:
    @functools.wraps(test)
    def played(tmp_path: Path) -> None:
        asyncio.run(test(tmp_path))

    return played


def _host_of(voicewell: ServedAtHome) -> Someone:
    host = voicewell.someone("host")
    host.opens_the_host_link(voicewell.host_link)
    return host


async def _asked[Asked: Record, Answer: Record](
    voicewell: ServedAtHome, ask: Ask[Asked, Answer], asked: Asked
) -> Answer:
    async with httpx2.AsyncClient(base_url=voicewell.address) as web:
        read = read_exactly((await web.post(ask.path, content=written(asked))).text, ask.answers)
    assert read is not None
    return read


async def _names_known(voicewell: ServedAtHome) -> list[tuple[int, str]]:
    shown = await _asked(voicewell, SEE_ACCOUNT, SeeAccount(voicewell.machine.secret))
    assert isinstance(shown, AccountShown)
    return [(voice.group, voice.name) for voice in shown.voices]


async def _ends(phone: Phone) -> None:
    await phone.says(EndSession())
    await phone.sees_it_end()


async def _ann_is_remembered(voicewell: ServedAtHome, host: Someone, started: Started) -> None:
    async with host.joins(started.host_key, language=_HOSTS_LANGUAGE) as phone:
        await voicewell.says_at_once(_MORNING, phone)
        await phone.says(NameVoice(phone.screen.bubbles[0].id, "Ann", remember=True))
        while "Ann" not in phone.screen.names.values():
            await phone.is_told()
        await _ends(phone)


@at_home
async def test_whoever_opens_the_host_link_hosts_and_a_guest_reads_along_in_their_language(tmp_path: Path) -> None:
    async with served_at_home(0, [], kept_in=tmp_path) as voicewell:
        host = _host_of(voicewell)
        started = await host.starts(await host.makes("Family"))
        async with (
            host.joins(started.host_key, language=_HOSTS_LANGUAGE) as hosts,
            voicewell.someone("guest").joins(started.guest_key, language=KOREAN) as guests,
        ):
            await voicewell.says_at_once(_MORNING, hosts)
            await guests.reads("[kor_Hang] GOOD MORNING EVERYONE")
            await _ends(hosts)
            await guests.sees_it_end()

        assert hosts.captions == ("good morning everyone", "shall we start")
        assert guests.captions == ("[kor_Hang] GOOD MORNING EVERYONE", "[kor_Hang] SHALL WE START")


@at_home
async def test_the_privacy_page_names_whoever_the_words_go_to_and_tells_each_translator_apart(tmp_path: Path) -> None:
    pages = [
        await _privacy_page(tmp_path, translator)
        for translator in (
            Haiku("sk-ant-1"),
            OpenAiCompatible("https://llm.example.com/v1", "gemma", None),
            OpenAiCompatible("http://localhost:11434/v1", "gemma", None),
            NoTranslator(),
        )
    ]

    named = [[each for each in ("Anthropic", "llm.example.com") if each in page] for page in pages]
    assert named == [["Anthropic"], ["llm.example.com"], [], []]
    assert len(set(pages)) == len(pages)


async def _privacy_page(tmp_path: Path, translator: TranslatorChoice) -> str:
    clock = SystemClock()
    reached = OnTheWifi(tmp_path / "certificates", FakeNetwork("192.168.1.5"), clock, port=8443)
    page = tmp_path / "about/index.html"
    page.parent.mkdir(exist_ok=True)
    page.touch()
    machine = assembled(Outside(FakeListener([]), NoTranslator(), clock, reached, tmp_path, tmp_path), translator)

    async with httpx2.AsyncClient(
        transport=httpx2.ASGITransport(machine.web_app), base_url=reached.addresses[0]
    ) as web:
        return html.unescape((await web.get("/about/")).text)


@at_home
async def test_each_group_keeps_its_own_voices_through_a_restart(tmp_path: Path) -> None:
    async with served_at_home(0, [], kept_in=tmp_path) as voicewell:
        host = _host_of(voicewell)
        family, choir = await host.makes("Family"), await host.makes("Choir")
        await _ann_is_remembered(voicewell, host, await host.starts(family))
        link = voicewell.host_link.partition("#")[2]

    async with served_at_home(0, [], kept_in=tmp_path) as voicewell:
        assert voicewell.host_link.partition("#")[2] == link
        assert await _names_known(voicewell) == [(family.id, "Ann")]
        host = _host_of(voicewell)
        for group, knows_ann in ((family, True), (choir, False)):
            started = await host.starts(group)
            async with host.joins(started.host_key, language=_HOSTS_LANGUAGE) as phone:
                await voicewell.says_at_once(_MORNING, phone)
                await _ends(phone)
                assert ("Ann" in phone.screen.names.values()) == knows_ann, group.name


@at_home
async def test_a_voice_renamed_meanwhile_keeps_that_name_as_a_session_hears_more_of_it(tmp_path: Path) -> None:
    async with served_at_home(0, [], kept_in=tmp_path) as voicewell:
        host, groups = _host_of(voicewell), voicewell.machine.groups
        family = await host.makes("Family")
        await _ann_is_remembered(voicewell, host, await host.starts(family))
        started = await host.starts(family)
        async with host.joins(started.host_key, language=_HOSTS_LANGUAGE) as phone:
            (ann,) = groups.voices(family.id)
            groups.change_voice(family.id, KeepVoice(replace(ann.voice, name="Anna"), ann.version))
            await voicewell.says_at_once(_MORNING, phone)
            await _ends(phone)

        assert await _names_known(voicewell) == [(family.id, "Anna")]


@at_home
async def test_a_start_refused_names_the_group_whose_session_is_on(tmp_path: Path) -> None:
    async with served_at_home(0, [], kept_in=tmp_path) as voicewell:
        host = _host_of(voicewell)
        await host.starts(await host.makes("Family"))
        choir = await host.makes("Choir")
        host_key = HostKey(b64encode(b"B" * KEY_BYTES).decode())
        start = StartSession(voicewell.machine.secret, choir.id, host_key, None)
        busy = await _asked(voicewell, START_SESSION, start)

        assert isinstance(busy, AllRoomsBusy)
        assert "Family" in busy.why


@at_home
async def test_a_stranger_can_neither_host_nor_see_whose_voices_are_kept(tmp_path: Path) -> None:
    async with served_at_home(0, [], kept_in=tmp_path) as voicewell:
        host = _host_of(voicewell)
        started = await host.starts(await host.makes("Family"))
        asked = [
            await _asked(voicewell, SEE_ACCOUNT, SeeAccount(mark))
            for mark in (None, SignInMark(""), SignInMark("guess"), SignInMark(started.guest_key))
        ]
        made = await _asked(voicewell, MAKE_GROUP, MakeGroup(SignInMark("guess"), "Mine"))
        async with voicewell.someone("guest").joins(started.guest_key, language=_HOSTS_LANGUAGE) as phone:
            await phone.says(EndSession())
            await voicewell.says_at_once(_MORNING, phone)

        assert [*asked, made] == [SignedOut(ByHostLink())] * 5


@at_home
async def test_stopping_the_program_ends_the_session_for_everyone(tmp_path: Path) -> None:
    async with served_at_home(0, [], kept_in=tmp_path) as voicewell:
        host = _host_of(voicewell)
        started = await host.starts(await host.makes("Family"))
        async with host.joins(started.host_key, language=_HOSTS_LANGUAGE) as phone, asyncio.TaskGroup() as together:
            together.create_task(voicewell.machine.sessions.stop())
            await phone.sees_it_end()

        assert phone.screen.ended


@at_home
async def test_the_page_reaches_only_this_machine_and_its_warning_can_be_clicked_through(tmp_path: Path) -> None:
    async with served_at_home(0, [], kept_in=tmp_path) as voicewell, httpx2.AsyncClient() as web:
        page, about, same = [
            await web.get(f"{voicewell.address}{path}") for path in ("/", "/about/", "/about/index.html")
        ]

        assert "strict-transport-security" not in page.headers
        assert "google" not in page.headers["content-security-policy"]
        assert about.status_code == httpx2.codes.OK
        assert "Credits" not in about.text
        assert same.text == about.text


@at_home
async def test_a_new_host_link_shuts_out_whoever_holds_the_old_one(tmp_path: Path) -> None:
    async with served_at_home(0, [], kept_in=tmp_path) as voicewell:
        old = voicewell.machine.secret
        family = await _host_of(voicewell).makes("Family")

    withdraw_the_host_link(tmp_path, FakeTerminal([]))

    async with served_at_home(0, [], kept_in=tmp_path) as voicewell:
        assert await _asked(voicewell, SEE_ACCOUNT, SeeAccount(old)) == SignedOut(ByHostLink())
        shown = await _asked(voicewell, SEE_ACCOUNT, SeeAccount(voicewell.machine.secret))
        assert isinstance(shown, AccountShown)
        assert shown.groups == (family,)


@at_home
async def test_a_phone_is_led_to_its_session_at_the_address_it_came_by(tmp_path: Path) -> None:
    network = FakeNetwork("192.168.1.5", "10.0.0.7")
    clock = SystemClock()
    reached = OnTheWifi(tmp_path / "certificates", network, clock, port=8443)
    machine = assembled(Outside(FakeListener([]), NoTranslator(), clock, reached, tmp_path, tmp_path), NoTranslator())
    group = machine.groups.make(AccountId(1), "Family")
    host_key = HostKey(b64encode(b"A" * KEY_BYTES).decode())
    assert isinstance(machine.sessions.start(group, host_key), Hosting)

    led_to = {}
    for address in (*reached.addresses, "https://voicewell.test"):
        async with httpx2.AsyncClient(transport=httpx2.ASGITransport(machine.web_app), base_url=address) as web:
            answer = (await web.post(FOLLOW_START.path, content=written(FollowStart(host_key)))).text
        ready = read_exactly(answer, FOLLOW_START.answers)
        assert isinstance(ready, Ready)
        led_to[address] = ready.address
    await machine.sessions.stop()

    assert led_to == {
        "https://192.168.1.5:8443": "https://192.168.1.5:8443",
        "https://10.0.0.7:8443": "https://10.0.0.7:8443",
        "https://voicewell.test": "https://192.168.1.5:8443",
    }
