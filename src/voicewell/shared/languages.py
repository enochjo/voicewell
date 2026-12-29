import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

__all__ = ["LANGUAGES", "READABLE", "SPEAKABLE", "Language", "may_be_heard"]


@dataclass(frozen=True)
class Language:
    code: str
    device_tag: str
    own_name: str
    english_name: str


LANGUAGES: Mapping[str, Language] = {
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

_LETTERS_WHEN_SPOKEN: Mapping[str, str] = {
    "eng_Latn": "a-z",
    "kor_Hang": r"\uac00-\ud7a3",
    "khm_Khmr": r"\u1780-\u17ff",
}

READABLE = tuple(LANGUAGES)
SPEAKABLE = tuple(_LETTERS_WHEN_SPOKEN)


def _is_in(language: str, *, letter: str) -> bool:
    return re.fullmatch(f"[{_LETTERS_WHEN_SPOKEN[language]}]", letter.lower()) is not None


def may_be_heard(letter: str, *, languages: Sequence[str]) -> bool:
    return (letter.isascii() and not letter.isalpha()) or any(_is_in(language, letter=letter) for language in languages)
