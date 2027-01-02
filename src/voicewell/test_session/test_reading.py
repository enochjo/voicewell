import functools
import json
from collections.abc import Callable, Mapping, MutableSequence, Sequence

import httpx2
import pytest

from voicewell.session.listener.fake import Said, sound_at
from voicewell.session.messages import Bubble, EndSession, Words, plain, sure
from voicewell.session.writer import ToRead, ToTranslate, Writer
from voicewell.session.writer.adapter import PromptingWriter, writer_of
from voicewell.session.writer.fake import FakeWriter
from voicewell.shared.clock.fake import SteppedClock
from voicewell.shared.desk_link.fake import FakeFrontDesk
from voicewell.shared.languages import LANGUAGES, LanguageCode
from voicewell.shared.translator import Haiku, NoTranslator
from voicewell.shared.translator.fake import FakeTranslator
from voicewell.test_session.playing import (
    EVERY_PHONE,
    MINUTE,
    a_guest,
    a_session,
    naming,
    played,
    shown,
    the_host,
    the_host_hearing,
    told,
    who_said,
)

GOES_ON = (Said("Ann", 1.0, "we will meet", EVERY_PHONE), Said("Ann", 3.6, "there", EVERY_PHONE))


def doubted(words: Words | None) -> list[str]:
    return [part.says for part in words or () if part.in_doubt]


def fails_until_it_goes_on(request: ToRead | ToTranslate) -> bool:
    return isinstance(request, ToTranslate) and not plain(request.words).endswith("there")


def with_marks(words: Words) -> str:
    return "".join(f"«{part.says}»" if part.in_doubt else part.says for part in words)


