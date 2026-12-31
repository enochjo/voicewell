import re
from collections.abc import Sequence
from pathlib import Path

import pytest

from voicewell.own_machine import settings
from voicewell.own_machine.command import set_up
from voicewell.own_machine.hardware import Gpu, NoGpu
from voicewell.own_machine.hardware.adapter import ThisMachinesHardware
from voicewell.own_machine.hardware.fake import FakeHardware
from voicewell.own_machine.key_store import CantKeepKeys, KeyStore
from voicewell.own_machine.key_store.fake import FakeKeyStore
from voicewell.own_machine.settings import Settings
from voicewell.own_machine.terminal.fake import FakeTerminal
from voicewell.own_machine.translator_key import with_its_key
from voicewell.shared.machines import Machine
from voicewell.shared.speech_models import Precision, SpeechModels
from voicewell.shared.translator import Haiku, OpenAiCompatible, TranslatorChoice

_CARD = Gpu("NVIDIA", "NVIDIA GeForce RTX 4090")
_MAC = Gpu("Apple", "this Mac")
_ENTER = ""
_OLLAMA = "http://localhost:11434/v1"
_LAN = "http://10.0.0.7/v1"


def _set_up(
    folder: Path,
    *answers: str,
    on: Gpu = _CARD,
    keys: KeyStore | None = None,
) -> FakeTerminal:
    terminal = FakeTerminal(answers)
    set_up(folder, terminal, FakeHardware(on), keys=keys or FakeKeyStore())
    return terminal


def _kept(folder: Path) -> Settings:
    return settings.read(folder / settings.FILE_NAME)


def _translated_by(folder: Path, keys: KeyStore, *answers: str) -> TranslatorChoice:
    return with_its_key(_kept(folder), FakeTerminal(answers), keys)


def test_enter_all_the_way_gives_the_usual_models_and_no_translator(tmp_path: Path) -> None:
    _set_up(tmp_path, *[_ENTER] * 4)

    assert _kept(tmp_path) == Settings("3B", "1B", "half", "none", _OLLAMA, None)


def test_a_mac_is_offered_the_smallest_models_in_8_bits(tmp_path: Path) -> None:
    _set_up(tmp_path, *[_ENTER] * 4, on=_MAC)

    assert (_kept(tmp_path).speech_models, _kept(tmp_path).precision) == (SpeechModels("300M", "300M"), "8-bit")


@pytest.mark.parametrize("on", [_CARD, _MAC])
@pytest.mark.parametrize("precision", ["half", "8-bit"])
def test_any_size_and_precision_offered_is_taken_as_chosen(tmp_path: Path, *, on: Gpu, precision: Precision) -> None:
    _set_up(tmp_path, "7B", "7B", precision, _ENTER, on=on)

    assert _kept(tmp_path) == Settings("7B", "7B", precision, "none", _OLLAMA, None)


def test_4_bits_are_offered_on_a_mac_alone(tmp_path: Path) -> None:
    _set_up(tmp_path, *[_ENTER] * 2, "4-bit", _ENTER, on=_MAC)
    assert _kept(tmp_path).precision == "4-bit"

    _set_up(tmp_path, *[_ENTER] * 2, "4-bit", "8-bit", _ENTER, on=_CARD)
    assert _kept(tmp_path).precision == "8-bit"


def test_haikus_key_is_typed_once_unseen_and_kept_in_no_file(tmp_path: Path) -> None:
    keys = FakeKeyStore()
    terminal = _set_up(tmp_path, "1B", "300M", "8-bit", "haiku", _ENTER, "haiku", "sk-ant-1", keys=keys)

    assert _kept(tmp_path) == Settings("1B", "300M", "8-bit", "haiku", _OLLAMA, None)
    assert _translated_by(tmp_path, keys) == Haiku("sk-ant-1")
    assert terminal.asked_unseen == ["", "sk-ant-1"]
    assert "sk-ant-1" not in terminal.shown
    assert [file for file in tmp_path.rglob("*") if b"sk-ant-1" in file.read_bytes()] == []


