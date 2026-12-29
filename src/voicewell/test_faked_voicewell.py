import asyncio
from collections.abc import Awaitable, Callable
from pathlib import Path
from urllib.parse import quote

import pytest
from results import COULDNT_RUN

from voicewell.faked_voicewell.browser import ENGINES, BrowserPhone, DoesNotFillTheScreen, Engine, browser_phone
from voicewell.faked_voicewell.held_phone import FromTheTab, NoPhone
from voicewell.faked_voicewell.moments import MOMENTS, Scrolled, pictured
from voicewell.faked_voicewell.sessions import SESSIONS, played

MEMORY_MB = 5000
_CIRCLE_MOVES_PX = 14
_LONG_PAGE = (
    '<!doctype html><meta name="viewport" content="width=device-width, viewport-fit=cover">'
    "<style>body { margin: 0; padding: 80px 20px 100px }</style>"
    f"<main>{'<p>Good morning everyone, shall we start?</p>' * 40}</main>"
)
_PINNED = "body::after { content: ''; position: fixed; left: 0; right: 0;"


@pytest.fixture(scope="session", params=ENGINES)
def engine(request: pytest.FixtureRequest) -> Engine:
    named: Engine = request.param
    return named


def shown_on[Done](engine: Engine, does: Callable[[BrowserPhone], Awaitable[Done]]) -> Done:
    async def done() -> Done:
        async with browser_phone(engine) as phone:
            return await does(phone)

    try:
        return asyncio.run(done())
    except NoPhone as told:
        pytest.exit(str(told), returncode=COULDNT_RUN)


def test_every_moment_opens_and_fills_the_screen(engine: Engine) -> None:
    async def opened(moment: str) -> None:
        async with browser_phone(engine) as phone:
            await pictured(moment, phone, taps=[], scrolled=[])

    async def all_at_once(_: BrowserPhone) -> list[BaseException | None]:
        return await asyncio.gather(*(opened(moment) for moment in MOMENTS), return_exceptions=True)

    went = shown_on(engine, all_at_once)

    assert {moment: wrong for moment, wrong in zip(MOMENTS, went, strict=True) if wrong is not None} == {}


def test_the_owner_can_ask_github_for_each_moment_and_session_on_the_iphone() -> None:
    offered = Path(".github/workflows/iphone.yml").read_text(encoding="utf-8")

    assert [name for name in ("all", *MOMENTS, *SESSIONS) if f"          - {name}\n" not in offered] == []


@pytest.mark.parametrize(
    ("fault", "told"),
    [
        (f"{_PINNED} bottom: 0; height: 83px; background: white }}", "under Safari's controls"),
        (f"{_PINNED} bottom: 0; height: 83px; background: linear-gradient(#fff0, #fff) }}", "under Safari's controls"),
        (f"{_PINNED} top: 0; height: 59px; background: white }}", "under the clock"),
        ("html, body { height: 100%; overflow: hidden } main { height: 700px; overflow-y: auto }", "inside itself"),
        ("body { padding-bottom: 0 }", "still behind Safari's controls"),
        ("body { padding-bottom: 200px }", "above Safari's controls"),
    ],
)
def test_a_page_that_stops_short_of_the_screens_edges_is_refused(
    engine: Engine, tmp_path: Path, *, fault: str, told: str
) -> None:
    async def pictures(phone: BrowserPhone) -> None:
        await phone.opens(f"data:text/html,{quote(_LONG_PAGE)}")
        await phone.pictured(tmp_path / "whole.png")
        await phone.opens(f"data:text/html,{quote(f'{_LONG_PAGE}<style>{fault}</style>')}")
        with pytest.raises(DoesNotFillTheScreen, match=told):
            await phone.pictured(tmp_path / "short.png")

    shown_on(engine, pictures)


def test_a_host_whose_phone_refuses_storage_holds_a_whole_session_with_a_guest(engine: Engine) -> None:
    session = shown_on(engine, lambda phone: played("A whole session as its Host", phone))

    signed_in, naming, inviting, talking, menu, receipt, reading_back = session.screens.values()
    assert "Start a session" in signed_in
    assert "Create" in naming
    assert "Copy link" in inviting
    assert "We're here." in talking
    assert "End session" in menu
    assert "receipt" in receipt
    assert "Good morning." in reading_back
    assert session.other_phone.captions == ("[kor_Hang] GOOD MORNING.", "[kor_Hang] WE'RE HERE.")
    assert session.other_phone.screen.ended
    assert (session.gpus_rented, session.gpus_kept) == (1, 0)


def test_a_guest_gets_past_a_refused_mic_a_lost_session_and_a_blocked_google(engine: Engine) -> None:
    session = shown_on(engine, lambda phone: played("A whole session as a Guest", phone))

    invited, mic_refused, talking, connection_lost, ended, google_blocked, start = session.screens.values()
    assert "Book club" in invited
    assert "isn't allowed to use the mic" in mic_refused
    assert "Good morning." in talking
    assert "Connection lost" in connection_lost
    assert "has ended" in ended
    assert "couldn't load" in google_blocked
    assert "Start a session" in start
    assert "[kor_Hang] GOOD MORNING." in session.other_phone.captions
    assert session.other_phone.screen.ended
    assert (session.gpus_rented, session.gpus_kept) == (1, 0)


def test_beside_the_menus_tab_a_named_and_an_unnamed_voices_circle_move_alike_and_words_keep_their_lines(
    engine: Engine,
) -> None:
    messages = ("Although the translation", "Wonderful, because", "That silence")
    places: tuple[FromTheTab, ...] = ("far-from", "near", "beside")
    scrolled = [Scrolled(place, message) for message in messages for place in places]
    pictures = shown_on(engine, lambda phone: pictured("Long session", phone, taps=[], scrolled=scrolled))

    lines: dict[str, list[list[float]]] = {message: [] for message in messages}
    circles: dict[str, list[float]] = {message: [] for message in messages[:2]}
    for to, picture in zip(scrolled, pictures, strict=True):
        message, shown = to.words, picture.shown
        words = next(one for one in shown.things if one["kind"] == "words" and one["says"].startswith(message))
        tab = next(thing for thing in shown.things if thing["says"] == "Menu")
        least, most = {"far-from": (200, 320), "near": (60, 140), "beside": (-20, 20)}[to.place]
        assert least <= words["top"] - (tab["top"] + tab["bottom"]) / 2 <= most
        assert min(words["lines"]) > 0
        lines[message].append(words["lines"])
        if message in circles:
            above = [one for one in shown.things if one["says"].startswith("Name ") and one["top"] < words["top"]]
            circles[message].append(max(above, key=lambda one: one["top"])["left"])
    for far, near, beside in lines.values():
        assert far == near == beside
    for rests, partly_drawn_in, drawn_in in circles.values():
        assert rests > partly_drawn_in > drawn_in
        assert round(rests - drawn_in) == _CIRCLE_MOVES_PX
