import asyncio
from collections.abc import Awaitable, Callable
from pathlib import Path
from types import MappingProxyType
from urllib.parse import quote

import pytest
from results import COULDNT_RUN

from voicewell.faked_voicewell.browser import BrowserPhone, DoesNotFillTheScreen, Engine, browser_phone
from voicewell.faked_voicewell.filling import Fault
from voicewell.faked_voicewell.held_phone import FromTheTab, NoPhone, NotOnTheScreen
from voicewell.faked_voicewell.moments import ANN, GROUP, MOMENTS, Scrolled, pictured
from voicewell.faked_voicewell.sessions import played

_CIRCLE_MOVES_PX = 14
_BROUGHT_INTO_VIEW_AND_TAPPED = "(one) => { one.scrollIntoView({ block: 'nearest' }); one.click(); }"
_LONG_PAGE = (
    '<!doctype html><meta name="viewport" content="width=device-width, viewport-fit=cover">'
    "<style>body { margin: 0; padding: 80px 20px 100px }</style>"
    f"<main>{'<p>Good morning everyone, shall we start?</p>' * 40}</main>"
)
_NEARS_ITS_END = """<script>
  const page = document.scrollingElement;
  const looks = () =>
    page.classList.toggle("nears-its-end", page.scrollHeight - innerHeight - page.scrollTop < 200);
  addEventListener("scroll", looks);
  looks();
</script>"""
_PINNED = "body::after { content: ''; position: fixed; left: 0; right: 0;"
_STOPS_SHORT = MappingProxyType(
    {
        "nothing": "",
        "strip below": f"{_PINNED} bottom: 0; height: 83px; background: white }}",
        "fade below": f"{_PINNED} bottom: 0; height: 83px; background: linear-gradient(#fff0, #fff) }}",
        "strip above": f"{_PINNED} top: 0; height: 59px; background: white }}",
        "tall strip above": f"{_PINNED} top: 0; height: 143px; background: white }}",
        "strip above that goes near the end": f"html:not(.nears-its-end) {_PINNED} top: 0; height: 59px; background: white }}",
        "strip below that comes near the end": f".nears-its-end {_PINNED} bottom: 0; height: 143px; background: white }}",
        "scrolling body": "html { height: 100%; overflow: hidden } body { box-sizing: border-box; height: 100%; overflow-y: auto }",
        "scrolling box": "html, body { box-sizing: border-box; height: 100%; overflow: hidden } main { height: 600px; overflow-y: auto }",
        "cut page": "html { overflow: hidden }",
        "cut box": "main { height: 600px; overflow: hidden }",
        "end hidden": "body { padding-bottom: 0 }",
        "end too high": "body { padding-bottom: 200px }",
    }
)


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


def test_a_page_that_stops_short_of_the_screens_edges_is_refused(engine: Engine, tmp_path: Path) -> None:
    async def refused(phone: BrowserPhone) -> dict[str, frozenset[Fault]]:
        faults = {}
        for name, breaks in _STOPS_SHORT.items():
            await phone.opens(f"data:text/html,{quote(f'{_LONG_PAGE}<style>{breaks}</style>{_NEARS_ITS_END}')}")
            try:
                await phone.pictured(tmp_path / f"{name}.png")
            except DoesNotFillTheScreen as short:
                faults[name] = short.faults
        return faults

    assert shown_on(engine, refused) == {
        "strip below": {"covered below"},
        "fade below": {"covered below"},
        "strip above": {"covered above"},
        "tall strip above": {"covered above"},
        "strip above that goes near the end": {"covered above"},
        "strip below that comes near the end": {"covered below", "end too high"},
        "scrolling body": {"scrolls inside"},
        "scrolling box": {"scrolls inside"},
        "cut page": {"cut off"},
        "cut box": {"cut off"},
        "end hidden": {"end hidden"},
        "end too high": {"end too high"},
    }


def test_the_lists_of_languages_and_groups_open(engine: Engine) -> None:
    async def listed(phone: BrowserPhone) -> list[set[str]]:
        opened = [
            await pictured("More Groups than fit", phone, taps=[], scrolled=[]),
            await pictured("Start", phone, taps=["English"], scrolled=[]),
            await pictured("You're invited", phone, taps=["English"], scrolled=[]),
        ]
        return [{thing["says"] for thing in one.shown.things} for (one,) in opened]

    groups, languages, guests_languages = shown_on(engine, listed)

    assert groups >= {"Family", "Work", "Neighbours", "Choir"}
    assert languages >= {"한국어", "Español"}
    assert guests_languages >= {"한국어", "Español"}


def test_a_button_below_the_screen_is_swiped_to_and_tapped(engine: Engine) -> None:
    async def started(phone: BrowserPhone) -> list[set[str]]:
        async with MOMENTS["Models with its Cards"](phone) as voicewell:
            before = await voicewell.shown_on(ANN)
            await phone.taps("Start session")
            await phone.sees("Join session")
            after = await voicewell.shown_on(ANN)
        return [{thing["says"] for thing in shown.things} for shown in (before, after)]

    before, after = shown_on(engine, started)

    assert "Start session" not in before
    assert "Copy link" in after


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


def test_a_language_chosen_while_the_menus_list_still_opens_leaves_nothing_drawn_over_the_menu(
    engine: Engine, tmp_path: Path
) -> None:
    async def looks_the_same_after(phone: BrowserPhone) -> bool:
        async with MOMENTS["In session"](phone):
            await phone.taps("Menu")
            title = phone.page.get_by_role("heading", name=GROUP)
            await phone.pictured(tmp_path / "before.png")
            before = await title.screenshot()
            for tapped in ("Language English", "한국어"):
                await phone.page.get_by_role("button", name=tapped, exact=True).evaluate(_BROUGHT_INTO_VIEW_AND_TAPPED)
            await phone.page.get_by_role("button", name="Language 한국어", exact=True).wait_for()
            await phone.pictured(tmp_path / "after.png")
            return before == await title.screenshot()

    assert shown_on(engine, looks_the_same_after)


def test_a_host_whose_phone_refuses_storage_holds_a_whole_session_with_a_guest(engine: Engine) -> None:
    session = shown_on(engine, lambda phone: played("A whole session as its Host", phone))

    signed_in, naming, inviting, talking, menu, receipt, reading_back = session.screens.values()
    assert "Start a session" in signed_in
    assert "Create" in naming
    assert "Copy link" in inviting
    assert "We're here." in talking
    assert "End session" in menu
    assert "Credits left" in receipt
    assert "Good morning." in reading_back
    assert session.other_phone.captions == ("[kor_Hang] GOOD MORNING.", "[kor_Hang] WE'RE HERE.")
    assert session.other_phone.screen.ended
    assert (session.gpus_rented, session.gpus_kept) == (1, 0)


def test_a_guest_gets_past_a_refused_mic_a_lost_session_and_a_blocked_google(engine: Engine) -> None:
    session = shown_on(engine, lambda phone: played("A whole session as a Guest", phone))

    invited, mic_refused, talking, connection_lost, ended, google_blocked, start = session.screens.values()
    assert "Book club" in invited
    assert "Turn on mic" in mic_refused
    assert "Good morning." in talking
    assert "Reconnecting" in connection_lost
    assert "Session ended" in ended
    assert "Try again" in google_blocked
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
