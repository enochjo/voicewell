import gc
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import pytest

from voicewell.session.listener.fake import FakeListener, Said, sound_at
from voicewell.session.messages import EndSession, SessionEnded
from voicewell.session.writer.fake import FakeWriter
from voicewell.shared.clock.adapter import SystemClock
from voicewell.shared.clock.fake import SteppedClock
from voicewell.shared.desk_link import Orders
from voicewell.shared.desk_link.fake import FakeFrontDesk
from voicewell.test_session.playing import (
    EVERY_PHONE,
    MINUTE,
    a_guest,
    a_session,
    ann_heard_by_the_host,
    has_ended_on,
    heard_by_two,
    names_kept,
    naming,
    played,
    shown,
    the_host,
    the_host_hearing,
)

ONE_TURN_READ_AND_TRANSLATED_TOKENS = 1200
TWO_TURNS_READ_AND_TRANSLATED_TOKENS = 2400


@asynccontextmanager
async def collected_only_when_let_go() -> AsyncGenerator[None, None]:
    gc.disable()
    try:
        yield
    finally:
        gc.enable()


class TestEnding:
    @played
    async def test_the_host_alone_ends_it_for_everyone(self) -> None:
        front_desk = FakeFrontDesk()
        async with a_session(front_desk=front_desk) as session:
            host, guest = await the_host(session), await a_guest(session)
            await guest.say(EndSession())
            await session.play_for(1)

            assert not has_ended_on(host)

            front_desk.reachable = False
            await host.say(EndSession())
            late = await a_guest(session, name="third")

            for phone in (host, guest, late):
                assert has_ended_on(phone)

    @played
    async def test_the_last_name_and_the_bill_reach_a_front_desk_that_was_away_as_it_ended(self) -> None:
        script = [Said("Ann", 1.0, "good morning everyone.", EVERY_PHONE)]
        front_desk = FakeFrontDesk()
        async with a_session(script, front_desk=front_desk) as session:
            host = await the_host(session)
            await a_guest(session, "kor_Hang")
            await host.tap(sound_at(script, "host"))
            await session.play_for(9)
            front_desk.reachable = False
            await host.say(naming(host, 1, "Ann", remember=True))
            await host.say(EndSession())
            await session.play_for(MINUTE)

            assert not session.over

            front_desk.reachable = True
            await session.ended()

            last = front_desk.heard[-1]
            assert last.ended_ago is not None
            assert MINUTE <= last.ended_ago.total_seconds() <= MINUTE + 5
            assert (last.haiku.input_tokens, last.haiku.output_tokens) == (1200, 100)
            assert names_kept(front_desk) == ["Ann"]

    @played
    async def test_an_end_nobody_answers_keeps_the_gpu_for_4_minutes_and_no_longer(self) -> None:
        front_desk = FakeFrontDesk()
        async with a_session(front_desk=front_desk) as session:
            host = await the_host(session)
            front_desk.reachable = False
            await host.say(EndSession())
            await session.play_for(4 * MINUTE - 1)

            assert not session.over

            await session.play_for(2)

            assert session.over

    @played
    async def test_a_voice_that_cant_be_saved_never_keeps_the_bill_running(self) -> None:
        front_desk = FakeFrontDesk()
        async with ann_heard_by_the_host(front_desk) as (session, host):
            front_desk.fails_to_keep_voices = True
            await host.say(naming(host, 1, "Ann", remember=True))
            await host.say(EndSession())
            await session.play_for(1)

            assert front_desk.heard[-1].ended_ago is not None

            await session.ended()

    @played
    async def test_nothing_said_after_the_end_is_translated_or_shown(self) -> None:
        script = [Said("Ann", 1.0 + 6 * number, f"this is point {number}.", EVERY_PHONE) for number in range(8)]
        front_desk, writer = FakeFrontDesk(), FakeWriter(SystemClock(), 0)
        async with a_session(script, front_desk=front_desk, writer=lambda _clock: writer) as session:
            host, guest = await the_host(session), await a_guest(session, "kor_Hang")
            await host.tap(sound_at(script, "host"))
            await session.play_for(12)
            front_desk.fails_to_keep_voices = True
            await host.say(naming(host, 1, "Ann", remember=True))
            await host.say(EndSession())
            await session.play_for(MINUTE)

            assert not session.over
            assert front_desk.heard[-1].haiku.input_tokens == TWO_TURNS_READ_AND_TRANSLATED_TOKENS
            assert writer.haiku_used.input_tokens == TWO_TURNS_READ_AND_TRANSLATED_TOKENS
            for phone in (host, guest):
                assert isinstance(phone.received[-1], SessionEnded)

    @played
    async def test_words_not_yet_captioned_as_it_ends_are_left_as_heard(
        self,
    ) -> None:
        script = [Said("Ann", 1.0, "can you hear me", EVERY_PHONE)]
        async with a_session(script) as session:
            host, guest = await the_host(session), await a_guest(session, "kor_Hang")
            await host.tap(sound_at(script, "host"))
            await session.play_for(3.5)

            assert shown(guest) == ["…"]

            await host.say(EndSession())

            assert shown(guest) == ["(not captioned)"]
            assert guest.screen.bubbles[0].heard
            assert isinstance(guest.received[-1], SessionEnded)

    @played
    async def test_words_read_before_the_end_stay_however_long_it_takes_to_leave(self) -> None:
        script = [
            Said("Ann", 1.0, "we will meet", EVERY_PHONE),
            Said("Ann", 3.7, "in the hall tomorrow at nine", EVERY_PHONE),
        ]
        front_desk, writers = FakeFrontDesk(), list[FakeWriter]()

        def written_by(clock: SteppedClock) -> FakeWriter:
            writers.append(FakeWriter(clock, 0.3))
            return writers[0]

        async with a_session(script, front_desk=front_desk, writer=written_by) as session:
            host = await the_host_hearing(session, script, seconds=3.6, reads="kor_Hang")
            writers[0].delay = MINUTE
            await session.play_for(4)
            front_desk.reachable = False
            await host.say(EndSession())

            assert shown(host) == ["[kor_Hang] WE WILL MEET in the hall tomorrow at nine (not captioned)"]

            await session.play_for(MINUTE)

            assert not session.over
            assert shown(host) == ["[kor_Hang] WE WILL MEET in the hall tomorrow at nine (not captioned)"]

    @pytest.mark.parametrize("listener_answers", [True, False])
    @played
    async def test_the_listener_then_remembers_nothing_of_phones_that_were_still_recording(
        self, *, listener_answers: bool
    ) -> None:
        listener = FakeListener([Said("Ann", 1.0, "good morning everyone", EVERY_PHONE)])
        async with a_session(listener) as session, collected_only_when_let_go():
            two = await heard_by_two(session, [])
            await session.play_for(3)
            listener.answers = listener_answers
            await session.play_for(1)

            assert listener.recordings_remembered == len((two.host, two.guest))

            await two.host.say(EndSession())
            await session.ended()

            assert listener.recordings_remembered == 0

    @played
    async def test_a_session_that_can_no_longer_hear_ends_as_any_other(self) -> None:
        script = [Said("Ann", 1.0, "good morning everyone.", EVERY_PHONE)]
        front_desk = FakeFrontDesk()
        listener = FakeListener(script, fails_from=12.0)
        async with a_session(listener, front_desk=front_desk) as session:
            host = await the_host(session)
            guest = await a_guest(session, "kor_Hang")
            await host.tap(sound_at(script, "host"))
            await session.play_for(9)
            await guest.say(naming(guest, 1, "Ann", remember=True))

            assert not has_ended_on(host)

            await session.play_for(6)

            assert has_ended_on(host)
            assert has_ended_on(guest)
            assert session.over
            assert front_desk.heard[-1].ended_ago is not None
            assert front_desk.heard[-1].haiku.input_tokens == ONE_TURN_READ_AND_TRANSLATED_TOKENS
            assert names_kept(front_desk) == ["Ann"]

    @played
    async def test_it_ends_itself_before_runpod_stops_its_gpu(self) -> None:
        async with a_session() as session:
            host = await the_host(session)
            await session.play_for(115 * MINUTE - 1)

            assert not has_ended_on(host)

            await session.play_for(2)

            assert has_ended_on(host)
            assert session.over

    @played
    async def test_it_ends_5_minutes_after_its_last_phone_left_unless_one_is_back(self) -> None:
        async with a_session() as session:
            host = await the_host(session)
            await session.play_for(6 * MINUTE)
            await host.leave()
            await session.play_for(5 * MINUTE - 1)
            back = await the_host(session, name="host again")
            await session.play_for(6 * MINUTE)

            assert not session.over

            await back.leave()
            await session.play_for(5 * MINUTE - 1)

            assert not session.over

            await session.play_for(2)

            assert session.over

    @played
    async def test_the_front_desk_can_end_it(self) -> None:
        front_desk = FakeFrontDesk()
        async with a_session(front_desk=front_desk) as session:
            host, guest = await the_host(session), await a_guest(session)
            front_desk.orders = Orders(credits_low=False, end=True)
            await session.play_for(11)

            assert has_ended_on(host)
            assert has_ended_on(guest)
            assert session.over
            assert front_desk.heard[-1].ended_ago is not None
