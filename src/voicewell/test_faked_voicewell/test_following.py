from dataclasses import replace

from voicewell.faked_voicewell.held_phone import CLOCK_HIGH, HIGH
from voicewell.session.messages import plain, sure
from voicewell.test_faked_voicewell.conversing import (
    LAST,
    NEXT,
    ROUNDED_PX,
    Conversation,
    Followed,
    Watched,
    bubbles_in_view,
    counts,
    grew,
    hidden_px,
    jumped_px,
    over,
    says,
    strayed_px,
)

_EARLY = 3
_SCROLLS_BY = """(by) => scrollBy({ top: by, behavior: "instant" })"""


def test_however_fast_people_talk_the_newest_words_stay_in_view(followed: Followed) -> None:
    said = [says(number, more=more) for number in range(NEXT, 30) for more in range(4)]

    async def talk(conversation: Conversation) -> dict[str, Watched]:
        return {"fast talk": await conversation.watched(said, every=0.05)}

    watched = followed(talk)

    before, after = watched["fast talk"][0], watched["fast talk"][-1]
    assert (max(before.bubbles), max(after.bubbles)) == (LAST, 29)
    assert over(0, hidden_px, watched) == {}
    assert abs(after.newest.bottom - before.newest.bottom) <= ROUNDED_PX


def test_new_words_glide_into_view_and_never_jump(followed: Followed) -> None:
    said = {
        "a new Bubble": says(NEXT, more=0),
        "it gains a line": says(NEXT, more=1),
        "it gains more": says(NEXT, more=2),
        "it gains still more": says(NEXT, more=3),
        "it loses them": says(NEXT, more=0),
        "a long Bubble after that": says(21, more=3),
    }
    corrected = replace(says(21, more=3), caption=sure(plain(says(21, more=3).caption).replace("little", "lot")))

    async def talk(conversation: Conversation) -> dict[str, Watched]:
        watched = await conversation.watched_in_turn({**said, "one word of it is corrected": corrected})
        await conversation.phone.sees("It says a lot more")
        return watched

    watched = followed(talk)

    assert [grew(watched[name], bubble.id) for name, bubble in said.items()] == [0, 1, 1, 1, -1, 0]
    assert [max(watched[name][-1].bubbles) for name in said] == [20, 20, 20, 20, 20, 21]
    wrong = {"hidden": over(0, hidden_px, watched), "jumped": over(0, jumped_px, watched)}
    assert wrong == {"hidden": {}, "jumped": {}}


def test_a_reader_who_scrolled_up_keeps_their_place(followed: Followed) -> None:
    said = {
        "a new Bubble": says(NEXT, more=3),
        "one above gains a line": says(_EARLY, more=1),
        "one above loses a line": says(_EARLY, more=0),
        "one below gains a line": says(LAST, more=1),
        "one below loses a line": says(LAST, more=0),
    }

    async def read(conversation: Conversation) -> dict[str, Watched]:
        await conversation.phone.swipes_down()
        return await conversation.watched_in_turn(said)

    watched = followed(read)

    in_view = bubbles_in_view(watched["a new Bubble"][0])
    assert _EARLY < min(in_view) < max(in_view) < LAST
    assert max(watched["a new Bubble"][-1].bubbles) == NEXT
    assert [grew(watched[name], bubble.id) for name, bubble in said.items()] == [0, 1, -1, 1, -1]
    assert over(ROUNDED_PX, lambda one: strayed_px(one, in_view), watched) == {}


def test_what_can_be_read_stays_while_a_bubble_behind_the_clock_changes_height(followed: Followed) -> None:
    behind = 8
    said = {"it gains lines": says(behind, more=3), "it loses them": says(behind, more=0)}

    async def read(conversation: Conversation) -> dict[str, Watched]:
        await conversation.phone.swipes_down()
        frame = (await conversation.watched([], every=0))[-1]
        await conversation.phone.page.evaluate(_SCROLLS_BY, frame.bubbles[behind].bottom - CLOCK_HIGH / 2)
        await conversation.watched([], every=0)
        return await conversation.watched_in_turn(said)

    watched = followed(read)

    before = watched["it gains lines"][0].bubbles[behind]
    assert 0 < before.bottom < CLOCK_HIGH
    assert [grew(watched[name], behind) for name in said] == [1, -1]
    strayed = over(ROUNDED_PX, lambda one: strayed_px(one, {behind + 1, behind + 2}), watched)
    assert strayed == {}


def test_a_reader_partway_into_a_long_bubble_keeps_their_words_as_the_phone_turns_and_turns_back(
    followed: Followed,
) -> None:
    long = [counts(_EARLY, up_to=words) for words in (30, 60, 120, 240)]

    async def turns(conversation: Conversation) -> dict[str, Watched]:
        phone = conversation.phone
        strayed: dict[int, tuple[int, int]] = {}
        await phone.swipes_down()
        for bubble in long:
            frame = (await conversation.watched([bubble], every=0))[-1].bubbles[_EARLY]
            await phone.page.evaluate(_SCROLLS_BY, (frame.top + frame.bottom) / 2 - CLOCK_HIGH)
            await conversation.watched([], every=0)
            upright = await conversation.words_of(bubble)
            read = next(word for word, top in upright.items() if top >= CLOCK_HIGH)
            await phone.turns("on its side")
            await conversation.watched([], every=0)
            on_its_side = await conversation.words_of(bubble)
            await phone.turns("upright")
            await conversation.watched([], every=0)
            back = await conversation.words_of(bubble)
            by = (round(on_its_side[read] - (upright[read] - CLOCK_HIGH)), round(back[read] - upright[read]))
            strayed[round(frame.high)] = by
        assert {high: by for high, by in strayed.items() if max(map(abs, by)) > ROUNDED_PX} == {}
        return {}

    followed(turns)


def test_following_goes_on_once_the_reader_scrolls_back_to_the_end(followed: Followed) -> None:
    async def goes_back(conversation: Conversation) -> dict[str, Watched]:
        await conversation.phone.swipes_down()
        reading = await conversation.watched([], every=0)
        assert LAST not in bubbles_in_view(reading[-1])
        await conversation.phone.swipes(HIGH)
        return await conversation.watched_in_turn({"a new Bubble": says(NEXT, more=3)})

    watched = followed(goes_back)

    assert NEXT in bubbles_in_view(watched["a new Bubble"][-1])
    assert over(0, hidden_px, watched) == {}
