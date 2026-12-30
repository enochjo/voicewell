from ipaddress import ip_address
from urllib.parse import urlsplit

from voicewell.hosting.where_sound_goes import to_be_captions, where_sound_goes
from voicewell.shared.translator import Haiku, NoTranslator, OpenAiCompatible, TranslatorChoice

__all__ = ["where_sound_goes_at_home"]

_ON_THE_WAY = (
    " If a service such as a Cloudflare Tunnel carries this page, it can hear the sound and read the words too."
)


def where_sound_goes_at_home(translator: TranslatorChoice, *, may_be_overheard: bool) -> str:
    told = where_sound_goes("the Host's own computer", words_go=_words_go(translator))
    return f"{told}{_ON_THE_WAY}" if may_be_overheard else told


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
