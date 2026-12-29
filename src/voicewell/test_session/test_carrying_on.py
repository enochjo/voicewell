import functools

import pytest

from voicewell.session.listener.fake import Said, sound_at
from voicewell.session.messages import EndSession
from voicewell.session.writer import ToRead, ToTranslate
from voicewell.session.writer.fake import FakeWriter
from voicewell.shared.clock.fake import SteppedClock
from voicewell.shared.languages import SPEAKABLE, may_be_heard
from voicewell.test_session.playing import (
    EVERY_PHONE,
    a_guest,
    a_session,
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
            assert (host.screen.bubbles[0].heard, guest.screen.bubbles[0].heard) == (None, "we will meet in the hall")

    @pytest.mark.parametrize(
        ("said", "settled_as", "then", "shows"),
        [
            ("내일 할게요", "내일 해요", "그래서", "내일 해요 그래서"),
            ("the ticket was fifteen", "the ticket was five", "so", "the ticket was five so"),
            ("it was fifteen dollar", "It was fifteen dollars.", "so", "It was fifteen dollars. so"),
            ("eye fin is did on the trail", "I finished it on the train.", "yes", "I finished it on the train. yes"),
            ("we will meet", "We will meet ...", "there", "We will meet ... there"),
            ("ខ្ញុំទៅសាលារៀន នៅ", "ខ្ញុំទៅសាលា", "ថ្ងៃស្អែក", "ខ្ញុំទៅសាលា រៀន នៅ ថ្ងៃស្អែក"),
        ],
    )
    @played
    async def test_a_word_heard_differently_as_someone_carries_on_isnt_taken_for_a_new_one(
        self, *, said: str, settled_as: str, then: str, shows: str
    ) -> None:
        first = Said("Ann", 1.0, said, EVERY_PHONE, misheard_as=settled_as)
        script = [first, Said("Ann", first.end + 1.2, then, EVERY_PHONE)]
        reads = next(code for code in SPEAKABLE if may_be_heard(then[0], languages=(code,)))
        async with a_session(script) as session:
            host = await the_host_hearing(session, script, seconds=first.end + 2.3, reads=reads)

            assert shown(host) == [f"{shows} …"]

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

            assert shown(host) == ["…"]
            assert (host.screen.bubbles[0].heard or "").startswith("i am sorry about that")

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
            await session.play_for(4)

            assert shown(host) == ["we will meet in the hall tomorrow at nine"]

            await session.play_for(5)

            assert shown(host) == ["we will meet in the hall tomorrow at nine"]

    @played
    async def test_a_caption_that_failed_is_tried_again_when_its_sentence_goes_on(self) -> None:
        script = [Said("Ann", 1.0, "we will meet", EVERY_PHONE), Said("Ann", 3.6, "...", EVERY_PHONE)]

        def fails(request: ToRead | ToTranslate) -> bool:
            return isinstance(request, ToTranslate) and not request.said.words.endswith("...")

        async with a_session(script, writer=functools.partial(FakeWriter, delay=0.3, fails=fails)) as session:
            host = await the_host_hearing(session, script, seconds=3.4, reads="kor_Hang")

            assert shown(host) == ["(not captioned)"]

            await session.play_for(8)

            assert shown(host) == ["[kor_Hang] WE WILL MEET ..."]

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
            await session.play_for(0.1)

            assert shown(guest) == ["[kor_Hang] WE WILL MEET …"]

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
