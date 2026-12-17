"""A run's Errors: what it kept that a reader would notice went wrong, each marked against the earlier run as new, still
there or fixed, or as found when there is no earlier run to mark it against. Every rule that makes an Error is here
alone."""

import itertools
from collections.abc import Callable, Hashable, Iterator, Sequence
from dataclasses import dataclass

import regex

from voicewell import languages
from voicewell.benchmark.viewer_file import (
    ErrorFound,
    ErrorKind,
    ErrorStatus,
    ViewerClause,
    ViewerClip,
    ViewerDiarizationFile,
    WrongWord,
)

# Each kind of word shown wrong, as its Errors are named, in the order Errors at one moment are listed.
_DIARIZATION_KINDS: dict[str, ErrorKind] = {
    "deletion": "Deletions",
    "substitution": "Substitutions",
    "speaker confusion": "Speaker confusion",
}
_KINDS: list[ErrorKind] = [*_DIARIZATION_KINDS.values(), "Voice split"]

# A translation past this many times its direction's normal length, and past the fewest visible characters, is Haiku explaining.
# The first prototype's 3× and 30 letters for English → Korean: alike on every such Clause kept by 2026-12-15.
_EXPLAINED_PAST_NORMAL = 6
_EXPLAINED_FEWEST_CHARACTERS = 23
# The English Haiku writes for a stretch of speech it didn't hear, never explained however long its translation.
_UNHEARD = "…"
# A Clause whose translation has more than this share of its letters in words copied from its source was left
# untranslated. Guessed as a majority.
_LEFT_UNTRANSLATED_COPIED_SHARE = 0.5
# The Latency, in seconds, past which a Clause was slow to appear: about twice the median. On run 2026-12-16-1356's after,
# each Condition's median was 3.3 to 3.6 s, and 1 to 7 of its Clauses took over 7 s, where 44 to 56 took over 5 s.
_SLOW_TO_APPEAR_PAST_S = 7.0
# The Errors' limits the Viewer colours by, by the name it knows each by.
LIMITS: dict[str, float] = {"SLOW_TO_APPEAR_PAST_S": _SLOW_TO_APPEAR_PAST_S}


# A Translation rule: whether a Clause, said as `said` and shown to its reader at last as `shown` after `latency_s`
# seconds, breaks it.
type _Rule = Callable[[str, str, float], bool]


def _explained(source: str, target: str) -> _Rule:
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


def _translation_rules(source: str, target: str) -> dict[ErrorKind, _Rule]:
    """Each Translation kind of Error and its rule for a Clause said in `source` and read in `target`, in the order
    listed. A Clause may break several."""
    return {
        "Haiku explained instead of translating": _explained(source, target),
        "Left untranslated": _left_untranslated,
        "Slow to appear": lambda _said, _shown, latency_s: latency_s > _SLOW_TO_APPEAR_PAST_S,
    }


@dataclass(frozen=True)
class _Found:
    """One run's Error before it is matched with the other run's: when, what was said, and what was shown instead."""

    from_s: float
    to_s: float
    said: str
    shown: str


# An Error's key, alike in both runs when it is the same Error: its place's picker value, its kind, and where in it.
type _Key = tuple[str, ErrorKind, Hashable]


def errors_found(
    earlier_run: ViewerDiarizationFile | None, this_run: ViewerDiarizationFile, source: str, target: str | None
) -> tuple[ErrorFound, ...]:
    """Every Error of `this_run`, said in `source` and translated into `target` unless None, and of `earlier_run`, None
    for none, in the order they happened, matched by Clip, kind and turn or Clause."""
    rules = {} if target is None else _translation_rules(source, target)
    earlier = (
        {} if earlier_run is None else dict(_diarization(earlier_run, source)) | dict(_translation(earlier_run, rules))
    )
    this = dict(_diarization(this_run, source)) | dict(_translation(this_run, rules))
    showed_earlier = {} if earlier_run is None else _showed(earlier_run)
    showed_this = _showed(this_run)
    places = list(dict.fromkeys(place for place, _ in (*showed_this, *showed_earlier)))
    kinds = [*_KINDS, *rules]
    errors = []
    for key in dict.fromkeys([*this, *earlier]):
        place, kind, where = key
        was, now = earlier.get(key), this.get(key)
        found = now or was
        assert found is not None, "an Error is found in one run at least"
        status: ErrorStatus = (
            "found" if earlier_run is None else "still there" if was and now else "new" if now else "fixed"
        )
        errors.append(
            ErrorFound(
                kind,
                status,
                source,
                target if kind in rules else None,
                place,
                found.from_s,
                found.to_s,
                found.said,
                showed_earlier.get((place, where)) if was is None else was.shown,
                showed_this.get((place, where)) if now is None else now.shown,
            )
        )
    return tuple(sorted(errors, key=lambda error: (places.index(error.place), error.from_s, kinds.index(error.kind))))


