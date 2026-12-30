import asyncio
from collections.abc import Sequence
from dataclasses import replace
from functools import partial

from playwright.async_api import Locator, expect

from voicewell.faked_voicewell.finger import drags
from voicewell.faked_voicewell.held_phone import CONTROLS_HIGH, HIGH
from voicewell.session.ids import TurnId
from voicewell.session.messages import BubbleGone, HostsCredits, SessionEnded, ToPhone
from voicewell.test_faked_voicewell.conversing import (
    A_WORD_SECONDS,
    LAST,
    NEXT,
    ROUNDED_PX,
    Conversation,
    Followed,
    Watched,
    bubbles_in_view,
    grew,
    hidden_px,
    jumped_px,
    over,
    says,
    strayed_px,
)

_SMALL_SWIPE_PX = 40
_EARLY, _IN_VIEW = 3, 17
_BROWSER_SCROLLS_UP = """(framesAfter) => {
  window.browserScrolled = new Promise((scrolled) => {
    const sizes = new MutationObserver(async () => {
      sizes.disconnect();
      for (let frame = 0; frame < framesAfter; frame++) {
        await new Promise(requestAnimationFrame);
      }
      const was = scrollY;
      scrollBy({ top: -innerHeight / 2, behavior: "instant" });
      scrolled(was - scrollY);
    });
    sizes.observe(document.querySelector(".feed"), { childList: true });
  });
}"""
_HEARS_THE_SECOND_A_FRAME_AFTER_THE_FIRST = """() => {
  const hears = EventTarget.prototype.dispatchEvent;
  const firstDrawn = new Promise((drawn) => {
    const bubbles = new MutationObserver(() => {
      bubbles.disconnect();
      requestAnimationFrame(drawn);
    });
    bubbles.observe(document.querySelector(".feed"), { childList: true });
  });
  let isFirst = true;
  EventTarget.prototype.dispatchEvent = function (told) {
    if (told.type === "message" && !isFirst) {
      firstDrawn.then(() => hears.call(this, told));
      return true;
    }
    isFirst &&= told.type !== "message";
    return hears.call(this, told);
  };
}"""
_NO_TOUCH_GLIDES_TO_THE_TOP_ONCE_THE_NEWEST_GREW = """() => new Promise((isWatched) => {
  let isFirst = true;
  const sizes = new ResizeObserver(() => {
    isWatched();
    if (!isFirst) {
      sizes.disconnect();
      requestAnimationFrame(() => scrollTo({ top: 0, behavior: "smooth" }));
    }
    isFirst = false;
  });
  sizes.observe([...document.querySelectorAll(".feed .bubble")].at(-1));
})"""
_TO_THE_PAGES_END = "document.scrollingElement.scrollHeight - innerHeight - scrollY"
_TAPS_AS_LATEST_FADES = """([across, down]) => {
  const fades = new MutationObserver(() => {
    fades.disconnect();
    document.elementFromPoint(across, down).click();
  });
  fades.observe(document.querySelector(".latest"), { attributeFilter: ["class"] });
}"""
_NO_TOUCH_SCROLLS_UP = """() => scrollBy({ top: -innerHeight / 2, behavior: "instant" })"""
_NO_TOUCH_GLIDES_TO_THE_TOP = """async () => {
  const [was, from] = [scrollY, performance.now()];
  scrollTo({ top: 0, behavior: "smooth" });
  while (scrollY > was - 20 && performance.now() - from < 1000) {
    await new Promise(requestAnimationFrame);
  }
}"""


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
    corrected = replace(says(21, more=3), caption=says(21, more=3).caption.replace("little", "lot"))

    async def talk(conversation: Conversation) -> dict[str, Watched]:
        watched = await conversation.watched_in_turn({**said, "one word of it is corrected": corrected})
        await conversation.phone.sees("It says a lot more")
        return watched

    watched = followed(talk)

    assert [grew(watched[name], bubble.id) for name, bubble in said.items()] == [0, 1, 1, 1, -1, 0]
    assert [max(watched[name][-1].bubbles) for name in said] == [20, 20, 20, 20, 20, 21]
    wrong = {"hidden": over(0, hidden_px, watched), "jumped": over(0, jumped_px, watched)}
    assert wrong == {"hidden": {}, "jumped": {}}


