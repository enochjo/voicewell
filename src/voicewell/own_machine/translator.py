import asyncio
import sys
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, replace
from ipaddress import ip_address
from urllib.parse import urlsplit

from voicewell.own_machine.key_store import CantKeepKeys, KeyStore
from voicewell.own_machine.settings import Answers, ServerChosen, TranslatorChosen, TranslatorName, is_web_address
from voicewell.own_machine.terminal import Terminal, one_of
from voicewell.shared.clock import Clock
from voicewell.shared.translator import (
    Haiku,
    NoAnswer,
    NoTranslator,
    OpenAiCompatible,
    Translator,
    TranslatorChoice,
)

__all__ = ["Surroundings", "TranslatorHere", "have_one_ready", "settled", "where_words_go"]

_LOOKS_AGAIN_AFTER_SECONDS = 5
_TRIES_AGAIN_AFTER_SECONDS = 60
_ABOUT: Mapping[TranslatorName, str] = {
    "haiku": "Claude Haiku, with your own Anthropic key.",
    "local": "A model you run yourself, such as with Ollama, at any address that speaks OpenAI's API.",
    "none": "The words stay as the speech models write them.",
}


@dataclass(frozen=True)
class Surroundings:
    terminal: Terminal
    keys: KeyStore
    reach: Callable[[Haiku | OpenAiCompatible], Translator]


@dataclass(frozen=True)
class TranslatorHere[Loaded]:
    beside: Loaded
    choice: TranslatorChoice
    translator: Translator | NoTranslator

    async def keep_ready(self, clock: Clock, *, is_needed_soon: Callable[[], bool]) -> None:
        if isinstance(self.translator, NoTranslator):
            return
        while True:
            no_answer = await self.translator.made_ready() if is_needed_soon() else None
            await clock.sleep(_LOOKS_AGAIN_AFTER_SECONDS if no_answer is None else _TRIES_AGAIN_AFTER_SECONDS)


def settled(around: Surroundings, *, before: Answers) -> Iterator[Answers]:
    terminal, keys, now = around.terminal, _Keys(around), before
    terminal.say("\nTranslator\nIt also adds capitals and punctuation.")
    for name, about in _ABOUT.items():
        terminal.say(f"  {name:<7} {about}")
    while True:
        now = replace(now, translator=one_of(terminal, "Who translates", [*_ABOUT], before=now.translator))
        yield now
        choice: Haiku | OpenAiCompatible
        match now.translator:
            case "haiku":
                if (key := keys.asked(_ANTHROPICS_KEY)) is None:
                    terminal.say("Haiku needs a key. You can make one at https://platform.claude.com.")
                    continue
                choice = Haiku(key)
            case "local":
                now = replace(now, server_address=_address(terminal, now.server_address))
                yield now
                model = _model(terminal, now.server_model)
                now = replace(now, server_model=model)
                yield now
                choice = OpenAiCompatible(now.server_address, model, keys.asked(_key_of_server(now.server_address)))
            case "none":
                return
        if (wrong := asyncio.run(_tried_alone(choice, around))) is None:
            terminal.say("It works.")
            return
        terminal.say(
            f"\n{wrong}\nAnswer again, or press Enter at each question to try the same once more. "
            "You can also choose another translator, or none."
        )


async def have_one_ready[Loaded](
    chosen: TranslatorChosen, around: Surroundings, *, beside: Callable[[], Loaded]
) -> TranslatorHere[Loaded]:
    choice = _with_its_key(chosen, _Keys(around))
    loaded = beside()
    if isinstance(choice, NoTranslator):
        return TranslatorHere(loaded, choice, choice)
    translator = around.reach(choice)
    if (wrong := await _whats_wrong(choice, translator, around.terminal)) is not None:
        sys.exit(
            f"Nothing would be translated. {wrong}\n"
            "Run scripts/run-at-home again to change your answers, or to go on with no translator."
        )
    return TranslatorHere(loaded, choice, translator)


def where_words_go(choice: TranslatorChoice) -> str:
    match choice:
        case Haiku():
            return _to_be_captions("Anthropic")
        case OpenAiCompatible(address) if _is_on_this_machine(address):
            return "to a program on that computer, which may send them on"
        case OpenAiCompatible(address):
            return _to_be_captions(urlsplit(address).hostname or address)
        case NoTranslator():
            return "no further than the phones here"


def _to_be_captions(written_by: str) -> str:
    return f"to {written_by} to be written as captions"


def _is_on_this_machine(address: str) -> bool:
    host = urlsplit(address).hostname or ""
    try:
        return ip_address(host).is_loopback
    except ValueError:
        return host == "localhost"


