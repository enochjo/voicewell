from voicewell.on_the_mac.iphone import on_the_iphone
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


def test_a_long_session_can_be_read_far_from_near_and_beside_the_menus_tab() -> None:
    message = "although the translation"
    pictures = on_the_iphone(
        lambda iphone: pictured(
            "Long session", iphone, [], [("far-from", message), ("near", message), ("beside", message)]
        )
    )

    far, near, beside = ({thing["says"]: thing for thing in shown.things} for shown in pictures.values())
    for things, least, most in ((far, 200, 320), (near, 60, 140), (beside, -20, 20)):
        words = next(thing for says, thing in things.items() if says.startswith(message))
        tab = things["Menu"]
        assert least <= words["top"] - (tab["top"] + tab["bottom"]) / 2 <= most
        assert len(words["lines"]) > 1
        assert min(words["lines"]) > 0
    assert "Name Ann" in beside
    assert "Name Voice 2" in beside
