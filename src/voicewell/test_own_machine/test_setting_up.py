import stat
from pathlib import Path

import pytest

from voicewell.own_machine import settings
from voicewell.own_machine.command import set_up
from voicewell.own_machine.hardware import AppleSilicon, NoGpu, NvidiaCard
from voicewell.own_machine.hardware.adapter import ThisMachinesHardware
from voicewell.own_machine.hardware.fake import FakeHardware
from voicewell.own_machine.settings import Settings
from voicewell.own_machine.terminal.fake import FakeTerminal
from voicewell.shared.machines import Machine
from voicewell.shared.speech_models import SpeechModels
from voicewell.shared.translator import Haiku, NoTranslator, OpenAiCompatible

_CARD = NvidiaCard("NVIDIA GeForce RTX 4090", 24)
_MAC = AppleSilicon("this Mac", 16)
_ENTER = ""
_ONLY_ITS_OWNER_READS = 0o600


def _set_up(folder: Path, *answers: str, on: NvidiaCard | AppleSilicon = _CARD, ask: bool = False) -> FakeTerminal:
    terminal = FakeTerminal(answers)
    set_up(folder, terminal, FakeHardware(on), ask=ask)
    return terminal


def _kept(folder: Path) -> Settings:
    return settings.read(folder / settings.FILE_NAME)


def test_enter_all_the_way_gives_the_usual_models_no_translator_and_the_wifi(tmp_path: Path) -> None:
    _set_up(tmp_path, *[_ENTER] * 5)

    assert _kept(tmp_path) == Settings(SpeechModels("3B", "1B"), "half", NoTranslator(), own_address=None, port=8443)


def test_a_mac_is_offered_the_smallest_models_in_8_bits(tmp_path: Path) -> None:
    _set_up(tmp_path, *[_ENTER] * 5, on=_MAC)

    assert (_kept(tmp_path).speech_models, _kept(tmp_path).precision) == (SpeechModels("300M", "300M"), "8-bit")


def test_haikus_key_is_typed_unseen_and_kept_where_only_its_owner_can_read_it(tmp_path: Path) -> None:
    terminal = _set_up(
        tmp_path, "1B", "300M", "8-bit", "haiku", _ENTER, "haiku", "sk-ant-1", "https://home.example.com/"
    )

    file = tmp_path / settings.FILE_NAME
    assert _kept(tmp_path) == Settings(
        SpeechModels("1B", "300M"), "8-bit", Haiku("sk-ant-1"), own_address="https://home.example.com", port=8443
    )
    assert terminal.asked_unseen == ["", "sk-ant-1"]
    assert "sk-ant-1" not in terminal.shown
    assert "Every word spoken goes to Anthropic" in terminal.shown
    assert stat.S_IMODE(file.stat().st_mode) == _ONLY_ITS_OWNER_READS


def test_a_server_of_ones_own_needs_an_address_and_a_model_but_no_key(tmp_path: Path) -> None:
    _set_up(tmp_path, _ENTER, _ENTER, _ENTER, "server", "localhost", _ENTER, _ENTER, "gemma", _ENTER, "wifi")

    assert _kept(tmp_path).translator == OpenAiCompatible("http://localhost:11434/v1", "gemma", None)


def test_an_answer_that_is_none_of_those_offered_is_asked_for_again(tmp_path: Path) -> None:
    _set_up(tmp_path, "2B", "7b", _ENTER, "4-bit", "8-BIT", "yes", "NONE", "http://plain.example.com", "wifi", on=_CARD)

    assert _kept(tmp_path).speech_models == SpeechModels("7B", "1B")


def test_models_too_big_for_the_machine_are_chosen_again_unless_wanted_all_the_same(tmp_path: Path) -> None:
    terminal = _set_up(tmp_path, "7B", "7B", _ENTER, _ENTER, "7B", "7B", _ENTER, "y", _ENTER, _ENTER)

    assert "need about 34 GB of memory, and NVIDIA GeForce RTX 4090 has 24 GB" in terminal.shown
    assert _kept(tmp_path).speech_models == SpeechModels("7B", "7B")


