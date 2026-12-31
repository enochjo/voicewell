from voicewell.own_machine.key_store import CantKeepKeys, KeyStore
from voicewell.own_machine.settings import Settings
from voicewell.own_machine.terminal import Terminal
from voicewell.shared.translator import Haiku, NoTranslator, OpenAiCompatible, TranslatorChoice

__all__ = ["ANTHROPIC", "ask_and_keep", "with_its_key"]

ANTHROPIC = "Anthropic"


def ask_and_keep(terminal: Terminal, keys: KeyStore, whom: str) -> bool:
    kept = keys.key_for(whom)
    if not isinstance(kept, CantKeepKeys):
        if not (typed := _typed(terminal, whom)):
            return kept is not None
        kept = keys.keep(typed, whom=whom)
    if isinstance(kept, CantKeepKeys):
        terminal.say(f"{kept.why} Voicewell will ask for the API key as it starts.")
    else:
        terminal.say(f"The key is kept in {keys.called}, not in a file.")
    return True


def with_its_key(chosen: Settings, terminal: Terminal, keys: KeyStore) -> TranslatorChoice:
    match chosen.translator:
        case "haiku":
            key = _key(terminal, keys, ANTHROPIC)
            while not key:
                key = _typed(terminal, ANTHROPIC)
            return Haiku(key)
        case "local":
            address, model = chosen.server_address, chosen.server_model
            assert model is not None, "settings.read takes no local LLM without its name"
            return OpenAiCompatible(address, model, _key(terminal, keys, address) or None)
        case "none":
            return NoTranslator()


def _key(terminal: Terminal, keys: KeyStore, whom: str) -> str | None:
    kept = keys.key_for(whom)
    return _typed(terminal, whom) if isinstance(kept, CantKeepKeys) else kept


def _typed(terminal: Terminal, whom: str) -> str:
    named = "Your Anthropic API key" if whom == ANTHROPIC else "Its API key"
    return terminal.ask_unseen(f"{named}: ").strip()
