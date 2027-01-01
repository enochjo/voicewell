import re
import typing
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

__all__ = ["LANGUAGES", "READABLE", "SPEAKABLE", "Language", "LanguageCode", "SpokenLanguage", "may_be_heard"]


type LanguageCode = Literal[
    "eng_Latn",
    "spa_Latn",
    "zho_Hans",
    "jpn_Jpan",
    "kor_Hang",
    "khm_Khmr",
    "arb_Arab",
    "rus_Cyrl",
    "fra_Latn",
    "ukr_Cyrl",
    "por_Latn",
    "ita_Latn",
    "ind_Latn",
    "deu_Latn",
    "hin_Deva",
    "ben_Beng",
    "swh_Latn",
    "yor_Latn",
]
type SpokenLanguage = Literal["eng_Latn", "kor_Hang", "khm_Khmr"]


@dataclass(frozen=True)
class Language:
    code: LanguageCode
    device_tag: str
    own_name: str
    english_name: str


_OFFERED = (
    Language("eng_Latn", "en", "English", "English"),
    Language("spa_Latn", "es", "Español", "Spanish"),
    Language("zho_Hans", "zh", "中文", "Chinese"),
    Language("jpn_Jpan", "ja", "日本語", "Japanese"),
    Language("kor_Hang", "ko", "한국어", "Korean"),
    Language("khm_Khmr", "km", "ខ្មែរ", "Khmer"),
    Language("arb_Arab", "ar", "العربية", "Arabic"),
    Language("rus_Cyrl", "ru", "Русский", "Russian"),
    Language("fra_Latn", "fr", "Français", "French"),
    Language("ukr_Cyrl", "uk", "Українська", "Ukrainian"),
)
_NO_LONGER_OFFERED = (
    Language("por_Latn", "pt", "Português", "Portuguese"),
    Language("ita_Latn", "it", "Italiano", "Italian"),
    Language("ind_Latn", "id", "Bahasa Indonesia", "Indonesian"),
    Language("deu_Latn", "de", "Deutsch", "German"),
    Language("hin_Deva", "hi", "हिन्दी", "Hindi"),
    Language("ben_Beng", "bn", "বাংলা", "Bengali"),
    Language("swh_Latn", "sw", "Kiswahili", "Swahili"),
    Language("yor_Latn", "yo", "Yorùbá", "Yoruba"),
)

LANGUAGES: Mapping[LanguageCode, Language] = {language.code: language for language in (*_OFFERED, *_NO_LONGER_OFFERED)}

assert set(LANGUAGES) == set(typing.get_args(LanguageCode.__value__)), "each code has its Language, and only those"

_LETTERS: Mapping[SpokenLanguage, str] = {
    "eng_Latn": "a-z",
    "kor_Hang": r"\uac00-\ud7a3",
    "khm_Khmr": r"\u1780-\u17ff",
}

READABLE = tuple(language.code for language in _OFFERED)
SPEAKABLE = tuple(_LETTERS)


def _is_in(language: SpokenLanguage, *, letter: str) -> bool:
    return re.fullmatch(f"[{_LETTERS[language]}]", letter.lower()) is not None


def may_be_heard(letter: str, *, languages: Sequence[SpokenLanguage]) -> bool:
    return (letter.isascii() and not letter.isalpha()) or any(_is_in(language, letter=letter) for language in languages)
