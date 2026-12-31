import argparse
import sys
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import replace
from pathlib import Path

from voicewell.own_machine import settings
from voicewell.own_machine.hardware import Gpu, Hardware, NoGpu
from voicewell.own_machine.hardware.adapter import ThisMachinesHardware
from voicewell.own_machine.host_link import make_a_new_secret
from voicewell.own_machine.key_store import KeyStore
from voicewell.own_machine.key_store.adapter import ThisMachinesKeyStore
from voicewell.own_machine.private_files import private_folder
from voicewell.own_machine.settings import Settings, TranslatorName, is_web_address
from voicewell.own_machine.terminal import Terminal
from voicewell.own_machine.terminal.adapter import ThisTerminal
from voicewell.own_machine.translator_key import ANTHROPICS_KEY, ask_and_keep, key_of_server
from voicewell.shared.machines import this_machine
from voicewell.shared.speech_models import CTC, PRECISIONS, ModelSize

__all__ = ["set_up", "withdraw_the_host_link"]

_ABOUT_TRANSLATORS: Mapping[TranslatorName, str] = {
    "haiku": "Claude Haiku, with your own Anthropic key.",
    "local": "A model you run yourself, such as with Ollama, at any address that speaks OpenAI's API.",
    "none": "The words stay as the speech models write them.",
}

_A_WEB_ADDRESS = "Enter a full web address, starting with http:// or https://."
_A_MODEL = "Enter the model's name."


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
        sys.exit("\nThe answers you gave are kept.")
    except EOFError:
        sys.exit("\nThe setup asks questions, so run this in a terminal.")


def set_up(folder: Path, terminal: Terminal, hardware: Hardware, *, keys: KeyStore) -> None:
    gpu = hardware.gpu()
    if isinstance(gpu, NoGpu):
        sys.exit(gpu.why)
    file = folder / settings.FILE_NAME
    terminal.say(f"Voicewell will run on {gpu.name}. Press Enter to accept the answer in [brackets].")
    last = settings.last_answers(file, gpu.made_by)
    if last.mistakes:
        terminal.say(f"\n{file} had mistakes, so defaults are offered in their place: {'; '.join(last.mistakes)}.")
    for answered in _answers(terminal, keys, gpu, before=last.settings):
        settings.write(answered, file)
    terminal.say(f"\nYour choices are kept in {file}.")


def withdraw_the_host_link(folder: Path, terminal: Terminal) -> None:
    make_a_new_secret(folder)
    terminal.say("The old Host link no longer works. The new one is shown once Voicewell is on.")


def _answers(terminal: Terminal, keys: KeyStore, gpu: Gpu, *, before: Settings) -> Iterator[Settings]:
    terminal.say(
        "\nSpeech models\nThe CTC writes the words while someone talks, and the LLM corrects them at each pause."
    )
    now = replace(before, ctc=_size(terminal, "CTC", before.ctc))
    yield now
    now = replace(now, llm=_size(terminal, "LLM", before.llm))
    yield now
    offered = PRECISIONS[gpu.made_by]
    precision = _one_of(terminal, f"Precision, {', '.join(offered)}", offered, before=before.precision)
    now = replace(now, precision=precision)
    yield now
    yield from _translators_answers(terminal, keys, before=now)


def _translators_answers(terminal: Terminal, keys: KeyStore, *, before: Settings) -> Iterator[Settings]:
    terminal.say("\nTranslator\nIt also adds capitals and punctuation.")
    for name, about in _ABOUT_TRANSLATORS.items():
        terminal.say(f"  {name:<7} {about}")
    while True:
        now = replace(
            before, translator=_one_of(terminal, "Who translates", [*_ABOUT_TRANSLATORS], before=before.translator)
        )
        yield now
        match now.translator:
            case "haiku":
                if ask_and_keep(terminal, keys, ANTHROPICS_KEY):
                    return
                terminal.say("Haiku needs a key. You can make one at https://platform.claude.com.")
            case "local":
                address = _text(
                    terminal, "Its address", before=now.server_address, works=is_web_address, needs=_A_WEB_ADDRESS
                )
                now = replace(now, server_address=address)
                yield now
                model = _text(
                    terminal, "The model's name there", before=now.server_model or "", works=bool, needs=_A_MODEL
                )
                yield replace(now, server_model=model)
                ask_and_keep(terminal, keys, key_of_server(address))
                return
            case "none":
                return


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


def _text(terminal: Terminal, name: str, *, before: str, works: Callable[[str], bool], needs: str) -> str:
    enter = f" [{before}]" if before else ""
    while not works(said := terminal.ask(f"{name}{enter}: ").strip() or before):
        terminal.say(needs)
    return said
