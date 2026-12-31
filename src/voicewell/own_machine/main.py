import asyncio
import logging
import signal
import sys
from collections.abc import Coroutine, Iterator
from dataclasses import dataclass
from itertools import batched
from pathlib import Path

import httpx2
import segno
from starlette.types import ASGIApp

from voicewell.hosting.database import Database
from voicewell.hosting.groups import Groups
from voicewell.hosting.page_asks import HOST_LINK_MARK, SignInMark
from voicewell.hosting.phone_page import PHONE_PAGE
from voicewell.own_machine import settings
from voicewell.own_machine.host_link import secret_of_the_host_link
from voicewell.own_machine.key_store.adapter import ThisMachinesKeyStore
from voicewell.own_machine.network.adapter import ThisMachinesNetwork
from voicewell.own_machine.private_files import private_folder
from voicewell.own_machine.reached import OnTheWifi, Reached, listens_for_phones
from voicewell.own_machine.sessions import Hears, OneAtATime
from voicewell.own_machine.terminal.adapter import ThisTerminal
from voicewell.own_machine.translator_key import with_its_key
from voicewell.own_machine.translator_ready import answers_or_stops, keep_ready
from voicewell.own_machine.website import Website
from voicewell.own_machine.where_sound_goes import where_sound_goes_at_home
from voicewell.session.listener import Listener, ModelsDontFit
from voicewell.session.listener.adapter import GpuListener
from voicewell.session.writer import Writer
from voicewell.session.writer.adapter import PromptingWriter
from voicewell.shared.clock import Clock
from voicewell.shared.clock.adapter import SystemClock
from voicewell.shared.serving import port_of, serving
from voicewell.shared.settings import log_to_output
from voicewell.shared.speech_models import Precision, SpeechModels
from voicewell.shared.tasks import started
from voicewell.shared.translator import NoTranslator, Translator, TranslatorChoice
from voicewell.shared.translator.adapter import translator_of

__all__ = ["Outside", "OwnMachine", "assembled"]

_LOOKS_AGAIN_AFTER_SECONDS = 10
_LIGHT, _DARK = 231, 16


@dataclass(frozen=True)
class Outside:
    listener: Listener
    writer: Writer | NoTranslator
    clock: Clock
    reached: Reached
    folder: Path
    phone_page: Path


@dataclass(frozen=True)
class OwnMachine:
    groups: Groups
    sessions: OneAtATime
    web_app: ASGIApp
    reached: Reached
    secret: SignInMark

    @property
    def host_link(self) -> str:
        return self._host_link_at(self.reached.addresses[0])

    @property
    def how_to_reach_it(self) -> str:
        first, *others = self.reached.addresses
        other_links = "".join(f"\n  {self._host_link_at(address)}" for address in others)
        told_of_others = (
            f"If your phone can't open the link below, this machine has others:\n{other_links}\n\n" if others else ""
        )
        return (
            "\nVoicewell is on. Ctrl-C ends it.\n"
            "Phones warn that they don't know this machine. Go on to the page all the same. If a phone then can't join, "
            f"let it trust this machine: {first}/about/ says how.\n"
            f"{told_of_others}"
            "The Host link is yours alone: whoever has it can host, and see your Groups. Guests join by the Invite link.\n"
            "To host, scan this with your phone, or open the Host link on it:\n\n"
            f"{_drawn(self.host_link)}\n\n  {self.host_link}"
        )

    def _host_link_at(self, address: str) -> str:
        return f"{address}/#{HOST_LINK_MARK}={self.secret}"


def assembled(outside: Outside, translator: TranslatorChoice) -> OwnMachine:
    database = Database(outside.folder / "voices.sqlite3")
    database.clear_the_log()
    groups, reached = Groups(database), outside.reached
    secret = secret_of_the_host_link(outside.folder)
    hears = Hears(outside.listener, outside.writer, outside.clock)
    sessions = OneAtATime(groups, hears, sound_goes=where_sound_goes_at_home(translator))
    website = Website(
        groups,
        sessions,
        reached,
        secret=secret,
        phone_page=outside.phone_page,
    )
    return OwnMachine(groups, sessions, website.web_app(), reached, secret)


