from dataclasses import dataclass

from voicewell.own_machine.key_store import CantKeepKeys, KeyStore
from voicewell.own_machine.settings import Settings
from voicewell.own_machine.terminal import Terminal
from voicewell.shared.translator import Haiku, NoTranslator, OpenAiCompatible, TranslatorChoice

__all__ = ["ANTHROPICS_KEY", "ApiKey", "ask_and_keep", "key_of_server", "with_its_key"]


@dataclass(frozen=True)
class ApiKey:
    kept_under: str
    question: str


ANTHROPICS_KEY = ApiKey("Anthropic", "Your Anthropic API key: ")


def key_of_server(address: str) -> ApiKey:
    return ApiKey(address, "Its API key: ")


def ask_and_keep(terminal: Terminal, keys: KeyStore, wanted: ApiKey) -> bool:
    kept = keys.key_for(wanted.kept_under)
    if not isinstance(kept, CantKeepKeys):
        if not (typed := _typed(terminal, wanted)):
            return kept is not None
        kept = keys.keep(typed, whom=wanted.kept_under)
    if isinstance(kept, CantKeepKeys):
        terminal.say(f"{kept.why} Voicewell will ask for the API key as it starts.")
    else:
        terminal.say(f"The key is kept in {keys.called}.")
    return True


def with_its_key(chosen: Settings, terminal: Terminal, keys: KeyStore) -> TranslatorChoice:
    match chosen.translator:
        case "haiku":
            key = _key(terminal, keys, ANTHROPICS_KEY)
            while not key:
                key = _typed(terminal, ANTHROPICS_KEY)
            return Haiku(key)
        case "local":
            address, model = chosen.server_address, chosen.server_model
            assert model is not None, "the setup asks until the model is named"
            return OpenAiCompatible(address, model, _key(terminal, keys, key_of_server(address)) or None)
        case "none":
            return NoTranslator()


def _key(terminal: Terminal, keys: KeyStore, wanted: ApiKey) -> str | None:
    kept = keys.key_for(wanted.kept_under)
    return _typed(terminal, wanted) if isinstance(kept, CantKeepKeys) else kept


def _typed(terminal: Terminal, wanted: ApiKey) -> str:
    return terminal.ask_unseen(wanted.question).strip()
