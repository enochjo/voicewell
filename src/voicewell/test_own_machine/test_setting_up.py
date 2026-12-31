import re
import socket
import stat
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path

import pytest

from voicewell.own_machine import settings
from voicewell.own_machine.command import set_up
from voicewell.own_machine.hardware import Gpu, NoGpu
from voicewell.own_machine.hardware.adapter import ThisMachinesHardware
from voicewell.own_machine.hardware.fake import FakeHardware
from voicewell.own_machine.reached import free_port, listens_for
from voicewell.own_machine.settings import Settings
from voicewell.own_machine.terminal.fake import FakeTerminal
from voicewell.shared.machines import Machine
from voicewell.shared.serving import port_of
from voicewell.shared.speech_models import Precision, SpeechModels
from voicewell.shared.translator import Haiku, NoTranslator, OpenAiCompatible

_CARD = Gpu("NVIDIA", "NVIDIA GeForce RTX 4090", 24)
_MAC = Gpu("Apple", "this Mac", 8)
_ENTER = ""
_ONLY_ITS_OWNER_READS = 0o600
_USUAL_PORT, _NEXT_PORT, _THE_ONE_AFTER = 8443, 8444, 8445
_OWN_ADDRESS = "https://home.example.com"


@dataclass(frozen=True)
class _Held:
    own_address: str | None
    port: int


def _every_port_is_free(usual: int, _own_address: str | None) -> int:
    return usual


def _phones_find_it_taken(usual: int, own_address: str | None) -> int:
    return usual + 1 if own_address is None else usual


def _set_up(
    folder: Path,
    *answers: str,
    on: Gpu = _CARD,
    ask: bool = False,
    finds: Callable[[int, str | None], int] = _every_port_is_free,
) -> FakeTerminal:
    terminal = FakeTerminal(answers)
    set_up(folder, terminal, FakeHardware(on), ask=ask, free_port=finds)
    return terminal


def _kept(folder: Path) -> Settings:
    return settings.read(folder / settings.FILE_NAME)


def test_enter_all_the_way_gives_the_usual_models_no_translator_and_the_wifi(tmp_path: Path) -> None:
    _set_up(tmp_path, *[_ENTER] * 5)

    assert _kept(tmp_path) == Settings(SpeechModels("3B", "1B"), "half", NoTranslator(), own_address=None, port=8443)


def test_a_mac_is_offered_the_smallest_models_in_8_bits(tmp_path: Path) -> None:
    _set_up(tmp_path, *[_ENTER] * 5, on=_MAC)

    assert (_kept(tmp_path).speech_models, _kept(tmp_path).precision) == (SpeechModels("300M", "300M"), "8-bit")


@pytest.mark.parametrize(
    ("on", "sizes", "offered"),
    [
        (_CARD, ("3B", "1B"), {"half": 16, "8-bit": 11}),
        (_CARD, ("300M", "300M"), {"half": 9, "8-bit": 8}),
        (_MAC, ("300M", "300M"), {"8-bit": 8, "4-bit": 7}),
    ],
)
def test_each_machine_offers_its_own_precisions_with_the_memory_each_takes(
    tmp_path: Path, *, on: Gpu, sizes: tuple[str, str], offered: Mapping[Precision, int]
) -> None:
    terminal = _set_up(tmp_path, *sizes, *[_ENTER] * 3, on=on)

    (question,) = [line for line in terminal.shown.splitlines() if line.startswith("Precision")]
    told = re.findall(r"(half|\d-bit)\D+(\d+) GB", question)
    assert {precision: int(needs) for precision, needs in told} == offered


@pytest.mark.parametrize(("on", "lacks", "has"), [(_CARD, "4-bit", "8-bit"), (_MAC, "half", "4-bit")])
def test_a_precision_that_the_machine_lacks_is_asked_for_again(
    tmp_path: Path, *, on: Gpu, lacks: Precision, has: Precision
) -> None:
    _set_up(tmp_path, "300M", "300M", lacks, has, _ENTER, _ENTER, on=on)

    assert _kept(tmp_path).precision == has


