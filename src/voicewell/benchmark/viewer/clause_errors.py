import itertools
from collections.abc import Callable, Mapping

import regex

from voicewell.benchmark.parts.part import ReadClause
from voicewell.benchmark.scoring.units import visible_characters
from voicewell.benchmark.viewer.kinds import ClauseErrorKey
from voicewell.shared.languages import LANGUAGES

type ClauseRule = Callable[[ReadClause], bool]

_EXPLAINED_PAST_NORMAL = 6
_EXPLAINED_FEWEST_CHARACTERS = 23
_LEFT_UNTRANSLATED_COPIED_SHARE = 0.5
_SLOW_TO_APPEAR_PAST_S = 7.0


def rules_for(source: str, *, target: str) -> Mapping[ClauseErrorKey, ClauseRule]:
    return {
        "explained": _explained(source, target=target),
        "left_untranslated": _left_untranslated,
        "slow": lambda clause: clause.latency_s > _SLOW_TO_APPEAR_PAST_S,
    }


def _explained(source: str, *, target: str) -> ClauseRule:
    heard, read = LANGUAGES[source].length_vs_english, LANGUAGES[target].length_vs_english
    normal = None if heard is None or read is None else read / heard

    def explained(clause: ReadClause) -> bool:
        source = clause.said.strip()
        return normal is not None and visible_characters(clause.final) > max(
            _EXPLAINED_PAST_NORMAL * normal * visible_characters(source), _EXPLAINED_FEWEST_CHARACTERS
        )

    return explained


_SCRIPTS = dict.fromkeys(script for each in LANGUAGES.values() for script in (*each.scripts, *each.borrows))
_WORD = regex.compile(
    "|".join(rf"\p{{sc={script}}}[\p{{sc={script}}}\p{{M}}]*" for script in _SCRIPTS) + r"|\p{L}\p{M}*"
)


def _words(text: str) -> list[str]:
    return [word.casefold() for word in _WORD.findall(text)]


def _left_untranslated(clause: ReadClause) -> bool:
    words = _words(clause.said)
    spelled = ["".join(run) for single, run in itertools.groupby(words, key=lambda word: len(word) == 1) if single]
    source = {*words, *spelled}
    read = _words(clause.final)
    letters = sum(visible_characters(word) for word in read)
    copied = sum(visible_characters(word) for word in read if word in source)
    return copied > _LEFT_UNTRANSLATED_COPIED_SHARE * letters
