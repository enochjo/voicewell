import functools
from collections.abc import Awaitable, Callable, Sequence

import pytest

from voicewell.session.listener.fake import Said, sound_at
from voicewell.session.writer import ToRead
from voicewell.session.writer.fake import FakeWriter
from voicewell.shared.translator import NoTranslator
from voicewell.test_session.played_table import HeldPhone
from voicewell.test_session.playing import (
    EVERY_PHONE,
    a_guest,
    a_session,
    all_words,
    heard_by_two,
    played,
    shown,
    the_host,
    the_host_hearing,
)

LONG = "we drove all the way down to the coast with two dogs a tent and nobody else"
LONG_THEN_MORE = (
    Said("Ann", 1.0, LONG, EVERY_PHONE, parts_words=True),
    Said("Ann", 10.4, "then it rained for days", EVERY_PHONE),
)

ON_AND_ON = (
    Said(
        "Ann",
        1.0,
        "one old road went past the mill over a bridge that someone had painted green while we sang songs and counted "
        "cows birds then home again for bread soup tea cake jam milk nuts figs plums until night fell so everybody "
        "slept well",
        EVERY_PHONE,
        parts_words=True,
    ),
)
WITH_PAUSES = (
    Said("Ann", 1.0, "we left early so nobody would have to drive", EVERY_PHONE, parts_words=True),
    Said("Ann", 5.9, "at night then found our tent had no poles", EVERY_PHONE, parts_words=True),
    Said("Ann", 10.8, "because my brother took them out last summer when", EVERY_PHONE, parts_words=True),
    Said("Ann", 15.7, "it rained for three days and he needed something", EVERY_PHONE, parts_words=True),
)


def none_shown_twice(phone: HeldPhone) -> bool:
    words = all_words(phone).split()
    return len(words) == len(set(words))


class TestTalkingAtLength:
    @played
    async def test_who_talks_on_without_a_pause_is_read_as_they_talk_with_no_word_lost_or_doubled(self) -> None:
        said = (
            "last summer we drove all the way down to the coast with two dogs and a tent "
            "that nobody had ever put up before we finally got there then it rained for three days"
        )
        script = [Said("Ann", 1.0, said, EVERY_PHONE, parts_words=True)]
        async with a_session(script) as session:
            host, guest = await the_host(session), await a_guest(session, "kor_Hang")
            await host.tap(sound_at(script, "host"))
            await session.play_for(14)

            assert shown(guest)[0].startswith("[kor_Hang] LAST SUMMER WE DROVE")
            assert all_words(host).startswith("last summer we drove all the way down to the coast with two dogs")

            await session.play_for(9)

            assert shown(host) == [said]

    @pytest.mark.parametrize(("ending", "goes_on", "bubbles"), [(".", ". Then", 2), (",", " then", 1)])
    @played
    async def test_long_talk_goes_on_in_a_new_bubble_only_once_a_sentence_ended(
        self, ending: str, goes_on: str, bubbles: int
    ) -> None:
        def suggests(request: ToRead) -> tuple[str, ...]:
            return tuple(f"{words.replace(ending, '').capitalize()}{ending}" for words in request.hearings)

        async with a_session(
            LONG_THEN_MORE, writer=functools.partial(FakeWriter, delay=0.3, suggests=suggests)
        ) as session:
            host = await the_host_hearing(session, LONG_THEN_MORE, seconds=18)

            assert all_words(host) == f"{LONG.capitalize()}{goes_on} it rained for days{ending}"
            assert len(shown(host)) == bubbles

    @pytest.mark.parametrize(("pause", "bubbles"), [(0.6, 2), (0.4, 1)])
    @played
    async def test_long_talk_without_a_translator_goes_on_in_a_new_bubble_only_after_a_real_pause(
        self, pause: float, bubbles: int
    ) -> None:
        first = LONG_THEN_MORE[0]
        script = [first, Said("Ann", first.end + pause, "then it rained for days", EVERY_PHONE)]
        async with a_session(script, writer=lambda _clock: NoTranslator()) as session:
            host = await the_host_hearing(session, script, seconds=18)

            assert all_words(host) == f"{LONG} then it rained for days"
            assert len(shown(host)) == bubbles

    @played
    async def test_long_talk_waits_for_a_slow_translator_only_until_what_follows_has_settled(self) -> None:
        async with a_session(LONG_THEN_MORE, writer=functools.partial(FakeWriter, delay=30)) as session:
            host = await the_host_hearing(session, LONG_THEN_MORE, seconds=12)

            assert shown(host) == [f"{LONG} then it …"]

            await session.play_for(4)

            assert shown(host) == [f"{LONG} …", "then it rained for days …"]

    @played
    async def test_long_talk_stays_in_one_bubble_at_a_pause_in_a_sentence_read_without_marks(self) -> None:
        async with a_session(LONG_THEN_MORE) as session:
            host = await the_host_hearing(session, LONG_THEN_MORE, seconds=18)

            assert shown(host) == [f"{LONG} then it rained for days"]


