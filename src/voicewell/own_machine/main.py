import asyncio
import logging
import signal
import sys
from collections.abc import Coroutine, Iterator, Sequence
from dataclasses import dataclass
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
from voicewell.own_machine.network.adapter import ThisMachinesNetwork
from voicewell.own_machine.private_files import private_folder
from voicewell.own_machine.reached import AtOwnAddress, OnTheWifi, Reached
from voicewell.own_machine.sessions import Hears, OneAtATime
from voicewell.own_machine.settings import Settings
from voicewell.own_machine.terminal.adapter import ThisTerminal
from voicewell.own_machine.translator_ready import answers_or_stops, keep_ready
from voicewell.own_machine.website import CERTIFICATE_PATH, Website
from voicewell.own_machine.where_sound_goes import where_sound_goes_at_home
from voicewell.session.listener import Listener, ModelsDontFit
from voicewell.session.listener.adapter import GpuListener
from voicewell.session.writer import Writer
from voicewell.session.writer.adapter import PromptingWriter
from voicewell.shared.clock import Clock
from voicewell.shared.clock.adapter import SystemClock
from voicewell.shared.serving import listens, listens_to_phones, serving
from voicewell.shared.settings import log_to_output
from voicewell.shared.speech_models import Precision, SpeechModels
from voicewell.shared.tasks import started
from voicewell.shared.translator import NoTranslator, Translator, TranslatorChoice
from voicewell.shared.translator.adapter import translator_of

__all__ = ["Outside", "OwnMachine", "assembled"]

_LOOKS_AGAIN_AFTER_SECONDS = 10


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
    def other_host_links(self) -> Sequence[str]:
        return [self._host_link_at(address) for address in self.reached.addresses[1:]]

    def _host_link_at(self, address: str) -> str:
        return f"{address}/#{HOST_LINK_MARK}={self.secret}"


def assembled(outside: Outside, translator: TranslatorChoice) -> OwnMachine:
    database = Database(outside.folder / "voices.sqlite3")
    database.clear_the_log()
    groups, reached = Groups(database), outside.reached
    secret = secret_of_the_host_link(outside.folder)
    hears = Hears(outside.listener, outside.writer, outside.clock)
    sound_goes = where_sound_goes_at_home(translator, may_be_overheard=reached.may_be_overheard)
    sessions = OneAtATime(groups, hears, sound_goes=sound_goes)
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
    clock = SystemClock()
    listening = listens_to_phones(chosen.port) if chosen.own_address is None else listens(chosen.port)
    reached = _reached(chosen, folder, clock)
    listener = _loaded(chosen.speech_models, chosen.precision)
    translator = _translator(chosen.translator, clock, file)
    writer = NoTranslator() if translator is None else PromptingWriter(translator)
    machine = assembled(Outside(listener, writer, clock, reached, folder, PHONE_PAGE), chosen.translator)

    async def served() -> None:
        tls = None if reached.certificates is None else reached.certificates.serves
        async with serving(machine.web_app, listening, tls=tls):
            _tell(machine, chosen)
            following = [started(each) for each in _following(machine, chosen, clock, translator=translator)]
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
    machine: OwnMachine, chosen: Settings, clock: Clock, *, translator: Translator | None
) -> Iterator[Coroutine[object, object, None]]:
    yield _follow_the_network(machine, chosen, clock)
    if translator is not None:
        yield keep_ready(translator, machine.sessions, clock)


async def _follow_the_network(machine: OwnMachine, chosen: Settings, clock: Clock) -> None:
    while True:
        await clock.sleep(_LOOKS_AGAIN_AFTER_SECONDS)
        if machine.reached.has_moved():
            print("\nThis machine's address on the Wi-Fi has changed.")
            _tell(machine, chosen)


def _reached(chosen: Settings, folder: Path, clock: Clock) -> Reached:
    if chosen.own_address is not None:
        return AtOwnAddress(chosen.own_address)
    return OnTheWifi(folder / "certificates", ThisMachinesNetwork(), clock, port=chosen.port)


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
            f"{named} don't fit in this machine's free graphics memory. Close other programs that use it. If the "
            "models aren't yet the smallest, 300M in 8 bits, choose smaller ones with scripts/run-at-home --ask."
        )
    except OSError as failed:
        why = str(failed).strip().partition("\n")[0]
        sys.exit(f"The speech models couldn't be downloaded or read. Check the internet connection. {why}")


def _tell(machine: OwnMachine, chosen: Settings) -> None:
    link, address = machine.host_link, machine.reached.addresses[0]
    print("\nVoicewell is on. Ctrl-C ends it.")
    if chosen.own_address is None:
        print(
            f"If a phone can't reach the page at all, let port {chosen.port} through this machine's firewall. On a Mac, "
            "allow incoming connections when it asks."
        )
        print(
            "Phones warn that they don't know this machine. Go on to the page all the same. If a phone then can't join, "
            f"let it trust this machine: open {address}{CERTIFICATE_PATH} on it. The README says how."
        )
    else:
        print(f"{address} has to lead to http://127.0.0.1:{chosen.port}, on this machine.")
    if others := machine.other_host_links:
        print("If your phone can't open the link below, this machine has others:\n\n  " + "\n  ".join(others) + "\n")
    print("The Host link is yours alone: whoever has it can host, and see your Groups. Guests join by the Invite link.")
    print("To host, scan this with your phone, or open the Host link on it:\n")
    segno.make(link).terminal(compact=True)
    print(f"\n  {link}", flush=True)
