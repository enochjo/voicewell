import argparse
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from pathlib import Path

from voicewell.own_machine import settings
from voicewell.own_machine.hardware import AppleSilicon, Gpu, Hardware, NoGpu
from voicewell.own_machine.hardware.adapter import ThisMachinesHardware
from voicewell.own_machine.host_link import make_a_new_secret
from voicewell.own_machine.private_files import private_folder
from voicewell.own_machine.settings import USUAL_SERVER, Settings, own_address, server_address
from voicewell.own_machine.terminal import Terminal
from voicewell.own_machine.terminal.adapter import ThisTerminal
from voicewell.shared.machines import this_machine
from voicewell.shared.speech_models import CTC, ModelSize, Precision, SpeechModel, SpeechModels
from voicewell.shared.translator import Haiku, NoTranslator, OpenAiCompatible, TranslatorChoice

__all__ = ["set_up", "withdraw_the_host_link"]

_SMALLEST = SpeechModels("300M", "300M")
_PRECISIONS: Mapping[str, Precision] = {"half": "half", "8-bit": "8-bit"}
_FIRST_CHOICES: Sequence[tuple[SpeechModels, Precision]] = (
    (SpeechModels(), "half"),
    (_SMALLEST, "half"),
    (_SMALLEST, "8-bit"),
)
_YES = frozenset({"y", "yes"})


class _Asked(argparse.Namespace):
    ask: bool
    new_host_link: bool


def main() -> None:
    parser = argparse.ArgumentParser(prog="scripts/run-at-home", description="Runs Voicewell on this machine.")
    parser.add_argument("--ask", action="store_true", help="ask the setup questions again")
    parser.add_argument(
        "--new-host-link",
        action="store_true",
        help="make a new Host link, and sign out every phone that used the old one",
    )
    asked = parser.parse_args(namespace=_Asked())
    try:
        folder, terminal = private_folder(settings.OWN_FOLDER), ThisTerminal()
        set_up(folder, terminal, ThisMachinesHardware(this_machine()), ask=asked.ask)
        if asked.new_host_link:
            withdraw_the_host_link(folder, terminal)
    except KeyboardInterrupt:
        sys.exit("\nNothing was changed.")
    except EOFError:
        sys.exit("\nThe setup questions need someone to answer them. Run this in a terminal.")


def set_up(folder: Path, terminal: Terminal, hardware: Hardware, *, ask: bool) -> None:
    gpu = hardware.gpu()
    if isinstance(gpu, NoGpu):
        sys.exit(gpu.why)
    file = folder / settings.FILE_NAME
    if file.exists() and not ask:
        settings.read(file)
        terminal.say(f"Running as {file} says. To be asked again: scripts/run-at-home --ask")
        return
    terminal.say(
        f"Voicewell will run on {gpu.name}, with {gpu.memory_gb} GB of memory. What is said is heard and written down "
        "here: no sound leaves this machine. Press Enter to take what is in [brackets]."
    )
    settings.write(_asked(terminal, gpu, _last_answers(terminal, file) if file.exists() else _at_first(gpu)), file)
    terminal.say(f"\nKept in {file}, which only you can read. You can change it there too.")


def withdraw_the_host_link(folder: Path, terminal: Terminal) -> None:
    make_a_new_secret(folder)
    terminal.say("The old Host link opens nothing now, on any phone. The new one is shown once Voicewell is on.")


def _last_answers(terminal: Terminal, file: Path) -> Settings:
    kept = settings.as_far_as_it_reads(file)
    if kept.mistakes:
        terminal.say(f"\n{file} had mistakes, so the usual is offered in their place: {'; '.join(kept.mistakes)}.")
    return kept.settings


def _at_first(gpu: Gpu) -> Settings:
    fitting = (
        (models, precision)
        for models, precision in _FIRST_CHOICES
        if models.memory_gb_by_precision[precision] <= gpu.memory_gb and not isinstance(gpu, AppleSilicon)
    )
    speech_models, precision = next(fitting, _FIRST_CHOICES[-1])
    return Settings(speech_models, precision, NoTranslator(), own_address=None, port=settings.PORT)


def _asked(terminal: Terminal, gpu: Gpu, before: Settings) -> Settings:
    return replace(
        _with_speech_models(terminal, gpu, before),
        translator=_translator(terminal, before.translator),
        own_address=_own_address(terminal, before.own_address),
    )


