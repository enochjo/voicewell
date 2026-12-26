import dataclasses
from collections.abc import Callable, Sequence
from contextlib import AbstractAsyncContextManager

import httpx2
import pytest

from voicewell.played_table import Table, table
from voicewell.session import HowPlayed, Outside, as_shipped
from voicewell.session.bubbles import GlotLid
from voicewell.session.bubbles.punctuator import WordsAsHeard
from voicewell.session.bubbles.punctuator.fake import FakePunctuator
from voicewell.session.bubbles.telling_language.fake import FakeGlotLid
from voicewell.session.bubbles.translator.adapter import HaikuTranslator
from voicewell.session.bubbles.translator.fake import FakeTranslator
from voicewell.session.hearing.listener.fake import FakeListener, Said, sound_at
from voicewell.session.phones.messages import NameVoice
from voicewell.session.transcript import NothingRemembered
from voicewell.shared.clock.stepped import SteppedClock
from voicewell.shared.desk_link.fake import FakeFrontDesk
from voicewell.test_session.playing import MINUTE, ROOM, a_guest, a_session, answering, played, shown, taps, the_host

ASKED_AT_MOST = 2


class TestReading:
    @played
    async def test_each_reads_their_own_language_as_heard_and_the_other_translated(self) -> None:
        script = [
            Said("Ann", 1.0, "good morning everyone.", ROOM),
            Said("Minji", 5.0, "이번 quarter의 budget은 작년보다 많아요.", ROOM),
            Said("Dara", 10.0, "សួស្តី អ្នក ទាំងអស់គ្នា", ROOM),
        ]
        async with a_session(script) as session:
            host, guest = await the_host(session, "eng_Latn"), await a_guest(session, "kor_Hang")
            await taps(host, sound_at(script, "host"))
            await session.play_for(18)

            assert shown(host) == [
                "good morning everyone.",
                "[eng_Latn] 이번 QUARTER의 BUDGET은 작년보다 많아요.",
                "សួស្តី អ្នក ទាំងអស់គ្នា (not translated)",
            ]
            assert shown(guest) == [
                "[kor_Hang] GOOD MORNING EVERYONE.",
                "이번 quarter의 budget은 작년보다 많아요.",
                "សួស្តី អ្នក ទាំងអស់គ្នា (not translated)",
            ]

    @played
    async def test_an_english_word_beside_a_korean_one_is_read_as_korean_without_stopping_to_load_a_model(
        self,
    ) -> None:
        script = [Said("Minji", 1.0, "AI 회의", ROOM), Said("Minji", 6.0, "okay 네", ROOM)]
        async with a_session_loading(refuse_to_load, script, as_shipped()) as session:
            host, guest = await the_host(session, "eng_Latn"), await a_guest(session, "kor_Hang")
            await taps(host, sound_at(script, "host"))
            await session.play_for(12)

            assert shown(host) == ["[eng_Latn] AI 회의", "[eng_Latn] OKAY 네"]
            assert shown(guest) == ["AI 회의", "okay 네"]

    @played
    async def test_chinese_is_told_from_japanese_where_both_are_written_in_chinese_characters(self) -> None:
        shipped = as_shipped()
        how = HowPlayed(shipped.config, shipped.scorers, frozenset({"zho_Hans", "jpn_Jpan"}))
        script = [Said("Li", 1.0, "我们 明天 开会", ROOM), Said("Aoi", 6.0, "会議室", ROOM)]
        glotlid = FakeGlotLid({"们": "__label__cmn_Hani", "議": "__label__jpn_Jpan"})
        people_are_in = False

        def load() -> GlotLid:
            return refuse_to_load() if people_are_in else glotlid

        async with a_session_loading(load, script, how) as session:
            people_are_in = True
            host, guest = await the_host(session, "zho_Hans"), await a_guest(session, "jpn_Jpan")
            await taps(host, sound_at(script, "host"))
            await session.play_for(12)

            assert shown(host) == ["我们 明天 开会", "[zho_Hans] 会議室"]
            assert shown(guest) == ["[jpn_Jpan] 我们 明天 开会", "会議室"]

    @played
    async def test_who_changes_my_language_reads_on_in_it_losing_no_word_shown_when_two_voices_become_one(self) -> None:
        script = [
            Said("Ann", 1.0, "good morning everyone.", ROOM),
            Said("Bob", 3.6, "shall we start with the hall.", ROOM),
        ]
        async with a_session(script) as session:
            host, guest = await the_host(session, "eng_Latn"), await a_guest(session, "eng_Latn")
            await a_guest(session, "kor_Hang", name="third")
            await taps(host, sound_at(script, "host"))
            await session.play_for(5)
            await guest.choose("kor_Hang")
            await session.play_for(7)

            assert shown(guest) == ["good morning everyone.", "[kor_Hang] SHALL WE START WITH THE HALL."]

            await host.say(NameVoice(1, "Ann", remember=False))
            await host.say(NameVoice(2, "Ann", remember=False))

            assert shown(guest) == ["[kor_Hang] GOOD MORNING EVERYONE. [kor_Hang] SHALL WE START WITH THE HALL."]

    @played
    async def test_two_voices_that_become_one_are_read_with_the_mark_between_them_once_in_arabic_too(self) -> None:
        script = [Said("Ann", 1.0, "good morning everyone.", ROOM), Said("Bob", 3.6, "shall we start.", ROOM)]
        haiku = haiku_answering(
            haikus_answer("tool_use", translation="صباح الخير،", input_tokens=1000, output_tokens=200),
            haikus_answer("tool_use", translation="، هل نبدأ؟", input_tokens=1000, output_tokens=200),
        )
        async with a_session(script, translator=answering(haiku)) as session:
            host, reader = await the_host(session, "eng_Latn"), await a_guest(session, "arb_Arab")
            await taps(host, sound_at(script, "host"))
            await session.play_for(12)

            assert shown(reader) == ["صباح الخير،", "، هل نبدأ؟"]

            await host.say(NameVoice(1, "Ann", remember=False))
            await host.say(NameVoice(2, "Ann", remember=False))

            assert shown(reader) == ["صباح الخير، هل نبدأ؟"]

    @pytest.mark.parametrize("late", [True, False], ids=["too slow", "failing"])
    @played
    async def test_a_translation_that_never_comes_leaves_nothing_on_its_way_and_is_not_asked_for_for_ever(
        self, *, late: bool
    ) -> None:
        script = [Said("Ann", 1.0, "good morning everyone.", ROOM)]
        translator = FakeTranslator(SteppedClock(), 0)
        translator.fails = not late
        async with a_session(script, translator=answering(translator, after=30 if late else 0.3)) as session:
            host = await the_host(session, "eng_Latn")
            reader = await a_guest(session, "kor_Hang")
            await taps(host, sound_at(script, "host"))
            await session.play_for(4)

            assert shown(reader) == ["…"]

            await session.play_for(MINUTE)

            assert shown(reader) == [""]
            assert len(translator.requests) <= ASKED_AT_MOST

    @played
    async def test_words_whose_translation_failed_are_translated_with_those_said_next(self) -> None:
        script = [Said("Ann", 1.0, "good morning everyone. shall we start with the hall or the food today.", ROOM)]
        translator = FakeTranslator(SteppedClock(), 0)
        translator.fails = True
        async with a_session(script, translator=answering(translator)) as session:
            host = await the_host(session, "eng_Latn")
            reader = await a_guest(session, "kor_Hang")
            await taps(host, sound_at(script, "host"))
            await session.play_for(7)

            assert translator.requests

            translator.fails = False
            await session.play_for(8)

            assert shown(reader) == [
                "[kor_Hang] GOOD MORNING EVERYONE. [kor_Hang] SHALL WE START WITH THE HALL OR THE FOOD TODAY."
            ]

    @played
    async def test_a_translation_haiku_was_too_busy_for_still_shows_and_the_host_pays_for_one_cut_off(self) -> None:
        overloaded = httpx2.Response(529, json={"type": "error"})
        whole = haikus_answer("tool_use", translation="좋은 아침입니다", input_tokens=1000, output_tokens=200)
        cut_off = haikus_answer("max_tokens", translation="시작", input_tokens=3000, output_tokens=64)
        haiku = haiku_answering(overloaded, whole, cut_off)
        script = [Said("Ann", 1.0, "good morning everyone.", ROOM), Said("Ann", 9.0, "shall we start.", ROOM)]
        front_desk = FakeFrontDesk()
        async with a_session(script, translator=answering(haiku), front_desk=front_desk) as session:
            host = await the_host(session, "eng_Latn")
            reader = await a_guest(session, "kor_Hang")
            await taps(host, sound_at(script, "host"))
            await session.play_for(16)

            assert shown(reader) == ["좋은 아침입니다", ""]

            await session.play_for(10)

            haiku_told = front_desk.heard[-1].haiku
            assert (haiku_told.input_tokens, haiku_told.output_tokens) == (4000, 264)

    @played
    async def test_words_haiku_answered_unreadably_are_translated_with_those_said_next(self) -> None:
        unreadable = haikus_answer("tool_use", translation=None, input_tokens=1000, output_tokens=200)
        whole = haikus_answer(
            "tool_use", translation="좋은 아침입니다 시작할까요", input_tokens=1000, output_tokens=200
        )
        script = [Said("Ann", 1.0, "good morning everyone. shall we start.", ROOM)]
        async with a_session(script, translator=answering(haiku_answering(unreadable, whole))) as session:
            host = await the_host(session, "eng_Latn")
            reader = await a_guest(session, "kor_Hang")
            await taps(host, sound_at(script, "host"))
            await session.play_for(16)

            assert shown(reader) == ["좋은 아침입니다 시작할까요"]

    @played
    async def test_english_is_read_with_capitals_and_punctuation_each_sentence_starting_with_a_capital(self) -> None:
        script = [Said("Ann", 1.0, "good morning everyone did nasa call bob", ROOM)]
        punctuator = FakePunctuator(["good morning, everyone. did NASA call Bob?"])
        async with a_session(script, punctuator=punctuator) as session:
            host = await the_host(session, "eng_Latn")
            await taps(host, sound_at(script, "host"))
            await session.play_for(12)

            assert shown(host) == ["Good morning, everyone. Did NASA call Bob?"]

    @played
    async def test_a_speech_too_long_for_one_bubble_goes_on_with_a_capital_only_where_a_sentence_starts(self) -> None:
        script = [
            Said("Ann", 1.0, "we show it to people in", ROOM),
            Said("Ann", 5.0, "the london office next monday", ROOM),
            Said("Ann", 8.5, "now lunch is ready", ROOM),
        ]
        punctuator = FakePunctuator(["we show it to people in the London office next Monday. now lunch is ready."])
        shipped = as_shipped()
        translation = dataclasses.replace(shipped.config.translation, longest_bubble_seconds=3.0)
        how = dataclasses.replace(shipped, config=dataclasses.replace(shipped.config, translation=translation))
        async with a_session(script, how=how, punctuator=punctuator) as session:
            host = await the_host(session, "eng_Latn")
            await taps(host, sound_at(script, "host"))
            await session.play_for(16)

            assert shown(host) == ["We show it to people in", "the London office next Monday.", "Now lunch is ready."]

    @played
    async def test_the_last_word_of_a_bubble_gets_its_mark_only_once_the_bubble_has_ended(self) -> None:
        script = [
            Said("Ann", 1.6, "good morning everyone", ROOM),
            Said("Ann", 4.0, "이번 회의는 작년보다 조금 많이 길어요", ROOM),
        ]
        async with a_session(script, punctuator=FakePunctuator(["Good morning, everyone."])) as session:
            host = await the_host(session, "eng_Latn")
            await a_guest(session, "kor_Hang")
            await taps(host, sound_at(script, "host"))
            await session.play_for(7)

            assert shown(host) == ["Good morning, everyone"]

            await session.play_for(2)

            assert shown(host)[0] == "Good morning, everyone."

    @played
    async def test_english_beneath_its_translation_is_punctuated_though_it_is_translated_from_the_bare_words(
        self,
    ) -> None:
        script = [Said("Ann", 1.0, "good morning everyone", ROOM)]
        async with a_session(script, punctuator=FakePunctuator(["Good morning, everyone."])) as session:
            host, guest = await the_host(session, "eng_Latn"), await a_guest(session, "kor_Hang")
            await taps(host, sound_at(script, "host"))
            await session.play_for(8)

            assert guest.screen.bubbles[0].heard == ("Good", "morning,", "everyone.")
            assert shown(guest) == ["[kor_Hang] GOOD MORNING EVERYONE"]

    @played
    async def test_korean_is_read_as_heard_even_where_it_borrows_an_english_word(self) -> None:
        script = [Said("Minji", 1.0, "ai 회의", ROOM)]
        async with a_session(script, punctuator=FakePunctuator(["AI 회의."])) as session:
            host = await the_host(session, "kor_Hang")
            await taps(host, sound_at(script, "host"))
            await session.play_for(8)

            assert shown(host) == ["ai 회의"]


