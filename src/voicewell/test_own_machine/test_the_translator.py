import asyncio
import json
from base64 import b64encode
from collections.abc import AsyncGenerator, Callable, Coroutine, Mapping
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from pathlib import Path

import httpx2
import pytest
from starlette.types import Message

from voicewell.hosting.groups import AccountId
from voicewell.hosting.page_asks import KEY_BYTES, SEE_ACCOUNT, Hosting, SeeAccount
from voicewell.own_machine.key_store import CantKeepKeys
from voicewell.own_machine.key_store.fake import FakeKeyStore
from voicewell.own_machine.main import Outside, OwnMachine, assembled
from voicewell.own_machine.network.fake import FakeNetwork
from voicewell.own_machine.reached import OnTheWifi
from voicewell.own_machine.settings import ServerChosen, TranslatorChosen
from voicewell.own_machine.terminal.fake import FakeTerminal
from voicewell.own_machine.translator import Surroundings, have_one_ready
from voicewell.session.listener.fake import FakeListener
from voicewell.session.messages import TEXT_PATH, Arrived, LanguageChosen
from voicewell.session.writer.adapter import PromptingWriter
from voicewell.shared.clock import Clock
from voicewell.shared.clock.adapter import SystemClock
from voicewell.shared.clock.fake import SettlingLoop, SteppedClock
from voicewell.shared.desk_link import HostKey
from voicewell.shared.tasks import started, stopped
from voicewell.shared.translator import NoTranslator
from voicewell.shared.translator.adapter import translator_of
from voicewell.shared.wire import written

_OLLAMA = ServerChosen("http://localhost:11434/v1", "gemma3:4b")
_PAID = ServerChosen("https://models.example.com/v1", "big")
_MINUTE, _HOUR = 60.0, 3600.0
_LOADING = 50.0
_HOST_KEY = HostKey(b64encode(b"A" * KEY_BYTES).decode())

type Answers = Callable[[httpx2.Request], httpx2.Response]


def _said_in_spanish() -> httpx2.Response:
    return _says(json.dumps({"spanish": "Buenos días."}))


def _says(said: str | None, *, finish_reason: str = "stop") -> httpx2.Response:
    return httpx2.Response(200, json={"choices": [{"finish_reason": finish_reason, "message": {"content": said}}]})


def _unreachable(_request: httpx2.Request) -> httpx2.Response:
    raise httpx2.ConnectError("refused")


def _never_answers(_request: httpx2.Request) -> httpx2.Response:
    raise httpx2.ReadTimeout("too slow")


def _refusing(status: int, said: str) -> Callable[[httpx2.Request], httpx2.Response]:
    return lambda _request: httpx2.Response(status, text=said)


def _around(terminal: FakeTerminal, clock: Clock, server: httpx2.MockTransport) -> Surroundings:
    keys = FakeKeyStore()
    keys.keep("sk-ant-1", whom="Anthropic")
    keys.keep("a-key", whom=_PAID.address)
    return Surroundings(terminal, keys, reach=lambda choice: translator_of(choice, clock, made=lambda: server))


def _started_with(chosen: TranslatorChosen, answers: Answers) -> str:
    terminal = FakeTerminal([])
    asyncio.run(
        have_one_ready(chosen, _around(terminal, SystemClock(), httpx2.MockTransport(answers)), beside=lambda: None)
    )
    return terminal.shown


def test_the_terminal_says_what_is_waited_for_and_goes_on_once_it_answers() -> None:
    shown = _started_with(_OLLAMA, lambda _request: _said_in_spanish())

    assert "gemma3:4b" in shown
    assert "http://localhost:11434/v1" in shown


@pytest.mark.parametrize(
    ("translated_by", "told"),
    [
        ((_OLLAMA, _unreachable), ("address",)),
        ((_OLLAMA, _never_answers), ("memory",)),
        ((_OLLAMA, _refusing(404, 'model "gemma3:4b" not found')), ("gemma3:4b", "model")),
        ((_OLLAMA, _refusing(200, "<html>A router's page</html>")), ("address",)),
        ((_OLLAMA, _refusing(500, "model requires more system memory")), ("more system memory",)),
        ((_PAID, _refusing(401, "wrong key a-key")), ("models.example.com", "API key")),
        (("haiku", _refusing(401, "invalid x-api-key")), ("Anthropic", "API key")),
        (("haiku", _refusing(400, "Your credit balance is too low")), ("credit balance is too low",)),
        (("haiku", _unreachable), ("Anthropic", "internet")),
    ],
)
def test_voicewell_stops_and_says_what_to_correct_if_nothing_would_be_translated(
    translated_by: tuple[TranslatorChosen, Answers], told: tuple[str, ...]
) -> None:
    with pytest.raises(SystemExit) as stopped_with:
        _started_with(*translated_by)

    said = str(stopped_with.value)
    assert [words for words in (*told, "scripts/run-at-home") if words not in said] == []
    assert "a-key" not in said


