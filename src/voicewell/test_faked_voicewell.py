from collections.abc import Awaitable, Callable

import pytest
from results import COULDNT_RUN

from voicewell.faked_voicewell.iphone import FromTheTab, IPhone, NoIPhone, on_the_iphone
from voicewell.faked_voicewell.moments import Scrolled, pictured
from voicewell.faked_voicewell.sessions import played

MEMORY_MB = 400
_CIRCLE_MOVES_PX = 14


def shown_on_the_iphone[Done](does: Callable[[IPhone], Awaitable[Done]]) -> Done:
    try:
        return on_the_iphone(does)
    except NoIPhone as told:
        pytest.exit(str(told), returncode=COULDNT_RUN)


def test_a_host_whose_iphone_refuses_storage_holds_a_whole_session_with_a_guest() -> None:
    session = shown_on_the_iphone(lambda iphone: played("A whole session as its Host", iphone))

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


def test_a_guest_on_the_iphone_gets_past_a_refused_mic_a_lost_session_and_a_blocked_google() -> None:
    session = shown_on_the_iphone(lambda iphone: played("A whole session as a Guest", iphone))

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


def test_beside_the_menus_tab_a_named_and_an_unnamed_voices_circle_move_alike_and_words_keep_their_lines() -> None:
    messages = ("Although the translation", "Wonderful, because", "That silence")
    places: tuple[FromTheTab, ...] = ("far-from", "near", "beside")
    scrolled = [Scrolled(place, message) for message in messages for place in places]
    pictures = shown_on_the_iphone(lambda iphone: pictured("Long session", iphone, taps=[], scrolled=scrolled))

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
