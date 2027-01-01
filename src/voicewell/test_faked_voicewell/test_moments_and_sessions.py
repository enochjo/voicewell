import asyncio
from collections.abc import Awaitable, Callable, Mapping

import pytest
from results import COULDNT_RUN

from voicewell.faked_voicewell.browser import BrowserPhone, Engine, browser_phone
from voicewell.faked_voicewell.held_phone import NoPhone, NotOnTheScreen
from voicewell.faked_voicewell.moments import ANN, MOMENTS, opens, pictured
from voicewell.faked_voicewell.served_at_home import served_at_home
from voicewell.faked_voicewell.sessions import Played, played

_HELD_IN: Mapping[str, Engine] = {"A whole session as its Host": "webkit", "A whole session as a Guest": "chromium"}

type _WholeSessions = Mapping[str, Played | BaseException]


@pytest.fixture(scope="module")
def whole_sessions() -> _WholeSessions:
    async def on(engine: Engine, whole: str) -> Played:
        async with browser_phone(engine, dots_per_px=3) as phone:
            return await played(whole, phone)

    async def side_by_side() -> list[Played | BaseException]:
        return await asyncio.gather(*(on(engine, whole) for whole, engine in _HELD_IN.items()), return_exceptions=True)

    return dict(zip(_HELD_IN, asyncio.run(side_by_side()), strict=True))


def went_well(session: Played | BaseException) -> Played:
    match session:
        case NoPhone() as told:
            pytest.exit(str(told), returncode=COULDNT_RUN)
        case BaseException() as failed:
            raise failed
        case Played():
            return session


def shown_on[Done](engine: Engine, does: Callable[[BrowserPhone], Awaitable[Done]]) -> Done:
    async def done() -> Done:
        async with browser_phone(engine, dots_per_px=3) as phone:
            return await does(phone)

    try:
        return asyncio.run(done())
    except NoPhone as told:
        pytest.exit(str(told), returncode=COULDNT_RUN)


def test_every_moment_opens_and_fills_the_screen(engine: Engine) -> None:
    async def opened(moment: str) -> None:
        async with browser_phone(engine, dots_per_px=3) as phone:
            await pictured(moment, phone, taps=[], scrolled=[])

    async def all_at_once(_: BrowserPhone) -> list[BaseException | None]:
        return await asyncio.gather(*(opened(moment) for moment in MOMENTS), return_exceptions=True)

    went = shown_on(engine, all_at_once)

    assert {moment: wrong for moment, wrong in zip(MOMENTS, went, strict=True) if wrong is not None} == {}


def test_words_folded_away_in_a_shut_panel_are_not_seen(engine: Engine) -> None:
    async def shuts_the_panel(phone: BrowserPhone) -> None:
        async with MOMENTS["Group panel"](phone):
            await phone.sees("Leave Group")
            await phone.taps("Tennis")
            await phone.sees("Meta Omnilingual")
            with pytest.raises(NotOnTheScreen):
                await phone.sees_within(1, "Leave Group")
            await phone.loses("Leave Group")

    shown_on(engine, shuts_the_panel)


def test_an_invite_link_opens_in_a_tab_that_shows_start(engine: Engine) -> None:
    async def follows_it(phone: BrowserPhone) -> str:
        async with MOMENTS["Start"](phone) as voicewell:
            host = voicewell.someone("host")
            await host.signs_in()
            started = await host.starts(await host.makes("Chess club"))
            await phone.opens(f"{voicewell.address}/#key={started.guest_key}")
            await phone.sees("Chess club")
            return await phone.page.get_by_role("heading").inner_text()

    assert shown_on(engine, follows_it).split() == ["Join", "Chess", "club"]


def test_the_host_link_opens_in_a_tab_that_is_signed_out(engine: Engine) -> None:
    async def follows_it(phone: BrowserPhone) -> str:
        async with served_at_home(0, [], kept_in=None) as voicewell:
            ann = voicewell.someone(ANN)
            ann.opens_the_host_link(voicewell.host_link)
            await ann.makes("Chess club")
            await opens(voicewell, phone, "/")
            await phone.sees("open the Host link")
            await phone.opens(voicewell.host_link)
            await phone.sees("Chess club")
            return await phone.page.get_by_role("heading").inner_text()

    assert shown_on(engine, follows_it).split() == ["Start", "a", "session", "with", "Chess", "club"]


def test_a_host_whose_phone_refuses_storage_holds_a_whole_session_with_a_guest(whole_sessions: _WholeSessions) -> None:
    session = went_well(whole_sessions["A whole session as its Host"])

    assert session.other_phone.captions == ("[kor_Hang] GOOD MORNING.", "[kor_Hang] WE'RE HERE.")
    assert session.other_phone.screen.ended
    assert (session.gpus_rented, session.gpus_kept) == (1, 0)


def test_a_guest_gets_past_a_refused_mic_a_lost_session_and_a_blocked_google(whole_sessions: _WholeSessions) -> None:
    session = went_well(whole_sessions["A whole session as a Guest"])

    assert "[kor_Hang] GOOD MORNING." in session.other_phone.captions
    assert session.other_phone.screen.ended
    assert (session.gpus_rented, session.gpus_kept) == (1, 0)
