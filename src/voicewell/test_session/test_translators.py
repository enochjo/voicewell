import json
import logging
from collections.abc import Callable, Mapping, MutableSequence, Sequence

import httpx2
import pytest

from voicewell.session.ids import PhraseId
from voicewell.session.listener.fake import Said
from voicewell.session.messages import Bubble, NotTranslated
from voicewell.session.writer import Writer
from voicewell.session.writer.adapter import writer_of
from voicewell.shared.clock.fake import SteppedClock
from voicewell.shared.desk_link import NO_HAIKU
from voicewell.shared.desk_link.fake import FakeFrontDesk
from voicewell.shared.languages import SPEAKABLE, LanguageCode
from voicewell.shared.translator import NoTranslator, OpenAiCompatible
from voicewell.test_session.played_orders import (
    Cast,
    Chooses,
    EndsIt,
    Goes,
    IsSaid,
    Leaves,
    Moment,
    PlayedPhone,
    Settles,
    TimePasses,
    phrases_in,
    random_orders,
)
from voicewell.test_session.playing import EVERY_PHONE, a_guest, a_session, played, shown, the_host_hearing, told

GOOD_MORNING = (Said("Ann", 1.0, "good morning everyone", EVERY_PHONE),)
AT_HOME = OpenAiCompatible("http://127.0.0.1:11434/v1", "qwen3:8b", None)

READ_AND_TRANSLATED = 2


class TestAnOpenAiCompatibleServer:
    @played
    async def test_it_translates_and_the_host_pays_nothing_for_haiku(self) -> None:
        asked, front_desk = list[httpx2.Request](), FakeFrontDesk()
        writer = written_by(AT_HOME, says_in_korean(asked, "{}"))
        async with a_session(GOOD_MORNING, writer=writer, front_desk=front_desk) as session:
            host = await the_host_hearing(session, GOOD_MORNING, seconds=30, reads="kor_Hang")

            assert shown(host) == ["좋은 아침입니다"]
            assert front_desk.heard[-1].haiku == NO_HAIKU

        assert {str(each.url) for each in asked} == {"http://127.0.0.1:11434/v1/chat/completions"}
        assert all("authorization" not in each.headers for each in asked)
        assert {json.loads(each.content)["model"] for each in asked} == {"qwen3:8b"}

    @pytest.mark.parametrize(
        ("reads", "named", "caption"),
        [("rus_Cyrl", "russian", "Доброе утро"), ("ukr_Cyrl", "ukrainian", "Доброго ранку")],
    )
    @played
    async def test_it_translates_into_russian_and_ukrainian(
        self, reads: LanguageCode, named: str, caption: str
    ) -> None:
        asked: list[httpx2.Request] = []
        writer = written_by(AT_HOME, says({named: caption}, asked, wrapped="{}"))
        async with a_session(GOOD_MORNING, writer=writer) as session:
            host = await the_host_hearing(session, GOOD_MORNING, seconds=30, reads=reads)

            assert shown(host) == [caption]

        assert any(f"Say the newest turn in {named.capitalize()}" in each.content.decode() for each in asked)

    @pytest.mark.parametrize(
        "wrapped",
        [
            "```json\n{}\n```",
            '<think>\nIs it {"korean": "안녕"}? No.\n</think>\n\n{}',
            "Here it is:\n{}\nAnything else?",
        ],
        ids=["in a code fence", "after thinking", "with a word before and after"],
    )
    @played
    async def test_an_answer_is_found_in_what_a_model_wraps_it_in(self, wrapped: str) -> None:
        async with a_session(GOOD_MORNING, writer=written_by(AT_HOME, says_in_korean([], wrapped))) as session:
            host = await the_host_hearing(session, GOOD_MORNING, seconds=30, reads="kor_Hang")

            assert shown(host) == ["좋은 아침입니다"]

    @played
    async def test_what_a_server_doesnt_take_is_left_out_from_then_on(self) -> None:
        asked: list[httpx2.Request] = []
        answers = says_in_korean([], "{}")

        def picky(request: httpx2.Request) -> httpx2.Response:
            asked.append(request)
            refusals = {
                "max_tokens": "Unsupported parameter: 'max_tokens'. Use 'max_completion_tokens' instead.",
                "reasoning_effort": "This model has no thinking to switch off",
                "response_format": "This model does not support response format `json_schema`",
            }
            sent = json.loads(request.content)
            why = next((why for field, why in refusals.items() if field in sent), None)
            return answers(request) if why is None else httpx2.Response(400, json={"error": {"message": why}})

        script = (*GOOD_MORNING, Said("Ann", 9.0, "good morning everyone", EVERY_PHONE))
        async with a_session(script, writer=written_by(AT_HOME, picky)) as session:
            host = await the_host_hearing(session, script, seconds=8, reads="kor_Hang")
            refused = [each for each in asked if "max_tokens" in json.loads(each.content)]
            asked.clear()
            await session.play_for(12)

            assert shown(host) == ["좋은 아침입니다", "좋은 아침입니다"]
            assert refused
            assert len(asked) == READ_AND_TRANSLATED

    @pytest.mark.parametrize(
        ("address", "asked_at"),
        [
            ("http://localhost:1234", "http://localhost:1234/v1/chat/completions"),
            ("http://localhost:1234/v1/", "http://localhost:1234/v1/chat/completions"),
            ("https://models.test/v1beta/openai", "https://models.test/v1beta/openai/chat/completions"),
        ],
    )
    @played
    async def test_its_address_may_be_given_with_or_without_its_path_and_its_key_goes_along(
        self, address: str, asked_at: str
    ) -> None:
        asked: list[httpx2.Request] = []
        writer = written_by(OpenAiCompatible(address, "any", "a-key"), says_in_korean(asked, "{}"))
        async with a_session(GOOD_MORNING, writer=writer) as session:
            await the_host_hearing(session, GOOD_MORNING, seconds=8, reads="kor_Hang")

        assert {(str(each.url), each.headers["authorization"]) for each in asked} == {(asked_at, "Bearer a-key")}