def test_a_kept_precision_that_the_machine_lacks_stops_the_start_and_isnt_offered_again(tmp_path: Path) -> None:
    _set_up(tmp_path, "300M", "300M", "half", _ENTER, _ENTER)

    with pytest.raises(SystemExit, match=r"PRECISION(.|\n)*8-bit(.|\n)*4-bit(.|\n)*--ask"):
        _set_up(tmp_path, on=_MAC)
    _set_up(tmp_path, *[_ENTER] * 5, on=_MAC, ask=True)

    assert _kept(tmp_path).precision == "8-bit"


@pytest.fixture(params=[(None, ""), (_OWN_ADDRESS, "127.0.0.1"), (_OWN_ADDRESS, "::1")], ids=str)
def held(request: pytest.FixtureRequest) -> Iterator[_Held]:
    own_address, held_at = request.param
    family = socket.AF_INET6 if held_at == "::1" else socket.AF_INET
    with socket.create_server((held_at, 0), family=family) as other_program:
        yield _Held(own_address, port_of([other_program]))


def test_a_port_that_another_program_holds_is_passed_over(held: _Held) -> None:
    chosen = free_port(held.port, held.own_address)

    assert chosen > held.port
    for each in listens_for(held.own_address, chosen):
        each.close()


def test_a_start_on_a_taken_port_is_told_how_to_get_another(held: _Held) -> None:
    with pytest.raises(SystemExit, match=rf"{held.port}(.|\n)*--ask"):
        listens_for(held.own_address, held.port)


def test_a_taken_port_gives_way_to_a_free_one_that_is_shown_and_kept(tmp_path: Path) -> None:
    first = _set_up(tmp_path, *[_ENTER] * 5, finds=_phones_find_it_taken)
    again = _set_up(tmp_path, *[_ENTER] * 5, ask=True, finds=_phones_find_it_taken)
    _set_up(tmp_path, *[_ENTER] * 5, ask=True)

    assert str(_NEXT_PORT) in first.shown
    assert str(_THE_ONE_AFTER) in again.shown
    assert _kept(tmp_path).port == _THE_ONE_AFTER


def test_an_own_address_goes_on_leading_to_its_port_though_only_phones_would_find_it_taken(tmp_path: Path) -> None:
    _set_up(tmp_path, *[_ENTER] * 4, _OWN_ADDRESS)
    _set_up(tmp_path, *[_ENTER] * 5, ask=True, finds=_phones_find_it_taken)

    assert _kept(tmp_path).port == _USUAL_PORT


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
    assert re.search(r"\bword.*Anthropic", terminal.shown)
    assert stat.S_IMODE(file.stat().st_mode) == _ONLY_ITS_OWNER_READS


def test_a_server_of_ones_own_needs_an_address_and_a_model_but_no_key(tmp_path: Path) -> None:
    _set_up(tmp_path, _ENTER, _ENTER, _ENTER, "server", "localhost", _ENTER, _ENTER, "gemma", _ENTER, "wifi")

    assert _kept(tmp_path).translator == OpenAiCompatible("http://localhost:11434/v1", "gemma", None)


def test_an_answer_that_is_none_of_those_offered_is_asked_for_again(tmp_path: Path) -> None:
    _set_up(tmp_path, "2B", "7b", _ENTER, "4-bit", "8-BIT", "yes", "NONE", "http://plain.example.com", "wifi", on=_CARD)

    assert _kept(tmp_path).speech_models == SpeechModels("7B", "1B")


def test_models_too_big_for_the_machine_are_chosen_again_unless_wanted_all_the_same(tmp_path: Path) -> None:
    terminal = _set_up(tmp_path, "7B", "7B", _ENTER, _ENTER, "7B", "7B", _ENTER, "y", _ENTER, _ENTER)

    assert re.search(r"\b34 GB.*\b24 GB", terminal.shown)
    assert _kept(tmp_path).speech_models == SpeechModels("7B", "7B")


