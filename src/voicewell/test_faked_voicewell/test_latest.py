import asyncio

from playwright.async_api import expect

from voicewell.test_faked_voicewell.conversing import (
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
