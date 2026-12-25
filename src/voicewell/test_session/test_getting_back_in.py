import asyncio
from collections.abc import Sequence

import pytest

from voicewell.played_table import NotLetIn, Table
from voicewell.session.bubbles.translator.fake import FakeTranslator
from voicewell.session.hearing import Listener
from voicewell.session.hearing.listener import Trip, Window
from voicewell.session.hearing.listener.fake import FakeListener, Said, sound_at
from voicewell.session.phones.messages import HostsCredits
from voicewell.shared.clock.stepped import SteppedClock
from voicewell.shared.desk_link import Orders
from voicewell.shared.desk_link.fake import FakeFrontDesk
from voicewell.test_session.test_speaking import (
    ROOM,
    a_guest,
    a_session,
    answering,
    played,
    shown,
    the_host,
    told,
)

MEMORY_MB = 1520


class TestGettingBackIn:
    @played
    async def test_a_key_lets_a_phone_in_again_and_again_and_any_other_key_never(self) -> None:
        front_desk = FakeFrontDesk()
        async with a_session(front_desk=front_desk) as session:
            with pytest.raises(NotLetIn):
                await session.arrive("stranger", "a key of another session")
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
    async def test_words_still_being_heard_as_every_phone_drops_are_in_a_known_language_once_they_are_back(
        self,
    ) -> None:
        script = [Said("Ann", 1.0, "good morning everyone.", ROOM), Said("Ben", 4.6, "the train leaves at nine.", ROOM)]
        listener = LateListener(FakeListener(script, ("the Listener's fake",)))
        async with a_session(listener=listener) as session:
            host, guest = await the_host(session, "eng_Latn"), await a_guest(session, "kor_Hang")
            await host.tap(sound_at(script, "host"))
            await session.play_for(6)
            listener.answers.clear()
            await session.play_for(3)
            await host.leave()
            await guest.leave()
            listener.answers.set()
            await session.play_for(8)
            host_back = await the_host(session, "eng_Latn", name="host again")
            guest_back = await a_guest(session, "kor_Hang", name="guest again")

            assert shown(host_back) == ["good morning everyone.", "the train leaves at nine."]
            assert shown(guest_back) == ["[kor_Hang] GOOD MORNING EVERYONE.", "[kor_Hang] THE TRAIN LEAVES AT NINE."]

    @played
    async def test_a_minute_after_its_last_reader_left_a_language_is_translated_no_more_until_one_is_back(self) -> None:
        script = [
            Said("Ann", 1.0, "good morning everyone.", ROOM),
            Said("Ann", 57.0, "we begin. then we go on talking for a while with no pause for breath at all.", ROOM),
            Said("Ann", 75.0, "nobody reads this.", ROOM),
            Said("Ann", 95.0, "welcome back.", ROOM),
        ]
        translator = FakeTranslator(SteppedClock(), 0)
        async with a_session(script, translator=answering(translator)) as session:
            await a_reader_of_korean_leaves(session, script)
            await session.play_for(86)
            back = await a_guest(session, "kor_Hang", name="guest again")

            assert shown(back) == ["[kor_Hang] GOOD MORNING EVERYONE.", "[kor_Hang] WE BEGIN."]

            await session.play_for(12)

            assert shown(back)[2:] == ["[kor_Hang] WELCOME BACK."]
            assert [" ".join(request.speech) for request in translator.requests] == [
                "good morning everyone.",
                "we begin.",
                "welcome back.",
            ]


async def a_reader_of_korean_leaves(session: Table, script: Sequence[Said]) -> None:
    host, guest = await the_host(session, "eng_Latn"), await a_guest(session, "kor_Hang")
    await host.tap(sound_at(script, "host"))
    await session.play_for(4)
    await guest.leave()


class LateListener:
    def __init__(self, listener: Listener) -> None:
        self._listener = listener
        self.answers = asyncio.Event()
        self.answers.set()
        self.builds = listener.builds

    async def hear(self, windows: Sequence[Window]) -> Trip:
        trip = await self._listener.hear(windows)
        await self.answers.wait()
        return trip
