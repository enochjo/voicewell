"""Every language Voicewell knows, each asked about by its code, such as "kor_Hang": its names, whether a Phone may read
or speak it, how its text is scored, and how long it runs against another. Only codes travel; nothing else in Voicewell
names a language. An unknown code is a mistake in the caller and stops the program."""

import unicodedata
from collections.abc import Callable
from dataclasses import KW_ONLY, dataclass
from enum import Enum, auto
from functools import cache
from typing import Any

import regex

__all__ = [
    "ScoredIn",
    "device_tag",
    "english_name",
    "in_their_scripts",
    "known",
    "language_of",
    "normal_length_ratio",
    "own_name",
    "readable",
    "scoring_unit",
    "scoring_units",
    "speakable",
    "visible_characters",
    "word_list",
    "written_scripts",
]


class _Offered(Enum):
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
class _Language:
    code: str
    # Its BCP 47 language subtag, as a browser names the language a device is set to.
    device_tag: str
    own_name: str
    english_name: str
    offered: _Offered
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
    # Its own word list's name, never a yes or no, so none borrows another's: none until its Benchmark shows one helps,
    # as no list is the one way of decoding that is the same in every language (research #870).
    word_list: str | None = None
    # Whether it is cleaned up before scoring as CHiME-8 does, so its scores compare with CHiME-8's, not as every other.
    scored_as_chime_8: bool = False


_WORDS, _CHARACTERS = ScoredIn.WORDS, ScoredIn.CHARACTERS
_NOT_YET, _READABLE, _SPEAKABLE = _Offered.NOT_YET, _Offered.READABLE, _Offered.SPEAKABLE

