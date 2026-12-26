import unicodedata
from collections.abc import Callable
from functools import cache

import regex

from voicewell.shared.languages import BORROWED_SCRIPTS, LANGUAGES, SCORED_AS_CHIME_8, ScoredIn

__all__ = ["scoring_units", "visible_characters"]


_GRAPHEME = regex.compile(r"\X")
_SPACE = regex.compile(r"\s")

_BRACKETED = regex.compile(r"[<\[][^>\]]*[>\]]|\([^)]*\)")
_PUNCTUATION_AND_SYMBOLS = regex.compile(r"[\p{P}\p{S}]")
_INVISIBLE = regex.compile(r"\p{Cf}")


def visible_characters(text: str) -> int:
    return len(_GRAPHEME.findall(_SPACE.sub("", text)))


def scoring_units(text: str, *, code: str) -> list[str]:
    cleaned = _chime_8_clean_up()(text) if code in SCORED_AS_CHIME_8 else _shared_clean_up(text)
    match LANGUAGES[code].scored_in:
        case ScoredIn.WORDS:
            return cleaned.split()
        case ScoredIn.CHARACTERS:
            return [piece for piece in _visible_characters(cleaned, code=code) if not piece.isspace()]


def _visible_characters(text: str, *, code: str) -> list[str]:
    borrowed = "".join(rf"\p{{sc={script}}}" for script in BORROWED_SCRIPTS.get(code, ()))
    return regex.findall(rf"[{borrowed}]+|\X" if borrowed else r"\X", text)


@cache
def _chime_8_clean_up() -> Callable[[str], str]:
    from chime_utils.text_norm.whisper_like import EnglishTextNormalizer

    clean_up: Callable[[str], str] = EnglishTextNormalizer()
    return clean_up


def _shared_clean_up(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).lower()
    text = _PUNCTUATION_AND_SYMBOLS.sub(" ", _BRACKETED.sub(" ", text))
    return " ".join(_INVISIBLE.sub("", text).split())
