from collections.abc import Sequence

import pytest

from voicewell.session.hearing.listener.fake import Said, sound_at
from voicewell.session.phones.captions.writer.fake import FakeWriter
from voicewell.session.phones.messages import HostsCredits
from voicewell.shared.clock.fake import SteppedClock
from voicewell.shared.desk_link import Orders
from voicewell.shared.desk_link.fake import FakeFrontDesk
from voicewell.test_session.played_table import IN_STEP, NotLetIn, Table
from voicewell.test_session.playing import ROOM, a_guest, a_session, played, shown, taps, the_host, told


class TestGettingBackIn:
    @played
    async def test_a_key_lets_a_phone_in_again_and_again_and_any_other_key_never(self) -> None:
        front_desk = FakeFrontDesk()
        async with a_session(front_desk=front_desk) as session:
            with pytest.raises(NotLetIn):
                await session.arrive("stranger", key="a key of another session", simulated=IN_STEP)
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
    async def test_a_phone_back_within_a_minute_misses_nothing_though_another_read_its_language_for_a_moment(
        self,
    ) -> None:
        script = [Said("Ann", 1.0, "good morning everyone.", ROOM), Said("Ann", 15.0, "shall we begin.", ROOM)]
        async with a_session(script) as session:
            await a_reader_of_korean_leaves(session, script)
            await session.play_for(4)
            passing = await a_guest(session, "kor_Hang", name="third")
            await session.play_for(3)
            await passing.choose("eng_Latn")
            await session.play_for(19)
            back = await a_guest(session, "kor_Hang", name="guest again")

            assert shown(back) == ["[kor_Hang] GOOD MORNING EVERYONE.", "[kor_Hang] SHALL WE BEGIN."]

    @played
    async def test_a_minute_after_its_last_reader_left_a_language_is_translated_no_more_until_one_is_back(self) -> None:
        script = [
            Said("Ann", 1.0, "good morning everyone.", ROOM),
            Said("Ann", 57.0, "we begin.", ROOM),
            Said("Ann", 75.0, "nobody reads this.", ROOM),
            Said("Ann", 95.0, "welcome back.", ROOM),
        ]
        writer = FakeWriter(SteppedClock(), 0)
        async with a_session(script, writer=lambda _clock: writer) as session:
            await a_reader_of_korean_leaves(session, script)
            await session.play_for(86)
            back = await a_guest(session, "kor_Hang", name="guest again")

            assert shown(back) == ["[kor_Hang] GOOD MORNING EVERYONE.", "[kor_Hang] WE BEGIN."]

            await session.play_for(12)

            assert shown(back)[2:] == ["[kor_Hang] WELCOME BACK."]
            assert [request.hearings[-1] for request in writer.requests if request.language == "kor_Hang"] == [
                "good morning everyone.",
                "we begin.",
                "welcome back.",
            ]


async def a_reader_of_korean_leaves(session: Table, script: Sequence[Said]) -> None:
    host, guest = await the_host(session, "eng_Latn"), await a_guest(session, "kor_Hang")
    await taps(host, sound_at(script, "host"))
    await session.play_for(4)
    await guest.leave()
