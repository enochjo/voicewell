"""Every language Voicewell knows, each asked about by its code, such as "kor_Hang": its names, whether a Phone may read
or speak it, how its text is cut into words and scored, and how long it runs against another. Only codes travel;
nothing else in Voicewell names a language. An unknown code is a mistake in the caller and stops the program."""

import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum, auto
from functools import cache
from typing import Any

import regex
from icu4py.breakers import WordBreaker

__all__ = [
    "ScoredIn",
    "device_tag",
    "english_name",
    "has_word_list",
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
    "words",
]


class _Offered(Enum):
    """How far a language is offered: known only here, read on Phones, or spoken in sessions and read too."""

    NOT_YET = auto()
    READABLE = auto()
    SPEAKABLE = auto()


class _WordCut(Enum):
    """How the Transcript cuts the language's text into words."""

    SPACES = auto()
    CHARACTERS = auto()
    DICTIONARY = auto()


class ScoredIn(Enum):
    """The unit Hearing is scored in: words, as tcpWER counts, or visible characters, as tcpCER does; each by what one
    of its units is, as the owner reads it."""

    WORDS = "word"
    CHARACTERS = "character"


class _CleanUp(Enum):
    """The clean-up before scoring: CHiME-8's English one, kept so English scores compare with CHiME-8's, or the one
    shared clean-up every other language gets."""

    ENGLISH = auto()
    SHARED = auto()


@dataclass(frozen=True, kw_only=True)
class _Language:
    code: str
    own_name: str
    english_name: str
    # Unicode's scripts, by their ISO 15924 codes: those its own words are written in, and those it keeps other
    # languages' words in ("AI" in Korean) without them saying anything of the language.
    scripts: tuple[str, ...]
    borrows: tuple[str, ...]
    word_cut: _WordCut
    scored_in: ScoredIn
    clean_up: _CleanUp
    # Visible characters it takes to say what English says in one, the median over NTREX-128's news sentences, which
    # are translated from English; None until measured.
    length_vs_english: float | None
    # GlotLID's label for it, where that isn't its code.
    glotlid_label: str | None
    offered: _Offered
    # Its BCP 47 language subtag, as a browser names the language a device is set to.
    device_tag: str
    # Whether the decoder leans on a word list of its words, with its own weight and bonus: none until its Bench shows
    # one helps, as no list is the one way of decoding that is the same in every language (research #870).
    word_list: bool = False


_SPACES, _CHARACTERS, _DICTIONARY = _WordCut.SPACES, _WordCut.CHARACTERS, _WordCut.DICTIONARY
_IN_WORDS, _IN_CHARACTERS = ScoredIn.WORDS, ScoredIn.CHARACTERS
_ENGLISH, _SHARED = _CleanUp.ENGLISH, _CleanUp.SHARED
_NOT_YET, _READABLE, _SPEAKABLE = _Offered.NOT_YET, _Offered.READABLE, _Offered.SPEAKABLE

