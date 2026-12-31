from ipaddress import ip_address
from urllib.parse import urlsplit

from voicewell.hosting.where_sound_goes import to_be_captions, where_sound_goes
from voicewell.shared.translator import Haiku, NoTranslator, OpenAiCompatible, TranslatorChoice

__all__ = ["where_sound_goes_at_home"]


def where_sound_goes_at_home(translator: TranslatorChoice) -> str:
    return where_sound_goes("the Host's own computer", words_go=_words_go(translator))


def _words_go(translator: TranslatorChoice) -> str:
    match translator:
        case Haiku():
            return to_be_captions("Anthropic")
        case OpenAiCompatible(address) if _is_on_this_machine(address):
            return "to a program on that computer, which may send them on"
        case OpenAiCompatible(address):
            return to_be_captions(urlsplit(address).hostname or address)
        case NoTranslator():
            return "no further than the phones here"


def _is_on_this_machine(address: str) -> bool:
    host = urlsplit(address).hostname or ""
    try:
        return ip_address(host).is_loopback
    except ValueError:
        return host == "localhost"
