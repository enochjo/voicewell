import argparse
import sys
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import httpx2

from voicewell.own_machine import settings
from voicewell.own_machine.hardware import Gpu, Hardware, NoGpu
from voicewell.own_machine.hardware.adapter import ThisMachinesHardware
from voicewell.own_machine.host_link import make_a_new_secret
from voicewell.own_machine.key_store.adapter import ThisMachinesKeyStore
from voicewell.own_machine.private_files import private_folder
from voicewell.own_machine.settings import Answers
from voicewell.own_machine.terminal import Terminal, one_of
from voicewell.own_machine.terminal.adapter import ThisTerminal
from voicewell.own_machine.translator import Surroundings, settled
from voicewell.shared.clock.adapter import SystemClock
from voicewell.shared.machines import this_machine
from voicewell.shared.speech_models import CTC, PRECISIONS, ModelSize
from voicewell.shared.translator.adapter import translator_of

__all__ = ["set_up", "withdraw_the_host_link"]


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
        folder, terminal, clock = private_folder(settings.OWN_FOLDER), ThisTerminal(), SystemClock()
        around = Surroundings(
            terminal,
            ThisMachinesKeyStore(),
            reach=lambda choice: translator_of(choice, clock, made=httpx2.AsyncHTTPTransport),
        )
        set_up(folder, ThisMachinesHardware(this_machine()), around)
        if asked.new_host_link:
            withdraw_the_host_link(folder, terminal)
    except KeyboardInterrupt:
        sys.exit("\nThe answers you gave are kept.")
    except EOFError:
        sys.exit("\nThe setup asks questions, so run this in a terminal.")


def set_up(folder: Path, hardware: Hardware, around: Surroundings) -> None:
    terminal, gpu = around.terminal, hardware.gpu()
    if isinstance(gpu, NoGpu):
        sys.exit(gpu.why)
    file = folder / settings.FILE_NAME
    terminal.say(f"Voicewell will run on {gpu.name}. Press Enter to accept the answer in [brackets].")
    last = settings.last_answers(file, gpu.made_by)
    if last.mistakes:
        terminal.say(f"\n{file} had mistakes, so defaults are offered in their place: {'; '.join(last.mistakes)}.")
    for answered in _answers(around, gpu, before=last.answers):
        settings.write(answered, file)
    terminal.say(f"\nYour choices are kept in {file}.")


def withdraw_the_host_link(folder: Path, terminal: Terminal) -> None:
    make_a_new_secret(folder)
    terminal.say("The old Host link no longer works. The new one is shown once Voicewell is on.")


def _answers(around: Surroundings, gpu: Gpu, *, before: Answers) -> Iterator[Answers]:
    terminal = around.terminal
    terminal.say(
        "\nSpeech models\nThe CTC writes the words while someone talks, and the LLM corrects them at each pause."
    )
    now = replace(before, ctc=_size(terminal, "CTC", before.ctc))
    yield now
    now = replace(now, llm=_size(terminal, "LLM", before.llm))
    yield now
    offered = PRECISIONS[gpu.made_by]
    precision = one_of(terminal, f"Precision, {', '.join(offered)}", offered, before=before.precision)
    now = replace(now, precision=precision)
    yield now
    yield from settled(around, before=now)


def _size(terminal: Terminal, of: str, before: ModelSize) -> ModelSize:
    return one_of(terminal, f"{of} size, {', '.join(CTC)}", [*CTC], before=before)