def a_session_loading(
    load: Callable[[], GlotLid], script: Sequence[Said], how: HowPlayed
) -> AbstractAsyncContextManager[Table]:
    def outside(clock: SteppedClock) -> Outside:
        translator = answering(FakeTranslator(SteppedClock(), 0))(clock)
        listener = FakeListener(script, ("the Listener's fake",))
        return Outside(listener, translator, FakeFrontDesk(), clock, NothingRemembered(), WordsAsHeard(), load)

    return table(outside, how)


def refuse_to_load() -> GlotLid:
    raise AssertionError("a session with people in it stopped to load a model")


def haiku_answering(*answers: httpx2.Response) -> HaikuTranslator:
    coming = iter(answers)
    transport = httpx2.MockTransport(lambda _: next(coming))
    return HaikuTranslator("a key", SteppedClock(), as_shipped().config.translation, made=lambda: transport)


def haikus_answer(
    stop_reason: str, *, translation: str | None, input_tokens: int, output_tokens: int
) -> httpx2.Response:
    form = {"clauses": [{"last_word": 3, "translation": translation}]}
    return httpx2.Response(
        200,
        json={
            "content": [{"type": "tool_use", "name": "show_clauses", "input": form}],
            "stop_reason": stop_reason,
            "usage": {"input_tokens": input_tokens, "output_tokens": output_tokens},
        },
    )
