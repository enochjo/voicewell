import functools

import pytest

from voicewell.session.listener.fake import Said, sound_at
from voicewell.session.messages import EndSession, plain, sure
from voicewell.session.writer import ToRead, ToTranslate
from voicewell.session.writer.fake import FakeWriter
from voicewell.shared.clock.fake import SteppedClock
from voicewell.shared.languages import SPEAKABLE, may_be_heard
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


class TestCarryingOnAfterAPause:
    @played
    async def test_who_carries_on_after_a_pause_has_their_new_words_added_to_what_stands_for_every_reader(self) -> None:
        script = [
            Said("Ann", 1.0, "we will meet", EVERY_PHONE),
            Said("Ann", 3.7, "in the hall tomorrow at nine", EVERY_PHONE),
        ]
        async with a_session(script) as session:
            guest, third = await a_guest(session, "kor_Hang"), await a_guest(session, "khm_Khmr", name="third")
            host = await the_host_hearing(session, script, seconds=5.5)
            late = await a_guest(session, "kor_Hang", name="late")

            assert shown(host) == ["we will meet in the hall …"]
            assert shown(guest) == shown(late) == ["[kor_Hang] WE WILL MEET in the hall …"]
            assert shown(third) == ["[khm_Khmr] WE WILL MEET in the hall …"]
            assert (host.screen.bubbles[0].heard, guest.screen.bubbles[0].heard) == (
                None,
                sure("we will meet in the hall"),
            )

    @pytest.mark.parametrize(
        ("said", "settled_as", "then"),
        [("내일 할게요", "내일 해요", "그래서"), ("eye fin is did on the trail", "I finished it on the train.", "yes")],
    )
    @played
    async def test_words_that_settled_stay_as_they_are_when_their_speaker_carries_on(
        self, *, said: str, settled_as: str, then: str
    ) -> None:
        first = Said("Ann", 1.0, said, EVERY_PHONE, misheard_as=settled_as)
        script = [first, Said("Ann", first.end + 1.2, then, EVERY_PHONE)]
        reads = next(code for code in SPEAKABLE if may_be_heard(then[0], languages=(code,)))
        async with a_session(script) as session:
            host = await the_host_hearing(session, script, seconds=first.end + 2.3, reads=reads)

            assert shown(host) == [f"{settled_as} {then} …"]

            await session.play_for(5)

            assert all_words(host).startswith(f"{settled_as} {then}")

    @played
    async def test_words_first_taken_for_another_language_make_way_as_someone_carries_on(self) -> None:
        script = [
            Said("Ann", 1.0, "i am sorry", EVERY_PHONE, sounds_like="아이 앰 쏘리"),
            Said("Ann", 3.7, "about that mistake", EVERY_PHONE),
        ]
        async with a_session(script) as session:
            host = await the_host_hearing(session, script, seconds=3.4, reads="kor_Hang")

            assert shown(host) == ["아이 앰 쏘리"]

            await session.play_for(2.1)

            assert shown(host) == ["아이 앰 쏘리 about that mistake …"]

            await session.play_for(3)

            assert shown(host) == ["[kor_Hang] I AM SORRY ABOUT THAT MISTAKE"]

    @played
    async def test_a_translation_that_comes_once_its_speaker_has_carried_on_still_shows(self) -> None:
        script = [
            Said("Ann", 1.0, "we will meet", EVERY_PHONE),
            Said("Ann", 3.7, "in the hall tomorrow at nine", EVERY_PHONE),
        ]
        slow = functools.partial(FakeWriter, delay=0.3, delay_in={"kor_Hang": 1.5})
        async with a_session(script, writer=slow) as session:
            host = await the_host_hearing(session, script, seconds=5.5, reads="kor_Hang")

            assert shown(host) == ["[kor_Hang] WE WILL MEET in the hall …"]

    @played
    async def test_a_late_caption_of_half_a_sentence_never_replaces_the_whole_one(self) -> None:
        script = [
            Said("Ann", 1.0, "we will meet", EVERY_PHONE),
            Said("Ann", 3.7, "in the hall tomorrow at nine", EVERY_PHONE),
        ]
        writers: list[FakeWriter] = []

        def written_by(clock: SteppedClock) -> FakeWriter:
            writers.append(FakeWriter(clock, 6.0))
            return writers[0]

        async with a_session(script, writer=written_by) as session:
            host = await the_host_hearing(session, script, seconds=5)
            writers[0].delay = 0.3
            await session.play_for(5)

            assert shown(host) == ["we will meet in the hall tomorrow at nine"]

            await session.play_for(5)

            assert shown(host) == ["we will meet in the hall tomorrow at nine"]

    @played
    async def test_a_caption_that_failed_is_tried_again_when_its_sentence_goes_on(self) -> None:
        script = [Said("Ann", 1.0, "we will meet", EVERY_PHONE), Said("Ann", 3.6, "there", EVERY_PHONE)]

        def fails(request: ToRead | ToTranslate) -> bool:
            return isinstance(request, ToTranslate) and not plain(request.words).endswith("there")

        async with a_session(script, writer=functools.partial(FakeWriter, delay=0.3, fails=fails)) as session:
            host = await the_host_hearing(session, script, seconds=3.4, reads="kor_Hang")

            assert shown(host) == ["(not captioned)"]

            await session.play_for(8)

            assert shown(host) == ["[kor_Hang] WE WILL MEET THERE"]

    @played
    async def test_a_translation_already_read_stays_though_the_one_with_what_follows_fails(self) -> None:
        script = [
            Said("Ann", 1.0, "we will meet", EVERY_PHONE),
            Said("Ann", 3.7, "in the hall tomorrow at nine", EVERY_PHONE),
        ]

        def fails(request: ToRead | ToTranslate) -> bool:
            return isinstance(request, ToTranslate) and plain(request.words).endswith("nine")

        async with a_session(script, writer=functools.partial(FakeWriter, delay=0.3, fails=fails)) as session:
            host = await the_host_hearing(session, script, seconds=12, reads="kor_Hang")

            assert shown(host) == ["[kor_Hang] WE WILL MEET in the hall tomorrow at nine (not captioned)"]

    @played
    async def test_a_translation_already_read_stays_though_its_newest_words_were_misheard_and_cant_be_translated(
        self,
    ) -> None:
        script = [
            Said("Ann", 1.0, "we will talk", EVERY_PHONE),
            Said("Ann", 3.5, "in the hall and meet", EVERY_PHONE, misheard_as="in the hall and meat"),
        ]

        def suggests(request: ToRead) -> tuple[str, ...]:
            return tuple(words.replace("meat", "meet") for words in request.hearings)

        def fails(request: ToRead | ToTranslate) -> bool:
            return isinstance(request, ToTranslate) and plain(request.words).endswith("meet")

        writer = functools.partial(FakeWriter, delay=0.3, suggests=suggests, fails=fails)
        async with a_session(script, writer=writer) as session:
            host = await the_host_hearing(session, script, seconds=12, reads="kor_Hang")

            assert shown(host) == ["[kor_Hang] WE WILL TALK IN THE HALL AND MEAT (not captioned)"]
            assert host.screen.bubbles[0].heard == sure("we will talk in the hall and meet")

    @played
    async def test_who_changes_my_language_in_a_pause_reads_the_rest_of_the_sentence(self) -> None:
        script = [
            Said("Ann", 1.0, "we will meet", EVERY_PHONE),
            Said("Ann", 3.7, "in the hall tomorrow at nine", EVERY_PHONE),
        ]
        async with a_session(script) as session:
            host, guest = await the_host(session), await a_guest(session)
            await a_guest(session, "kor_Hang", name="third")
            await host.tap(sound_at(script, "host"))
            await session.play_for(4.0)

            assert shown(guest) == ["we will meet"]

            await guest.choose("kor_Hang")
            await session.play_for(0.5)

            assert shown(guest) == ["[kor_Hang] WE WILL MEET in …"]

            await session.play_for(9)

            assert shown(guest) == ["[kor_Hang] WE WILL MEET IN THE HALL TOMORROW AT NINE"]

    @played
    async def test_the_end_takes_no_caption_away(self) -> None:
        script = [
            Said("Ann", 1.0, "we will meet", EVERY_PHONE),
            Said("Ann", 3.7, "in the hall tomorrow at nine", EVERY_PHONE),
        ]
        async with a_session(script) as session:
            guest = await a_guest(session, "kor_Hang")
            host = await the_host_hearing(session, script, seconds=5.5)
            await host.say(EndSession())

            assert shown(host) == ["we will meet in the hall (not captioned)"]
            assert shown(guest) == ["[kor_Hang] WE WILL MEET in the hall (not captioned)"]

    @pytest.mark.parametrize("starts", [4.0, 4.1, 4.2, 4.3])
    @played
    async def test_a_sound_too_short_to_be_a_word_after_a_pause_leaves_no_bubble_waiting(self, starts: float) -> None:
        script = [
            Said("Ann", 1.0, "we will meet at nine", EVERY_PHONE),
            Said("Ann", starts, "tk", EVERY_PHONE, lasts=0.12),
        ]
        async with a_session(script) as session:
            host = await the_host_hearing(session, script, seconds=20)

            assert shown(host) == ["we will meet at nine"]

    @pytest.mark.parametrize(
        ("first", "then", "read_as", "shows"),
        [
            ("see you tomorrow", "hm", "See you tomorrow.", "see you tomorrow hm"),
            ("won", "derful day", "Wonderful day.", "won derful day"),
        ],
    )
    @played
    async def test_a_reading_of_the_whole_never_doubles_or_loses_what_was_heard(
        self, *, first: str, then: str, read_as: str, shows: str
    ) -> None:
        begins = Said("Ann", 1.0, first, EVERY_PHONE)
        script = [begins, Said("Ann", begins.end + 0.6, then, EVERY_PHONE)]

        def suggests(request: ToRead) -> tuple[str, ...]:
            return (read_as,) if request.hearings[0].endswith(then) else request.hearings

        async with a_session(script, writer=functools.partial(FakeWriter, delay=0.3, suggests=suggests)) as session:
            host = await the_host_hearing(session, script, seconds=8)

            assert shown(host) == [shows]

    @played
    async def test_who_goes_on_in_another_language_leaves_the_words_before_as_they_are(self) -> None:
        script = [
            Said("Ann", 1.0, "my mother always says", EVERY_PHONE),
            Said("Ann", 3.8, "천천히 가면 멀리 간다", EVERY_PHONE),
        ]
        async with a_session(script) as session:
            host = await the_host_hearing(session, script, seconds=9)

            assert shown(host) == ["my mother always says", "[eng_Latn] 천천히 가면 멀리 간다"]