# In the order a Phone offers them: English, then those Haiku is published as translating well. A language not yet on
# the Phone joins it when it becomes speakable.
_LANGUAGES = {
    language.code: language
    for language in (
        _Language(
            code="eng_Latn",
            own_name="English",
            english_name="English",
            scripts=("Latn",),
            borrows=(),
            word_cut=_SPACES,
            scored_in=_IN_WORDS,
            clean_up=_ENGLISH,
            length_vs_english=1.0,
            glotlid_label=None,
            offered=_SPEAKABLE,
            device_tag="en",
            word_list=True,
        ),
        _Language(
            code="spa_Latn",
            own_name="Español",
            english_name="Spanish",
            scripts=("Latn",),
            borrows=(),
            word_cut=_SPACES,
            scored_in=_IN_WORDS,
            clean_up=_SHARED,
            length_vs_english=1.15,
            glotlid_label=None,
            offered=_READABLE,
            device_tag="es",
        ),
        _Language(
            code="por_Latn",
            own_name="Português",
            english_name="Portuguese",
            scripts=("Latn",),
            borrows=(),
            word_cut=_SPACES,
            scored_in=_IN_WORDS,
            clean_up=_SHARED,
            length_vs_english=None,
            glotlid_label=None,
            offered=_READABLE,
            device_tag="pt",
        ),
        _Language(
            code="ita_Latn",
            own_name="Italiano",
            english_name="Italian",
            scripts=("Latn",),
            borrows=(),
            word_cut=_SPACES,
            scored_in=_IN_WORDS,
            clean_up=_SHARED,
            length_vs_english=None,
            glotlid_label=None,
            offered=_READABLE,
            device_tag="it",
        ),
        _Language(
            code="fra_Latn",
            own_name="Français",
            english_name="French",
            scripts=("Latn",),
            borrows=(),
            word_cut=_SPACES,
            scored_in=_IN_WORDS,
            clean_up=_SHARED,
            length_vs_english=None,
            glotlid_label=None,
            offered=_READABLE,
            device_tag="fr",
        ),
        _Language(
            code="ind_Latn",
            own_name="Bahasa Indonesia",
            english_name="Indonesian",
            scripts=("Latn",),
            borrows=(),
            word_cut=_SPACES,
            scored_in=_IN_WORDS,
            clean_up=_SHARED,
            length_vs_english=None,
            glotlid_label=None,
            offered=_READABLE,
            device_tag="id",
        ),
        _Language(
            code="deu_Latn",
            own_name="Deutsch",
            english_name="German",
            scripts=("Latn",),
            borrows=(),
            word_cut=_SPACES,
            scored_in=_IN_WORDS,
            clean_up=_SHARED,
            length_vs_english=None,
            glotlid_label=None,
            offered=_READABLE,
            device_tag="de",
        ),
        _Language(
            code="arb_Arab",
            own_name="العربية",
            english_name="Arabic",
            scripts=("Arab",),
            borrows=(),
            word_cut=_SPACES,
            scored_in=_IN_WORDS,
            clean_up=_SHARED,
            length_vs_english=None,
            glotlid_label=None,
            offered=_READABLE,
            device_tag="ar",
        ),
        _Language(
            code="zho_Hans",
            own_name="中文",
            english_name="Chinese",
            scripts=("Hani",),
            borrows=("Latn",),
            word_cut=_CHARACTERS,
            scored_in=_IN_CHARACTERS,
            clean_up=_SHARED,
            length_vs_english=0.40,
            glotlid_label="cmn_Hani",
            offered=_READABLE,
            device_tag="zh",
        ),
        _Language(
            code="kor_Hang",
            own_name="한국어",
            english_name="Korean",
            scripts=("Hang",),
            borrows=("Latn",),
            word_cut=_SPACES,
            scored_in=_IN_CHARACTERS,
            clean_up=_SHARED,
            length_vs_english=0.49,
            glotlid_label=None,
            offered=_SPEAKABLE,
            device_tag="ko",
        ),
        _Language(
            code="jpn_Jpan",
            own_name="日本語",
            english_name="Japanese",
            scripts=("Hira", "Kana", "Hani"),
            borrows=("Latn",),
            word_cut=_CHARACTERS,
            scored_in=_IN_CHARACTERS,
            clean_up=_SHARED,
            length_vs_english=0.54,
            glotlid_label=None,
            offered=_READABLE,
            device_tag="ja",
        ),
        _Language(
            code="hin_Deva",
            own_name="हिन्दी",
            english_name="Hindi",
            scripts=("Deva",),
            borrows=(),
            word_cut=_SPACES,
            scored_in=_IN_WORDS,
            clean_up=_SHARED,
            length_vs_english=None,
            glotlid_label=None,
            offered=_READABLE,
            device_tag="hi",
        ),
        _Language(
            code="ben_Beng",
            own_name="বাংলা",
            english_name="Bengali",
            scripts=("Beng",),
            borrows=(),
            word_cut=_SPACES,
            scored_in=_IN_WORDS,
            clean_up=_SHARED,
            length_vs_english=None,
            glotlid_label=None,
            offered=_READABLE,
            device_tag="bn",
        ),
        _Language(
            code="swh_Latn",
            own_name="Kiswahili",
            english_name="Swahili",
            scripts=("Latn",),
            borrows=(),
            word_cut=_SPACES,
            scored_in=_IN_WORDS,
            clean_up=_SHARED,
            length_vs_english=None,
            glotlid_label=None,
            offered=_READABLE,
            device_tag="sw",
        ),
        _Language(
            code="yor_Latn",
            own_name="Yorùbá",
            english_name="Yoruba",
            scripts=("Latn",),
            borrows=(),
            word_cut=_SPACES,
            scored_in=_IN_WORDS,
            clean_up=_SHARED,
            length_vs_english=None,
            glotlid_label=None,
            offered=_READABLE,
            device_tag="yo",
        ),
        _Language(
            code="rus_Cyrl",
            own_name="Русский",
            english_name="Russian",
            scripts=("Cyrl",),
            borrows=("Latn",),
            word_cut=_SPACES,
            scored_in=_IN_WORDS,
            clean_up=_SHARED,
            length_vs_english=1.14,
            glotlid_label=None,
            offered=_NOT_YET,
            device_tag="ru",
        ),
        _Language(
            code="khm_Khmr",
            own_name="ខ្មែរ",
            english_name="Khmer",
            scripts=("Khmr",),
            borrows=(),
            word_cut=_DICTIONARY,
            scored_in=_IN_CHARACTERS,
            clean_up=_SHARED,
            length_vs_english=0.73,
            glotlid_label=None,
            offered=_NOT_YET,
            device_tag="km",
        ),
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


def has_word_list(code: str) -> bool:
    """Whether the decoder leans on a word list of the language's words when it is spoken."""
    return _LANGUAGES[code].word_list


def language_of(text: str, spoken_languages: frozenset[str], last: str | None) -> str | None:
    """Which of `spoken_languages` the heard words `text` are in, or None for another; one sharing a script with
    another is the one the words surely read as, else `last`, their voice's last language, if tied, else the first."""
    # Runs, not letters, are counted, so two borrowed words don't outvote the language around them.
    runs = {code: len(_own_script_runs(code).findall(text)) for code in spoken_languages}
    if any(runs.values()):
        most = max(runs.values())
        tied = [code for code in _LANGUAGES if runs.get(code) == most]
        if len(tied) > 1 and (told := _told_apart(text, tied)) is not None:
            return told
    elif regex.search(r"\p{L}", text) or not spoken_languages:
        return None
    else:
        tied = [code for code in _LANGUAGES if code in spoken_languages]
    return last if last in tied else tied[0]


# GlotLID v4's pinned build, Apache 2.0 plus notices, run on the processor; the full model, not the small one, far less
# accurate on short text (docs/research/telling-apart-shared-scripts.md, on branch research/telling-apart-shared-scripts).
_GLOTLID = "cis-lmu/glotlid"
_GLOTLID_REVISION = "4f3ae7047429cd39a273cd98a64e96b26a3402d7"
_GLOTLID_FILE = "model_v4.bin"
# The share of the tied languages' likelihood GlotLID's choice must hold to settle a tie. An unmeasured starting value:
# "中国", written alike in Chinese and Japanese, gets about half.
_GLOTLID_SURE = 0.75


def _told_apart(text: str, tied: list[str]) -> str | None:
    """Which of `tied` GlotLID reads `text` as, measured among them alone, or None when it isn't sure."""
    labels, likelihoods = _glotlid().predict(" ".join(text.split()), k=-1)
    read = dict(zip(labels, likelihoods, strict=True))
    among = {code: float(read.get(f"__label__{_LANGUAGES[code].glotlid_label or code}", 0.0)) for code in tied}
    best = max(among, key=among.__getitem__)
    total = sum(among.values())
    return best if total > 0 and among[best] / total >= _GLOTLID_SURE else None


@cache
def _glotlid() -> Any:
    """The language-telling model, loaded once, the first time a tie needs it. Only the programs that hear speech
    install it, so the Front desk, which names languages too, never loads it."""
    import fasttext
    from huggingface_hub import hf_hub_download

    return fasttext.load_model(hf_hub_download(_GLOTLID, _GLOTLID_FILE, revision=_GLOTLID_REVISION))


def in_their_scripts(word: str, spoken_languages: frozenset[str]) -> bool:
    """Whether `word` is written only in scripts `spoken_languages` write in, their own or borrowed, and in what every
    script shares: digits, punctuation, marks."""
    return _written_in(spoken_languages).fullmatch(word) is not None


@cache
def _written_in(spoken_languages: frozenset[str]) -> regex.Pattern[str]:
    # Unicode's Common and Inherited scripts hold what every script shares.
    scripts = {"Zyyy", "Zinh"}
    for code in spoken_languages:
        scripts.update(_LANGUAGES[code].scripts, _LANGUAGES[code].borrows)
    return regex.compile("[" + "".join(rf"\p{{sc={script}}}" for script in sorted(scripts)) + "]*")


@cache
def _own_script_runs(code: str) -> regex.Pattern[str]:
    """Finds each run of letters in the scripts the language of `code` writes its own words in, marks on them included."""
    own = "".join(rf"\p{{sc={script}}}" for script in _LANGUAGES[code].scripts)
    return regex.compile(rf"[{own}][{own}\p{{M}}]*")


def normal_length_ratio(spoken: str, reading: str) -> float | None:
    """How many visible characters a translation from `spoken` into `reading` usually takes for each one heard; None
    until both languages' lengths are measured."""
    spoken_length, reading_length = _LANGUAGES[spoken].length_vs_english, _LANGUAGES[reading].length_vs_english
    return None if spoken_length is None or reading_length is None else reading_length / spoken_length


def words(text: str, code: str) -> list[str]:
    """`text`, written in the language of `code`, cut into its words, leaving out what lies between them."""
    language = _LANGUAGES[code]
    match language.word_cut:
        case _WordCut.SPACES:
            return text.split()
        case _WordCut.CHARACTERS:
            return [piece for piece in _visible_characters(text, language) if _HAS_A_LETTER.search(piece)]
        case _WordCut.DICTIONARY:
            # ICU picks its dictionary by the text's script, so the language's own code is locale enough.
            return [piece for piece in WordBreaker(text, code.partition("_")[0]) if _HAS_A_LETTER.search(piece)]


# A piece of text that holds a letter or a number, unlike a space or punctuation.
_HAS_A_LETTER = regex.compile(r"[\p{L}\p{N}]")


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
    """`text`, written in the language of `code`, cleaned up and cut into the units Hearing is scored in."""
    language = _LANGUAGES[code]
    cleaned = _scoring_clean_up(text, code)
    match language.scored_in:
        case ScoredIn.WORDS:
            return cleaned.split()
        case ScoredIn.CHARACTERS:
            return [piece for piece in _visible_characters(cleaned, language) if not piece.isspace()]


def scoring_unit(code: str) -> ScoredIn:
    """The unit Hearing is scored in in the language of `code`: words, so its error rate is tcpWER, or visible
    characters, so it is tcpCER."""
    return _LANGUAGES[code].scored_in


def _scoring_clean_up(text: str, code: str) -> str:
    """`text`, written in the language of `code`, cleaned up as Hearing scores it: only what was said is left."""
    return _chime_8_clean_up()(text) if _LANGUAGES[code].clean_up is _CleanUp.ENGLISH else _shared_clean_up(text)


@cache
def _chime_8_clean_up() -> Callable[[str], str]:
    # Only the Bench scores, and only the Bench installs CHiME-8's clean-up.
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
