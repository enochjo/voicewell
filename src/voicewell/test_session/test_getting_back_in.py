from collections.abc import Sequence

from voicewell.session.listener.fake import Said, sound_at
from voicewell.session.messages import HostsCredits
from voicewell.shared.desk_link import Orders
from voicewell.shared.desk_link.fake import FakeFrontDesk
from voicewell.test_session.played_table import Table
from voicewell.test_session.playing import (
    ENGLISH,
    EVERY_PHONE,
    KOREAN,
    a_guest,
    a_session,
    played,
    shown,
    the_host,
    told,
)

FOUR_TURNS_READ_AND_THREE_TRANSLATED_TOKENS = 4200


class TestGettingBackIn:
    @played
    async def test_the_host_alone_is_told_when_credits_run_low_and_again_on_coming_back(self) -> None:
        front_desk = FakeFrontDesk()
        async with a_session(front_desk=front_desk) as session:
            host, guest = await the_host(session), await a_guest(session)
            await host.leave()
            front_desk.orders = Orders(credits_low=True, end=False)
            await session.play_for(11)
            back = await the_host(session, name="host again")
            await session.play_for(11)
            front_desk.orders = Orders(credits_low=False, end=False)
            await session.play_for(11)

            assert told(host, HostsCredits) == [HostsCredits(low=False)]
            assert told(back, HostsCredits) == [HostsCredits(low=True), HostsCredits(low=False)]
            assert told(guest, HostsCredits) == []

    @played
    async def test_a_phone_back_within_a_minute_misses_nothing(
        self,
    ) -> None:
        script = [
            Said("Ann", 1.0, "good morning everyone.", EVERY_PHONE),
            Said("Ann", 15.0, "shall we begin.", EVERY_PHONE),
        ]
        async with a_session(script) as session:
            await a_reader_of_korean_leaves(session, script)
            await session.play_for(4)
            passing = await a_guest(session, KOREAN, name="third")
            await session.play_for(3)
            await passing.choose(ENGLISH)
            await session.play_for(19)
            back = await a_guest(session, KOREAN, name="guest again")

            assert shown(back) == ["[kor_Hang] GOOD MORNING EVERYONE.", "[kor_Hang] SHALL WE BEGIN."]

    @played
    async def test_a_language_nobody_has_read_for_a_minute_is_translated_no_more_until_someone_is_back(self) -> None:
        script = [
            Said("Ann", 1.0, "good morning everyone.", EVERY_PHONE),
            Said("Ann", 57.0, "we begin.", EVERY_PHONE),
            Said("Ann", 75.0, "nobody reads this.", EVERY_PHONE),
            Said("Ann", 95.0, "welcome back.", EVERY_PHONE),
        ]
        front_desk = FakeFrontDesk()
        async with a_session(script, front_desk=front_desk) as session:
            await a_reader_of_korean_leaves(session, script)
            await session.play_for(86)
            back = await a_guest(session, KOREAN, name="guest again")

            assert shown(back) == ["[kor_Hang] GOOD MORNING EVERYONE.", "[kor_Hang] WE BEGIN."]

            await session.play_for(12)

            assert shown(back)[2:] == ["[kor_Hang] WELCOME BACK."]

            await session.play_for(10)

            assert front_desk.heard[-1].haiku.input_tokens == FOUR_TURNS_READ_AND_THREE_TRANSLATED_TOKENS

    @played
    async def test_what_was_being_said_as_a_language_stopped_being_translated_is_captioned_once_one_is_back(
        self,
    ) -> None:
        script = [Said("Ann", 62.0, "we will all meet in the hall tomorrow at nine", 0.1)]
        async with a_session(script) as session:
            await a_reader_of_korean_leaves(session, script)
            await session.play_for(75)
            back = await a_guest(session, KOREAN, name="guest again")
            await session.play_for(2)

            assert shown(back) == ["[kor_Hang] WE WILL ALL MEET IN THE HALL TOMORROW AT NINE"]


async def a_reader_of_korean_leaves(session: Table, script: Sequence[Said]) -> None:
    host, guest = await the_host(session), await a_guest(session, KOREAN)
    await host.tap(sound_at(script, "host"))
    await session.play_for(4)
    await guest.leave()