def _translation(run: ViewerDiarizationFile, rules: dict[ErrorKind, _Rule]) -> Iterator[tuple[_Key, _Found]]:
    """A run's Errors of translation, each by its Clip, kind and Clause, its words and when said: one for each rule
    a Clause breaks as it showed at last, from its first word said until its translation first reached the reader."""
    for clip in run.clips:
        clock = clip.phones[0]
        for clause in clip.clauses:
            shown_s = clock.recording_at_session_start + clock.recording_seconds_per_session_second * clause.shown_at
            for kind, breaks in rules.items():
                if breaks(clause.said, clause.final, clause.latency_s):
                    yield (
                        (clip.name, kind, _clause_key(clause)),
                        _Found(clause.from_s, round(shown_s, 3), clause.said, clause.final),
                    )


def _clause_key(clause: ViewerClause) -> Hashable:
    """A Clause, alike in both runs when it translates the same words said at the same moment."""
    return (clause.said, clause.from_s)


def _showed(run: ViewerDiarizationFile) -> dict[tuple[str, Hashable], str]:
    """What a run showed in each place an Error may be, an Error or not, by its Clip and Reference turn, the lines
    heard over it, or by its Clip and Clause, its translation as it showed at last."""
    return {
        **{
            (clip.name, turn): _lines_over(clip, said.start_s, said.end_s)
            for clip in run.clips
            for turn, said in enumerate(clip.reference)
        },
        **{(clip.name, _clause_key(clause)): clause.final for clip in run.clips for clause in clip.clauses},
    }


def _lines_over(clip: ViewerClip, start_s: float, end_s: float) -> str:
    """Each line `clip` showed heard from `start_s` to `end_s` after its voice; nothing for none."""
    return " · ".join(
        f"{line.voice}: {line.words}" for line in clip.lines if line.start_s < end_s and start_s < line.end_s
    )


def _diarization(run: ViewerDiarizationFile, source: str) -> Iterator[tuple[_Key, _Found]]:
    """A run's Errors of diarization, each by its Clip, kind and Reference turn: one for each kind of word shown wrong in a
    turn, a word shown as another person's counted a Voice split when that voice is one of its speaker's two or more."""
    for clip in run.clips:
        # Words of a language scored in characters are its characters, written with no space between.
        scored_in = languages.scoring_unit(source)
        apart = "" if scored_in is languages.ScoredIn.CHARACTERS else " "
        split = {(whose.speaker, voice) for whose in clip.who_is_who if len(whose.voices) > 1 for voice in whose.voices}
        found: dict[tuple[int, ErrorKind], list[WrongWord]] = {}
        for word in clip.wrong_words:
            split_off = word.kind == "speaker confusion" and (clip.reference[word.turn].speaker, word.voice) in split
            found.setdefault((word.turn, "Voice split" if split_off else _DIARIZATION_KINDS[word.kind]), []).append(
                word
            )
        for (turn, kind), said in sorted(found.items(), key=lambda each: (each[0][0], _KINDS.index(each[0][1]))):
            yield (
                (clip.name, kind, turn),
                _Found(
                    said[0].start_s,
                    said[-1].end_s,
                    f"{clip.reference[turn].speaker}: {apart.join(word.said for word in said)}",
                    _shown(said, apart),
                ),
            )


def _shown(words: Sequence[WrongWord], apart: str) -> str:
    """What was shown in place of `words`, each voice's run of them after its name, `apart` between them; nothing for
    words missed."""
    return " · ".join(
        f"{voice}: {apart.join(word.shown for word in run)}"
        for voice, run in itertools.groupby(words, key=lambda word: word.voice)
        if voice is not None
    )
