import json
from collections.abc import Sequence
from dataclasses import replace
from typing import override

import httpx2
import pytest

from voicewell.session import shipped_config
from voicewell.session.hearing.listener import Heard, Stretch
from voicewell.session.hearing.listener.fake import FakeListener, Said, sound_at
from voicewell.session.phones.captions.writer.adapter import HaikuWriter
from voicewell.session.phones.captions.writer.fake import FakeWriter
from voicewell.session.phones.messages import NameVoice
from voicewell.shared.clock.fake import SteppedClock
from voicewell.shared.desk_link.fake import FakeFrontDesk
from voicewell.test_session.playing import MINUTE, ROOM, a_guest, a_session, played, shown, taps, the_host, who_said


class TestReading:
    @played
    async def test_each_reads_every_language_in_their_own_with_what_was_said_beneath_a_translation(self) -> None:
        script = [
            Said("Ann", 1.0, "good morning everyone", ROOM),
            Said("Minji", 5.0, "안녕하세요 시작할까요", ROOM),
            Said("Dara", 10.0, "សួស្តី អ្នក ទាំងអស់គ្នា", ROOM),
        ]
        async with a_session(script) as session:
            host, guest = await the_host(session, "eng_Latn"), await a_guest(session, "kor_Hang")
            await taps(host, sound_at(script, "host"))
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
            assert guest.screen.bubbles[0].heard == ("good", "morning", "everyone")
            assert guest.screen.bubbles[1].heard == ()

    @played
    async def test_words_show_as_they_are_said_before_any_caption(self) -> None:
        script = [Said("Ann", 1.0, "good morning everyone shall we start with the hall", ROOM)]
        async with a_session(script) as session:
            host = await the_host(session, "kor_Hang")
            await taps(host, sound_at(script, "host"))
            await session.play_for(4)

            (bubble,) = host.screen.bubbles
            assert bubble.speaking
            assert bubble.heard[:2] == ("good", "morning")

    @played
    async def test_who_changes_my_language_reads_on_in_it_and_two_voices_that_become_one_lose_no_word(self) -> None:
        script = [Said("Ann", 1.0, "good morning everyone", ROOM), Said("Bob", 7.0, "shall we start", ROOM)]
        async with a_session(script) as session:
            host, guest = await the_host(session, "eng_Latn"), await a_guest(session, "eng_Latn")
            await taps(host, sound_at(script, "host"))
            await session.play_for(6)
            await guest.choose("kor_Hang")
            await session.play_for(8)

            assert shown(guest) == ["good morning everyone", "[kor_Hang] SHALL WE START"]

            await host.say(NameVoice(1, "Ann", remember=False))
            await host.say(NameVoice(2, "Ann", remember=False))

            assert who_said(host) == [("Ann", "good morning everyone"), ("Ann", "shall we start")]

    @pytest.mark.parametrize("already_read", [True, False])
    @pytest.mark.parametrize("changes_after", [3.0, 4.7])
    @played
    async def test_who_changes_my_language_in_the_middle_of_a_turn_reads_it_finished(
        self, *, already_read: bool, changes_after: float
    ) -> None:
        script = [Said("Ann", 1.0, "good morning everyone shall we", ROOM)]
        async with a_session(script) as session:
            host, guest = await the_host(session, "eng_Latn"), await a_guest(session, "eng_Latn")
            if already_read:
                await a_guest(session, "kor_Hang", name="third")
            await taps(host, sound_at(script, "host"))
            await session.play_for(changes_after)

            assert shown(guest) == ["…"]

            await guest.choose("kor_Hang")
            await session.play_for(8)

            assert shown(guest) == ["[kor_Hang] GOOD MORNING EVERYONE SHALL WE"]

    @played
    async def test_who_changes_my_language_in_a_pause_reads_the_rest_of_the_sentence(self) -> None:
        script = [Said("Ann", 1.0, "we will meet", ROOM), Said("Ann", 3.7, "in the hall tomorrow at nine", ROOM)]
        async with a_session(script) as session:
            host, guest = await the_host(session, "eng_Latn"), await a_guest(session, "eng_Latn")
            await a_guest(session, "kor_Hang", name="third")
            await taps(host, sound_at(script, "host"))
            while shown(guest) != ["we will meet"]:
                await session.play_for(0.1)
            await guest.choose("kor_Hang")
            await session.play_for(0.1)

            assert shown(guest) == ["we will meet"]

            await session.play_for(9)

            assert shown(guest) == ["[kor_Hang] WE WILL MEET IN THE HALL TOMORROW AT NINE"]

    @pytest.mark.parametrize("late", [True, False], ids=["too slow", "failing"])
    @played
    async def test_a_caption_that_never_comes_leaves_the_words_heard_and_nothing_on_its_way(
        self, *, late: bool
    ) -> None:
        script = [Said("Ann", 1.0, "good morning everyone", ROOM)]
        writer = FakeWriter(SteppedClock(), 0)
        writer.fails = not late

        def written_by(clock: SteppedClock) -> FakeWriter:
            writer.answers_after(lambda: clock.sleep(10 * MINUTE if late else 0.3))
            return writer

        async with a_session(script, writer=written_by) as session:
            host = await the_host(session, "kor_Hang")
            await taps(host, sound_at(script, "host"))
            await session.play_for(MINUTE)

            assert shown(host) == ["(not translated)"]
            assert host.screen.bubbles[0].heard == ("good", "morning", "everyone")
            assert len(writer.requests) == 1

    @played
    async def test_a_caption_haiku_was_too_busy_for_still_shows_and_the_host_pays_for_one_cut_off(self) -> None:
        answers = iter(
            [
                httpx2.Response(529, json={"type": "error"}),
                haikus_answer("end_turn", caption="좋은 아침입니다", input_tokens=1000, output_tokens=200),
                haikus_answer("max_tokens", caption="시작", input_tokens=3000, output_tokens=64),
            ]
        )
        script = [Said("Ann", 1.0, "good morning everyone", ROOM), Said("Ann", 12.0, "shall we start", ROOM)]
        front_desk = FakeFrontDesk()

        def written_by(clock: SteppedClock) -> HaikuWriter:
            answering = httpx2.MockTransport(lambda _asked: next(answers))
            return HaikuWriter("key", clock, shipped_config().captions, made=lambda: answering)

        async with a_session(script, writer=written_by, front_desk=front_desk) as session:
            host = await the_host(session, "kor_Hang")
            await taps(host, sound_at(script, "host"))
            await session.play_for(30)

            assert shown(host) == ["좋은 아침입니다", "(not translated)"]
            told = front_desk.heard[-1].haiku
            assert (told.input_tokens, told.output_tokens) == (4000, 264)

    @played
    async def test_a_caption_is_marked_unsure_where_the_two_hearings_of_a_turn_disagree(self) -> None:
        script = [
            Said("Ann", 1.0, "twelve bags are left", ROOM, "noise owl back"),
            Said("Ann", 9.0, "we need more", ROOM),
        ]
        async with a_session(script) as session:
            host = await the_host(session, "eng_Latn")
            await taps(host, sound_at(script, "host"))
            await session.play_for(16)

            assert shown(host) == ["twelve bags are left (?)", "we need more"]

    @pytest.mark.parametrize("others", [("", "", "noise owl back"), ("", "")], ids=["one disagrees", "none has words"])
    @played
    async def test_a_caption_is_marked_unsure_where_only_silent_hearings_agree(self, others: tuple[str, ...]) -> None:
        class MostlyDeaf(FakeListener):
            @override
            async def settled(self, turns: Sequence[Sequence[Stretch]]) -> list[Heard]:
                return [replace(heard, other_hearings=others) for heard in await super().settled(turns)]

        script = [Said("Ann", 1.0, "twelve bags are left", ROOM)]
        async with a_session(MostlyDeaf(script)) as session:
            host = await the_host(session, "eng_Latn")
            await taps(host, sound_at(script, "host"))
            await session.play_for(9)

            assert shown(host) == ["twelve bags are left (?)"]

    @played
    async def test_a_sound_haiku_finds_no_words_in_leaves_no_bubble(self) -> None:
        nothing = haikus_answer("end_turn", caption="", input_tokens=1000, output_tokens=10)

        def written_by(clock: SteppedClock) -> HaikuWriter:
            answering = httpx2.MockTransport(lambda _asked: nothing)
            return HaikuWriter("key", clock, shipped_config().captions, made=lambda: answering)

        script = [Said("Ann", 1.0, "hm hm", ROOM)]
        async with a_session(script, writer=written_by) as session:
            host = await the_host(session, "eng_Latn")
            await taps(host, sound_at(script, "host"))
            await session.play_for(9)

            assert shown(host) == []


def haikus_answer(why_it_stopped: str, *, caption: str, input_tokens: int, output_tokens: int) -> httpx2.Response:
    form = json.dumps({"english": caption, "korean": caption})
    return httpx2.Response(
        200,
        json={
            "content": [{"type": "text", "text": form}],
            "stop_reason": why_it_stopped,
            "usage": {"input_tokens": input_tokens, "output_tokens": output_tokens},
        },
    )
