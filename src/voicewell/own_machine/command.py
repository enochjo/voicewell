import argparse
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from voicewell.own_machine import settings
from voicewell.own_machine.hardware import Gpu, Hardware, NoGpu
from voicewell.own_machine.hardware.adapter import ThisMachinesHardware
from voicewell.own_machine.host_link import make_a_new_secret
from voicewell.own_machine.private_files import private_folder
from voicewell.own_machine.reached import free_port
from voicewell.own_machine.settings import USUAL_SERVER, Settings, TranslatorName, own_address, server_address
from voicewell.own_machine.terminal import Terminal
from voicewell.own_machine.terminal.adapter import ThisTerminal
from voicewell.shared.machines import GpuMaker, this_machine
from voicewell.shared.speech_models import CTC, ModelSize, Precision, SpeechModels
from voicewell.shared.translator import Haiku, NoTranslator, OpenAiCompatible, TranslatorChoice

__all__ = ["set_up", "withdraw_the_host_link"]

_ABOUT_TRANSLATORS: Mapping[TranslatorName, str] = {
    "haiku": "Claude Haiku, paid for with your own Anthropic key. Every word spoken goes to Anthropic.",
    "server": (
        "Any server that speaks OpenAI's API, on this machine or elsewhere. Every word spoken goes to it,\n"
        "          and it may send them on, as Ollama's cloud models do."
    ),
    "none": "No words are sent anywhere to be translated. Everyone reads them as they were spoken.",
}
_YES = frozenset({"y", "yes"})


@dataclass(frozen=True)
class _Models:
    sizes: SpeechModels
    precision: Precision

    @property
    def needs_gb(self) -> int:
        return self.sizes.memory_gb_by_precision[self.precision]