def test_without_a_password_store_the_key_is_asked_for_as_voicewell_starts(tmp_path: Path) -> None:
    keys = FakeKeyStore()
    keys.trouble = CantKeepKeys("This machine has no password store.")
    haiku = _set_up(tmp_path, *[_ENTER] * 3, "haiku", keys=keys)
    assert "no password store" in haiku.shown
    assert _translated_by(tmp_path, keys, _ENTER, "sk-ant-1") == Haiku("sk-ant-1")

    _set_up(tmp_path, *[_ENTER] * 3, "local", _ENTER, "gemma", keys=keys)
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

    assert _kept(tmp_path) == Settings("3B", "1B", "half", "local", "http://10.0.0.7/v1", "gemma")


@pytest.mark.parametrize(
    ("answers", "kept"),
    [
        (("7B",), Settings("7B", "1B", "half", "none", _OLLAMA, None)),
        (("7B", "3B", "8-bit"), Settings("7B", "3B", "8-bit", "none", _OLLAMA, None)),
        (("7B", "3B", "8-bit", "haiku"), Settings("7B", "3B", "8-bit", "haiku", _OLLAMA, None)),
        (("7B", "3B", "8-bit", "local"), Settings("7B", "3B", "8-bit", "local", _OLLAMA, None)),
        (("7B", "3B", "8-bit", "local", _LAN), Settings("7B", "3B", "8-bit", "local", _LAN, None)),
        (("7B", "3B", "8-bit", "local", _LAN, "gemma"), Settings("7B", "3B", "8-bit", "local", _LAN, "gemma")),
    ],
)
def test_a_setup_cut_short_keeps_every_answer_given_and_the_next_one_offers_them(
    tmp_path: Path, answers: Sequence[str], kept: Settings
) -> None:
    with pytest.raises(EOFError):
        _set_up(tmp_path, *answers)
    assert _kept(tmp_path) == kept

    with pytest.raises(EOFError):
        _set_up(tmp_path, *[_ENTER] * len(answers))
    assert _kept(tmp_path) == kept


def test_a_machine_with_no_gpu_to_use_is_told_so_before_any_question(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match="no card"):
        set_up(
            tmp_path,
            FakeTerminal([]),
            FakeHardware(NoGpu("There is no card here.")),
            keys=FakeKeyStore(),
        )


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
        set_up(tmp_path, FakeTerminal([]), ThisMachinesHardware(machine), keys=FakeKeyStore())


@pytest.mark.parametrize("release", ["14.0", "26.2"])
def test_a_mac_with_macos_14_or_later_is_asked_the_questions(tmp_path: Path, release: str) -> None:
    set_up(
        tmp_path,
        FakeTerminal([_ENTER] * 4),
        ThisMachinesHardware(Machine("macOS", release, "arm64")),
        keys=FakeKeyStore(),
    )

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

    assert _kept(tmp_path) == Settings("3B", "300M", "half", "local", _OLLAMA, "gemma")
    (told,) = [line for line in terminal.shown.splitlines() if "CTCS" in line]
    assert str(file) in told
    assert {"CTC", "SERVER_ADDRESS"} <= set(re.findall(r"\w+", told))


def test_a_mac_is_offered_what_suits_a_mac_for_a_missing_or_wrong_line(tmp_path: Path) -> None:
    (tmp_path / settings.FILE_NAME).write_text("CTC=2B\nTRANSLATOR=none\n")
    _set_up(tmp_path, *[_ENTER] * 4, on=_MAC)

    assert _kept(tmp_path) == Settings("300M", "300M", "8-bit", "none", _OLLAMA, None)


def test_an_address_that_can_not_work_is_asked_for_again(tmp_path: Path) -> None:
    _set_up(tmp_path, *[_ENTER] * 3, "local", "http://[", "http://my server", _ENTER, "gemma", _ENTER)

    assert _kept(tmp_path) == Settings("3B", "1B", "half", "local", _OLLAMA, "gemma")