# In the order a Phone offers them: English, then those Haiku is published as translating well. A language not yet on
# the Phone joins it when it becomes speakable.
_LANGUAGES = {
    language.code: language
    for language in (
        _Language(
            "eng_Latn",
            "en",
            "English",
            "English",
            _SPEAKABLE,
            _WORDS,
            ("Latn",),
            length_vs_english=1.0,
            word_list="librispeech-3-gram",
            scored_as_chime_8=True,
        ),
        _Language("spa_Latn", "es", "Español", "Spanish", _READABLE, _WORDS, ("Latn",), length_vs_english=1.15),
        _Language("por_Latn", "pt", "Português", "Portuguese", _READABLE, _WORDS, ("Latn",)),
        _Language("ita_Latn", "it", "Italiano", "Italian", _READABLE, _WORDS, ("Latn",)),
        _Language("fra_Latn", "fr", "Français", "French", _READABLE, _WORDS, ("Latn",)),
        _Language("ind_Latn", "id", "Bahasa Indonesia", "Indonesian", _READABLE, _WORDS, ("Latn",)),
        _Language("deu_Latn", "de", "Deutsch", "German", _READABLE, _WORDS, ("Latn",)),
        _Language("arb_Arab", "ar", "العربية", "Arabic", _READABLE, _WORDS, ("Arab",)),
        _Language(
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
        _Language(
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
        _Language(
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
        _Language("hin_Deva", "hi", "हिन्दी", "Hindi", _READABLE, _WORDS, ("Deva",)),
        _Language("ben_Beng", "bn", "বাংলা", "Bengali", _READABLE, _WORDS, ("Beng",)),
        _Language("swh_Latn", "sw", "Kiswahili", "Swahili", _READABLE, _WORDS, ("Latn",)),
        _Language("yor_Latn", "yo", "Yorùbá", "Yoruba", _READABLE, _WORDS, ("Latn",)),
        _Language(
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
        _Language("khm_Khmr", "km", "ខ្មែរ", "Khmer", _SPEAKABLE, _CHARACTERS, ("Khmr",), length_vs_english=0.73),
    )
}


def known(code: str) -> bool:
    """Whether `code` is a language Voicewell knows, the one question asked of a code before it is trusted."""
    return code in _LANGUAGES


def readable() -> tuple[str, ...]:
    """The code of each language a Phone may read in, in the order a Phone offers them."""
    return tuple(code for code, language in _LANGUAGES.items() if language.offered is not _NOT_YET)


def speakable() -> tuple[str, ...]:
    """The code of each language a session may hear spoken, every one of them readable too."""
    return tuple(code for code, language in _LANGUAGES.items() if language.offered is _SPEAKABLE)


def device_tag(code: str) -> str:
    """The BCP 47 language subtag a browser gives a device set to the language, such as "ko"."""
    return _LANGUAGES[code].device_tag


def english_name(code: str) -> str:
    """The language's name in English, as the owner reads it, such as "Korean"."""
    return _LANGUAGES[code].english_name


def own_name(code: str) -> str:
    """The language's name in its own script, as a reader sees it."""
    return _LANGUAGES[code].own_name


def word_list(code: str) -> str | None:
    """The name of the word list of the language's words the decoder leans on when it is spoken, or None for none."""
    return _LANGUAGES[code].word_list


def written_scripts() -> tuple[str, ...]:
    """Every Unicode script, by its ISO 15924 code, some language Voicewell knows writes in, its own or borrowed, each
    once, in the table's order."""
    return tuple(
        dict.fromkeys(script for language in _LANGUAGES.values() for script in (*language.scripts, *language.borrows))
    )


def language_of(text: str, source_languages: frozenset[str], last: str | None, sure: float) -> str | None:
    """Which of `source_languages` the heard words `text` are in, or None for another; of those tied on a script, the
    one read as holding `sure` of the tied likelihood, else `last`, their voice's last language, if tied, else first."""
    # Runs, not letters, are counted, so two borrowed words don't outvote the language around them.
    runs = {code: len(_own_script_runs(code).findall(text)) for code in source_languages}
    if any(runs.values()):
        most = max(runs.values())
        tied = [code for code in _LANGUAGES if runs.get(code) == most]
        if len(tied) > 1 and (told := _told_apart(text, tied, sure)) is not None:
            return told
    elif regex.search(r"\p{L}", text) or not source_languages:
        return None
    else:
        tied = [code for code in _LANGUAGES if code in source_languages]
    return last if last in tied else tied[0]


# GlotLID v4's pinned build, Apache 2.0 plus notices, run on the processor; the full model, not the small one, far less
# accurate on short text (docs/research/telling-apart-shared-scripts.md, on branch research/telling-apart-shared-scripts).
_GLOTLID = "cis-lmu/glotlid"
_GLOTLID_REVISION = "3895306d5b941d8847d61ab162f68be3aac1964e"
_GLOTLID_FILE = "model_v4.bin"


def _told_apart(text: str, tied: list[str], sure: float) -> str | None:
    """Which of `tied` GlotLID reads `text` as, measured among them alone, or None when its choice holds less than
    `sure` of their likelihood."""
    labels, likelihoods = _glotlid().predict(" ".join(text.split()), k=-1)
    read = dict(zip(labels, likelihoods, strict=True))
    among = {code: float(read.get(f"__label__{_LANGUAGES[code].glotlid_label or code}", 0.0)) for code in tied}
    best = max(among, key=among.__getitem__)
    total = sum(among.values())
    return best if total > 0 and among[best] / total >= sure else None


@cache
def _glotlid() -> Any:
    """The language-telling model, loaded once, the first time a tie needs it. Only the programs that hear speech
    install it, so the Front desk, which names languages too, never loads it."""
    import fasttext
    from huggingface_hub import hf_hub_download

    return fasttext.load_model(hf_hub_download(_GLOTLID, _GLOTLID_FILE, revision=_GLOTLID_REVISION))


def in_their_scripts(word: str, source_languages: frozenset[str]) -> bool:
    """Whether `word` is written only in scripts `source_languages` write in, their own or borrowed, and in what every
    script shares: digits, punctuation, marks."""
    return _written_in(source_languages).fullmatch(word) is not None


@cache
def _written_in(source_languages: frozenset[str]) -> regex.Pattern[str]:
    # Unicode's Common and Inherited scripts hold what every script shares.
    scripts = {"Zyyy", "Zinh"}
    for code in source_languages:
        scripts.update(_LANGUAGES[code].scripts, _LANGUAGES[code].borrows)
    return regex.compile("[" + "".join(rf"\p{{sc={script}}}" for script in sorted(scripts)) + "]*")


@cache
def _own_script_runs(code: str) -> regex.Pattern[str]:
    """Finds each run of letters in the scripts the language of `code` writes its own words in, marks on them included."""
    own = "".join(rf"\p{{sc={script}}}" for script in _LANGUAGES[code].scripts)
    return regex.compile(rf"[{own}][{own}\p{{M}}]*")


def normal_length_ratio(source: str, target: str) -> float | None:
    """How many visible characters a translation from `source` into `target` usually takes for each one heard; None
    until both languages' lengths are measured."""
    source_length, target_length = _LANGUAGES[source].length_vs_english, _LANGUAGES[target].length_vs_english
    return None if source_length is None or target_length is None else target_length / source_length


def _visible_characters(text: str, language: _Language) -> list[str]:
    """`text` cut into the characters a reader sees, but for a run of letters in a script `language` borrows, such as
    "Zoom" in Japanese, kept whole as the language it comes from writes it."""
    borrowed = "".join(rf"\p{{sc={script}}}" for script in language.borrows)
    return regex.findall(rf"[{borrowed}]+|\X" if borrowed else r"\X", text)


def visible_characters(text: str) -> int:
    """How many characters a reader sees in `text`, in any language: a letter with signs stacked on it counts once, and
    no space counts."""
    return len(_GRAPHEME.findall(_SPACE.sub("", text)))


# One character as a reader sees it, a grapheme cluster; and any space.
_GRAPHEME = regex.compile(r"\X")
_SPACE = regex.compile(r"\s")


def scoring_units(text: str, code: str) -> list[str]:
    """`text`, written in the language of `code`, cleaned up, so only what was said is left, and cut into the units
    Hearing is scored in."""
    language = _LANGUAGES[code]
    cleaned = _chime_8_clean_up()(text) if language.scored_as_chime_8 else _shared_clean_up(text)
    match language.scored_in:
        case ScoredIn.WORDS:
            return cleaned.split()
        case ScoredIn.CHARACTERS:
            return [piece for piece in _visible_characters(cleaned, language) if not piece.isspace()]


def scoring_unit(code: str) -> ScoredIn:
    """The unit Hearing is scored in in the language of `code`: words, so its error rate is tcpWER, or visible
    characters, so it is tcpCER."""
    return _LANGUAGES[code].scored_in


@cache
def _chime_8_clean_up() -> Callable[[str], str]:
    # Only the Benchmark scores, and only the Benchmark installs CHiME-8's clean-up.
    from chime_utils.text_norm.whisper_like import EnglishTextNormalizer

    return EnglishTextNormalizer()  # type: ignore[no-any-return]


# Words in brackets or parentheses, which say how something was said rather than what.
_BRACKETED = regex.compile(r"[<\[][^>\]]*[>\]]|\([^)]*\)")
# Punctuation and symbols, which aren't said; marks stay, as they are part of a letter.
_PUNCTUATION_AND_SYMBOLS = regex.compile(r"[\p{P}\p{S}]")
# Invisible format characters, such as the zero-width space Khmer writers type between words.
_INVISIBLE = regex.compile(r"\p{Cf}")


def _shared_clean_up(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).lower()
    text = _PUNCTUATION_AND_SYMBOLS.sub(" ", _BRACKETED.sub(" ", text))
    return " ".join(_INVISIBLE.sub("", text).split())
