from collections.abc import Mapping
from dataclasses import KW_ONLY, dataclass
from enum import Enum, auto

__all__ = ["LANGUAGES", "READABLE", "SPEAKABLE", "Language", "ScoredIn"]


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
    _: KW_ONLY
    borrows: tuple[str, ...] = ()
    length_vs_english: float | None = None
    glotlid_label: str | None = None
    scored_as_chime_8: bool = False
    punctuated: bool = False


_WORDS, _CHARACTERS = ScoredIn.WORDS, ScoredIn.CHARACTERS
_NOT_YET, _READABLE, _SPEAKABLE = Offered.NOT_YET, Offered.READABLE, Offered.SPEAKABLE

LANGUAGES: Mapping[str, Language] = {
    language.code: language
    for language in (
        Language(
            "eng_Latn",
            "en",
            "English",
            "English",
            _SPEAKABLE,
            _WORDS,
            ("Latn",),
            length_vs_english=1.0,
            scored_as_chime_8=True,
            punctuated=True,
        ),
        Language("spa_Latn", "es", "Español", "Spanish", _READABLE, _WORDS, ("Latn",), length_vs_english=1.15),
        Language("por_Latn", "pt", "Português", "Portuguese", _READABLE, _WORDS, ("Latn",)),
        Language("ita_Latn", "it", "Italiano", "Italian", _READABLE, _WORDS, ("Latn",)),
        Language("fra_Latn", "fr", "Français", "French", _READABLE, _WORDS, ("Latn",)),
        Language("ind_Latn", "id", "Bahasa Indonesia", "Indonesian", _READABLE, _WORDS, ("Latn",)),
        Language("deu_Latn", "de", "Deutsch", "German", _READABLE, _WORDS, ("Latn",)),
        Language("arb_Arab", "ar", "العربية", "Arabic", _READABLE, _WORDS, ("Arab",)),
        Language(
            "zho_Hans",
            "zh",
            "中文",
            "Chinese",
            _READABLE,
            _CHARACTERS,
            ("Hani",),
            borrows=("Latn",),
            length_vs_english=0.40,
            glotlid_label="cmn_Hani",
        ),
        Language(
            "kor_Hang",
            "ko",
            "한국어",
            "Korean",
            _SPEAKABLE,
            _CHARACTERS,
            ("Hang",),
            borrows=("Latn",),
            length_vs_english=0.49,
        ),
        Language(
            "jpn_Jpan",
            "ja",
            "日本語",
            "Japanese",
            _READABLE,
            _CHARACTERS,
            ("Hira", "Kana", "Hani"),
            borrows=("Latn",),
            length_vs_english=0.54,
        ),
        Language("hin_Deva", "hi", "हिन्दी", "Hindi", _READABLE, _WORDS, ("Deva",)),
        Language("ben_Beng", "bn", "বাংলা", "Bengali", _READABLE, _WORDS, ("Beng",)),
        Language("swh_Latn", "sw", "Kiswahili", "Swahili", _READABLE, _WORDS, ("Latn",)),
        Language("yor_Latn", "yo", "Yorùbá", "Yoruba", _READABLE, _WORDS, ("Latn",)),
        Language(
            "rus_Cyrl",
            "ru",
            "Русский",
            "Russian",
            _NOT_YET,
            _WORDS,
            ("Cyrl",),
            borrows=("Latn",),
            length_vs_english=1.14,
        ),
        Language("khm_Khmr", "km", "ខ្មែរ", "Khmer", _SPEAKABLE, _CHARACTERS, ("Khmr",), length_vs_english=0.73),
    )
}

READABLE = tuple(code for code, language in LANGUAGES.items() if language.offered is not _NOT_YET)
SPEAKABLE = tuple(code for code, language in LANGUAGES.items() if language.offered is _SPEAKABLE)
