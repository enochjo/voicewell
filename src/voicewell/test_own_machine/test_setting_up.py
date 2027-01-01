import asyncio
import json
import re
from collections.abc import Callable, Sequence
from pathlib import Path

import httpx2
import pytest

from voicewell.own_machine import settings
from voicewell.own_machine.command import set_up
from voicewell.own_machine.hardware import Gpu, NoGpu
from voicewell.own_machine.hardware.adapter import ThisMachinesHardware
from voicewell.own_machine.hardware.fake import FakeHardware
from voicewell.own_machine.key_store import CantKeepKeys, KeyStore
from voicewell.own_machine.key_store.fake import FakeKeyStore
from voicewell.own_machine.settings import ServerChosen, Settings
from voicewell.own_machine.terminal.fake import FakeTerminal
from voicewell.own_machine.translator import Surroundings, have_one_ready
from voicewell.shared.clock.adapter import SystemClock
from voicewell.shared.machines import Machine
from voicewell.shared.speech_models import Precision, SpeechModels
from voicewell.shared.translator import Haiku, NoTranslator, OpenAiCompatible, TranslatorChoice
from voicewell.shared.translator.adapter import translator_of
from voicewell.shared.translator.fake import FakeTranslator

_CARD = Gpu("NVIDIA", "NVIDIA GeForce RTX 4090")
_MAC = Gpu("Apple", "this Mac")
_ENTER = ""
_MODELS = (_ENTER, _ENTER, _ENTER)
_OLLAMA = "http://localhost:11434/v1"
_LAN = "http://10.0.0.7/v1"
_USUAL = SpeechModels("3B", "1B")

type Server = Callable[[httpx2.Request], httpx2.Response]


def _around(terminal: FakeTerminal, keys: KeyStore | None = None) -> Surroundings:
    return Surroundings(terminal, keys or FakeKeyStore(), reach=lambda _choice: FakeTranslator({}))


def _set_up(
    folder: Path,
    *answers: str,
    on: Gpu = _CARD,
    keys: KeyStore | None = None,
) -> FakeTerminal:
    terminal = FakeTerminal(answers)
    set_up(folder, FakeHardware(on), _around(terminal, keys))
    return terminal


def _tried_on(server: Server, folder: Path, *answers: str, keys: KeyStore | None = None) -> FakeTerminal:
    terminal = FakeTerminal([*_MODELS, *answers])
    around = Surroundings(
        terminal,
        keys or FakeKeyStore(),
        reach=lambda choice: translator_of(choice, SystemClock(), made=lambda: httpx2.MockTransport(server)),
    )
    set_up(folder, FakeHardware(_CARD), around)
    return terminal


def _kept(folder: Path) -> Settings:
    return settings.read(folder / settings.FILE_NAME)


def _translated_by(folder: Path, keys: KeyStore, *answers: str) -> TranslatorChoice:
    around = _around(FakeTerminal(answers), keys)
    return asyncio.run(have_one_ready(_kept(folder).translator, around, beside=lambda: None)).choice


def test_enter_all_the_way_gives_the_usual_models_and_no_translator(tmp_path: Path) -> None:
    _set_up(tmp_path, *[_ENTER] * 4)

    assert _kept(tmp_path) == Settings(_USUAL, "half", "none")


def test_a_mac_is_offered_the_smallest_models_in_8_bits(tmp_path: Path) -> None:
    _set_up(tmp_path, *[_ENTER] * 4, on=_MAC)

    assert (_kept(tmp_path).speech_models, _kept(tmp_path).precision) == (SpeechModels("300M", "300M"), "8-bit")


@pytest.mark.parametrize("on", [_CARD, _MAC])
@pytest.mark.parametrize("precision", ["half", "8-bit"])
def test_any_size_and_precision_offered_is_taken_as_chosen(tmp_path: Path, *, on: Gpu, precision: Precision) -> None:
    _set_up(tmp_path, "7B", "7B", precision, _ENTER, on=on)

    assert _kept(tmp_path) == Settings(SpeechModels("7B", "7B"), precision, "none")


def test_4_bits_are_offered_on_a_mac_alone(tmp_path: Path) -> None:
    _set_up(tmp_path, *[_ENTER] * 2, "4-bit", _ENTER, on=_MAC)
    assert _kept(tmp_path).precision == "4-bit"

    _set_up(tmp_path, *[_ENTER] * 2, "4-bit", "8-bit", _ENTER, on=_CARD)
    assert _kept(tmp_path).precision == "8-bit"