class TestASecondPhoneWhileSomeoneTalks:
    @pytest.mark.parametrize(
        ("script", "joins_at"), [(ON_AND_ON, 12.5), (WITH_PAUSES, 2.75), (WITH_PAUSES, 11.0), (WITH_PAUSES, 14.75)]
    )
    @played
    async def test_no_word_is_lost_or_shown_twice_when_a_clearer_phone_joins_while_someone_talks(
        self, script: Sequence[Said], joins_at: float
    ) -> None:
        async with a_session(script, writer=lambda _clock: NoTranslator()) as session:
            host, guest = await the_host(session), await a_guest(session)
            await host.tap(sound_at(script, "host", background=0.004))
            await session.play_for(joins_at)
            await guest.tap(sound_at(script, "guest"))
            while session.now < script[-1].end + 5:
                await session.play_for(0.5)

                assert none_shown_twice(host)

            assert all_words(host) == " ".join(said.words for said in script)

    @pytest.mark.parametrize(
        ("joins_at", "goes_at", "goes"),
        [
            (2.3, 9.4, HeldPhone.stop_recording),
            (4.3, 17.6, HeldPhone.stop_recording),
            (2.3, 9.4, HeldPhone.lose_signal),
            (4.3, 11.0, HeldPhone.lose_signal),
        ],
    )
    @played
    async def test_no_word_is_lost_or_shown_twice_when_the_first_phone_goes_while_someone_talks(
        self, joins_at: float, goes_at: float, goes: Callable[[HeldPhone], Awaitable[None]]
    ) -> None:
        async with a_session(ON_AND_ON, writer=lambda _clock: NoTranslator()) as session:
            host, guest = await the_host(session), await a_guest(session)
            await host.tap(sound_at(ON_AND_ON, "host", background=0.001))
            await session.play_for(joins_at)
            await guest.tap(sound_at(ON_AND_ON, "guest", background=0.0012))
            await session.play_for(goes_at - joins_at)
            await goes(host)
            while session.now < ON_AND_ON[-1].end + 5:
                await session.play_for(0.5)

                assert none_shown_twice(guest)

            assert all_words(guest) == " ".join(said.words for said in ON_AND_ON)

    @played
    async def test_a_noise_in_a_pause_that_only_the_other_phone_hears_adds_no_words(self) -> None:
        script = [
            Said("Ann", 1.0, "we will all meet", EVERY_PHONE),
            Said("Ann", 3.2, "tk", {"guest": 0.2}, lasts=0.15),
            Said("Ann", 3.55, "in the big hall", EVERY_PHONE),
        ]
        async with a_session(script) as session:
            two = await heard_by_two(session, script)
            await session.play_for(12)

            assert shown(two.host) == ["we will all meet in the big hall"]