_SMALLEST = SpeechModels("300M", "300M")
_BEST_FIRST: Mapping[GpuMaker, Sequence[_Models]] = {
    "NVIDIA": (_Models(SpeechModels(), "half"), _Models(_SMALLEST, "half"), _Models(_SMALLEST, "8-bit")),
    "Apple": (_Models(_SMALLEST, "8-bit"), _Models(_SMALLEST, "4-bit")),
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
        set_up(folder, terminal, ThisMachinesHardware(this_machine()), ask=asked.ask, free_port=free_port)
        if asked.new_host_link:
            withdraw_the_host_link(folder, terminal)
    except KeyboardInterrupt:
        sys.exit("\nNothing was changed.")
    except EOFError:
        sys.exit("\nThe setup questions need someone to answer them. Run this in a terminal.")


def set_up(
    folder: Path, terminal: Terminal, hardware: Hardware, *, ask: bool, free_port: Callable[[int, str | None], int]
) -> None:
    gpu = hardware.gpu()
    if isinstance(gpu, NoGpu):
        sys.exit(gpu.why)
    file = folder / settings.FILE_NAME
    if file.exists() and not ask:
        _stop_unless_offered(settings.read(file).precision, gpu, file)
        terminal.say(f"Running as {file} says. To be asked again: scripts/run-at-home --ask")
        return
    terminal.say(
        f"Voicewell will run on {gpu.name}, with {gpu.memory_gb} GB of memory. What is said is heard and written down "
        "here, on this machine. Press Enter to take what is in [brackets]."
    )
    asked = _asked(terminal, gpu, _last_answers(terminal, file) if file.exists() else _at_first(gpu))
    port = free_port(asked.port, asked.own_address)
    if port != asked.port:
        terminal.say(f"\nAnother program uses port {asked.port}, so Voicewell will use port {port}.")
    settings.write(replace(asked, port=port), file)
    terminal.say(f"\nKept in {file}, which only you can read. You can change it there too.")


def withdraw_the_host_link(folder: Path, terminal: Terminal) -> None:
    make_a_new_secret(folder)
    terminal.say("The old Host link opens nothing now, on any phone. The new one is shown once Voicewell is on.")


def _stop_unless_offered(precision: Precision, gpu: Gpu, file: Path) -> None:
    if precision not in (offered := _precisions(gpu)):
        sys.exit(
            f"{file} can't be used: on {gpu.name}, PRECISION is {' or '.join(offered)}, and not {precision}. Correct "
            "it there, or be asked again with scripts/run-at-home --ask."
        )


def _precisions(gpu: Gpu) -> Sequence[Precision]:
    return [*dict.fromkeys(models.precision for models in _BEST_FIRST[gpu.made_by])]


def _last_answers(terminal: Terminal, file: Path) -> Settings:
    kept = settings.as_far_as_it_reads(file)
    if kept.mistakes:
        terminal.say(f"\n{file} had mistakes, so the usual is offered in their place: {'; '.join(kept.mistakes)}.")
    return kept.settings


def _at_first(gpu: Gpu) -> Settings:
    models = _usual_that_fit(gpu) or _BEST_FIRST[gpu.made_by][-1]
    return Settings(models.sizes, models.precision, NoTranslator(), own_address=None, port=settings.PORT)


def _usual_that_fit(gpu: Gpu) -> _Models | None:
    return next((models for models in _BEST_FIRST[gpu.made_by] if models.needs_gb <= gpu.memory_gb), None)


def _asked(terminal: Terminal, gpu: Gpu, before: Settings) -> Settings:
    models = _models(terminal, gpu, _Models(before.speech_models, before.precision))
    return Settings(
        models.sizes,
        models.precision,
        _translator(terminal, before.translator),
        own_address=_own_address(terminal, before.own_address),
        port=before.port,
    )


def _models(terminal: Terminal, gpu: Gpu, before: _Models) -> _Models:
    terminal.say(
        "\nSpeech models\n"
        "The CTC writes the words while someone talks, and the LLM corrects them at each pause. Bigger ones need more "
        "memory and a longer first download. The fewer bits their numbers are kept in, the less memory they take."
    )
    fitting = _usual_that_fit(gpu)
    if fitting is None:
        smallest = _BEST_FIRST[gpu.made_by][-1]
        terminal.say(
            f"Even the smallest, at {smallest.precision} precision, need about {smallest.needs_gb} GB of memory, and "
            f"{gpu.name} has {gpu.memory_gb} GB, so whichever you choose may be slow or not start."
        )
    precisions = _precisions(gpu)
    offered = before if before.precision in precisions else replace(before, precision=precisions[0])
    while True:
        chosen = _chosen(terminal, offered, precisions)
        if fitting is None or chosen.needs_gb <= gpu.memory_gb or _wanted_all_the_same(terminal, gpu, chosen):
            return chosen
        offered = fitting


def _chosen(terminal: Terminal, offered: _Models, precisions: Sequence[Precision]) -> _Models:
    sizes = SpeechModels(_size(terminal, "CTC", offered.sizes.ctc), _size(terminal, "LLM", offered.sizes.llm))
    only = {"4-bit": f"{settings.WHERE_4_BIT}, "}
    needs = [f"{each} ({only.get(each, '')}about {_Models(sizes, each).needs_gb} GB of memory)" for each in precisions]
    question = f"Precision, {' or '.join(needs)}"
    return _Models(sizes, _one_of(terminal, question, precisions, before=offered.precision))


def _wanted_all_the_same(terminal: Terminal, gpu: Gpu, chosen: _Models) -> bool:
    terminal.say(
        f"CTC {chosen.sizes.ctc} and LLM {chosen.sizes.llm} need about {chosen.needs_gb} GB of memory, and {gpu.name} "
        f"has {gpu.memory_gb} GB, so they may be slow or not start."
    )
    return terminal.ask("Use them all the same? y or n [n]: ").strip().lower() in _YES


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


def _translator(terminal: Terminal, before: TranslatorChoice) -> TranslatorChoice:
    terminal.say("\nTranslator")
    for name, about in _ABOUT_TRANSLATORS.items():
        terminal.say(f"  {name:<7} {about}")
    while True:
        match _one_of(terminal, "Who translates", [*_ABOUT_TRANSLATORS], before=settings.name_of(before)):
            case "haiku":
                kept = before.anthropic_api_key if isinstance(before, Haiku) else None
                if key := _key(terminal, "Your Anthropic key", before=kept):
                    return Haiku(key)
                terminal.say("Haiku needs a key. You can make one at https://platform.claude.com.")
            case "server":
                return _server(terminal, before if isinstance(before, OpenAiCompatible) else None)
            case "none":
                return NoTranslator()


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
        "If this machine has an HTTPS address of its own, such as Tailscale's, they can use that instead.\n"
        "On Wi-Fi or by Tailscale, nobody on the way can hear or read a session. A service that opens the encryption\n"
        "itself, such as a Cloudflare Tunnel, can hear the sound and read the words."
    )
    enter = before or settings.WIFI
    while True:
        try:
            return own_address(
                terminal.ask(f"{settings.WIFI}, or an address that begins with https:// [{enter}]: ").strip() or enter
            )
        except ValueError:
            terminal.say(f"Answer with {settings.WIFI}, or an address such as {settings.EXAMPLE_ADDRESS}.")
