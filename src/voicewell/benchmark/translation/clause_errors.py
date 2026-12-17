"""The Translation benchmark's kinds of Error a Clause may be, each with its rule: what a reader would notice went wrong
with a translation."""

import itertools
from collections.abc import Mapping

import regex

from voicewell import languages
from voicewell.benchmark.part import ClauseRule
from voicewell.benchmark.viewer.file import ErrorKind

# A translation past this many times its direction's normal length, and past the fewest visible characters, is Haiku explaining.
# The first prototype's 3× and 30 letters for English → Korean: alike on every such Clause kept by 2026-12-15.
_EXPLAINED_PAST_NORMAL = 6
_EXPLAINED_FEWEST_CHARACTERS = 23
# The English Haiku writes for a stretch of speech it didn't hear, never explained however long its translation.
_UNHEARD = "…"
# A Clause whose translation has more than this share of its letters in words copied from its source was left
# untranslated. Guessed as a majority.
_LEFT_UNTRANSLATED_COPIED_SHARE = 0.5
# The Latency, in seconds, past which a Clause was slow to appear: about twice the median. On run 2026-12-16-1356,
# each Condition's median was 3.3 to 3.6 s, and 1 to 7 of its Clauses took over 7 s, where 44 to 56 took over 5 s.
_SLOW_TO_APPEAR_PAST_S = 7.0


def rules_for(source: str, target: str) -> Mapping[ErrorKind, ClauseRule]:
    """Each kind of Error a Clause said in `source` and read in `target` may be, and its rule, in the order listed. A
    Clause may break several."""
    return {
        "Haiku explained instead of translating": _explained(source, target),
        "Left untranslated": _left_untranslated,
        "Slow to appear": lambda _said, _shown, latency_s: latency_s > _SLOW_TO_APPEAR_PAST_S,
    }


def _explained(source: str, target: str) -> ClauseRule:
    """Whether a Clause said in `source` and read in `target` is Haiku explaining: its translation far longer than is
    normal for that Translation direction, never while the direction's normal length ratio isn't measured yet."""
    normal = languages.normal_length_ratio(source, target)

    def explained(said: str, shown: str, _latency_s: float) -> bool:
        source = said.strip()
        return (
            normal is not None
            and source != _UNHEARD
            and languages.visible_characters(shown)
            > max(_EXPLAINED_PAST_NORMAL * normal * languages.visible_characters(source), _EXPLAINED_FEWEST_CHARACTERS)
        )

    return explained


# A word as the rules cut it, in any language: a run of letters in one script the languages table names, marks on them
# included, so "budget은" is two; a letter of any other script is a word alone.
_WORD = regex.compile(
    "|".join(rf"\p{{sc={script}}}[\p{{sc={script}}}\p{{M}}]*" for script in languages.written_scripts())
    + r"|\p{L}\p{M}*"
)


def _words(text: str) -> list[str]:
    """`text` cut into its words, folded to one case."""
    return [word.casefold() for word in _WORD.findall(text)]


def _left_untranslated(said: str, shown: str, _latency_s: float) -> bool:
    """Whether most of a Clause's translation's letters lie in words copied from its source, in whatever script: a word
    spelled out letter by letter in the source, as Test meetings write "T_V_", copied whole as "TV"."""
    words = _words(said)
    spelled = ["".join(run) for single, run in itertools.groupby(words, key=lambda word: len(word) == 1) if single]
    source = {*words, *spelled}
    read = _words(shown)
    letters = sum(languages.visible_characters(word) for word in read)
    copied = sum(languages.visible_characters(word) for word in read if word in source)
    return copied > _LEFT_UNTRANSLATED_COPIED_SHARE * letters