class TestReading:
    @played
    async def test_each_reads_every_language_in_their_own_and_is_told_what_was_said_with_a_translation(self) -> None:
        script = [
            Said("Ann", 1.0, "good morning everyone", EVERY_PHONE),
            Said("Minji", 5.0, "안녕하세요 시작할까요", EVERY_PHONE),
            Said("Dara", 10.0, "សួស្តី អ្នក ទាំងអស់គ្នា", EVERY_PHONE),
        ]
        async with a_session(script) as session:
            host, guest = await the_host(session), await a_guest(session, "kor_Hang")
            await host.tap(sound_at(script, "host"))
            await session.play_for(18)

            assert shown(host) == [
                "good morning everyone",
                "[eng_Latn] 안녕하세요 시작할까요",
                "[eng_Latn] សួស្តី អ្នក ទាំងអស់គ្នា",
            ]
            assert shown(guest) == [
                "[kor_Hang] GOOD MORNING EVERYONE",
                "안녕하세요 시작할까요",
                "[kor_Hang] សួស្តី អ្នក ទាំងអស់គ្នា",
            ]
            assert guest.screen.bubbles[0].heard == sure("good morning everyone")
            assert not guest.screen.bubbles[1].heard

    @played
    async def test_words_show_as_they_are_said_before_any_caption(self) -> None:
        script = [Said("Ann", 1.0, "good morning everyone shall we start with the hall", EVERY_PHONE)]
        async with a_session(script) as session:
            host = await the_host_hearing(session, script, seconds=4, reads="kor_Hang")

            (bubble,) = host.screen.bubbles
            assert bubble.progress == "on_its_way"
            assert plain(bubble.heard or ()).startswith("good morning")

    @played
    async def test_who_changed_my_language_still_sees_two_voices_become_one(self) -> None:
        script = [
            Said("Ann", 1.0, "good morning everyone", EVERY_PHONE),
            Said("Bob", 7.0, "shall we start", EVERY_PHONE),
        ]
        async with a_session(script) as session:
            host, guest = await the_host(session), await a_guest(session)
            await host.tap(sound_at(script, "host"))
            await session.play_for(6)
            await guest.choose("kor_Hang")
            await session.play_for(8)

            await host.say(naming(host, 2, "Ann", remember=False))
            await host.say(naming(host, 1, "Ann", remember=False))

            assert who_said(guest) == [("Ann", "good morning everyone"), ("Ann", "[kor_Hang] SHALL WE START")]

    @pytest.mark.parametrize("already_read", [True, False])
    @pytest.mark.parametrize("changes_after", [3.0, 3.6])
    @played
    async def test_who_changes_my_language_in_the_middle_of_a_turn_reads_it_finished(
        self, *, already_read: bool, changes_after: float
    ) -> None:
        script = [Said("Ann", 1.0, "good morning everyone shall we", EVERY_PHONE)]
        async with a_session(script) as session:
            host, guest = await the_host(session), await a_guest(session)
            if already_read:
                await a_guest(session, "kor_Hang", name="third")
            await host.tap(sound_at(script, "host"))
            await session.play_for(changes_after)

            assert shown(guest) == ["…"]

            await guest.choose("kor_Hang")
            await session.play_for(8)

            assert shown(guest) == ["[kor_Hang] GOOD MORNING EVERYONE SHALL WE"]

    @played
    async def test_who_changes_my_language_to_one_already_written_reads_it_at_once(self) -> None:
        script = [Said("Minji", 1.0, "안녕하세요 시작할까요", EVERY_PHONE)]
        slow_in_english = functools.partial(FakeWriter, delay=0.3, delay_in={"eng_Latn": 6.0})
        async with a_session(script, writer=slow_in_english) as session:
            host, guest = await the_host(session, "khm_Khmr"), await a_guest(session)
            await host.tap(sound_at(script, "host"))
            await session.play_for(5.5)

            assert (shown(host), shown(guest)) == (["[khm_Khmr] 안녕하세요 시작할까요"], ["…"])

            await guest.choose("khm_Khmr")

            assert shown(guest) == ["[khm_Khmr] 안녕하세요 시작할까요"]

    @played
    async def test_a_language_its_reader_left_still_shows_who_comes_to_it_what_was_said(self) -> None:
        script = [Said("Ann", 1.0, "good morning everyone", EVERY_PHONE)]
        async with a_session(script) as session:
            host = await the_host_hearing(session, script, seconds=6)
            await host.choose("kor_Hang")

            guest = await a_guest(session)

            assert shown(guest) == ["good morning everyone"]

    @played
    async def test_more_is_said_to_be_coming_until_the_words_can_change_no_more(self) -> None:
        script = [Said("Ann", 1.0, "twelve bags are left", EVERY_PHONE, misheard_as="shelf bags or lift")]
        async with a_session(script, writer=suggesting("Twelve bags are left.")) as session:
            guest = await a_guest(session, "kor_Hang")
            host = await the_host_hearing(session, script, seconds=4.6)

            assert shown(host) == ["shelf bags or lift …"]
            assert shown(guest) == ["[kor_Hang] SHELF BAGS OR LIFT …"]

            await session.play_for(4)

            assert shown(host) == ["Twelve bags are left."]
            assert shown(guest) == ["[kor_Hang] TWELVE BAGS ARE LEFT."]

    @played
    async def test_a_caption_whose_words_could_still_have_changed_is_finished_by_the_end(self) -> None:
        script = [Said("Ann", 1.0, "good morning everyone", EVERY_PHONE)]
        async with a_session(script, writer=suggesting("Good morning, everyone.")) as session:
            guest = await a_guest(session, "kor_Hang")
            host = await the_host_hearing(session, script, seconds=4)

            assert (shown(host), shown(guest)) == (["good morning everyone …"], ["[kor_Hang] GOOD MORNING EVERYONE …"])

            await host.say(EndSession())

            assert (shown(host), shown(guest)) == (["good morning everyone"], ["[kor_Hang] GOOD MORNING EVERYONE"])

    @pytest.mark.parametrize("late", [True, False], ids=["too slow", "failing"])
    @played
    async def test_without_haiku_only_who_reads_another_language_is_left_with_the_words_heard(
        self, *, late: bool
    ) -> None:
        script = [Said("Ann", 1.0, "good morning everyone", EVERY_PHONE)]
        writer = functools.partial(FakeWriter, delay=10 * MINUTE if late else 0.3, fails=lambda _request: not late)
        async with a_session(script, writer=writer) as session:
            guest = await a_guest(session)
            host = await the_host_hearing(session, script, seconds=MINUTE, reads="kor_Hang")

            assert shown(guest) == ["good morning everyone"]
            assert shown(host) == ["(not captioned)"]
            assert host.screen.bubbles[0].heard == sure("good morning everyone")

    @played
    async def test_a_caption_given_up_on_still_shows_once_it_comes(self) -> None:
        script = [Said("Ann", 1.0, "good morning everyone", EVERY_PHONE)]
        slow_in_korean = functools.partial(FakeWriter, delay=0.3, delay_in={"kor_Hang": 12.0})
        async with a_session(script, writer=slow_in_korean) as session:
            host = await the_host_hearing(session, script, seconds=13.5, reads="kor_Hang")

            assert shown(host) == ["(not captioned)"]

            await session.play_for(5)

            assert shown(host) == ["[kor_Hang] GOOD MORNING EVERYONE"]

    @played
    async def test_a_caption_haiku_was_too_busy_for_still_shows_and_the_host_pays_for_one_cut_off(self) -> None:
        korean = iter(
            [
                httpx2.Response(529, json={"type": "error"}),
                haikus_answer(
                    "end_turn", {"english": "Good morning.", "korean": "좋은 아침입니다"}, tokens=(1000, 200)
                ),
                haikus_answer("max_tokens", {"english": "Good"}, tokens=(3000, 64)),
            ]
        )

        def answer(asked: httpx2.Request) -> httpx2.Response:
            if b'"readings"' in asked.content:
                return haikus_answer("end_turn", {"readings": ["Good morning everyone."]}, tokens=(1000, 10))
            return next(korean)

        script = [
            Said("Ann", 1.0, "good morning everyone", EVERY_PHONE),
            Said("Ann", 12.0, "good morning everyone", EVERY_PHONE),
        ]
        front_desk = FakeFrontDesk()
        async with a_session(script, writer=over_the_web(answer), front_desk=front_desk) as session:
            host = await the_host_hearing(session, script, seconds=30, reads="kor_Hang")

            assert shown(host) == ["좋은 아침입니다", "(not captioned)"]
            paid = front_desk.heard[-1].haiku
            assert (paid.input_tokens, paid.output_tokens) == (6000, 284)

    @played
    async def test_only_the_words_that_hardly_fit_the_sound_are_in_doubt_in_every_language(self) -> None:
        script = [Said("Ann", 1.0, "twelve bags are left", EVERY_PHONE, misheard_as="shelf bags or lift")]
        async with a_session(script) as session:
            host, guest = await the_host(session), await a_guest(session, "kor_Hang")
            await host.tap(sound_at(script, "host"))
            await session.play_for(9)

            assert shown(host) == ["shelf bags or lift"]
            assert shown(guest) == ["[kor_Hang] SHELF BAGS OR LIFT"]
            assert doubted(host.screen.bubbles[0].caption) == ["shelf", "or", "lift"]
            assert doubted(guest.screen.bubbles[0].caption) == ["SHELF", "OR", "LIFT"]
            assert doubted(guest.screen.bubbles[0].heard) == ["shelf", "or", "lift"]

    @played
    async def test_a_word_in_doubt_stays_so_while_they_talk_on_and_what_is_being_said_is_not(self) -> None:
        script = [
            Said("Ann", 1.0, "twelve bags are left", EVERY_PHONE, misheard_as="shelf bags are left"),
            Said("Ann", 3.6, "so we can all go home now", EVERY_PHONE, misheard_as="so we can all go foam now"),
        ]
        async with a_session(script) as session:
            host = await the_host_hearing(session, script, seconds=9)

            settled = [each.caption for each in told(host, Bubble) if "shelf" in plain(each.caption)]
            assert {tuple(doubted(caption)) for caption in settled} == {("shelf",), ("shelf", "foam")}

    @played
    async def test_a_word_with_a_mark_inside_it_is_in_doubt_as_one(self) -> None:
        script = [Said("Ann", 1.0, "we can go", EVERY_PHONE, misheard_as="we don't go")]
        async with a_session(script) as session:
            host = await the_host_hearing(session, script, seconds=9)

            assert doubted(host.screen.bubbles[0].caption) == ["don't"]

    @played
    @pytest.mark.parametrize(
        ("into", "marked", "copied"),
        [
            ("spa_Latn", "Quedan bolsas de «estante».", [("de estante", "estante")]),
            ("spa_Latn", "Quedan 12 bolsas y «2» «estantes».", [("y 2", "2"), ("2 estantes", "estantes")]),
            ("spa_Latn", "Quedan bolsas de estante.", [("shelf bags", "shelf")]),
            ("spa_Latn", "Quedan dos bolsas y «dos» estantes.", [("y dos estantes", "dos")]),
            ("spa_Latn", "Quedan «dos» bolsas y dos estantes.", [("dos bolsas", "dos"), ("dos bolsas", "dos")]),
            ("spa_Latn", "Quedan «dos bolsas» ahí.", [("Quedan dos", "dos"), ("dos bolsas", "dos bolsas")]),
            ("kor_Hang", "네덜란드에 «네» 개 있어요.", [("nowhere in it", "네")]),
        ],
    )
    async def test_the_words_of_a_translation_that_say_what_was_hard_to_hear_are_in_doubt(
        self, into: LanguageCode, marked: str, copied: Sequence[tuple[str, str]]
    ) -> None:
        asked = list[str]()
        language, translation = LANGUAGES[into].english_name.lower(), marked.replace("«", "").replace("»", "")

        def answer(request: httpx2.Request) -> httpx2.Response:
            if b'"readings"' in request.content:
                return haikus_answer("end_turn", {"readings": ["Shelf bags are left."]}, tokens=(1, 1))
            asked.append(json.loads(request.content)["messages"][0]["content"])
            copies = [{"with_words_around": around, "words": words} for around, words in copied]
            form = {"english": "Shelf bags are left.", language: translation, f"hard_to_hear_in_{language}": copies}
            return haikus_answer("end_turn", form, tokens=(1, 1))

        script = [Said("Ann", 1.0, "twelve bags are left", EVERY_PHONE, misheard_as="shelf bags are left")]
        async with a_session(script, writer=over_the_web(answer)) as session:
            host = await the_host_hearing(session, script, seconds=9, reads=into)

            assert asked[0].lower().count("shelf") > asked[0].lower().count("bags")
            assert shown(host) == [translation]
            assert with_marks(host.screen.bubbles[0].caption) == marked

    @played
    async def test_what_haiku_makes_of_misheard_words_shows_where_it_fits_the_sound(self) -> None:
        script = [Said("Ann", 1.0, "twelve bags are left", EVERY_PHONE, misheard_as="shelf bags or lift")]
        async with a_session(script, writer=suggesting("Shelves, bags or a lift.", "Twelve bags are left.")) as session:
            host = await the_host_hearing(session, script, seconds=9)

            assert shown(host) == ["Twelve bags are left."]

    @played
    async def test_a_translation_shows_at_once_and_is_redone_only_if_the_words_turn_out_different(self) -> None:
        script = [
            Said("Ann", 1.0, "ninety dollars", EVERY_PHONE),
            Said("Ann", 7.0, "twelve bags are left", EVERY_PHONE, misheard_as="shelf bags or lift"),
        ]
        front_desk, writer = FakeFrontDesk(), suggesting("Ninety dollars.", "Twelve bags are left.")
        async with a_session(script, writer=writer, front_desk=front_desk) as session:
            host = await the_host_hearing(session, script, seconds=3.6, reads="kor_Hang")

            assert shown(host) == ["[kor_Hang] NINETY DOLLARS …"]

            await session.play_for(6.8)

            assert shown(host)[1:] == ["[kor_Hang] SHELF BAGS OR LIFT …"]

            await session.play_for(11)

            assert shown(host) == ["[kor_Hang] NINETY DOLLARS", "[kor_Hang] TWELVE BAGS ARE LEFT."]
            paid = front_desk.heard[-1].haiku
            assert (paid.input_tokens, paid.output_tokens) == (3000, 250)

    @played
    async def test_a_sound_that_turns_out_to_hold_no_words_goes_for_who_changed_language_meanwhile(self) -> None:
        script = [Said("Ann", 1.0, "hm hm", EVERY_PHONE)]
        async with a_session(script, writer=suggesting()) as session:
            host = await the_host_hearing(session, script, seconds=3.6)

            assert shown(host) == ["hm hm …"]

            await host.choose("kor_Hang")
            await session.play_for(6)

            assert shown(host) == []

    @played
    async def test_who_comes_to_a_new_language_just_after_a_sentence_need_not_wait_for_haikus_readings(self) -> None:
        script = [Said("Ann", 1.0, "good morning", EVERY_PHONE)]
        slow_to_read = functools.partial(FakeWriter, delay=25.0, delay_in={"kor_Hang": 0.3})
        async with a_session(script, writer=slow_to_read) as session:
            await the_host_hearing(session, script, seconds=3.6)
            guest = await a_guest(session, "kor_Hang")
            await session.play_for(1)

            assert shown(guest) == ["[kor_Hang] GOOD MORNING …"]

    @played
    async def test_who_changes_from_a_language_they_came_back_to_still_reads_what_was_being_said(self) -> None:
        script = [Said("Ann", 57.5, "we will meet in the hall", EVERY_PHONE)]
        slow = functools.partial(FakeWriter, delay=0.3, delay_in={"spa_Latn": 30.0})
        async with a_session(script, writer=slow) as session:
            guest = await a_guest(session, "spa_Latn")
            await guest.choose("kor_Hang")
            await the_host_hearing(session, script, seconds=66)
            await a_guest(session, "rus_Cyrl", name="third")
            await guest.choose("spa_Latn")
            await session.play_for(0.5)
            await guest.choose("rus_Cyrl")
            await session.play_for(3)

            assert shown(guest) == ["[rus_Cyrl] WE WILL MEET IN THE HALL"]

    @played
    async def test_a_page_from_before_a_language_stopped_being_offered_still_reads_in_it(self) -> None:
        script = [Said("Ann", 1.0, "we will meet", EVERY_PHONE)]
        async with a_session(script) as session:
            host = await the_host_hearing(session, script, seconds=6, reads="por_Latn")

            assert shown(host) == ["[por_Latn] WE WILL MEET"]

    @played
    async def test_a_caption_that_fails_only_after_its_sentence_went_on_is_tried_again_too(self) -> None:
        slow = functools.partial(FakeWriter, delay=0.3, delay_in={"kor_Hang": 4.0}, fails=fails_until_it_goes_on)
        async with a_session(GOES_ON, writer=slow) as session:
            host = await the_host_hearing(session, GOES_ON, seconds=14, reads="kor_Hang")

            assert shown(host) == ["[kor_Hang] WE WILL MEET THERE"]

    @played
    async def test_a_translation_that_breaks_down_leaves_the_words_as_heard(self) -> None:
        script = [Said("Ann", 1.0, "we will meet", EVERY_PHONE)]

        def breaks_down(request: ToRead | ToTranslate) -> bool:
            assert isinstance(request, ToRead), "nothing can be translated"
            return False

        async with a_session(script, writer=functools.partial(FakeWriter, delay=0.3, fails=breaks_down)) as session:
            host = await the_host_hearing(session, script, seconds=6, reads="kor_Hang")

            assert shown(host) == ["(not captioned)"]
            assert host.screen.bubbles[0].heard == sure("we will meet")

    @played
    async def test_a_translation_that_hangs_is_asked_for_again_once_its_sentence_went_on(self) -> None:
        writers: list[FakeWriter] = []

        def written_by(clock: SteppedClock) -> FakeWriter:
            writers.append(FakeWriter(clock, 5 * MINUTE))
            return writers[0]

        async with a_session(GOES_ON, writer=written_by) as session:
            host = await the_host_hearing(session, GOES_ON, seconds=3.4, reads="kor_Hang")
            writers[0].delay = 0.3
            await session.play_for(9)

            assert shown(host) == ["[kor_Hang] WE WILL MEET THERE"]

    @played
    async def test_a_finished_caption_stays_until_the_one_in_the_new_language_comes(self) -> None:
        script = [Said("Ann", 1.0, "good morning everyone", EVERY_PHONE)]
        slow = functools.partial(FakeWriter, delay=1.0, delay_in={"kor_Hang": 5.0})
        async with a_session(script, writer=slow) as session:
            host = await the_host_hearing(session, script, seconds=3.5)

            assert shown(host) == ["good morning everyone …"]

            await host.choose("kor_Hang")
            await session.play_for(3)

            assert shown(host) == ["good morning everyone"]

            await session.play_for(4)

            assert shown(host) == ["[kor_Hang] GOOD MORNING EVERYONE"]

    @played
    async def test_a_translation_of_misheard_words_goes_once_the_right_ones_cant_be_translated(self) -> None:
        script = [Said("Ann", 1.0, "twelve bags are left", EVERY_PHONE, misheard_as="shelf bags or lift")]

        def fails(request: ToRead | ToTranslate) -> bool:
            return isinstance(request, ToTranslate) and plain(request.words) == "Twelve bags are left."

        misheard_at_first = functools.partial(
            FakeWriter,
            delay=2.0,
            delay_in={"kor_Hang": 0.3},
            suggests=lambda _asked: ("Twelve bags are left.",),
            fails=fails,
        )
        async with a_session(script, writer=misheard_at_first) as session:
            host = await the_host_hearing(session, script, seconds=4.4, reads="kor_Hang")

            assert shown(host) == ["[kor_Hang] SHELF BAGS OR LIFT …"]

            await session.play_for(8)

            assert shown(host) == ["(not captioned)"]
            assert host.screen.bubbles[0].heard == sure("Twelve bags are left.")

    @played
    async def test_a_word_haiku_spells_with_an_accent_shows_with_it(self) -> None:
        script = [Said("Ann", 1.0, "meet me at the cafe", EVERY_PHONE)]
        async with a_session(script, writer=suggesting("Meet me at the café.")) as session:
            host = await the_host_hearing(session, script, seconds=8)

            assert shown(host) == ["Meet me at the café."]

    @played
    async def test_every_reader_sees_the_same_words_as_heard_once_they_are_spelled_right(self) -> None:
        script = [Said("Ann", 1.0, "icecream please", EVERY_PHONE)]
        async with a_session(script, writer=suggesting("Ice cream, please.")) as session:
            guest = await a_guest(session, "khm_Khmr")
            host = await the_host_hearing(session, script, seconds=9, reads="kor_Hang")

            assert [plain(bubble.heard or ()) for bubble in host.screen.bubbles] == ["Ice cream, please."]
            assert [plain(bubble.heard or ()) for bubble in guest.screen.bubbles] == ["Ice cream, please."]

    @played
    async def test_what_haiku_makes_up_never_shows(self) -> None:
        script = [Said("Ann", 1.0, "ninety dollars", EVERY_PHONE)]
        async with a_session(script, writer=suggesting("Ninety dollars, is that what we have to pay?")) as session:
            host = await the_host_hearing(session, script, seconds=9)

            assert shown(host) == ["ninety dollars"]

    @played
    async def test_a_short_reply_that_sounds_foreign_is_read_in_the_language_its_voice_speaks(self) -> None:
        script = [
            Said("Minji", 1.0, "우리 어머니가 칠 층까지 걸어 올라가셨어요", EVERY_PHONE),
            Said("Ann", 8.0, "then we should find her a chair", EVERY_PHONE),
            Said("Minji", 14.0, "네", EVERY_PHONE, sounds_like="nay"),
            Said("Ann", 19.0, "nay", EVERY_PHONE, sounds_like="네"),
        ]
        async with a_session(script) as session:
            host = await the_host_hearing(session, script, seconds=26, reads="kor_Hang")

            assert [bubble.heard for bubble in host.screen.bubbles] == [
                None,
                sure("then we should find her a chair"),
                None,
                sure("nay"),
            ]

    @played
    async def test_haiku_is_asked_for_each_readers_own_language(self) -> None:
        haiku = FakeTranslator(
            {
                "readings": lambda _given: {"readings": ["Good morning."]},
                "korean": lambda _given: {"english": "Good morning.", "korean": "좋은 아침입니다."},
                "khmer": lambda _given: {"english": "Good morning.", "khmer": "អរុណសួស្តី។"},
            }
        )
        script = [Said("Ann", 1.0, "good morning", EVERY_PHONE)]
        async with a_session(script, writer=lambda _clock: PromptingWriter(haiku)) as session:
            guest, third = await a_guest(session, "kor_Hang"), await a_guest(session, "khm_Khmr", name="third")
            host = await the_host_hearing(session, script, seconds=6)

            assert (shown(host), shown(guest), shown(third)) == (
                ["Good morning."],
                ["좋은 아침입니다."],
                ["អរុណសួស្តី។"],
            )