def test_enter_all_the_way_ends_on_a_card_too_small_for_any_models(tmp_path: Path) -> None:
    terminal = _set_up(tmp_path, *[_ENTER] * 5, on=Gpu("NVIDIA", "NVIDIA GeForce GTX 1060", 6))

    assert terminal.shown.count("Even the smallest") == 1
    assert (_kept(tmp_path).speech_models, _kept(tmp_path).precision) == (SpeechModels("300M", "300M"), "8-bit")


def test_kept_models_too_big_for_the_card_give_way_to_ones_that_fit(tmp_path: Path) -> None:
    _set_up(tmp_path, "7B", "7B", _ENTER, "y", _ENTER, _ENTER)
    _set_up(tmp_path, *[_ENTER] * 9, ask=True)

    assert _kept(tmp_path).speech_models == SpeechModels("3B", "1B")


def test_whoever_gives_an_address_of_their_own_is_told_first_who_may_hear_on_the_way(tmp_path: Path) -> None:
    terminal = _set_up(tmp_path, *[_ENTER] * 5)

    before_the_question = terminal.shown.partition("wifi, or an address")[0]
    assert "Cloudflare Tunnel" in before_the_question


def test_it_asks_once_then_only_when_told_to_with_the_last_answers_as_they_stand(tmp_path: Path) -> None:
    _set_up(tmp_path, "1B", "1B", _ENTER, "haiku", "sk-ant-1", _ENTER)
    unasked = _set_up(tmp_path)
    _set_up(tmp_path, "3B", *[_ENTER] * 5, ask=True)

    assert "--ask" in unasked.shown
    assert _kept(tmp_path) == Settings(SpeechModels("3B", "1B"), "half", Haiku("sk-ant-1"), own_address=None, port=8443)


def test_a_machine_with_no_gpu_to_use_is_told_so_before_any_question(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match="no card"):
        set_up(
            tmp_path,
            FakeTerminal([]),
            FakeHardware(NoGpu("There is no card here.")),
            ask=False,
            free_port=_every_port_is_free,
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
        set_up(tmp_path, FakeTerminal([]), ThisMachinesHardware(machine), ask=False, free_port=_every_port_is_free)


@pytest.mark.parametrize("release", ["14.0", "26.2"])
def test_a_mac_with_macos_14_or_later_is_asked_the_questions(tmp_path: Path, release: str) -> None:
    set_up(
        tmp_path,
        FakeTerminal([_ENTER] * 5),
        ThisMachinesHardware(Machine("macOS", release, "arm64")),
        ask=False,
        free_port=_every_port_is_free,
    )

    assert _kept(tmp_path).precision == "8-bit"


@pytest.mark.parametrize(
    ("line", "told"),
    [
        ("CTC=2B", ("CTC", "300M", "1B", "3B", "7B")),
        ("TRANSLATOR=haiku", ("ANTHROPIC_API_KEY",)),
        ("OWN_ADDRESS=http://home.example.com", ("OWN_ADDRESS", "wifi", "https://")),
        ("OWN_ADDRESS=https://[", ("OWN_ADDRESS", "wifi", "https://")),
        ("TRANSLATOR=server\nSERVER_MODEL=gemma\nSERVER_ADDRESS=localhost:11434/v1", ("SERVER_ADDRESS",)),
        ("PORT=99999", ("PORT", "1024", "65535")),
        ("CTCS=3B", ("CTCS",)),
        ("PORT=many", ("PORT",)),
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
    (told,) = [line for line in terminal.shown.splitlines() if "CTCS" in line]
    assert str(file) in told
    assert {"CTC", "SERVER_ADDRESS", "PORT"} <= set(re.findall(r"\w+", told))


def test_an_address_that_can_not_work_is_asked_for_again(tmp_path: Path) -> None:
    _set_up(
        tmp_path, *[_ENTER] * 3, "server", "http://[", "http://my server", _ENTER, "gemma", _ENTER, "https://[", "WiFi"
    )

    assert _kept(tmp_path).translator == OpenAiCompatible("http://localhost:11434/v1", "gemma", None)
    assert _kept(tmp_path).own_address is None
