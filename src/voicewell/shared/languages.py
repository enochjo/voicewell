import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import NewType

__all__ = ["LANGUAGES", "READABLE", "SPEAKABLE", "Language", "NamedLanguage", "may_be_heard"]

Language = NewType("Language", str)


@dataclass(frozen=True)
class NamedLanguage:
    device_tag: str
    own_name: str
    english_name: str


LANGUAGES: Mapping[Language, NamedLanguage] = {
    Language("eng_Latn"): NamedLanguage("en", "English", "English"),
    Language("spa_Latn"): NamedLanguage("es", "Español", "Spanish"),
    Language("por_Latn"): NamedLanguage("pt", "Português", "Portuguese"),
    Language("ita_Latn"): NamedLanguage("it", "Italiano", "Italian"),
    Language("fra_Latn"): NamedLanguage("fr", "Français", "French"),
    Language("ind_Latn"): NamedLanguage("id", "Bahasa Indonesia", "Indonesian"),
    Language("deu_Latn"): NamedLanguage("de", "Deutsch", "German"),
    Language("arb_Arab"): NamedLanguage("ar", "العربية", "Arabic"),
    Language("zho_Hans"): NamedLanguage("zh", "中文", "Chinese"),
    Language("kor_Hang"): NamedLanguage("ko", "한국어", "Korean"),
    Language("jpn_Jpan"): NamedLanguage("ja", "日本語", "Japanese"),
    Language("hin_Deva"): NamedLanguage("hi", "हिन्दी", "Hindi"),
    Language("ben_Beng"): NamedLanguage("bn", "বাংলা", "Bengali"),
    Language("swh_Latn"): NamedLanguage("sw", "Kiswahili", "Swahili"),
    Language("yor_Latn"): NamedLanguage("yo", "Yorùbá", "Yoruba"),
    Language("khm_Khmr"): NamedLanguage("km", "ខ្មែរ", "Khmer"),
}

_LETTERS_WHEN_SPOKEN: Mapping[Language, str] = {
    Language("eng_Latn"): "a-z",
    Language("kor_Hang"): r"\uac00-\ud7a3",
    Language("khm_Khmr"): r"\u1780-\u17ff",
}

READABLE = tuple(LANGUAGES)
SPEAKABLE = tuple(_LETTERS_WHEN_SPOKEN)


def _is_in(language: Language, *, letter: str) -> bool:
    return re.fullmatch(f"[{_LETTERS_WHEN_SPOKEN[language]}]", letter.lower()) is not None


def may_be_heard(letter: str, *, languages: Sequence[Language]) -> bool:
    return (letter.isascii() and not letter.isalpha()) or any(_is_in(language, letter=letter) for language in languages)