class TestNoTranslator:
    @played
    async def test_everyone_reads_the_words_as_spoken_as_soon_as_they_settle(self) -> None:
        async with a_session(GOOD_MORNING, writer=untranslated) as session:
            guest = await a_guest(session, "kor_Hang")
            host = await the_host_hearing(session, GOOD_MORNING, seconds=4.6)

            assert (shown(host), shown(guest)) == (["good morning everyone"], ["good morning everyone"])
            assert (told(host, NotTranslated), told(guest, NotTranslated)) == ([NotTranslated()], [NotTranslated()])

    def test_nothing_is_logged_as_going_wrong(self, caplog: pytest.LogCaptureFixture) -> None:
        @played
        async def a_minute() -> None:
            async with a_session(GOOD_MORNING, writer=untranslated) as session:
                await the_host_hearing(session, GOOD_MORNING, seconds=60, reads="kor_Hang")

        with caplog.at_level(logging.WARNING, "voicewell"):
            a_minute()

        assert caplog.messages == []

    def test_whatever_happens_every_phone_reads_what_was_said_and_nothing_is_asked(self) -> None:
        cast = Cast(speakers=2, phrases=4, phones=("a", "b"), languages=SPEAKABLE, names=(), translated=False)

        tried = random_orders(cast, WordsAsSpoken, begins=(), seeds=range(500))

        assert {IsSaid, Settles, Goes, TimePasses, Chooses, Leaves, EndsIt} <= tried.events


class WordsAsSpoken:
    def __init__(self) -> None:
        self._said: dict[PhraseId, IsSaid | Settles] = {}
        self._heard_by: set[tuple[PhraseId, PlayedPhone]] = set()

    def sees(self, moment: Moment) -> None:
        assert not moment.asked, "there is no Translator to ask"
        event, phones = moment.event, moment.phones.values()
        if isinstance(event, IsSaid | Settles):
            self._said[event.phrase] = event
            self._heard_by |= {(event.phrase, phone) for phone in phones if phone.language is not None}
        elif isinstance(event, Goes):
            del self._said[event.phrase]
        for phone in phones:
            read = [
                phrase for bubble in phone.screen.bubbles for phrase in self._read_in(bubble, is_over=moment.is_over)
            ]
            missed = {phrase for phrase in self._said.keys() - read if (phrase, phone) in self._heard_by}
            assert not missed, f"{phone.audio_key} never reads {missed}"
            assert len(read) == len(set(read)), f"{phone.audio_key} reads a Phrase twice"

    def _read_in(self, bubble: Bubble, *, is_over: bool) -> Sequence[PhraseId]:
        words = bubble.caption or bubble.heard or ""
        phrases = [*phrases_in(words)]
        said = [self._said[phrase] for phrase in phrases]
        assert words == " ".join(each.words for each in said)
        if all(isinstance(each, Settles) for each in said):
            assert bubble == Bubble(bubble.id, words, None, "written")
        else:
            assert bubble.progress == ("not_captioned" if is_over else "on_its_way")
        return phrases

    def sees_all_go_well(self, moment: Moment) -> None:
        pass


def untranslated(clock: SteppedClock) -> Writer | NoTranslator:
    return writer_of(NoTranslator(), clock, made=httpx2.AsyncHTTPTransport)


def written_by(
    choice: OpenAiCompatible, answer: Callable[[httpx2.Request], httpx2.Response]
) -> Callable[[SteppedClock], Writer | NoTranslator]:
    return lambda clock: writer_of(choice, clock, made=lambda: httpx2.MockTransport(answer))


def says_in_korean(asked: MutableSequence[httpx2.Request], wrapped: str) -> Callable[[httpx2.Request], httpx2.Response]:
    return says({"korean": "좋은 아침입니다"}, asked, wrapped=wrapped)


def says(
    translated: Mapping[str, str], asked: MutableSequence[httpx2.Request], *, wrapped: str
) -> Callable[[httpx2.Request], httpx2.Response]:
    def answer(request: httpx2.Request) -> httpx2.Response:
        asked.append(request)
        is_to_read = b"readings" in request.content
        form: Mapping[str, object] = (
            {"readings": ["Good morning everyone."]} if is_to_read else {"english": "Good morning.", **translated}
        )
        said = wrapped.replace("{}", json.dumps(form, ensure_ascii=False))
        return httpx2.Response(200, json={"choices": [{"finish_reason": "stop", "message": {"content": said}}]})

    return answer
