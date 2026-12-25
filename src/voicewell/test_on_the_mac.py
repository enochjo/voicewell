from voicewell.on_the_mac.iphone import FromTheTab, on_the_iphone
from voicewell.on_the_mac.moments import pictured
from voicewell.on_the_mac.sessions import played

MEMORY_MB = 400


def test_a_host_whose_iphone_refuses_storage_holds_a_whole_session_with_a_guest() -> None:
    session = on_the_iphone(lambda iphone: played("A whole session as its Host", iphone))

    signed_in, naming, inviting, talking, menu, receipt, reading_back = session.screens.values()
    assert "Start a session with" in signed_in
    assert "Create" in naming
    assert "Copy link" in inviting
    assert "Someone joined, speaking 한국어. It is now translated." in talking
    assert "good morning." in talking
    assert "we're here." in talking
    assert "Book club" in menu
    assert "End session" in menu
    assert "Here's your receipt." in receipt
    assert "$5.00" in receipt
    assert "good morning." in reading_back
    assert session.other_phone.bubbles == ("[kor_Hang] GOOD MORNING.", "[kor_Hang] WE'RE HERE.")
    assert session.other_phone.ended
    assert (session.gpus_rented, session.gpus_kept) == (1, 0)


def test_a_guest_on_the_iphone_joins_a_session_loses_it_gets_back_and_goes_on_to_start() -> None:
    session = on_the_iphone(lambda iphone: played("A whole session as a Guest", iphone))

    invited, talking, connection_lost, ended, start = session.screens.values()
    assert "Book club" in invited
    assert "good morning." in talking
    assert "Connection lost. Reconnecting." in connection_lost
    assert "we're here." in ended
    assert "The session has ended." in ended
    assert "Start a session with" in start
    assert "Book club" in start
    assert "[kor_Hang] GOOD MORNING." in session.other_phone.bubbles
    assert session.other_phone.ended
    assert (session.gpus_rented, session.gpus_kept) == (1, 0)


def test_beside_the_menus_tab_a_named_and_an_unnamed_voices_circle_move_alike_and_words_keep_their_lines() -> None:
    messages = ("although the translation", "wonderful, because", "that silence")
    places: tuple[FromTheTab, ...] = ("far-from", "near", "beside")
    scrolled = [(place, message) for message in messages for place in places]
    pictures = on_the_iphone(lambda iphone: pictured("Long session", iphone, [], scrolled))

    lines: dict[str, list[list[float]]] = {message: [] for message in messages}
    circles: dict[str, list[float]] = {message: [] for message in messages[:2]}
    for (place, message), picture in zip(scrolled, pictures, strict=True):
        shown = picture.shown
        words = next(one for one in shown.things if one["kind"] == "words" and one["says"].startswith(message))
        tab = next(thing for thing in shown.things if thing["says"] == "Menu")
        least, most = {"far-from": (200, 320), "near": (60, 140), "beside": (-20, 20)}[place]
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
        assert round(rests - drawn_in) == 14