def test_haikus_key_is_typed_once_unseen_and_kept_in_no_file(tmp_path: Path) -> None:
    keys = FakeKeyStore()
    terminal = _set_up(tmp_path, "1B", "300M", "8-bit", "haiku", _ENTER, "haiku", "sk-ant-1", keys=keys)

    assert _kept(tmp_path) == Settings(SpeechModels("1B", "300M"), "8-bit", "haiku")
    assert _translated_by(tmp_path, keys) == Haiku("sk-ant-1")
    assert terminal.asked_unseen == ["", "sk-ant-1"]
    assert "sk-ant-1" not in terminal.shown
    assert [file for file in tmp_path.rglob("*") if b"sk-ant-1" in file.read_bytes()] == []


def test_without_a_password_store_the_key_is_tried_at_once_and_asked_for_again_as_voicewell_starts(
    tmp_path: Path,
) -> None:
    keys = FakeKeyStore()
    keys.trouble = CantKeepKeys("This machine has no password store.")
    haiku = _tried_on(_wants_key("sk-ant-1"), tmp_path, "haiku", "sk-ant-1", keys=keys)
    assert "no password store" in haiku.shown
    assert haiku.asked_unseen == ["sk-ant-1"]
    assert _translated_by(tmp_path, keys, _ENTER, "sk-ant-1") == Haiku("sk-ant-1")

    _set_up(tmp_path, *_MODELS, "local", _ENTER, "gemma", _ENTER, keys=keys)
    assert _translated_by(tmp_path, keys, _ENTER) == OpenAiCompatible(_OLLAMA, "gemma", None)
    assert _translated_by(tmp_path, keys, "sk-own") == OpenAiCompatible(_OLLAMA, "gemma", "sk-own")


def test_a_servers_key_goes_to_no_other_server(tmp_path: Path) -> None:
    keys, models = FakeKeyStore(), [_ENTER] * 3
    _set_up(tmp_path, *models, "local", "http://10.0.0.7/v1", "gemma", "sk-own", keys=keys)
    _set_up(tmp_path, *models, "local", "http://10.0.0.8/v1", _ENTER, _ENTER, keys=keys)

    assert _translated_by(tmp_path, keys) == OpenAiCompatible("http://10.0.0.8/v1", "gemma", None)


def test_a_server_of_ones_own_needs_an_address_and_a_model_but_no_key(tmp_path: Path) -> None:
    keys = FakeKeyStore()
    _set_up(tmp_path, *[_ENTER] * 3, "local", "localhost", _ENTER, _ENTER, "gemma", _ENTER, keys=keys)

    assert _translated_by(tmp_path, keys) == OpenAiCompatible(_OLLAMA, "gemma", None)


def test_an_answer_that_is_none_of_those_offered_is_asked_for_again(tmp_path: Path) -> None:
    _set_up(tmp_path, "2B", "7b", _ENTER, "4-bit", "8-BIT", "yes", "NONE")

    assert _kept(tmp_path).speech_models == SpeechModels("7B", "1B")


def test_every_translators_answers_are_kept_so_enter_brings_them_back(tmp_path: Path) -> None:
    keys, models = FakeKeyStore(), [_ENTER] * 3
    server = OpenAiCompatible("http://10.0.0.7:8000/v1", "gemma", "sk-own")
    _set_up(tmp_path, *models, "haiku", "sk-ant-1", keys=keys)
    _set_up(tmp_path, *models, "local", server.address, server.model, "sk-own", keys=keys)
    _set_up(tmp_path, *models, "none", keys=keys)

    _set_up(tmp_path, *models, "haiku", _ENTER, keys=keys)
    assert _translated_by(tmp_path, keys) == Haiku("sk-ant-1")

    _set_up(tmp_path, *models, "local", *[_ENTER] * 3, keys=keys)
    assert _translated_by(tmp_path, keys) == server


def test_each_start_asks_again_and_enter_keeps_the_last_answer(tmp_path: Path) -> None:
    _set_up(tmp_path, "1B", "1B", _ENTER, "local", "http://10.0.0.7/v1", "gemma", _ENTER)
    _set_up(tmp_path, "3B", *[_ENTER] * 6)

    assert _kept(tmp_path) == Settings(_USUAL, "half", ServerChosen(_LAN, "gemma"))


