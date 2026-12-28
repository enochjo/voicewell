import json
from collections.abc import Callable, Mapping, MutableSequence, Sequence

import httpx2
import pytest

from voicewell.session.captions.writer.adapter import HaikuWriter
from voicewell.session.captions.writer.fake import FakeWriter
from voicewell.session.hearing.listener.fake import Said, sound_at
from voicewell.session.messages import Bubble, SessionLanguages
from voicewell.shared.anthropic import Anthropic
from voicewell.shared.clock.fake import SteppedClock
from voicewell.shared.desk_link.fake import FakeFrontDesk
from voicewell.test_session.playing import (
    EVERY_PHONE,
    MINUTE,
    a_guest,
    a_session,
    heard_by_two,
    naming,
    played,
    shown,
    the_host,
    the_host_hearing,
    told,
    who_said,
)


class TestReading:
    @played
    async def test_each_reads_every_language_in_their_own_with_what_was_said_beneath_a_translation(self) -> None:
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
            assert guest.screen.bubbles[0].heard == "good morning everyone"
            assert not guest.screen.bubbles[1].heard

    @played
    async def test_words_show_as_they_are_said_before_any_caption(self) -> None:
        script = [Said("Ann", 1.0, "good morning everyone shall we start with the hall", EVERY_PHONE)]
        async with a_session(script) as session:
            host = await the_host_hearing(session, script, seconds=4, reads="kor_Hang")

            (bubble,) = host.screen.bubbles
            assert bubble.speaking
            assert bubble.heard.startswith("good morning")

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
    @pytest.mark.parametrize("changes_after", [3.0, 4.7])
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
        script = [Said("Ann", 1.0, "good morning everyone", EVERY_PHONE)]

        def written_by(clock: SteppedClock) -> FakeWriter:
            writer = FakeWriter(clock, 0.3)
            writer.delay_in["eng_Latn"] = 6.0
            return writer

        async with a_session(script, writer=written_by) as session:
            host, guest = await the_host(session, "kor_Hang"), await a_guest(session)
            await host.tap(sound_at(script, "host"))
            await session.play_for(5.5)

            assert (shown(host), shown(guest)) == (["[kor_Hang] GOOD MORNING EVERYONE"], ["…"])

            await guest.choose("kor_Hang")

            assert shown(guest) == ["[kor_Hang] GOOD MORNING EVERYONE"]

    @played
    async def test_a_language_its_reader_left_still_shows_who_comes_to_it_what_was_said(self) -> None:
        script = [Said("Ann", 1.0, "good morning everyone", EVERY_PHONE)]
        async with a_session(script) as session:
            host = await the_host_hearing(session, script, seconds=6)
            await host.choose("kor_Hang")

            guest = await a_guest(session)

            assert shown(guest) == ["good morning everyone"]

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
            await session.play_for(4.5)

            assert shown(guest) == ["we will meet"]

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
        script = [Said("Ann", 1.0, "good morning everyone", EVERY_PHONE)]

        def written_by(clock: SteppedClock) -> FakeWriter:
            writer = FakeWriter(clock, 10 * MINUTE if late else 0.3)
            writer.fails = not late
            return writer

        async with a_session(script, writer=written_by) as session:
            host = await the_host_hearing(session, script, seconds=MINUTE, reads="kor_Hang")

            assert shown(host) == ["(not captioned)"]
            assert host.screen.bubbles[0].heard == "good morning everyone"

    @played
    async def test_a_caption_given_up_on_still_shows_once_it_comes(self) -> None:
        script = [Said("Ann", 1.0, "good morning everyone", EVERY_PHONE)]
        async with a_session(script, writer=lambda clock: FakeWriter(clock, 12)) as session:
            host = await the_host_hearing(session, script, seconds=13, reads="kor_Hang")

            assert shown(host) == ["(not captioned)"]

            await session.play_for(5)

            assert shown(host) == ["[kor_Hang] GOOD MORNING EVERYONE"]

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
    async def test_a_caption_haiku_was_too_busy_for_still_shows_and_the_host_pays_for_one_cut_off(self) -> None:
        answers = iter(
            [
                httpx2.Response(529, json={"type": "error"}),
                haikus_answer("end_turn", {"english": "Good morning", "korean": "좋은 아침입니다"}, tokens=(1000, 200)),
                haikus_answer("max_tokens", {"english": "Shall we start", "korean": "시작"}, tokens=(3000, 64)),
            ]
        )
        script = [
            Said("Ann", 1.0, "good morning everyone", EVERY_PHONE),
            Said("Ann", 12.0, "shall we start", EVERY_PHONE),
        ]
        front_desk = FakeFrontDesk()
        async with a_session(script, writer=haiku(lambda _asked: next(answers)), front_desk=front_desk) as session:
            host = await the_host_hearing(session, script, seconds=30, reads="kor_Hang")

            assert shown(host) == ["좋은 아침입니다", "(not captioned)"]
            paid = front_desk.heard[-1].haiku
            assert (paid.input_tokens, paid.output_tokens) == (4000, 264)

    @played
    async def test_a_caption_is_marked_unsure_where_only_silent_hearings_agree(self) -> None:
        script = [Said("Ann", 1.0, "twelve bags are left", {"host": 0.1, "guest": 0.005}, misheard_as="")]
        async with a_session(script) as session:
            two = await heard_by_two(session, script)
            await session.play_for(9)

            assert shown(two.host) == ["twelve bags are left (?)"]

    @played
    async def test_a_sound_haiku_finds_no_words_in_leaves_no_bubble(self) -> None:
        script = [Said("Ann", 1.0, "hm hm", EVERY_PHONE)]
        async with a_session(script, writer=haiku(lambda _asked: haikus_words(""))) as session:
            host = await the_host_hearing(session, script, seconds=9)

            assert told(host, Bubble)
            assert shown(host) == []

    @played
    async def test_haiku_is_asked_for_each_readers_own_language(self) -> None:
        written = {"english": "Good morning.", "korean": "좋은 아침입니다."}

        def fills_in(asked: httpx2.Request) -> httpx2.Response:
            wanted = json.loads(asked.content)["output_config"]["format"]["schema"]["required"]
            return haikus_answer("end_turn", {field: written[field] for field in wanted}, tokens=(1000, 10))

        script = [Said("Ann", 1.0, "good morning", EVERY_PHONE)]
        async with a_session(script, writer=haiku(fills_in)) as session:
            guest = await a_guest(session, "kor_Hang")
            host = await the_host_hearing(session, script, seconds=6)

            assert (shown(host), shown(guest)) == (["Good morning."], ["좋은 아침입니다."])

    @played
    async def test_everyone_is_told_who_comes_changes_language_or_goes_and_what_is_spoken_then(self) -> None:
        async with a_session() as session:
            host, guest = await the_host(session), await a_guest(session, "kor_Hang")
            await guest.choose("spa_Latn")
            await guest.leave()

            assert told(host, SessionLanguages) == [
                SessionLanguages((), 1, "joined", None, yours=True),
                SessionLanguages(("eng_Latn",), 1, "joined", "eng_Latn", yours=True),
                SessionLanguages(("eng_Latn",), 2, "joined", None, yours=False),
                SessionLanguages(("eng_Latn", "kor_Hang"), 2, "joined", "kor_Hang", yours=False),
                SessionLanguages(("eng_Latn",), 2, "changed", "spa_Latn", yours=False),
                SessionLanguages(("eng_Latn",), 1, "left", "spa_Latn", yours=False),
            ]
            assert told(guest, SessionLanguages)[-1] == SessionLanguages(
                ("eng_Latn",), 2, "changed", "spa_Latn", yours=True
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
        sent = await sent_to_anthropic(script, [haikus_words(word) for word in said])

        assert len(sent) == len(said)
        assert [word for word in said if word in sent[-1]] == said[1:]

    @played
    async def test_it_is_told_no_name_given_to_a_voice(self) -> None:
        script = [
            Said("Ann", 1.0, "good morning everyone", EVERY_PHONE),
            Said("Ann", 9.0, "shall we start", EVERY_PHONE),
        ]
        sent: list[str] = []
        answers = [haikus_words("good morning everyone"), haikus_words("shall we start")]
        async with a_session(script, writer=haiku_noting(sent, answers)) as session:
            host = await the_host_hearing(session, script, seconds=6)
            await host.say(naming(host, 1, "Rosalind", remember=False))
            await session.play_for(9)

            assert who_said(host) == [("Rosalind", "good morning everyone"), ("Rosalind", "shall we start")]

        _, second = sent
        assert "good morning everyone" in second
        assert "Rosalind" not in second

    @played
    async def test_it_is_sent_every_hearing_of_a_turn(self) -> None:
        script = [Said("Ann", 1.0, "we will meet in the hall", EVERY_PHONE, "wheel meat inner haul")]
        (sent,) = await sent_to_anthropic(script, [haikus_words("we will meet in the hall")])

        assert "we will meet in the hall" in sent
        assert "wheel meat inner haul" in sent

    @played
    async def test_the_last_hearing_it_is_sent_is_the_best_though_others_agree_with_it(self) -> None:
        script = [
            Said("Ann", 1.0, "we will meet", {"host": 0.1, "guest": 0.03}, "wheel meat"),
            Said("Ann", 2.5, "tomorrow", {"host": 0.1, "guest": 0.015}),
        ]
        sent: list[str] = []
        answers = [haikus_words("we will meet tomorrow")]
        async with a_session(script, writer=haiku_noting(sent, answers)) as session:
            await heard_by_two(session, script)
            await session.play_for(9)

        (asked,) = sent
        assert "wheel meat" in asked
        assert asked.rindex("we will meet") == asked.rindex("we will meet tomorrow")


async def sent_to_anthropic(script: Sequence[Said], answers: Sequence[httpx2.Response]) -> list[str]:
    sent: list[str] = []
    async with a_session(script, writer=haiku_noting(sent, answers)) as session:
        host = await the_host(session)
        await host.tap(sound_at(script, "host"))
        await session.play_for(script[-1].end + 6)
    return sent


def haiku_noting(
    sent: MutableSequence[str], answers: Sequence[httpx2.Response]
) -> Callable[[SteppedClock], HaikuWriter]:
    answered = iter(answers)

    def answer(asked: httpx2.Request) -> httpx2.Response:
        sent.append(asked.content.decode())
        return next(answered)

    return haiku(answer)


def haiku(answer: Callable[[httpx2.Request], httpx2.Response]) -> Callable[[SteppedClock], HaikuWriter]:
    return lambda clock: HaikuWriter(Anthropic("key", clock, made=lambda: httpx2.MockTransport(answer)))


def haikus_words(words: str) -> httpx2.Response:
    return haikus_answer("end_turn", {"english": words}, tokens=(1000, 10))


def haikus_answer(why_it_stopped: str, form: Mapping[str, str], *, tokens: tuple[int, int]) -> httpx2.Response:
    read, written = tokens
    return httpx2.Response(
        200,
        json={
            "content": [{"type": "text", "text": json.dumps(form)}],
            "stop_reason": why_it_stopped,
            "usage": {"input_tokens": read, "output_tokens": written},
        },
    )