def test_what_ollama_said_stays_inside_its_sentence_though_it_ends_with_a_new_line() -> None:
    refusal = '{"error":{"message":"model not found"}}'
    with pytest.raises(SystemExit) as stopped_with:
        _started_with(_OLLAMA, _refusing(404, f"{refusal}\n"))

    (line,) = [line for line in str(stopped_with.value).splitlines() if refusal in line]
    assert not line.endswith(refusal)


def test_a_key_is_asked_for_before_the_speech_models_load_and_tried_only_once_they_have() -> None:
    terminal, tries = FakeTerminal(["a-key"]), list[httpx2.Request]()
    keys = FakeKeyStore()
    keys.trouble = CantKeepKeys("This machine has no password store.")

    def answers(request: httpx2.Request) -> httpx2.Response:
        tries.append(request)
        return _said_in_spanish()

    around = Surroundings(
        terminal,
        keys,
        reach=lambda choice: translator_of(choice, SystemClock(), made=lambda: httpx2.MockTransport(answers)),
    )

    def loads() -> None:
        assert terminal.asked_unseen == ["a-key"]
        assert tries == []

    asyncio.run(have_one_ready(_PAID, around, beside=loads))
    assert len(tries) == 1


_HALF_AN_ANSWER = '{"spanish": "Buenos'
_HAIKU_SAYS_NOTHING: Mapping[str, object] = {
    "usage": {"input_tokens": 9, "output_tokens": 1},
    "stop_reason": "end_turn",
    "content": [{"type": "text", "text": '{"spanish": ""}'}],
}


@pytest.mark.parametrize(
    ("translated_by", "to_check"),
    [
        ((_OLLAMA, _says("Buenos días.")), "model"),
        ((_OLLAMA, _says("{}")), "model"),
        ((_OLLAMA, _says('{"spanish": " "}')), "model"),
        ((_OLLAMA, _says('{"spanish": null}')), "model"),
        ((_OLLAMA, _says(None)), "model"),
        ((_OLLAMA, _says(_HALF_AN_ANSWER)), "model"),
        ((_OLLAMA, _says(_HALF_AN_ANSWER, finish_reason="length")), "model"),
        ((_OLLAMA, httpx2.Response(200, json={"choices": []})), "address"),
        (("haiku", httpx2.Response(200, json=_HAIKU_SAYS_NOTHING)), "newer Voicewell"),
    ],
)
def test_voicewell_stops_if_the_translator_answers_without_translating(
    translated_by: tuple[TranslatorChosen, httpx2.Response], to_check: str
) -> None:
    choice, answer = translated_by
    with pytest.raises(SystemExit, match=to_check):
        _started_with(choice, lambda _request: answer)


@pytest.mark.parametrize(
    "said",
    [
        '```json\n{"spanish": "Buenos días."}\n```',
        '<think>{"spanish"?}</think>{"spanish": "Buenos días."}',
        'Sure! {"spanish": "Good morning.", "note": "I kept it in English."}',
        '{"Spanish": "\\n¡Buenas!\\n"}',
    ],
)
def test_an_odd_answer_that_can_be_read_is_enough_to_start(said: str) -> None:
    shown = _started_with(_OLLAMA, lambda _request: _says(said))

    assert "gemma3:4b" in shown


class _LoadsOnDemand:
    def __init__(self, clock: SteppedClock) -> None:
        self.asked_at: list[datetime] = []
        self._clock = clock
        self._kept_until = clock.now()

    @property
    def is_loaded(self) -> bool:
        return self._clock.now() < self._kept_until

    async def answer(self, _request: httpx2.Request) -> httpx2.Response:
        self.asked_at.append(self._clock.now())
        if not self.is_loaded:
            await self._clock.sleep(_LOADING)
        self._kept_until = self._clock.now() + timedelta(minutes=5)
        return _said_in_spanish()