@pytest.mark.parametrize(
    "answers",
    [
        ("7B",),
        ("7B", "3B", "8-bit"),
        ("7B", "3B", "8-bit", "haiku"),
        ("7B", "3B", "8-bit", "local"),
        ("7B", "3B", "8-bit", "local", _LAN),
        ("7B", "3B", "8-bit", "local", _LAN, "gemma"),
    ],
)
def test_a_setup_cut_short_keeps_every_answer_given_and_the_next_one_offers_them(
    tmp_path: Path, answers: Sequence[str]
) -> None:
    with pytest.raises(EOFError):
        _set_up(tmp_path, *answers)

    terminal = FakeTerminal([_ENTER] * len(answers))
    with pytest.raises(EOFError):
        set_up(tmp_path, FakeHardware(_CARD), _around(terminal))
    assert re.findall(r"\[(.*)\]: $", terminal.shown, re.MULTILINE) == [*answers]


def test_voicewell_does_not_start_on_a_setup_cut_short_before_the_model_is_named(tmp_path: Path) -> None:
    with pytest.raises(EOFError):
        _set_up(tmp_path, *_MODELS, "local", _LAN)

    with pytest.raises(SystemExit, match="scripts/run-at-home"):
        _kept(tmp_path)


def test_a_machine_with_no_gpu_to_use_is_told_so_before_any_question(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match="no card"):
        set_up(tmp_path, FakeHardware(NoGpu("There is no card here.")), _around(FakeTerminal([])))


@pytest.mark.parametrize(
    ("machine", "told"),
    [
        (Machine("macOS", "13.6.9", "arm64"), "macOS 14(.|\n)*13.6.9"),
        (Machine("macOS", "15.1", "x86_64"), "Apple Silicon(.|\n)*x86_64"),
        (Machine("Linux", "6.8.0", "aarch64"), "64-bit Linux(.|\n)*aarch64"),
        (Machine("Windows", "11", "AMD64"), "Linux(.|\n)*Windows"),
    ],
)
def test_a_machine_that_can_not_run_the_models_is_told_what_is_needed_before_any_question(
    tmp_path: Path, machine: Machine, told: str
) -> None:
    with pytest.raises(SystemExit, match=told):
        set_up(tmp_path, ThisMachinesHardware(machine), _around(FakeTerminal([])))


@pytest.mark.parametrize("release", ["14.0", "26.2"])
def test_a_mac_with_macos_14_or_later_is_asked_the_questions(tmp_path: Path, release: str) -> None:
    set_up(tmp_path, ThisMachinesHardware(Machine("macOS", release, "arm64")), _around(FakeTerminal([_ENTER] * 4)))

    assert _kept(tmp_path).precision == "8-bit"


@pytest.mark.parametrize(
    ("line", "told"),
    [
        ("CTC=2B", ("CTC", "300M", "1B", "3B", "7B")),
        ("TRANSLATOR=local\nSERVER_MODEL=gemma\nSERVER_ADDRESS=localhost:11434/v1", ("SERVER_ADDRESS",)),
        ("CTCS=3B", ("CTCS",)),
        ("PRECISION=4-bit", ("PRECISION", "half", "8-bit")),
    ],
)
def test_a_slip_in_the_file_is_told_with_what_is_allowed_there(
    tmp_path: Path, line: str, told: tuple[str, ...]
) -> None:
    file = tmp_path / settings.FILE_NAME
    file.write_text(f"# edited by hand\nTRANSLATOR=none\n{line}\n")

    said = _set_up(tmp_path, *[_ENTER] * 7).shown
    assert [words for words in told if words not in said] == []


def test_with_a_slip_in_the_file_the_questions_start_from_the_rest_of_it(tmp_path: Path) -> None:
    file = tmp_path / settings.FILE_NAME
    file.write_text("CTC=2B\nLLM=300M\nTRANSLATOR=local\nSERVER_ADDRESS=localhost\nSERVER_MODEL=gemma\nCTCS=3B\n")
    terminal = _set_up(tmp_path, *[_ENTER] * 7)

    assert _kept(tmp_path) == Settings(SpeechModels("3B", "300M"), "half", ServerChosen(_OLLAMA, "gemma"))
    (told,) = [line for line in terminal.shown.splitlines() if "CTCS" in line]
    assert str(file) in told
    assert {"CTC", "SERVER_ADDRESS"} <= set(re.findall(r"\w+", told))


def test_a_mac_is_offered_what_suits_a_mac_for_a_missing_or_wrong_line(tmp_path: Path) -> None:
    (tmp_path / settings.FILE_NAME).write_text("CTC=2B\nTRANSLATOR=none\n")
    _set_up(tmp_path, *[_ENTER] * 4, on=_MAC)

    assert _kept(tmp_path) == Settings(SpeechModels("300M", "300M"), "8-bit", "none")