def test_nothing_jumps_while_the_conversation_is_shorter_than_the_screen(followed: Followed) -> None:
    said: dict[str, ToPhone] = {
        "the first Bubble": says(0, more=0),
        "the second": says(1, more=0),
        "the first gains a line": says(0, more=1),
        "the first gains more": says(0, more=3),
        "a problem": HostsCredits(low=True),
        "the first loses lines": says(0, more=0),
        "the problem is over": HostsCredits(low=False),
        "the second gains lines": says(1, more=3),
        "the ending": SessionEnded(),
    }

    watched = followed(lambda conversation: conversation.watched_in_turn(said), already=0)

    assert [len(one[-1].bubbles) for one in watched.values()] == [1, 2, 2, 2, 3, 3, 2, 2, 3]
    assert [grew(watched[name], 0) for name in said] == [0, 0, 1, 1, 0, -1, 0, 0, 0]
    assert over(0, jumped_px, watched) == {}


def test_the_newest_bubble_stays_where_it_is_while_an_older_one_changes_height(followed: Followed) -> None:
    said = {
        "one in view gains a line": says(_IN_VIEW, more=1),
        "one in view loses a line": says(_IN_VIEW, more=0),
        "one out of view gains a line": says(_EARLY, more=1),
        "one out of view loses a line": says(_EARLY, more=0),
    }

    watched = followed(lambda conversation: conversation.watched_in_turn(said))

    assert [grew(watched[name], bubble.id) for name, bubble in said.items()] == [1, -1, 1, -1]
    strayed = over(ROUNDED_PX, lambda one: strayed_px(one, {LAST}), watched)
    assert {"strayed": strayed, "jumped": over(0, jumped_px, watched)} == {"strayed": {}, "jumped": {}}


def test_a_scroll_the_reader_didnt_make_never_stops_the_following(followed: Followed) -> None:
    scrolls_after_frames = {"as a Bubble comes": 0, "a frame after one came": 2, "under a finger that rests": 0}

    async def scrolled(conversation: Conversation) -> dict[str, Watched]:
        page, watched = conversation.phone.page, {}
        for number, (name, frames) in zip((20, 22, 24), scrolls_after_frames.items(), strict=True):
            if name == "under a finger that rests":
                await conversation.phone.holds(_SMALL_SWIPE_PX)
                await conversation.watched([], every=0)
            await page.evaluate(_BROWSER_SCROLLS_UP, frames)
            conversation.is_told(says(number, more=0))
            assert await page.evaluate("browserScrolled") > CONTROLS_HIGH
            await asyncio.sleep(A_WORD_SECONDS)
            watched[name] = await conversation.watched([says(number + 1, more=0)], every=0)
        return watched

    watched = followed(scrolled)

    assert [max(one[-1].bubbles) for one in watched.values()] == [21, 23, 25]
    assert over(0, hidden_px, watched) == {}


def test_a_scroll_up_without_a_touch_stops_the_following_as_a_fingers_does(followed: Followed) -> None:
    said = {"a new Bubble": says(NEXT, more=3), "one below gains a line": says(LAST, more=1)}
    meanwhile = [says(number, more=3) for number in range(21, 25)]

    async def read(conversation: Conversation) -> dict[str, Watched]:
        page = conversation.phone.page
        await page.evaluate(_NO_TOUCH_SCROLLS_UP)
        await conversation.watched([], every=0)
        watched = await conversation.watched_in_turn(said)
        await conversation.phone.swipes(2 * HIGH)
        await conversation.watched([], every=0)
        await page.evaluate(_NO_TOUCH_GLIDES_TO_THE_TOP)
        to_the_top = await conversation.watched(meanwhile, every=0.1)
        return {
            **watched,
            "a glide to the top": to_the_top,
            "at the top": await conversation.watched([says(25, more=3)], every=0),
        }

    watched = followed(read)

    assert [max(one[-1].bubbles) for one in watched.values()] == [20, 20, 24, 25]
    glide = watched["a glide to the top"]
    assert 0 not in bubbles_in_view(glide[0])
    assert 0 in bubbles_in_view(glide[-1]) & bubbles_in_view(watched["at the top"][0])
    kept = {name: watched[name] for name in (*said, "at the top")}
    assert over(ROUNDED_PX, lambda one: strayed_px(one, bubbles_in_view(one[0])), kept) == {}


