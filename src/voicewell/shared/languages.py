import re
import typing
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

__all__ = ["LANGUAGES", "READABLE", "SPEAKABLE", "Language", "LanguageCode", "may_be_heard"]


type LanguageCode = Literal[
    "eng_Latn",
    "spa_Latn",
    "por_Latn",
    "ita_Latn",
    "fra_Latn",
    "ind_Latn",
    "deu_Latn",
    "arb_Arab",
    "zho_Hans",
    "kor_Hang",
    "jpn_Jpan",
    "hin_Deva",
    "ben_Beng",
    "swh_Latn",
    "yor_Latn",
    "khm_Khmr",
]


@dataclass(frozen=True)
class Language:
    code: LanguageCode
    device_tag: str
    own_name: str
    english_name: str


LANGUAGES: Mapping[LanguageCode, Language] = {
    language.code: language
    for language in (
        Language("eng_Latn", "en", "English", "English"),
        Language("spa_Latn", "es", "Español", "Spanish"),
        Language("por_Latn", "pt", "Português", "Portuguese"),
        Language("ita_Latn", "it", "Italiano", "Italian"),
        Language("fra_Latn", "fr", "Français", "French"),
        Language("ind_Latn", "id", "Bahasa Indonesia", "Indonesian"),
        Language("deu_Latn", "de", "Deutsch", "German"),
        Language("arb_Arab", "ar", "العربية", "Arabic"),
        Language("zho_Hans", "zh", "中文", "Chinese"),
        Language("kor_Hang", "ko", "한국어", "Korean"),
        Language("jpn_Jpan", "ja", "日本語", "Japanese"),
        Language("hin_Deva", "hi", "हिन्दी", "Hindi"),
        Language("ben_Beng", "bn", "বাংলা", "Bengali"),
        Language("swh_Latn", "sw", "Kiswahili", "Swahili"),
        Language("yor_Latn", "yo", "Yorùbá", "Yoruba"),
        Language("khm_Khmr", "km", "ខ្មែរ", "Khmer"),
    )
}

assert set(LANGUAGES) == set(typing.get_args(LanguageCode.__value__)), "each code has its Language, and only those"

_LETTERS_WHEN_SPOKEN: Mapping[LanguageCode, str] = {
    "eng_Latn": "a-z",
    "kor_Hang": r"\uac00-\ud7a3",
    "khm_Khmr": r"\u1780-\u17ff",
}

READABLE = tuple(LANGUAGES)
SPEAKABLE = tuple(_LETTERS_WHEN_SPOKEN)


def _is_in(language: LanguageCode, *, letter: str) -> bool:
    return re.fullmatch(f"[{_LETTERS_WHEN_SPOKEN[language]}]", letter.lower()) is not None


def may_be_heard(letter: str, *, languages: Sequence[LanguageCode]) -> bool:
    return (letter.isascii() and not letter.isalpha()) or any(_is_in(language, letter=letter) for language in languages)
