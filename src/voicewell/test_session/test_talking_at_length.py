import functools
import itertools
import re
import string
from collections.abc import Callable

import pytest

from voicewell.session.listener.fake import Said, sound_at
from voicewell.session.writer import ToRead, Writer
from voicewell.session.writer.fake import FakeWriter
from voicewell.shared.clock.fake import SteppedClock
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
NEVER_PAUSING = " ".join(
    f"word{one}{other}" for one, other in itertools.product("abcdefghi", string.ascii_lowercase[:20])
)
NEVER_PAUSING_SECONDS = 91
MOST_WORDS_IN_A_BUBBLE = 56
WRITES_WORDS_A_SECOND = 25.0


def in_sentences_of_12_words(request: ToRead) -> tuple[str, ...]:
    ends = NEVER_PAUSING.split()[11::12]
    return tuple(
        " ".join(f"{word}." if word in ends else word for word in words.replace(".", "").split())
        for words in request.hearings
    )


def as_one_sentence(request: ToRead, *, ending: str) -> tuple[str, ...]:
    return tuple(f"{words.replace(ending, '').capitalize()}{ending}" for words in request.hearings)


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
        suggests = functools.partial(as_one_sentence, ending=ending)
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

    @pytest.mark.parametrize("delay", [0.3, 3.0])
    @played
    async def test_who_never_pauses_goes_on_in_a_new_bubble_after_a_sentence(self, delay: float) -> None:
        script = [Said("Ann", 1.0, NEVER_PAUSING, EVERY_PHONE, parts_words=True)]
        marking = functools.partial(FakeWriter, delay=delay, suggests=in_sentences_of_12_words)
        async with a_session(script, writer=marking) as session:
            host = await the_host_hearing(session, script, seconds=NEVER_PAUSING_SECONDS + 15)

            assert all_words(host).replace(".", "") == NEVER_PAUSING
            assert all(words.endswith(".") for words in shown(host))
            assert max(len(words.split()) for words in shown(host)) <= MOST_WORDS_IN_A_BUBBLE

    @played
    async def test_a_title_before_a_name_ends_no_bubble(self) -> None:
        said = " ".join(f"{' '.join(words)} mr" for words in itertools.batched(NEVER_PAUSING.split(), 5))
        script = [Said("Ann", 1.0, said, EVERY_PHONE, parts_words=True)]
        with_titles = functools.partial(
            FakeWriter, delay=0.3, suggests=lambda request: (re.sub(r"\bmr\b", "Mr.", request.hearings[0]),)
        )
        async with a_session(script, writer=with_titles) as session:
            host = await the_host_hearing(session, script, seconds=60)

            assert len(shown(host)) > 1
            assert not any(words.endswith("Mr.") for words in shown(host)[:-1])

    @pytest.mark.parametrize(
        "writer",
        [functools.partial(FakeWriter, delay=0.3), functools.partial(FakeWriter, delay=30), lambda _: NoTranslator()],
        ids=["no marks", "a Translator that hangs", "no Translator"],
    )
    @played
    async def test_who_never_pauses_goes_on_in_a_new_bubble_though_nobody_knows_where_a_sentence_ends(
        self, writer: Callable[[SteppedClock], Writer | NoTranslator]
    ) -> None:
        script = [Said("Ann", 1.0, NEVER_PAUSING, EVERY_PHONE, parts_words=True)]
        async with a_session(script, writer=writer) as session:
            host = await the_host_hearing(session, script, seconds=NEVER_PAUSING_SECONDS + 15)

            assert all_words(host) == NEVER_PAUSING
            assert max(len(words.split()) for words in shown(host)) <= MOST_WORDS_IN_A_BUBBLE

    @played
    async def test_a_translator_that_answers_one_question_at_a_time_keeps_up_with_who_never_pauses(self) -> None:
        def one_at_a_time(clock: SteppedClock) -> FakeWriter:
            writer = FakeWriter(clock, 0.0, suggests=in_sentences_of_12_words)
            writer.words_a_second = WRITES_WORDS_A_SECOND
            return writer

        script = [Said("Ann", 1.0, NEVER_PAUSING, EVERY_PHONE, parts_words=True)]
        async with a_session(script, writer=one_at_a_time) as session:
            host = await the_host_hearing(session, script, seconds=NEVER_PAUSING_SECONDS + 15, reads="kor_Hang")

            assert all_words(host).replace("[kor_Hang] ", "").replace(".", "") == NEVER_PAUSING.upper()

    @pytest.mark.parametrize(("ending", "goes_on", "bubbles"), [(".", ". then", 2), (",", " then", 1)])
    @played
    async def test_long_talk_waits_for_a_slow_translator_to_say_whether_its_sentence_ended(
        self, ending: str, goes_on: str, bubbles: int
    ) -> None:
        suggests = functools.partial(as_one_sentence, ending=ending)
        async with a_session(
            LONG_THEN_MORE, writer=functools.partial(FakeWriter, delay=5, suggests=suggests)
        ) as session:
            host = await the_host_hearing(session, LONG_THEN_MORE, seconds=14)

            assert len(shown(host)) == 1
            assert all_words(host).endswith("nobody else then it rained for days …")

            await session.play_for(8)

            assert all_words(host) == f"{LONG.capitalize()}{goes_on} it rained for days{ending}"
            assert len(shown(host)) == bubbles

    @played
    async def test_words_that_someone_has_answered_never_move_below_the_answer(self) -> None:
        suggests = functools.partial(as_one_sentence, ending=".")
        script = [*LONG_THEN_MORE, Said("Bob", 13.0, "how awful", EVERY_PHONE)]
        async with a_session(script, writer=functools.partial(FakeWriter, delay=5, suggests=suggests)) as session:
            host = await the_host_hearing(session, script, seconds=25)

            assert [words.lower() for words in shown(host)] == [f"{LONG} then it rained for days.", "how awful."]

    @played
    async def test_long_talk_stays_in_one_bubble_at_a_pause_in_a_sentence_read_without_marks(self) -> None:
        async with a_session(LONG_THEN_MORE) as session:
            host = await the_host_hearing(session, LONG_THEN_MORE, seconds=18)

            assert shown(host) == [f"{LONG} then it rained for days"]