def test_a_scroll_up_without_a_touch_goes_on_while_people_talk(followed: Followed) -> None:
    said = says(NEXT, more=0)
    on_one_line = [replace(said, caption=f"{said.caption} {more}") for more in ("It", "It was", "It was so")]
    talk = [*on_one_line, *(says(NEXT, more=more % 4) for more in range(1, 12))]

    async def read(conversation: Conversation) -> dict[str, Watched]:
        await conversation.watched([said], every=0)
        await conversation.phone.page.evaluate(_NO_TOUCH_GLIDES_TO_THE_TOP_ONCE_THE_NEWEST_GREW)
        return {
            "a glide to the top": await conversation.watched(talk, every=0.1),
            "at the top": await conversation.watched([says(NEXT + 1, more=3)], every=0),
        }

    watched = followed(read)

    assert [max(one[-1].bubbles) for one in watched.values()] == [NEXT, NEXT + 1]
    assert 0 in bubbles_in_view(watched["a glide to the top"][-1])
    at_the_top = watched["at the top"]
    assert strayed_px(at_the_top, bubbles_in_view(at_the_top[0])) <= ROUNDED_PX


def test_bubbles_taken_back_as_others_come_never_stop_the_following(followed: Followed) -> None:
    async def taken_back(conversation: Conversation) -> dict[str, Watched]:
        await conversation.watched([says(NEXT, more=3)], every=0)
        return {
            f"{number} instead of {number - 1}": await conversation.watched(
                [BubbleGone(TurnId(number - 1)), says(number, more=3)], every=0
            )
            for number in (21, 22, 23)
        }

    watched = followed(taken_back)

    assert [sorted(one[0].bubbles)[-2:] for one in watched.values()] == [[19, 20], [19, 21], [19, 22]]
    assert [sorted(one[-1].bubbles)[-2:] for one in watched.values()] == [[19, 21], [19, 22], [19, 23]]
    assert over(0, hidden_px, watched) == {}


def test_nothing_moves_when_a_bubble_as_high_comes_a_frame_after_one_is_taken_back(followed: Followed) -> None:
    async def taken_back(conversation: Conversation) -> dict[str, Watched]:
        await conversation.watched([says(NEXT, more=3)], every=0)
        await conversation.phone.page.evaluate(_HEARS_THE_SECOND_A_FRAME_AFTER_THE_FIRST)
        gone, comes = BubbleGone(TurnId(NEXT)), says(NEXT + 1, more=3)
        return {"the next comes": await conversation.watched([gone, comes], every=0)}

    watched = followed(taken_back)

    before, *between, after = watched["the next comes"]
    assert (max(before.bubbles), max(after.bubbles)) == (NEXT, NEXT + 1)
    assert LAST in {max(frame.bubbles) for frame in between}
    assert over(ROUNDED_PX, lambda one: strayed_px(one, {LAST}), watched) == {}


def test_what_is_left_glides_down_when_the_newest_bubble_is_taken_back(followed: Followed) -> None:
    comes, goes = says(NEXT, more=3), BubbleGone(TurnId(NEXT))

    async def taken_back(conversation: Conversation) -> dict[str, Watched]:
        followed = {
            "it comes": await conversation.watched([comes], every=0),
            "it goes": await conversation.watched([goes], every=0),
        }
        await conversation.watched([replace(comes, id=TurnId(NEXT + 1))], every=0)
        await conversation.phone.swipes(-_SMALL_SWIPE_PX)
        await conversation.watched([], every=0)
        gone = await conversation.watched([BubbleGone(TurnId(NEXT + 1))], every=0)
        return {**followed, "it goes from a reader near the end": gone}

    watched = followed(taken_back)

    before = watched["it comes"][0].newest.bottom
    after = [one[-1] for one in watched.values()]
    assert [max(frame.bubbles) for frame in after] == [NEXT, LAST, LAST]
    assert max(abs(frame.newest.bottom - before) for frame in after) <= ROUNDED_PX
    assert over(0, jumped_px, watched) == {}


