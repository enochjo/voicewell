from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum, auto

__all__ = [
    "BORROWED_SCRIPTS",
    "GLOTLID_LABELS",
    "LANGUAGES",
    "LENGTHS_VS_ENGLISH",
    "PUNCTUATED",
    "READABLE",
    "SCORED_AS_CHIME_8",
    "SPEAKABLE",
    "Language",
    "ScoredIn",
]


class Offered(Enum):
    NOT_YET = auto()
    READABLE = auto()
    SPEAKABLE = auto()


class ScoredIn(Enum):
    WORDS = "word"
    CHARACTERS = "character"


@dataclass(frozen=True)
class Language:
    code: str
    device_tag: str
    own_name: str
    english_name: str
    offered: Offered
    scored_in: ScoredIn
    scripts: tuple[str, ...]


_WORDS, _CHARACTERS = ScoredIn.WORDS, ScoredIn.CHARACTERS
_NOT_YET, _READABLE, _SPEAKABLE = Offered.NOT_YET, Offered.READABLE, Offered.SPEAKABLE

LANGUAGES: Mapping[str, Language] = {
    language.code: language
    for language in (
        Language("eng_Latn", "en", "English", "English", _SPEAKABLE, _WORDS, ("Latn",)),
        Language("spa_Latn", "es", "Español", "Spanish", _READABLE, _WORDS, ("Latn",)),
        Language("por_Latn", "pt", "Português", "Portuguese", _READABLE, _WORDS, ("Latn",)),
        Language("ita_Latn", "it", "Italiano", "Italian", _READABLE, _WORDS, ("Latn",)),
        Language("fra_Latn", "fr", "Français", "French", _READABLE, _WORDS, ("Latn",)),
        Language("ind_Latn", "id", "Bahasa Indonesia", "Indonesian", _READABLE, _WORDS, ("Latn",)),
        Language("deu_Latn", "de", "Deutsch", "German", _READABLE, _WORDS, ("Latn",)),
        Language("arb_Arab", "ar", "العربية", "Arabic", _READABLE, _WORDS, ("Arab",)),
        Language("zho_Hans", "zh", "中文", "Chinese", _READABLE, _CHARACTERS, ("Hani",)),
        Language("kor_Hang", "ko", "한국어", "Korean", _SPEAKABLE, _CHARACTERS, ("Hang",)),
        Language("jpn_Jpan", "ja", "日本語", "Japanese", _READABLE, _CHARACTERS, ("Hira", "Kana", "Hani")),
        Language("hin_Deva", "hi", "हिन्दी", "Hindi", _READABLE, _WORDS, ("Deva",)),
        Language("ben_Beng", "bn", "বাংলা", "Bengali", _READABLE, _WORDS, ("Beng",)),
        Language("swh_Latn", "sw", "Kiswahili", "Swahili", _READABLE, _WORDS, ("Latn",)),
        Language("yor_Latn", "yo", "Yorùbá", "Yoruba", _READABLE, _WORDS, ("Latn",)),
        Language("rus_Cyrl", "ru", "Русский", "Russian", _NOT_YET, _WORDS, ("Cyrl",)),
        Language("khm_Khmr", "km", "ខ្មែរ", "Khmer", _SPEAKABLE, _CHARACTERS, ("Khmr",)),
    )
}

BORROWED_SCRIPTS: Mapping[str, tuple[str, ...]] = {
    "zho_Hans": ("Latn",),
    "kor_Hang": ("Latn",),
    "jpn_Jpan": ("Latn",),
    "rus_Cyrl": ("Latn",),
}
LENGTHS_VS_ENGLISH: Mapping[str, float] = {
    "eng_Latn": 1.0,
    "spa_Latn": 1.15,
    "zho_Hans": 0.40,
    "kor_Hang": 0.49,
    "jpn_Jpan": 0.54,
    "rus_Cyrl": 1.14,
    "khm_Khmr": 0.73,
}
GLOTLID_LABELS: Mapping[str, str] = {"zho_Hans": "cmn_Hani"}
SCORED_AS_CHIME_8 = frozenset({"eng_Latn"})
PUNCTUATED = frozenset({"eng_Latn"})

READABLE = tuple(code for code, language in LANGUAGES.items() if language.offered is not _NOT_YET)
SPEAKABLE = tuple(code for code, language in LANGUAGES.items() if language.offered is _SPEAKABLE)
