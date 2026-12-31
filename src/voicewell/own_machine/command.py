import argparse
import sys
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

from voicewell.own_machine import settings
from voicewell.own_machine.hardware import Gpu, Hardware, NoGpu
from voicewell.own_machine.hardware.adapter import ThisMachinesHardware
from voicewell.own_machine.host_link import make_a_new_secret
from voicewell.own_machine.private_files import private_folder
from voicewell.own_machine.settings import USUAL_SERVER, Settings, TranslatorName, is_web_address
from voicewell.own_machine.terminal import Terminal
from voicewell.own_machine.terminal.adapter import ThisTerminal
from voicewell.shared.machines import GpuMaker, this_machine
from voicewell.shared.speech_models import CTC, ModelSize, Precision, SpeechModels
from voicewell.shared.translator import Haiku, NoTranslator, OpenAiCompatible, TranslatorChoice

__all__ = ["set_up", "withdraw_the_host_link"]

_PRECISIONS: Mapping[GpuMaker, Mapping[Precision, str]] = {
    "NVIDIA": {"half": "half", "8-bit": "8-bit"},
    "Apple": {"half": "half", "8-bit": "8-bit", "4-bit": "4-bit (the encoders stay at 8-bit)"},
}
_AT_FIRST: Mapping[GpuMaker, Settings] = {
    "NVIDIA": Settings(SpeechModels(), "half", NoTranslator(), ()),
    "Apple": Settings(SpeechModels("300M", "300M"), "8-bit", NoTranslator(), ()),
}
_ABOUT_TRANSLATORS: Mapping[TranslatorName, str] = {
    "haiku": "Claude Haiku, with your own Anthropic key.",
    "local": "An LLM you run yourself, such as with Ollama, at any address that speaks OpenAI's API.",
    "none": "The words stay as the speech models write them.",
}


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
        terminal.say(f"Using your answers kept in {file}. To change them: scripts/run-at-home --ask")
        return
    terminal.say(f"Voicewell will run on {gpu.name}. Press Enter to take what is in [brackets].")
    asked = _asked(terminal, gpu, _last_answers(terminal, file) if file.exists() else _AT_FIRST[gpu.made_by])
    settings.write(asked, file)
    terminal.say(f"\nKept in {file}, which only you can read. You can change it there too.")


def withdraw_the_host_link(folder: Path, terminal: Terminal) -> None:
    make_a_new_secret(folder)
    terminal.say("The old Host link opens nothing now, on any phone. The new one is shown once Voicewell is on.")


def _last_answers(terminal: Terminal, file: Path) -> Settings:
    kept = settings.as_far_as_it_reads(file)
    if kept.mistakes:
        terminal.say(f"\n{file} had mistakes, so the usual is offered in their place: {'; '.join(kept.mistakes)}.")
    return kept.settings


def _asked(terminal: Terminal, gpu: Gpu, before: Settings) -> Settings:
    terminal.say(
        "\nSpeech models\nThe CTC writes the words while someone talks, and the LLM corrects them at each pause."
    )
    sizes = SpeechModels(
        _size(terminal, "CTC", before.speech_models.ctc), _size(terminal, "LLM", before.speech_models.llm)
    )
    offered = _PRECISIONS[gpu.made_by]
    usual = before.precision if before.precision in offered else _AT_FIRST[gpu.made_by].precision
    precision = _one_of(terminal, f"Precision, {', '.join(offered.values())}", [*offered], before=usual)
    translator, kept = _translator(terminal, before), (before.translator, *before.unused)
    unused = tuple(each for each in kept if not isinstance(each, (NoTranslator, type(translator))))
    return Settings(sizes, precision, translator, unused)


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


def _translator(terminal: Terminal, before: Settings) -> TranslatorChoice:
    kept = (before.translator, *before.unused)
    terminal.say("\nTranslator\nIt translates, and it adds capitals and punctuation.")
    for name, about in _ABOUT_TRANSLATORS.items():
        terminal.say(f"  {name:<7} {about}")
    while True:
        match _one_of(terminal, "Who translates", [*_ABOUT_TRANSLATORS], before=settings.name_of(before.translator)):
            case "haiku":
                last = next((each.anthropic_api_key for each in kept if isinstance(each, Haiku)), None)
                if key := _key(terminal, "Your Anthropic key", before=last):
                    return Haiku(key)
                terminal.say("Haiku needs a key. You can make one at https://platform.claude.com.")
            case "local":
                return _server(terminal, next((each for each in kept if isinstance(each, OpenAiCompatible)), None))
            case "none":
                return NoTranslator()


def _key(terminal: Terminal, name: str, *, before: str | None) -> str | None:
    enter = "none" if before is None else "the one kept"
    return terminal.ask_unseen(f"{name}, not shown as you type [{enter}]: ").strip() or before


def _server(terminal: Terminal, before: OpenAiCompatible | None) -> OpenAiCompatible:
    was = before or OpenAiCompatible(USUAL_SERVER, "", None)
    address = _text(terminal, "Its address", before=was.address, works=is_web_address)
    model = _text(terminal, "The model's name there", before=was.model, works=bool)
    return OpenAiCompatible(address, model, _key(terminal, "Its key", before=was.api_key))


def _text(terminal: Terminal, name: str, *, before: str, works: Callable[[str], bool]) -> str:
    enter = f" [{before}]" if before else ""
    while not works(said := terminal.ask(f"{name}{enter}: ").strip() or before):
        terminal.say(f"That can't be {name.lower()}.")
    return said