def test_following_goes_on_once_the_newest_bubble_is_taken_back_from_a_reader_near_the_end(followed: Followed) -> None:
    async def taken_back(conversation: Conversation) -> dict[str, Watched]:
        await conversation.phone.swipes(-_SMALL_SWIPE_PX)
        await expect(_latest_on(conversation)).to_be_visible()
        await conversation.watched([BubbleGone(TurnId(LAST))], every=0)
        await expect(_latest_on(conversation)).to_have_count(0)
        return {"a new Bubble": await conversation.watched([says(NEXT, more=3)], every=0)}

    watched = followed(taken_back)

    assert max(watched["a new Bubble"][-1].bubbles) == NEXT
    assert over(0, hidden_px, watched) == {}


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


def test_a_small_swipe_up_is_enough_to_stop_the_following(followed: Followed) -> None:
    async def read(conversation: Conversation) -> dict[str, Watched]:
        await conversation.phone.swipes(-_SMALL_SWIPE_PX)
        await conversation.watched([], every=0)
        return await conversation.watched_in_turn({"a new Bubble": says(NEXT, more=3)})

    watched = followed(read)

    assert max(watched["a new Bubble"][-1].bubbles) == NEXT
    in_view = bubbles_in_view(watched["a new Bubble"][0])
    assert over(ROUNDED_PX, lambda one: strayed_px(one, in_view), watched) == {}


def test_a_reader_who_scrolled_up_keeps_their_place_through_a_reconnect(followed: Followed) -> None:
    async def returns(conversation: Conversation) -> dict[str, Watched]:
        await conversation.phone.swipes_down()
        reading = await conversation.watched([], every=0)
        await conversation.reconnects(meanwhile=[says(NEXT, more=3), says(_EARLY, more=3)])
        await expect(_latest_on(conversation)).to_be_visible()
        back = await conversation.watched([], every=0)
        first_read = min(bubbles_in_view(back[-1]))
        await conversation.reconnects(meanwhile=[BubbleGone(TurnId(first_read))])
        return {"before": reading, "back": back, "back without the first": await conversation.watched([], every=0)}

    watched = followed(returns)

    before, *after = (one[-1] for one in watched.values())
    first_read, second_read, *_ = sorted(bubbles_in_view(before))
    assert [NEXT in now.bubbles for now in after] == [True, True]
    assert [first_read in now.bubbles for now in after] == [True, False]
    assert max(abs(now.bubbles[second_read].bottom - before.bubbles[second_read].bottom) for now in after) <= ROUNDED_PX


def test_a_reader_who_scrolled_up_keeps_their_place_as_the_phone_turns(followed: Followed) -> None:
    async def turns(conversation: Conversation) -> dict[str, Watched]:
        page = conversation.phone.page
        await conversation.phone.swipes_down()
        watched = {"before": await conversation.watched([], every=0)}
        for name, (wide, high) in {"on its side": (HIGH, 393), "upright again": (393, HIGH)}.items():
            await page.set_viewport_size({"width": wide, "height": high})
            watched[name] = await conversation.watched([], every=0)
        await expect(_latest_on(conversation)).to_be_visible()
        return watched

    watched = followed(turns)

    before = watched["before"][-1]
    first_read = min(bubbles_in_view(before))
    after = [one[-1].bubbles[first_read].top for one in watched.values()]
    assert max(abs(top - before.bubbles[first_read].top) for top in after) <= ROUNDED_PX