def test_an_address_that_can_not_work_is_asked_for_again(tmp_path: Path) -> None:
    _set_up(tmp_path, *[_ENTER] * 3, "local", "http://[", "http://my server", _ENTER, "gemma", _ENTER)

    assert _kept(tmp_path) == Settings(_USUAL, "half", ServerChosen(_OLLAMA, "gemma"))


def _greeted() -> httpx2.Response:
    said = json.dumps({"spanish": "Buenos días."})
    return httpx2.Response(
        200,
        json={
            "choices": [{"finish_reason": "stop", "message": {"content": said}}],
            "usage": {"input_tokens": 9, "output_tokens": 9},
            "stop_reason": "end_turn",
            "content": [{"type": "text", "text": said}],
        },
    )


def _wants_key(key: str) -> Server:
    def answer(request: httpx2.Request) -> httpx2.Response:
        given = request.headers.get("x-api-key", request.headers.get("authorization", ""))
        return _greeted() if given.endswith(key) else httpx2.Response(401, text="no such key")

    return answer


def _own_server(request: httpx2.Request) -> httpx2.Response:
    if request.url.host != "10.0.0.7":
        raise httpx2.ConnectError("refused")
    if json.loads(request.content)["model"] != "gemma":
        return httpx2.Response(404, text="model not found")
    return _wants_key("sk-own")(request)


@pytest.mark.parametrize(
    ("answers", "told"),
    [
        (("http://10.0.0.8/v1", "gemma", "sk-own", _ENTER, _LAN, _ENTER, "sk-own"), ("10.0.0.8", "address")),
        ((_LAN, "gema", "sk-own", _ENTER, _ENTER, "gemma", _ENTER), ("10.0.0.7", "model", "404")),
        ((_LAN, "gemma", "sk-wrong", _ENTER, _ENTER, _ENTER, "sk-own"), ("10.0.0.7", "API key", "401")),
    ],
)
def test_a_wrong_address_model_or_key_is_told_during_the_setup_and_only_that_answer_is_given_again(
    tmp_path: Path, answers: Sequence[str], told: Sequence[str]
) -> None:
    keys = FakeKeyStore()
    terminal = _tried_on(_own_server, tmp_path, "local", *answers, keys=keys)

    assert [words for words in told if words not in terminal.shown] == []
    assert "sk-wrong" not in terminal.shown
    assert _translated_by(tmp_path, keys) == OpenAiCompatible(_LAN, "gemma", "sk-own")


def test_enter_all_the_way_tries_the_same_once_more_even_where_no_key_can_be_kept(tmp_path: Path) -> None:
    keys, tries = FakeKeyStore(), list[httpx2.Request]()
    keys.trouble = CantKeepKeys("This machine has no password store.")

    def starts_late(request: httpx2.Request) -> httpx2.Response:
        if request.url.path.endswith("/completions"):
            tries.append(request)
        if len(tries) == 1:
            raise httpx2.ConnectError("refused")
        return _own_server(request)

    _tried_on(starts_late, tmp_path, "local", _LAN, "gemma", "sk-own", *[_ENTER] * 4, keys=keys)

    assert _kept(tmp_path).translator == ServerChosen(_LAN, "gemma")
    assert len(tries) == len(("refused", "answered"))


def test_every_model_tried_during_the_setup_leaves_the_memory_to_the_speech_models(tmp_path: Path) -> None:
    in_memory = set[str]()

    def ollama(request: httpx2.Request) -> httpx2.Response:
        asked = json.loads(request.content)
        in_memory.add(asked["model"])
        if request.url.path == "/api/generate" and asked["keep_alive"] == 0:
            in_memory.remove(asked["model"])
        return _greeted() if asked["model"] == "gemma" else httpx2.Response(500, text="out of memory")

    too_big, fits = (_ENTER, "gemma-huge", _ENTER), (_ENTER, "gemma", _ENTER)
    terminal = _tried_on(ollama, tmp_path, "local", *too_big, "local", *fits)

    assert "It works." in terminal.shown
    assert in_memory == set()


def test_someone_offline_can_go_on_with_no_translator(tmp_path: Path) -> None:
    keys = FakeKeyStore()

    def offline(_request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("no network")

    terminal = _tried_on(offline, tmp_path, "haiku", "sk-ant-1", "none", keys=keys)

    assert "internet" in terminal.shown
    assert _translated_by(tmp_path, keys) == NoTranslator()
