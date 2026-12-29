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
    Language("eng_Latn"): NamedLanguage("en", own_name="English", english_name="English"),
    Language("spa_Latn"): NamedLanguage("es", own_name="Español", english_name="Spanish"),
    Language("por_Latn"): NamedLanguage("pt", own_name="Português", english_name="Portuguese"),
    Language("ita_Latn"): NamedLanguage("it", own_name="Italiano", english_name="Italian"),
    Language("fra_Latn"): NamedLanguage("fr", own_name="Français", english_name="French"),
    Language("ind_Latn"): NamedLanguage("id", own_name="Bahasa Indonesia", english_name="Indonesian"),
    Language("deu_Latn"): NamedLanguage("de", own_name="Deutsch", english_name="German"),
    Language("arb_Arab"): NamedLanguage("ar", own_name="العربية", english_name="Arabic"),
    Language("zho_Hans"): NamedLanguage("zh", own_name="中文", english_name="Chinese"),
    Language("kor_Hang"): NamedLanguage("ko", own_name="한국어", english_name="Korean"),
    Language("jpn_Jpan"): NamedLanguage("ja", own_name="日本語", english_name="Japanese"),
    Language("hin_Deva"): NamedLanguage("hi", own_name="हिन्दी", english_name="Hindi"),
    Language("ben_Beng"): NamedLanguage("bn", own_name="বাংলা", english_name="Bengali"),
    Language("swh_Latn"): NamedLanguage("sw", own_name="Kiswahili", english_name="Swahili"),
    Language("yor_Latn"): NamedLanguage("yo", own_name="Yorùbá", english_name="Yoruba"),
    Language("khm_Khmr"): NamedLanguage("km", own_name="ខ្មែរ", english_name="Khmer"),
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