def test_a_browsers_scroll_behind_the_naming_card_or_menu_is_undone_once_it_closes(followed: Followed) -> None:
    async def closes(conversation: Conversation, opened: str) -> dict[str, Watched]:
        page = conversation.phone.page
        before = await conversation.watched([], every=0)
        await conversation.phone.taps(opened)
        await page.set_viewport_size({"width": 393, "height": 500})
        await page.evaluate("scrollBy({ top: -200, behavior: 'instant' })")
        await conversation.watched([says(_EARLY, more=3)], every=0)
        await page.set_viewport_size({"width": 393, "height": HIGH})
        await page.get_by_role("button", name="Close", exact=True).tap(position={"x": 5, "y": 300})
        return {f"{opened}, before": before, f"{opened}, after": await conversation.watched([], every=0)}

    async def reads(conversation: Conversation) -> dict[str, Watched]:
        following = await closes(conversation, "Menu")
        await conversation.phone.swipes_down()
        return {**following, **await closes(conversation, "Name Voice 1")}

    watched = followed(reads)

    menu_before, menu_after, card_before, card_after = (one[-1] for one in watched.values())
    assert LAST in bubbles_in_view(menu_before)
    assert LAST not in bubbles_in_view(card_before)
    strayed = [
        after.newest.top - before.newest.top for before, after in ((menu_before, menu_after), (card_before, card_after))
    ]
    assert max(map(abs, strayed)) <= ROUNDED_PX


def test_the_page_never_scrolls_itself_under_a_finger(followed: Followed) -> None:
    async def rests(conversation: Conversation) -> dict[str, Watched]:
        page = conversation.phone.page
        await conversation.phone.holds(-HIGH / 2)
        await conversation.watched([], every=0)
        scrolled = await page.evaluate("scrollY")
        held = await conversation.watched([says(_EARLY, more=3), says(NEXT, more=3)], every=0.1)
        assert await page.evaluate("scrollY") == scrolled
        await conversation.phone.lifts()
        return {"a finger rests": held, "it lifts": await conversation.watched([], every=0)}

    watched = followed(rests)

    held = watched["a finger rests"]
    assert (grew(held, _EARLY), max(held[-1].bubbles)) == (1, NEXT)
    assert over(ROUNDED_PX, lambda one: strayed_px(one, bubbles_in_view(one[0])), watched) == {}


def test_a_finger_on_a_bubble_that_is_taken_back_never_keeps_the_page_from_scrolling(followed: Followed) -> None:
    async def taken_back(conversation: Conversation) -> dict[str, Watched]:
        page = conversation.phone.page
        await conversation.phone.holds(0)
        under = [BubbleGone(TurnId(number)) for number in range(5, NEXT)]
        await conversation.watched([*under, *(says(number, more=3) for number in range(NEXT, 30))], every=0)
        await conversation.phone.lifts()
        lifted = await conversation.watched([], every=0)
        assert await page.evaluate(_TO_THE_PAGES_END) <= ROUNDED_PX
        return {"lifted": lifted}

    watched = followed(taken_back)

    assert over(0, hidden_px, watched) == {}


def test_messages_that_come_during_a_swipe_leave_the_page_under_the_finger(followed: Followed) -> None:
    said = [says(_EARLY, more=1), says(NEXT, more=3), says(_EARLY, more=3)]

    async def swiped(conversation: Conversation, told: Sequence[ToPhone]) -> Watched:
        watched, _ = await asyncio.gather(conversation.watched(told, every=0.1), conversation.phone.swipes_down())
        return watched

    async def twice(conversation: Conversation) -> dict[str, Watched]:
        quiet = await swiped(conversation, [])
        await conversation.phone.swipes(HIGH)
        await conversation.watched([], every=0)
        return {"quiet": quiet, "with messages": await swiped(conversation, said)}

    watched = followed(twice)

    down = {name: one[-1].bubbles[_IN_VIEW].top - one[0].bubbles[_IN_VIEW].top for name, one in watched.items()}
    assert max(watched["with messages"][-1].bubbles) == NEXT
    assert grew(watched["with messages"], _EARLY) == 1
    assert down["quiet"] > HIGH / 4
    assert abs(down["with messages"] - down["quiet"]) <= ROUNDED_PX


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


