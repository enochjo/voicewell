"""Each language's facts, one entry each, by its code, such as "kor_Hang": only codes travel or are kept, and nothing else
in Voicewell names a language. What is worked out from these facts is worked out by whoever needs it."""

from collections.abc import Mapping
from dataclasses import KW_ONLY, dataclass
from enum import Enum, auto

__all__ = ["LANGUAGES", "READABLE", "SPEAKABLE", "Language", "ScoredIn"]


class Offered(Enum):
    """How far a language is offered: known only here, read on Phones, or spoken in sessions and read too."""

    NOT_YET = auto()
    READABLE = auto()
    SPEAKABLE = auto()


class ScoredIn(Enum):
    """The unit Hearing is scored in: words, as tcpWER counts, or visible characters, as tcpCER does; each by what one
    of its units is, as the owner reads it."""

    WORDS = "word"
    CHARACTERS = "character"


@dataclass(frozen=True)
class Language:
    """What Voicewell knows of one language."""

    code: str
    # Its BCP 47 language subtag, as a browser names the language a device is set to.
    device_tag: str
    # Its name in its own script, as a reader sees it, and in English, as the owner does.
    own_name: str
    english_name: str
    offered: Offered
    scored_in: ScoredIn
    # Unicode's scripts, by their ISO 15924 codes, its own words are written in.
    scripts: tuple[str, ...]
    _: KW_ONLY
    # The scripts it keeps other languages' words in ("AI" in Korean) without them saying anything of the language.
    borrows: tuple[str, ...] = ()
    # Visible characters it takes to say what English says in one, the median over NTREX-128's news sentences, which
    # are translated from English; None until measured.
    length_vs_english: float | None = None
    # GlotLID's label for it, where that isn't its code.
    glotlid_label: str | None = None
    # Whether it is cleaned up before scoring as CHiME-8 does, so its scores compare with CHiME-8's, not as every other.
    scored_as_chime_8: bool = False


_WORDS, _CHARACTERS = ScoredIn.WORDS, ScoredIn.CHARACTERS
_NOT_YET, _READABLE, _SPEAKABLE = Offered.NOT_YET, Offered.READABLE, Offered.SPEAKABLE

# In the order a Phone offers them: English, then those Haiku is published as translating well. A language not yet on
# the Phone joins it when it becomes speakable.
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

# The code of each language a Phone may read in, in the order a Phone offers them; and of each a session may hear spoken.
READABLE = tuple(code for code, language in LANGUAGES.items() if language.offered is not _NOT_YET)
SPEAKABLE = tuple(code for code, language in LANGUAGES.items() if language.offered is _SPEAKABLE)