def main() -> None:
    log_to_output(logging.WARNING)
    folder = private_folder(settings.OWN_FOLDER)
    file = folder / settings.FILE_NAME
    chosen = settings.read(file)
    choice = with_its_key(chosen, ThisTerminal(), ThisMachinesKeyStore())
    clock = SystemClock()
    listening = listens_for_phones()
    reached = OnTheWifi(folder / "certificates", ThisMachinesNetwork(), clock, port=port_of(listening))
    listener = _loaded(chosen.speech_models, chosen.precision)
    translator = _translator(choice, clock, file)
    writer = NoTranslator() if translator is None else PromptingWriter(translator)
    machine = assembled(Outside(listener, writer, clock, reached, folder, PHONE_PAGE), choice)

    async def served() -> None:
        async with serving(machine.web_app, listening, tls=reached.certificates.serves):
            print(machine.how_to_reach_it, flush=True)
            following = [started(each) for each in _following(machine, clock, translator=translator)]
            try:
                await asyncio.Event().wait()
            finally:
                for each in following:
                    each.cancel()
                print("\nEnding, once every remembered voice is saved.", flush=True)
                await machine.sessions.stop()

    _run_until_stopped(served())


def _run_until_stopped(program: Coroutine[object, object, None]) -> None:
    signal.signal(signal.SIGINT, signal.default_int_handler)
    try:
        asyncio.run(program)
    except KeyboardInterrupt:
        print("Voicewell has stopped.")


def _translator(choice: TranslatorChoice, clock: Clock, file: Path) -> Translator | None:
    if isinstance(choice, NoTranslator):
        return None
    translator = translator_of(choice, clock, made=httpx2.AsyncHTTPTransport)
    asyncio.run(answers_or_stops(translator, choice, ThisTerminal(), file=file))
    return translator


def _following(
    machine: OwnMachine, clock: Clock, *, translator: Translator | None
) -> Iterator[Coroutine[object, object, None]]:
    yield _follow_the_network(machine, clock)
    if translator is not None:
        yield keep_ready(translator, machine.sessions, clock)


async def _follow_the_network(machine: OwnMachine, clock: Clock) -> None:
    while True:
        await clock.sleep(_LOOKS_AGAIN_AFTER_SECONDS)
        if machine.reached.has_moved():
            print("\nThis machine's address on the Wi-Fi has changed.")
            print(machine.how_to_reach_it, flush=True)


def _loaded(speech_models: SpeechModels, precision: Precision) -> Listener:
    named = f"CTC {speech_models.ctc} and LLM {speech_models.llm}"
    print(
        f"Loading the speech models, {named}. The first time, they are downloaded: about "
        f"{speech_models.download_gb:.0f} GB, kept for next time.",
        flush=True,
    )
    try:
        return GpuListener(speech_models, precision)
    except ModelsDontFit:
        sys.exit(
            f"{named} don't fit in this machine's free graphics memory. Close other programs that use it, or run "
            "scripts/run-at-home again and choose smaller models or fewer bits."
        )
    except OSError as failed:
        why = str(failed).strip().partition("\n")[0]
        sys.exit(f"The speech models couldn't be downloaded or read. Check the internet connection. {why}")


def _drawn(link: str) -> str:
    rows = [*segno.make(link).matrix_iter()]
    lines = [zip(upper, lower, strict=True) for upper, lower in batched([*rows, bytes(len(rows))], 2)]
    return "\n".join("".join(_cell(upper, below=lower) for upper, lower in line) + "\033[0m" for line in lines)


def _cell(upper: int, *, below: int) -> str:
    return f"\033[48;5;{_colour(upper)};38;5;{_colour(below)}m▄"


def _colour(module: int) -> int:
    return _DARK if module else _LIGHT
