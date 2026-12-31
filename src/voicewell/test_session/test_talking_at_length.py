import functools

import pytest

from voicewell.session.listener.fake import Said, sound_at
from voicewell.session.writer import ToRead
from voicewell.session.writer.fake import FakeWriter
from voicewell.shared.translator import NoTranslator
from voicewell.test_session.playing import (
    EVERY_PHONE,
    a_guest,
    a_session,
    all_words,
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