def _with_speech_models(terminal: Terminal, gpu: Gpu, before: Settings) -> Settings:
    terminal.say(
        "\nSpeech models\n"
        "The CTC writes the words while someone talks, and the LLM corrects them at each pause. Bigger ones need more "
        "memory and a longer first download. In 8 bits they take less memory than at half precision."
    )
    while True:
        was = before.speech_models
        chosen = SpeechModels(_size(terminal, "CTC", was.ctc), _size(terminal, "LLM", was.llm))
        precision = _one_of(terminal, "Precision, half or 8-bit", _PRECISIONS, before=before.precision)
        needs_gb = chosen.memory_gb_by_precision[precision]
        if needs_gb <= gpu.memory_gb:
            return replace(before, speech_models=chosen, precision=precision)
        terminal.say(
            f"CTC {chosen.ctc} and LLM {chosen.llm} need about {needs_gb} GB of memory, and {gpu.name} has "
            f"{gpu.memory_gb} GB, so they may not start."
        )
        if terminal.ask("Use them all the same? y or n [n]: ").strip().lower() in _YES:
            return replace(before, speech_models=chosen, precision=precision)


def _size(terminal: Terminal, of: str, before: ModelSize) -> ModelSize:
    sizes: Mapping[ModelSize, SpeechModel] = CTC
    named = {size.lower(): size for size in sizes}
    return _one_of(terminal, f"{of} size, {', '.join(sizes)}", named, before=before)


def _one_of[Choice: str](terminal: Terminal, question: str, named: Mapping[str, Choice], *, before: Choice) -> Choice:
    while True:
        answer = terminal.ask(f"{question} [{before}]: ").strip().lower()
        if not answer:
            return before
        if answer in named:
            return named[answer]
        terminal.say(f"Answer with one of {', '.join(named.values())}.")


def _translator(terminal: Terminal, before: TranslatorChoice) -> TranslatorChoice:
    terminal.say(
        "\nTranslator\n"
        "  haiku   Claude Haiku, paid for with your own Anthropic key. Every word spoken goes to Anthropic.\n"
        "  server  Any server that speaks OpenAI's API, on this machine or elsewhere. Every word spoken goes to it,\n"
        "          and it may send them on, as Ollama's cloud models do.\n"
        "  none    No words leave this machine and your phones. Everyone reads them as they were spoken."
    )
    who = {"haiku": "haiku", "server": "server", "none": "none"}
    while True:
        match _one_of(terminal, "Who translates", who, before=_named(before)):
            case "haiku":
                kept = before.anthropic_api_key if isinstance(before, Haiku) else None
                if key := _key(terminal, "Your Anthropic key", before=kept):
                    return Haiku(key)
                terminal.say("Haiku needs a key. You can make one at https://platform.claude.com.")
            case "server":
                return _server(terminal, before if isinstance(before, OpenAiCompatible) else None)
            case _:
                return NoTranslator()


def _named(translator: TranslatorChoice) -> str:
    match translator:
        case Haiku():
            return "haiku"
        case OpenAiCompatible():
            return "server"
        case NoTranslator():
            return "none"


def _key(terminal: Terminal, name: str, *, before: str | None) -> str | None:
    enter = "none" if before is None else "the one kept"
    return terminal.ask_unseen(f"{name}, not shown as you type [{enter}]: ").strip() or before


def _server(terminal: Terminal, before: OpenAiCompatible | None) -> OpenAiCompatible:
    was = before or OpenAiCompatible(USUAL_SERVER, "", None)
    address = _text(terminal, "Its address", before=was.address, read=server_address)
    model = _text(terminal, "The model's name there", before=was.model, read=_something)
    return OpenAiCompatible(address, model, _key(terminal, "Its key", before=was.api_key))


def _text(terminal: Terminal, name: str, *, before: str, read: Callable[[str], str]) -> str:
    enter = f" [{before}]" if before else ""
    while True:
        try:
            return read(terminal.ask(f"{name}{enter}: ").strip() or before)
        except ValueError:
            terminal.say(f"That can't be {name.lower()}.")


def _something(said: str) -> str:
    if not said:
        raise ValueError(said)
    return said


def _own_address(terminal: Terminal, before: str | None) -> str | None:
    terminal.say(
        "\nPhones\n"
        "Phones on the same Wi-Fi can join as it is. They warn once that they don't know this machine.\n"
        "If this machine has an HTTPS address of its own, such as Tailscale's, they can use that instead."
    )
    enter = before or "wifi"
    while True:
        try:
            return own_address(
                terminal.ask(f"wifi, or an address that begins with https:// [{enter}]: ").strip() or enter
            )
        except ValueError:
            terminal.say(f"Answer with wifi, or an address such as {settings.EXAMPLE_ADDRESS}.")
