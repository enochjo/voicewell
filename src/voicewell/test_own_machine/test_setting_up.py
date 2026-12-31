import re
import stat
from pathlib import Path

import pytest

from voicewell.own_machine import settings
from voicewell.own_machine.command import set_up
from voicewell.own_machine.hardware import Gpu, NoGpu
from voicewell.own_machine.hardware.adapter import ThisMachinesHardware
from voicewell.own_machine.hardware.fake import FakeHardware
from voicewell.own_machine.settings import Settings
from voicewell.own_machine.terminal.fake import FakeTerminal
from voicewell.shared.machines import Machine
from voicewell.shared.speech_models import Precision, SpeechModels
from voicewell.shared.translator import Haiku, NoTranslator, OpenAiCompatible

_CARD = Gpu("NVIDIA", "NVIDIA GeForce RTX 4090")
_MAC = Gpu("Apple", "this Mac")
_ENTER = ""
_ONLY_ITS_OWNER_READS = 0o600


def _set_up(
    folder: Path,
    *answers: str,
    on: Gpu = _CARD,
    ask: bool = False,
) -> FakeTerminal:
    terminal = FakeTerminal(answers)
    set_up(folder, terminal, FakeHardware(on), ask=ask)
    return terminal


def _kept(folder: Path) -> Settings:
    return settings.read(folder / settings.FILE_NAME)


def test_enter_all_the_way_gives_the_usual_models_and_no_translator(tmp_path: Path) -> None:
    _set_up(tmp_path, *[_ENTER] * 4)

    assert _kept(tmp_path) == Settings(SpeechModels("3B", "1B"), "half", NoTranslator(), ())


def test_a_mac_is_offered_the_smallest_models_in_8_bits(tmp_path: Path) -> None:
    _set_up(tmp_path, *[_ENTER] * 4, on=_MAC)

    assert (_kept(tmp_path).speech_models, _kept(tmp_path).precision) == (SpeechModels("300M", "300M"), "8-bit")


@pytest.mark.parametrize("on", [_CARD, _MAC])
@pytest.mark.parametrize("precision", ["half", "8-bit"])
def test_any_size_and_precision_offered_is_taken_as_chosen(tmp_path: Path, *, on: Gpu, precision: Precision) -> None:
    _set_up(tmp_path, "7B", "7B", precision, _ENTER, on=on)

    assert _kept(tmp_path) == Settings(SpeechModels("7B", "7B"), precision, NoTranslator(), ())


def test_4_bits_are_offered_on_a_mac_alone(tmp_path: Path) -> None:
    _set_up(tmp_path, *[_ENTER] * 2, "4-bit", _ENTER, on=_MAC)
    assert _kept(tmp_path).precision == "4-bit"

    _set_up(tmp_path, *[_ENTER] * 2, "4-bit", "8-bit", _ENTER, on=_CARD, ask=True)
    assert _kept(tmp_path).precision == "8-bit"


def test_haikus_key_is_typed_unseen_and_kept_where_only_its_owner_can_read_it(tmp_path: Path) -> None:
    terminal = _set_up(tmp_path, "1B", "300M", "8-bit", "haiku", _ENTER, "haiku", "sk-ant-1")

    file = tmp_path / settings.FILE_NAME
    assert _kept(tmp_path) == Settings(SpeechModels("1B", "300M"), "8-bit", Haiku("sk-ant-1"), ())
    assert terminal.asked_unseen == ["", "sk-ant-1"]
    assert "sk-ant-1" not in terminal.shown
    assert stat.S_IMODE(file.stat().st_mode) == _ONLY_ITS_OWNER_READS


def test_a_server_of_ones_own_needs_an_address_and_a_model_but_no_key(tmp_path: Path) -> None:
    _set_up(tmp_path, _ENTER, _ENTER, _ENTER, "local", "localhost", _ENTER, _ENTER, "gemma", _ENTER)

    assert _kept(tmp_path).translator == OpenAiCompatible("http://localhost:11434/v1", "gemma", None)


def test_an_answer_that_is_none_of_those_offered_is_asked_for_again(tmp_path: Path) -> None:
    _set_up(tmp_path, "2B", "7b", _ENTER, "4-bit", "8-BIT", "yes", "NONE")

    assert _kept(tmp_path).speech_models == SpeechModels("7B", "1B")


