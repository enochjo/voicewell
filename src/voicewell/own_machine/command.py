import argparse
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from pathlib import Path

from voicewell.own_machine import settings
from voicewell.own_machine.hardware import Gpu, Hardware, NoGpu
from voicewell.own_machine.hardware.adapter import ThisMachinesHardware
from voicewell.own_machine.host_link import make_a_new_secret
from voicewell.own_machine.key_store import KeyStore
from voicewell.own_machine.key_store.adapter import ThisMachinesKeyStore
from voicewell.own_machine.private_files import private_folder
from voicewell.own_machine.settings import USUAL, Settings, TranslatorName, is_web_address
from voicewell.own_machine.terminal import Terminal
from voicewell.own_machine.terminal.adapter import ThisTerminal
from voicewell.own_machine.translator_key import ANTHROPIC, ask_and_keep
from voicewell.shared.machines import GpuMaker, this_machine
from voicewell.shared.speech_models import CTC, ModelSize, Precision

__all__ = ["set_up", "withdraw_the_host_link"]

_PRECISIONS: Mapping[GpuMaker, Sequence[Precision]] = {
    "NVIDIA": ("half", "8-bit"),
    "Apple": ("half", "8-bit", "4-bit"),
}
_AT_FIRST: Mapping[GpuMaker, Settings] = {
    "NVIDIA": USUAL,
    "Apple": replace(USUAL, ctc="300M", llm="300M", precision="8-bit"),
}
_ABOUT_TRANSLATORS: Mapping[TranslatorName, str] = {
    "haiku": "Claude Haiku, with your own Anthropic key.",
    "local": "An LLM you run yourself, such as with Ollama, at any address that speaks OpenAI's API.",
    "none": "The words stay as the speech models write them.",
}


class _Asked(argparse.Namespace):
    new_host_link: bool


def main() -> None:
    parser = argparse.ArgumentParser(prog="scripts/run-at-home", description="Runs Voicewell on this machine.")
    parser.add_argument(
        "--new-host-link",
        action="store_true",
        help="make a new Host link, and sign out every phone that used the old one",
    )
    asked = parser.parse_args(namespace=_Asked())
    try:
        folder, terminal = private_folder(settings.OWN_FOLDER), ThisTerminal()
        set_up(folder, terminal, ThisMachinesHardware(this_machine()), keys=ThisMachinesKeyStore())
        if asked.new_host_link:
            withdraw_the_host_link(folder, terminal)
    except KeyboardInterrupt:
        sys.exit("\nNothing was changed.")
    except EOFError:
        sys.exit("\nThe setup questions need someone to answer them. Run this in a terminal.")


def set_up(folder: Path, terminal: Terminal, hardware: Hardware, *, keys: KeyStore) -> None:
    gpu = hardware.gpu()
    if isinstance(gpu, NoGpu):
        sys.exit(gpu.why)
    file = folder / settings.FILE_NAME
    terminal.say(f"Voicewell will run on {gpu.name}. Press Enter to take what is in [brackets].")
    before = _last_answers(terminal, file) if file.exists() else _AT_FIRST[gpu.made_by]
    settings.write(_translator(terminal, keys, _speech_models(terminal, gpu, before)), file)
    terminal.say(f"\nYour choices are kept in {file}.")


def withdraw_the_host_link(folder: Path, terminal: Terminal) -> None:
    make_a_new_secret(folder)
    terminal.say("The old Host link opens nothing now, on any phone. The new one is shown once Voicewell is on.")


def _last_answers(terminal: Terminal, file: Path) -> Settings:
    kept = settings.read(file)
    if kept.mistakes:
        terminal.say(f"\n{file} had mistakes, so the usual is offered in their place: {'; '.join(kept.mistakes)}.")
    return kept.settings


def _speech_models(terminal: Terminal, gpu: Gpu, before: Settings) -> Settings:
    terminal.say(
        "\nSpeech models\nThe CTC writes the words while someone talks, and the LLM corrects them at each pause."
    )
    ctc, llm = _size(terminal, "CTC", before.ctc), _size(terminal, "LLM", before.llm)
    offered = _PRECISIONS[gpu.made_by]
    usual = before.precision if before.precision in offered else _AT_FIRST[gpu.made_by].precision
    precision = _one_of(terminal, f"Precision, {', '.join(offered)}", offered, before=usual)
    return replace(before, ctc=ctc, llm=llm, precision=precision)


def _size(terminal: Terminal, of: str, before: ModelSize) -> ModelSize:
    return _one_of(terminal, f"{of} size, {', '.join(CTC)}", [*CTC], before=before)


def _one_of[Choice: str](terminal: Terminal, question: str, choices: Sequence[Choice], *, before: Choice) -> Choice:
    named = {choice.lower(): choice for choice in choices}
    while True:
        answer = terminal.ask(f"{question} [{before}]: ").strip().lower()
        if not answer:
            return before
        if answer in named:
            return named[answer]
        terminal.say(f"Answer with one of {', '.join(choices)}.")


def _translator(terminal: Terminal, keys: KeyStore, before: Settings) -> Settings:
    terminal.say("\nTranslator\nIt translates, and it adds capitals and punctuation.")
    for name, about in _ABOUT_TRANSLATORS.items():
        terminal.say(f"  {name:<7} {about}")
    while True:
        chosen = _one_of(terminal, "Who translates", [*_ABOUT_TRANSLATORS], before=before.translator)
        if chosen == "local":
            before = _server(terminal, before)
            ask_and_keep(terminal, keys, before.server_address)
        if chosen != "haiku" or ask_and_keep(terminal, keys, ANTHROPIC):
            return replace(before, translator=chosen)
        terminal.say("Haiku needs a key. You can make one at https://platform.claude.com.")


def _server(terminal: Terminal, before: Settings) -> Settings:
    address = _text(terminal, "Its address", before=before.server_address, works=is_web_address)
    model = _text(terminal, "The model's name there", before=before.server_model or "", works=bool)
    return replace(before, server_address=address, server_model=model)


def _text(terminal: Terminal, name: str, *, before: str, works: Callable[[str], bool]) -> str:
    enter = f" [{before}]" if before else ""
    while not works(said := terminal.ask(f"{name}{enter}: ").strip() or before):
        terminal.say(f"That can't be {name.lower()}.")
    return said
