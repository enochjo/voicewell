"""The rule for each kind of Error a Clause of the Translation benchmark may be: what a reader would notice went wrong with a
translation."""

import itertools
from collections.abc import Callable, Mapping

import regex

from voicewell.benchmark.scoring.units import visible_characters
from voicewell.benchmark.viewer.kinds import ClauseErrorKey
from voicewell.shared.languages import LANGUAGES

# Whether a Clause, said as `said` and shown to its reader at last as `shown` after `latency_s` seconds, is an Error.
type ClauseRule = Callable[[str, str, float], bool]

# A translation past this many times its direction's normal length, and past the fewest visible characters, is Haiku explaining.
# The first prototype's 3× and 30 letters for English → Korean: alike on every such Clause kept by 2026-12-15.
_EXPLAINED_PAST_NORMAL = 6
_EXPLAINED_FEWEST_CHARACTERS = 23
# A Clause whose translation has more than this share of its letters in words copied from its source was left
# untranslated. Guessed as a majority.
_LEFT_UNTRANSLATED_COPIED_SHARE = 0.5
# The Latency, in seconds, past which a Clause was slow to appear: about twice the median. On run 2026-12-16-1356,
# each Condition's median was 3.3 to 3.6 s, and 1 to 7 of its Clauses took over 7 s, where 44 to 56 took over 5 s.
_SLOW_TO_APPEAR_PAST_S = 7.0


def rules_for(source: str, target: str) -> Mapping[ClauseErrorKey, ClauseRule]:
    """Each kind of Error a Clause said in `source` and read in `target` may be, and its rule. A Clause may
    break several."""
    return {
        "explained": _explained(source, target),
        "left_untranslated": _left_untranslated,
        "slow": lambda _said, _shown, latency_s: latency_s > _SLOW_TO_APPEAR_PAST_S,
    }


def _explained(source: str, target: str) -> ClauseRule:
    """Whether a Clause said in `source` and read in `target` is Haiku explaining: its translation far longer than is
    normal for that Translation direction, never while the direction's normal length ratio isn't measured yet."""
    heard, read = LANGUAGES[source].length_vs_english, LANGUAGES[target].length_vs_english
    # How many visible characters a translation usually takes for each one heard.
    normal = None if heard is None or read is None else read / heard

    def explained(said: str, shown: str, _latency_s: float) -> bool:
        source = said.strip()
        return normal is not None and visible_characters(shown) > max(
            _EXPLAINED_PAST_NORMAL * normal * visible_characters(source), _EXPLAINED_FEWEST_CHARACTERS
        )

    return explained


# A word as the rules cut it, in any language: a run of letters in one script the languages table names, marks on them
# included, so "budget은" is two; a letter of any other script is a word alone.
_SCRIPTS = dict.fromkeys(script for each in LANGUAGES.values() for script in (*each.scripts, *each.borrows))
_WORD = regex.compile(
    "|".join(rf"\p{{sc={script}}}[\p{{sc={script}}}\p{{M}}]*" for script in _SCRIPTS) + r"|\p{L}\p{M}*"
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
    letters = sum(visible_characters(word) for word in read)
    copied = sum(visible_characters(word) for word in read if word in source)
    return copied > _LEFT_UNTRANSLATED_COPIED_SHARE * letters
