"""The units the Benchmark counts text in: words or the characters a reader sees, of what was said and nothing else."""

import unicodedata
from collections.abc import Callable
from functools import cache

import regex

from voicewell.shared.languages import LANGUAGES, Language, ScoredIn

__all__ = ["scoring_units", "visible_characters"]


# One character as a reader sees it, a grapheme cluster; and any space.
_GRAPHEME = regex.compile(r"\X")
_SPACE = regex.compile(r"\s")

# Words in brackets or parentheses, which say how something was said rather than what.
_BRACKETED = regex.compile(r"[<\[][^>\]]*[>\]]|\([^)]*\)")
# Punctuation and symbols, which aren't said; marks stay, as they are part of a letter.
_PUNCTUATION_AND_SYMBOLS = regex.compile(r"[\p{P}\p{S}]")
# Invisible format characters, such as the zero-width space Khmer writers type between words.
_INVISIBLE = regex.compile(r"\p{Cf}")


def visible_characters(text: str) -> int:
    """How many characters a reader sees in `text`, in any language: a letter with signs stacked on it counts once, and
    no space counts."""
    return len(_GRAPHEME.findall(_SPACE.sub("", text)))


def scoring_units(text: str, code: str) -> list[str]:
    """`text`, written in the language of `code`, cleaned up, so only what was said is left, and cut into the units
    Hearing is scored in."""
    language = LANGUAGES[code]
    cleaned = _chime_8_clean_up()(text) if language.scored_as_chime_8 else _shared_clean_up(text)
    match language.scored_in:
        case ScoredIn.WORDS:
            return cleaned.split()
        case ScoredIn.CHARACTERS:
            return [piece for piece in _visible_characters(cleaned, language) if not piece.isspace()]


def _visible_characters(text: str, language: Language) -> list[str]:
    """`text` cut into the characters a reader sees, but for a run of letters in a script `language` borrows, such as
    "Zoom" in Japanese, kept whole as the language it comes from writes it."""
    borrowed = "".join(rf"\p{{sc={script}}}" for script in language.borrows)
    return regex.findall(rf"[{borrowed}]+|\X" if borrowed else r"\X", text)


@cache
def _chime_8_clean_up() -> Callable[[str], str]:
    # Only the Benchmark scores, and only the Benchmark installs CHiME-8's clean-up.
    from chime_utils.text_norm.whisper_like import EnglishTextNormalizer

    clean_up: Callable[[str], str] = EnglishTextNormalizer()
    return clean_up


def _shared_clean_up(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).lower()
    text = _PUNCTUATION_AND_SYMBOLS.sub(" ", _BRACKETED.sub(" ", text))
    return " ".join(_INVISIBLE.sub("", text).split())