def test_a_reader_who_scrolls_back_to_nearly_the_end_is_followed_again(followed: Followed) -> None:
    async def goes_back(conversation: Conversation) -> dict[str, Watched]:
        page = conversation.phone.page
        end = await page.evaluate("scrollY")
        await conversation.phone.swipes_down()
        await expect(_latest_on(conversation)).to_be_visible()
        for short_of_it in (14, 10):
            await drags(page, to=end - short_of_it)
        return {"a new Bubble": await conversation.watched([says(NEXT, more=3)], every=0)}

    watched = followed(goes_back)

    assert max(watched["a new Bubble"][-1].bubbles) == NEXT
    assert over(0, hidden_px, watched) == {}


def test_one_tap_on_latest_brings_a_reader_who_scrolled_up_back_to_the_newest_words(followed: Followed) -> None:
    meanwhile = [says(number, more=3) for number in (20, 21, 22)]
    on_the_way = [says(number, more=3) for number in (23, 24)]

    async def goes_back(conversation: Conversation) -> dict[str, Watched]:
        latest = _latest_on(conversation)
        await expect(latest).to_have_count(0)
        await conversation.phone.swipes_down()
        await expect(latest).to_be_visible()
        reading = await conversation.watched(meanwhile, every=0.1)
        await expect(latest).to_be_visible()
        going_back, _ = await asyncio.gather(
            conversation.watched(on_the_way, every=0.15), conversation.phone.taps("Latest")
        )
        await expect(latest).to_have_count(0)
        after = await conversation.watched([says(25, more=3)], every=0)
        await expect(latest).to_have_count(0)
        return {"reading": reading, "going back": going_back, "back": after}

    watched = followed(goes_back)

    assert [max(one[-1].bubbles) for one in watched.values()] == [22, 24, 25]
    sees_the_newest = [max(one[-1].bubbles) in bubbles_in_view(one[-1]) for one in watched.values()]
    assert sees_the_newest == [False, True, True]
    assert over(0, jumped_px, watched) == {}
    assert hidden_px(watched["back"]) == 0


def test_a_double_tap_on_latest_changes_no_bubble_behind_it(followed: Followed) -> None:
    translated = [replace(says(number, more=3), heard="So wurde es gesagt.") for number in range(10, NEXT)]

    async def taps_twice(conversation: Conversation) -> dict[str, Watched]:
        page, latest, watched = conversation.phone.page, _latest_on(conversation), {}
        await conversation.watched(translated, every=0)
        for name in ("at once", "after 0.2 s", "as the button fades"):
            await conversation.phone.swipes_down()
            await conversation.watched([], every=0)
            box = await latest.bounding_box()
            assert box is not None
            middle = (box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
            if name == "as the button fades":
                await page.evaluate(_TAPS_AS_LATEST_FADES, middle)
            await page.touchscreen.tap(*middle)
            if name != "as the button fades":
                await asyncio.sleep(0.2 if name == "after 0.2 s" else 0)
                await page.touchscreen.tap(*middle)
            watched[name] = await conversation.watched([], every=0)
            await expect(page.locator(".original:not(.away)")).to_have_count(0)
            await expect(latest).to_have_count(0)
        return watched

    watched = followed(taps_twice)

    assert [LAST in bubbles_in_view(one[-1]) for one in watched.values()] == [True, True, True]


def test_latest_hands_its_focus_to_the_newest_words_as_it_goes(followed: Followed) -> None:
    async def goes(conversation: Conversation) -> dict[str, Watched]:
        phone, latest = conversation.phone, _latest_on(conversation)
        focused, watched = phone.page.locator(":focus"), {}
        for how, goes_back in {
            "by hand": partial(phone.swipes, HIGH),
            "by a tap": partial(phone.taps, "Latest"),
        }.items():
            await phone.swipes_down()
            await latest.focus()
            await goes_back()
            await expect(latest).to_have_count(0)
            await expect(focused).to_contain_text(says(LAST, more=0).caption)
            await phone.page.evaluate("document.activeElement.blur()")
            watched[how] = await conversation.watched([], every=0)
        return watched

    watched = followed(goes)

    assert [LAST in bubbles_in_view(one[-1]) for one in watched.values()] == [True, True]


def _latest_on(conversation: Conversation) -> Locator:
    return conversation.phone.page.get_by_role("button", name="Latest", exact=True)
