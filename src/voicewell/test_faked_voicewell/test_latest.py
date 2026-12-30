import asyncio
from dataclasses import replace
from functools import partial

from playwright.async_api import expect

from voicewell.faked_voicewell.held_phone import HIGH
from voicewell.test_faked_voicewell.conversing import (
    LAST,
    NEXT,
    Conversation,
    Followed,
    Watched,
    bubbles_in_view,
    hidden_px,
    jumped_px,
    latest_on,
    over,
    says,
)

_TAPS_AS_LATEST_FADES = """([across, down]) => {
  const fades = new MutationObserver(() => {
    fades.disconnect();
    document.elementFromPoint(across, down).click();
  });
  fades.observe(document.querySelector(".latest"), { attributeFilter: ["class"] });
}"""


def test_one_tap_on_latest_brings_a_reader_who_scrolled_up_back_to_the_newest_words(followed: Followed) -> None:
    meanwhile = [says(number, more=3) for number in (20, 21, 22)]
    on_the_way = [says(number, more=3) for number in (23, 24)]

    async def goes_back(conversation: Conversation) -> dict[str, Watched]:
        latest = latest_on(conversation)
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


def test_a_tap_on_latest_is_kept_through_a_reconnect(followed: Followed) -> None:
    async def reconnects(conversation: Conversation) -> dict[str, Watched]:
        await conversation.phone.swipes_down()
        await conversation.watched([], every=0)
        await conversation.phone.taps("Latest")
        await conversation.reconnects(meanwhile=[says(NEXT, more=3)])
        watched = await conversation.watched([], every=0)
        await expect(latest_on(conversation)).to_have_count(0)
        return {"back": watched}

    watched = followed(reconnects, already=2 * NEXT)

    assert 2 * NEXT - 1 in bubbles_in_view(watched["back"][-1])


def test_a_double_tap_on_latest_changes_no_bubble_behind_it(followed: Followed) -> None:
    translated = [replace(says(number, more=3), heard="So wurde es gesagt.") for number in range(10, NEXT)]

    async def taps_twice(conversation: Conversation) -> dict[str, Watched]:
        page, latest, watched = conversation.phone.page, latest_on(conversation), {}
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
        phone, latest = conversation.phone, latest_on(conversation)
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