def test_every_translators_answers_are_kept_so_enter_brings_them_back(tmp_path: Path) -> None:
    models = [_ENTER] * 3
    server = OpenAiCompatible("http://10.0.0.7:8000/v1", "gemma", "sk-own")
    _set_up(tmp_path, *models, "haiku", "sk-ant-1")
    _set_up(tmp_path, *models, "local", server.address, server.model, "sk-own", ask=True)
    _set_up(tmp_path, *models, "none", ask=True)

    _set_up(tmp_path, *models, "haiku", _ENTER, ask=True)
    assert _kept(tmp_path).translator == Haiku("sk-ant-1")

    _set_up(tmp_path, *models, "local", *[_ENTER] * 3, ask=True)
    assert _kept(tmp_path).translator == server


def test_it_asks_once_then_only_when_told_to_with_the_last_answers_as_they_stand(tmp_path: Path) -> None:
    _set_up(tmp_path, "1B", "1B", _ENTER, "haiku", "sk-ant-1")
    unasked = _set_up(tmp_path)
    _set_up(tmp_path, "3B", *[_ENTER] * 4, ask=True)

    assert "--ask" in unasked.shown
    assert _kept(tmp_path) == Settings(SpeechModels("3B", "1B"), "half", Haiku("sk-ant-1"), ())


def test_a_machine_with_no_gpu_to_use_is_told_so_before_any_question(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match="no card"):
        set_up(
            tmp_path,
            FakeTerminal([]),
            FakeHardware(NoGpu("There is no card here.")),
            ask=False,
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
        set_up(tmp_path, FakeTerminal([]), ThisMachinesHardware(machine), ask=False)


@pytest.mark.parametrize("release", ["14.0", "26.2"])
def test_a_mac_with_macos_14_or_later_is_asked_the_questions(tmp_path: Path, release: str) -> None:
    set_up(
        tmp_path,
        FakeTerminal([_ENTER] * 4),
        ThisMachinesHardware(Machine("macOS", release, "arm64")),
        ask=False,
    )

    assert _kept(tmp_path).precision == "8-bit"


@pytest.mark.parametrize(
    ("line", "told"),
    [
        ("CTC=2B", ("CTC", "300M", "1B", "3B", "7B")),
        ("TRANSLATOR=haiku", ("ANTHROPIC_API_KEY",)),
        ("TRANSLATOR=local\nSERVER_MODEL=gemma\nSERVER_ADDRESS=localhost:11434/v1", ("SERVER_ADDRESS",)),
        ("CTCS=3B", ("CTCS",)),
    ],
)
def test_a_slip_in_the_file_is_told_with_what_is_allowed_there(
    tmp_path: Path, line: str, told: tuple[str, ...]
) -> None:
    file = tmp_path / settings.FILE_NAME
    file.write_text(f"# edited by hand\nTRANSLATOR=none\n{line}\n")

    with pytest.raises(SystemExit) as stopped_with:
        settings.read(file)

    said = str(stopped_with.value)
    assert [words for words in told if words not in said] == []


def test_with_a_slip_in_the_file_the_questions_start_from_the_rest_of_it(tmp_path: Path) -> None:
    file = tmp_path / settings.FILE_NAME
    file.write_text("CTC=2B\nLLM=300M\nTRANSLATOR=local\nSERVER_ADDRESS=localhost\nSERVER_MODEL=gemma\nCTCS=3B\n")
    terminal = _set_up(tmp_path, *[_ENTER] * 7, ask=True)

    assert _kept(tmp_path) == Settings(
        SpeechModels("3B", "300M"),
        "half",
        OpenAiCompatible("http://localhost:11434/v1", "gemma", None),
        (),
    )
    (told,) = [line for line in terminal.shown.splitlines() if "CTCS" in line]
    assert str(file) in told
    assert {"CTC", "SERVER_ADDRESS"} <= set(re.findall(r"\w+", told))


def test_an_address_that_can_not_work_is_asked_for_again(tmp_path: Path) -> None:
    _set_up(tmp_path, *[_ENTER] * 3, "local", "http://[", "http://my server", _ENTER, "gemma", _ENTER)

    assert _kept(tmp_path).translator == OpenAiCompatible("http://localhost:11434/v1", "gemma", None)
