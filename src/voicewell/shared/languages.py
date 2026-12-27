import re
from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum, auto

__all__ = ["LANGUAGES", "READABLE", "SPEAKABLE", "Language", "may_be_heard"]


class Offered(Enum):
    NOT_YET = auto()
    READABLE = auto()
    SPEAKABLE = auto()


@dataclass(frozen=True)
class Language:
    code: str
    device_tag: str
    own_name: str
    english_name: str
    offered: Offered
    letters: str

    def writes(self, letter: str) -> bool:
        return re.fullmatch(f"[{self.letters}]", letter.lower()) is not None


_NOT_YET, _READABLE, _SPEAKABLE = Offered.NOT_YET, Offered.READABLE, Offered.SPEAKABLE

LANGUAGES: Mapping[str, Language] = {
    language.code: language
    for language in (
        Language("eng_Latn", "en", "English", "English", _SPEAKABLE, "a-z"),
        Language("spa_Latn", "es", "Español", "Spanish", _READABLE, "a-záéíñóúü"),
        Language("por_Latn", "pt", "Português", "Portuguese", _READABLE, "a-zàáâãçéêíóôõú"),
        Language("ita_Latn", "it", "Italiano", "Italian", _READABLE, "a-zàèéìíîòóùú"),
        Language("fra_Latn", "fr", "Français", "French", _READABLE, "a-zàâæçèéêëîïôœùûüÿ"),
        Language("ind_Latn", "id", "Bahasa Indonesia", "Indonesian", _READABLE, "a-z"),
        Language("deu_Latn", "de", "Deutsch", "German", _READABLE, "a-zäöüß"),
        Language("arb_Arab", "ar", "العربية", "Arabic", _READABLE, r"\u0621-\u0652"),
        Language("zho_Hans", "zh", "中文", "Chinese", _READABLE, r"\u4e00-\u9fff"),
        Language("kor_Hang", "ko", "한국어", "Korean", _SPEAKABLE, r"\uac00-\ud7a3"),
        Language("jpn_Jpan", "ja", "日本語", "Japanese", _READABLE, r"\u3005\u3041-\u30ff\u4e00-\u9fff"),
        Language("hin_Deva", "hi", "हिन्दी", "Hindi", _READABLE, r"\u0900-\u097f"),
        Language("ben_Beng", "bn", "বাংলা", "Bengali", _READABLE, r"\u0980-\u09ff"),
        Language("swh_Latn", "sw", "Kiswahili", "Swahili", _READABLE, "a-z"),
        Language("yor_Latn", "yo", "Yorùbá", "Yoruba", _READABLE, r"a-zàáèéẹìíòóọṣùú\u0300\u0301\u0323"),
        Language("rus_Cyrl", "ru", "Русский", "Russian", _NOT_YET, "а-яё"),
        Language("khm_Khmr", "km", "ខ្មែរ", "Khmer", _SPEAKABLE, r"\u1780-\u17ff"),
    )
}

READABLE = tuple(code for code, language in LANGUAGES.items() if language.offered is not _NOT_YET)
SPEAKABLE = tuple(code for code, language in LANGUAGES.items() if language.offered is _SPEAKABLE)


def may_be_heard(letter: str) -> bool:
    return (letter.isascii() and not letter.isalpha()) or any(LANGUAGES[code].writes(letter) for code in SPEAKABLE)
