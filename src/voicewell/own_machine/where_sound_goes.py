from ipaddress import ip_address
from urllib.parse import urlsplit

from voicewell.shared.translator import Haiku, NoTranslator, OpenAiCompatible, TranslatorChoice

__all__ = ["where_sound_goes"]


def where_sound_goes(translator: TranslatorChoice) -> str:
    return (
        "What your mic hears goes to the Host's own computer, which writes down who says what. "
        f"The words go {_words_go(translator)}."
    )


def _words_go(translator: TranslatorChoice) -> str:
    match translator:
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