class TestWhatAnthropicIsSent:
    @played
    async def test_it_is_sent_what_was_said_in_the_12_turns_before_and_no_more(self) -> None:
        said = [
            "apricots",
            "blueberries",
            "cucumbers",
            "damsons",
            "elderflower",
            "fennel",
            "gooseberries",
            "hazelnuts",
            "kumquats",
            "lemons",
            "mushrooms",
            "nectarines",
            "olives",
            "parsley",
        ]
        script = [Said("Ann", 1.0 + 3 * number, word, EVERY_PHONE) for number, word in enumerate(said)]
        sent: list[str] = []
        async with a_session(script, writer=noting(sent)) as session:
            await the_host_hearing(session, script, seconds=script[-1].end + 6)

        assert len(sent) == len(said)
        assert [word for word in said if word in sent[-1]] == said[1:]

    @played
    async def test_it_is_told_no_name_given_to_a_voice(self) -> None:
        script = [
            Said("Ann", 1.0, "good morning everyone", EVERY_PHONE),
            Said("Ann", 9.0, "shall we start", EVERY_PHONE),
        ]
        sent: list[str] = []
        async with a_session(script, writer=noting(sent)) as session:
            host = await the_host_hearing(session, script, seconds=6)
            await host.say(naming(host, 1, "Rosalind", remember=False))
            await session.play_for(9)

            assert who_said(host) == [("Rosalind", "good morning everyone"), ("Rosalind", "shall we start")]

        _, second = sent
        assert "good morning everyone" in second
        assert "Rosalind" not in second


def suggesting(*readings: str) -> Callable[[SteppedClock], FakeWriter]:
    return functools.partial(
        FakeWriter, delay=2.0, delay_in={"kor_Hang": 0.3, "khm_Khmr": 0.3}, suggests=lambda _asked: readings
    )


def noting(sent: MutableSequence[str]) -> Callable[[SteppedClock], Writer | NoTranslator]:
    def answer(asked: httpx2.Request) -> httpx2.Response:
        sent.append(asked.content.decode())
        return haikus_answer("end_turn", {"readings": ["Hm."]}, tokens=(1000, 10))

    return over_the_web(answer)


def over_the_web(
    answer: Callable[[httpx2.Request], httpx2.Response],
) -> Callable[[SteppedClock], Writer | NoTranslator]:
    return lambda clock: writer_of(Haiku("key"), clock, made=lambda: httpx2.MockTransport(answer))


def haikus_answer(why_it_stopped: str, form: Mapping[str, object], *, tokens: tuple[int, int]) -> httpx2.Response:
    read, written = tokens
    return httpx2.Response(
        200,
        json={
            "content": [{"type": "text", "text": json.dumps(form)}],
            "stop_reason": why_it_stopped,
            "usage": {"input_tokens": read, "output_tokens": written},
        },
    )
