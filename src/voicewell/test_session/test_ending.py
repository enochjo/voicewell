from voicewell.session.bubbles.punctuator.fake import FakePunctuator
from voicewell.session.bubbles.translator.fake import FakeTranslator
from voicewell.session.hearing.listener.fake import FakeListener, Said, sound_at
from voicewell.session.phones.messages import EndSession, NameVoice, SessionEnded
from voicewell.shared.clock.stepped import SteppedClock
from voicewell.shared.desk_link import (
    Orders,
)
from voicewell.shared.desk_link.fake import FakeFrontDesk
from voicewell.test_session.playing import (
    MINUTE,
    ROOM,
    Desk,
    a_guest,
    a_session,
    ann_heard_by_the_host,
    answering,
    has_ended_on,
    names_kept,
    played,
    shown,
    taps,
    the_host,
)

READ_IN_ONE_REQUEST_TOKENS = 1000


class TestEnding:
    @played
    async def test_the_host_alone_ends_it_for_everyone_and_the_last_name_and_the_bill_reach_a_front_desk_that_was_away(
        self,
    ) -> None:
        script = [Said("Ann", 1.0, "good morning everyone.", ROOM)]
        front_desk = FakeFrontDesk()
        async with a_session(script, front_desk=front_desk) as session:
            host, guest = await the_host(session, "eng_Latn"), await a_guest(session, "kor_Hang")
            await taps(host, sound_at(script, "host"))
            await session.play_for(9)
            await guest.say(EndSession())
            await session.play_for(1)

            assert not has_ended_on(host)

            front_desk.reachable = False
            await host.say(NameVoice(1, "Ann", remember=True))
            await host.say(EndSession())

            assert has_ended_on(host)
            assert has_ended_on(guest)

            late = await a_guest(session, name="third")

            assert has_ended_on(late)

            await session.play_for(MINUTE)

            assert not session.over

            front_desk.reachable = True
            await session.ended()

            last = front_desk.heard[-1]
            assert last.ended_ago is not None
            assert MINUTE <= last.ended_ago.total_seconds() <= MINUTE + 5
            assert (last.haiku.input_tokens, last.haiku.output_tokens) == (1000, 200)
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
    async def test_a_voice_that_cant_be_saved_never_holds_up_the_report_that_stops_the_bill(self) -> None:
        desk = Desk()
        async with ann_heard_by_the_host(desk) as (session, host):
            desk.fails_to_keep_voices = True
            await host.say(NameVoice(1, "Ann", remember=True))
            await host.say(EndSession())
            await session.play_for(1)

            assert desk.calls[-1].ended_ago is not None

            await session.ended()

    @played
    async def test_once_ended_nothing_said_is_translated_or_told_while_it_waits_to_save_a_voice(self) -> None:
        script = [Said("Ann", 1.0 + 6 * number, f"this is point {number}.", ROOM) for number in range(8)]
        desk, translator = Desk(), FakeTranslator(SteppedClock(), 0)
        async with a_session(
            script, front_desk=desk.reached_by_a_session(), translator=answering(translator)
        ) as session:
            host, guest = await the_host(session, "eng_Latn"), await a_guest(session, "kor_Hang")
            await taps(host, sound_at(script, "host"))
            await session.play_for(12)
            desk.fails_to_keep_voices = True
            await host.say(NameVoice(1, "Ann", remember=True))
            await host.say(EndSession())
            paid_for = len(translator.requests)
            await session.play_for(MINUTE)

            assert not session.over
            assert len(translator.requests) == paid_for
            for phone in (host, guest):
                assert isinstance(phone.received[-1].message, SessionEnded)

    @played
    async def test_words_still_being_said_as_it_ends_get_their_closing_mark_before_anyone_is_told_it_has_ended(
        self,
    ) -> None:
        script = [Said("Ann", 1.0, "can you hear me", ROOM)]
        punctuator = FakePunctuator(["Can you hear me?"])
        async with a_session(script, punctuator=punctuator) as session:
            host = await the_host(session, "eng_Latn")
            await taps(host, sound_at(script, "host"))
            await session.play_for(4.5)

            assert shown(host) == ["Can you hear me"]
            assert host.screen.bubbles[0].partial

            await host.say(EndSession())

            assert shown(host) == ["Can you hear me?"]
            assert isinstance(host.received[-1].message, SessionEnded)

    @played
    async def test_a_session_that_can_no_longer_hear_ends_as_any_other(self) -> None:
        script = [Said("Ann", 1.0, "good morning everyone.", ROOM)]
        front_desk = FakeFrontDesk()
        listener = FakeListener(script, ("the Listener's fake",), fails_at_beat=7)
        async with a_session(listener, front_desk=front_desk) as session:
            host = await the_host(session, "eng_Latn")
            guest = await a_guest(session, "kor_Hang")
            await taps(host, sound_at(script, "host"))
            await session.play_for(9)
            await guest.say(NameVoice(1, "Ann", remember=True))

            assert not has_ended_on(host)

            await session.play_for(6)

            assert has_ended_on(host)
            assert has_ended_on(guest)
            assert session.over
            assert front_desk.heard[-1].ended_ago is not None
            assert front_desk.heard[-1].haiku.input_tokens == READ_IN_ONE_REQUEST_TOKENS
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