@dataclass(frozen=True)
class _ApiKey:
    kept_under: str
    question: str


_ANTHROPICS_KEY = _ApiKey("Anthropic", "Your Anthropic API key")


def _key_of_server(address: str) -> _ApiKey:
    return _ApiKey(address, "Its API key")


class _Keys:
    def __init__(self, around: Surroundings) -> None:
        self._terminal = around.terminal
        self._store = around.keys
        self._typed: dict[str, str] = {}

    def asked(self, wanted: _ApiKey) -> str | None:
        kept = self._store.key_for(wanted.kept_under)
        last = self._typed.get(wanted.kept_under) or (None if isinstance(kept, CantKeepKeys) else kept)
        typed = self._ask(f"{wanted.question} [the last one]" if last else wanted.question)
        if typed is None:
            return last
        self._typed[wanted.kept_under] = typed
        if (trouble := self._store.keep(typed, whom=wanted.kept_under)) is None:
            self._terminal.say(f"The key is kept in {self._store.called}.")
        else:
            self._terminal.say(f"{trouble.why} Voicewell will ask for the API key again as it starts.")
        return typed

    def kept_or_asked(self, wanted: _ApiKey) -> str | None:
        kept = self._store.key_for(wanted.kept_under)
        return self._ask(wanted.question) if isinstance(kept, CantKeepKeys) else kept

    def _ask(self, question: str) -> str | None:
        return self._terminal.ask_unseen(f"{question}: ").strip() or None


def _with_its_key(chosen: TranslatorChosen, keys: _Keys) -> TranslatorChoice:
    match chosen:
        case "haiku":
            key = keys.kept_or_asked(_ANTHROPICS_KEY)
            while key is None:
                key = keys.asked(_ANTHROPICS_KEY)
            return Haiku(key)
        case ServerChosen(address, model):
            return OpenAiCompatible(address, model, keys.kept_or_asked(_key_of_server(address)))
        case "none":
            return NoTranslator()


def _address(terminal: Terminal, before: str) -> str:
    while not is_web_address(said := terminal.ask(f"Its address [{before}]: ").strip() or before):
        terminal.say("Enter a full web address, starting with http:// or https://.")
    return said


def _model(terminal: Terminal, before: str | None) -> str:
    offered = f" [{before}]" if before else ""
    while not (said := terminal.ask(f"The model's name there{offered}: ").strip() or before):
        terminal.say("Enter the model's name.")
    return said


@dataclass(frozen=True)
class _Trial:
    begins: str
    who: str
    key: str
    model: str
    within_reach_if: str


async def _tried_alone(choice: Haiku | OpenAiCompatible, around: Surroundings) -> str | None:
    translator = around.reach(choice)
    wrong = await _whats_wrong(choice, translator, around.terminal)
    await translator.let_go()
    return wrong


async def _whats_wrong(choice: Haiku | OpenAiCompatible, translator: Translator, terminal: Terminal) -> str | None:
    trial = _trial_of(choice)
    terminal.say(trial.begins)
    no_answer = await translator.made_ready()
    return None if no_answer is None else _why(no_answer, trial)


def _trial_of(choice: Haiku | OpenAiCompatible) -> _Trial:
    match choice:
        case Haiku():
            return _Trial(
                begins="Checking your Anthropic key with one short translation.",
                who="Anthropic",
                key="your Anthropic API key",
                model="for a newer Voicewell",
                within_reach_if="the internet connection",
            )
        case OpenAiCompatible(address, model):
            return _Trial(
                begins=f"Waiting for {model} at {address} to translate something short. If it has to be loaded first, "
                "that can take a few minutes.",
                who=f"The server at {address}",
                key="its API key",
                model="the model's name and the server's address",
                within_reach_if="that it is running, and its address",
            )


def _why(no_answer: NoAnswer, trial: _Trial) -> str:
    why = {
        "out_of_reach": f"can't be reached. Check {trial.within_reach_if}",
        "too_slow": "took too long to answer. Check that the model fits in its memory",
        "key_refused": f"refused the key ({no_answer.said}). Check {trial.key}",
        "not_found": f"doesn't know the model ({no_answer.said}). Check {trial.model}",
        "refused": f"refused to translate ({no_answer.said})",
        "not_understood": f"answered with something else than a translation. Check {trial.within_reach_if}",
        "not_filled_in": f"answered, but without the translation it was asked for. Check {trial.model}",
    }
    return f"{trial.who} {why[no_answer.why]}."
