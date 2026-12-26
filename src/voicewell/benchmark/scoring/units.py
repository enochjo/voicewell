import unicodedata
from collections.abc import Callable
from functools import cache

import regex

from voicewell.shared.languages import LANGUAGES, Language, ScoredIn

__all__ = ["scoring_units", "visible_characters"]


_GRAPHEME = regex.compile(r"\X")
_SPACE = regex.compile(r"\s")

_BRACKETED = regex.compile(r"[<\[][^>\]]*[>\]]|\([^)]*\)")
_PUNCTUATION_AND_SYMBOLS = regex.compile(r"[\p{P}\p{S}]")
_INVISIBLE = regex.compile(r"\p{Cf}")


def visible_characters(text: str) -> int:
    return len(_GRAPHEME.findall(_SPACE.sub("", text)))


def scoring_units(text: str, *, code: str) -> list[str]:
    language = LANGUAGES[code]
    cleaned = _chime_8_clean_up()(text) if language.scored_as_chime_8 else _shared_clean_up(text)
    match language.scored_in:
        case ScoredIn.WORDS:
            return cleaned.split()
        case ScoredIn.CHARACTERS:
            return [piece for piece in _visible_characters(cleaned, language) if not piece.isspace()]


def _visible_characters(text: str, language: Language) -> list[str]:
    borrowed = "".join(rf"\p{{sc={script}}}" for script in language.borrows)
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
