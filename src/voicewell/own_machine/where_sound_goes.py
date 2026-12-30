from ipaddress import ip_address
from urllib.parse import urlsplit

from voicewell.shared.translator import Haiku, NoTranslator, OpenAiCompatible, TranslatorChoice

__all__ = ["where_sound_goes"]


def where_sound_goes(translator: TranslatorChoice) -> str:
    return f"What your mic hears goes to the Host's own computer, which writes down who says what. {_then(translator)}"


def _then(translator: TranslatorChoice) -> str:
    match translator:
        case Haiku():
            return "The words go to Anthropic to be written as captions."
        case OpenAiCompatible(address) if _is_on_this_machine(address):
            return "The words go to a program on that computer, which may send them on."
        case OpenAiCompatible(address):
            return f"The words go to {urlsplit(address).hostname} to be written as captions."
        case NoTranslator():
            return "The words go no further than the phones here."


def _is_on_this_machine(address: str) -> bool:
    host = urlsplit(address).hostname or ""
    try:
        return ip_address(host).is_loopback
    except ValueError:
        return host == "localhost"