def test_it_asks_once_then_only_when_told_to_with_the_last_answers_as_they_stand(tmp_path: Path) -> None:
    _set_up(tmp_path, "1B", "1B", _ENTER, "haiku", "sk-ant-1", _ENTER)
    unasked = _set_up(tmp_path)
    _set_up(tmp_path, "3B", *[_ENTER] * 5, ask=True)

    assert "--ask" in unasked.shown
    assert _kept(tmp_path) == Settings(SpeechModels("3B", "1B"), "half", Haiku("sk-ant-1"), own_address=None, port=8443)


def test_a_machine_with_no_gpu_to_use_is_told_so_before_any_question(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match="no card"):
        set_up(tmp_path, FakeTerminal([]), FakeHardware(NoGpu("There is no card here.")), ask=False)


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
        set_up(tmp_path, FakeTerminal([]), ThisMachinesHardware(machine), ask=False)


@pytest.mark.parametrize("release", ["14.0", "26.2"])
def test_a_mac_with_macos_14_or_later_is_asked_the_questions(tmp_path: Path, release: str) -> None:
    set_up(tmp_path, FakeTerminal([_ENTER] * 5), ThisMachinesHardware(Machine("macOS", release, "arm64")), ask=False)

    assert _kept(tmp_path).precision == "8-bit"


@pytest.mark.parametrize(
    ("line", "told"),
    [
        ("CTC=2B", "CTC isn't one of 300M, 1B, 3B, 7B"),
        ("TRANSLATOR=haiku", "ANTHROPIC_API_KEY is missing"),
        ("OWN_ADDRESS=http://home.example.com", "OWN_ADDRESS is neither wifi nor an address"),
        ("OWN_ADDRESS=https://[", "OWN_ADDRESS is neither wifi nor an address"),
        ("TRANSLATOR=server\nSERVER_MODEL=gemma\nSERVER_ADDRESS=localhost:11434/v1", "SERVER_ADDRESS isn't an address"),
        ("PORT=99999", "PORT isn't a whole number from 1024 to 65535"),
        ("CTCS=3B", "no setting of Voicewell's: CTCS"),
        ("PORT=many", "PORT isn't a whole number"),
    ],
)
def test_a_slip_in_the_file_is_told_in_a_sentence(tmp_path: Path, line: str, told: str) -> None:
    file = tmp_path / settings.FILE_NAME
    file.write_text(f"# edited by hand\nTRANSLATOR=none\n{line}\n")

    with pytest.raises(SystemExit, match=told):
        settings.read(file)


def test_with_a_slip_in_the_file_the_questions_start_from_the_rest_of_it(tmp_path: Path) -> None:
    file = tmp_path / settings.FILE_NAME
    file.write_text(
        "CTC=2B\nLLM=300M\nTRANSLATOR=server\nSERVER_ADDRESS=localhost\nSERVER_MODEL=gemma\nPORT=99999\nCTCS=3B\n"
    )
    terminal = _set_up(tmp_path, *[_ENTER] * 8, ask=True)

    assert _kept(tmp_path) == Settings(
        SpeechModels("3B", "300M"),
        "half",
        OpenAiCompatible("http://localhost:11434/v1", "gemma", None),
        own_address=None,
        port=8443,
    )
    for told in (str(file), "CTC isn't", "SERVER_ADDRESS isn't", "PORT isn't", "CTCS"):
        assert told in terminal.shown


def test_an_address_that_can_not_work_is_asked_for_again(tmp_path: Path) -> None:
    _set_up(
        tmp_path, *[_ENTER] * 3, "server", "http://[", "http://my server", _ENTER, "gemma", _ENTER, "https://[", "WiFi"
    )

    assert _kept(tmp_path).translator == OpenAiCompatible("http://localhost:11434/v1", "gemma", None)
    assert _kept(tmp_path).own_address is None