class _AtHome:
    def __init__(self, machine: OwnMachine, server: _LoadsOnDemand, clock: SteppedClock) -> None:
        self.machine = machine
        self.server = server
        self.clock = clock

    async def host_opens_the_page(self) -> None:
        async with httpx2.AsyncClient(
            transport=httpx2.ASGITransport(self.machine.web_app), base_url="https://a.test"
        ) as web:
            (await web.post(SEE_ACCOUNT.path, content=written(SeeAccount(self.machine.secret)))).raise_for_status()

    async def host_joins_a_session(self) -> None:
        group = self.machine.groups.make(AccountId(1), "Family")
        assert isinstance(self.machine.sessions.start(group, _HOST_KEY), Hosting)
        self._phone = started(self._stays_in_it())
        await self.clock.run_on(0)

    async def _stays_in_it(self) -> None:
        says: list[Message] = [
            {"type": "websocket.connect"},
            *(
                {"type": "websocket.receive", "text": written(each)}
                for each in (Arrived(_HOST_KEY), LanguageChosen("eng_Latn"))
            ),
        ]

        async def receive() -> Message:
            return says.pop(0) if says else await asyncio.get_running_loop().create_future()

        async def send(_told: Message) -> None:
            pass

        scope = {"type": "websocket", "path": TEXT_PATH, "query_string": b"", "headers": []}
        await self.machine.web_app(scope, receive, send)


@asynccontextmanager
async def _at_home(chosen: ServerChosen, folder: Path) -> AsyncGenerator[_AtHome, None]:
    clock = SteppedClock()
    server = _LoadsOnDemand(clock)
    around = _around(FakeTerminal([]), clock, httpx2.MockTransport(server.answer))
    here = await clock.run_until(have_one_ready(chosen, around, beside=lambda: None))
    assert not isinstance(here.translator, NoTranslator)
    reached = OnTheWifi(folder / "certificates", FakeNetwork("192.168.1.5"), clock, port=8443)
    outside = Outside(FakeListener([]), PromptingWriter(here.translator), clock, reached, folder, folder)
    machine = assembled(outside, here.choice)
    kept = started(here.keep_ready(clock, is_needed_soon=lambda: machine.sessions.are_likely_soon))
    try:
        yield _AtHome(machine, server, clock)
    finally:
        await stopped([kept])


def _played(test: Coroutine[object, object, None]) -> None:
    asyncio.run(test, loop_factory=SettlingLoop)


def test_the_model_stays_loaded_through_an_hour_of_silence_in_a_session(tmp_path: Path) -> None:
    async def an_hour() -> None:
        async with _at_home(_OLLAMA, tmp_path) as home:
            await home.host_joins_a_session()
            await home.clock.run_on(_MINUTE)
            for _ in range(60):
                await home.clock.run_on(_MINUTE)
                assert home.server.is_loaded

    _played(an_hour())


def test_the_model_is_let_go_when_nobody_comes_and_loads_as_soon_as_the_host_opens_the_page(tmp_path: Path) -> None:
    async def a_night() -> None:
        async with _at_home(_OLLAMA, tmp_path) as home:
            await home.clock.run_on(8 * _HOUR)
            assert not home.server.is_loaded
            assert home.clock.now() - home.server.asked_at[-1] > timedelta(hours=7)

            await home.host_opens_the_page()
            await home.clock.run_on(_LOADING + 10)
            assert home.server.is_loaded

    _played(a_night())


def test_a_session_that_ends_early_leaves_the_model_loading_for_the_next(tmp_path: Path) -> None:
    async def two_sessions() -> None:
        async with _at_home(_OLLAMA, tmp_path) as home:
            await home.clock.run_on(8 * _HOUR)
            await home.host_joins_a_session()
            await home.clock.run_on(10)
            await home.machine.sessions.end(_HOST_KEY)
            await home.clock.run_on(_LOADING)

            assert home.server.is_loaded

    _played(two_sessions())


def test_a_paid_server_is_asked_next_to_nothing_in_a_silent_session(tmp_path: Path) -> None:
    async def fifty_minutes() -> None:
        async with _at_home(_PAID, tmp_path) as home:
            await home.host_joins_a_session()
            await home.clock.run_on(50 * _MINUTE)

            assert len(home.server.asked_at) == 1

    _played(fifty_minutes())
