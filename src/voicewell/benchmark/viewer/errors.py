"""A run's Errors: what it kept that a reader would notice went wrong, each marked against the last run as new, still
there or fixed, or as found when there is no last run to mark it against. Every rule that makes an Error of who
spoke when is here alone; its part gives the rules for Clauses."""

import itertools
from collections.abc import Hashable, Iterator, Mapping, Sequence
from dataclasses import dataclass

from voicewell.benchmark.parts import ClauseErrorKind, ClauseRule, Metrics
from voicewell.benchmark.viewer.sent import DiarizationErrorKind, ErrorFound, ErrorStatus
from voicewell.benchmark.viewer_file import ViewerClause, ViewerClip, ViewerFile, WrongWord
from voicewell.shared import languages

# Each kind of word shown wrong, as its Errors are named, in the order Errors at one moment are listed.
_DIARIZATION_KINDS: dict[str, DiarizationErrorKind] = {
    "deletion": "Deletions",
    "substitution": "Substitutions",
    "speaker confusion": "Speaker confusion",
}
_KINDS: list[DiarizationErrorKind] = [*_DIARIZATION_KINDS.values(), "Voice split"]


@dataclass(frozen=True)
class _Found:
    """One run's Error before it is matched with the other run's: when, what was said, and what was shown instead."""

    from_s: float
    to_s: float
    said: str
    shown: str


# An Error's key, alike in both runs when it is the same Error: its place's picker value, its kind, and where in it.
type _Key = tuple[str, DiarizationErrorKind | ClauseErrorKind, Hashable]


def errors_found(last_run: ViewerFile | None, this_run: ViewerFile, metrics: Metrics) -> tuple[ErrorFound, ...]:
    """Every Error of `this_run`, read by `metrics`, and of `last_run`, None for none, in the order they happened, matched
    by Clip, kind and turn or Clause."""
    source, direction, rules = metrics.identity.source, metrics.identity.direction, metrics.clause_rules
    last = {} if last_run is None else dict(_diarization(last_run, source)) | dict(_translation(last_run, rules))
    this = dict(_diarization(this_run, source)) | dict(_translation(this_run, rules))
    showed_last = {} if last_run is None else _showed(last_run)
    showed_this = _showed(this_run)
    places = list(dict.fromkeys(place for place, _ in (*showed_this, *showed_last)))
    kinds: list[DiarizationErrorKind | ClauseErrorKind] = [*_KINDS, *rules]
    errors = []
    for key in dict.fromkeys([*this, *last]):
        place, kind, where = key
        was, now = last.get(key), this.get(key)
        found = now or was
        assert found is not None, "an Error is found in one run at least"
        status: ErrorStatus = (
            "found" if last_run is None else "still there" if was and now else "new" if now else "fixed"
        )
        errors.append(
            ErrorFound(
                kind,
                status,
                direction.target if direction is not None and kind in rules else None,
                place,
                found.from_s,
                found.to_s,
                found.said,
                showed_last.get((place, where)) if was is None else was.shown,
                showed_this.get((place, where)) if now is None else now.shown,
            )
        )
    return tuple(sorted(errors, key=lambda error: (places.index(error.place), error.from_s, kinds.index(error.kind))))


def _translation(run: ViewerFile, rules: Mapping[ClauseErrorKind, ClauseRule]) -> Iterator[tuple[_Key, _Found]]:
    """A run's Errors of translation, each by its Clip, kind and Clause, its words and when said: one for each rule
    a Clause breaks as it showed at last, from its first word said until its translation first reached the reader."""
    for clip in run.clips:
        for clause in clip.clauses:
            shown_s = clip.phones[0].recording_at(clause.shown_at)
            for kind, breaks in rules.items():
                if breaks(clause.said, clause.final, clause.latency_s):
                    yield (
                        (clip.name, kind, _clause_key(clause)),
                        _Found(clause.from_s, round(shown_s, 3), clause.said, clause.final),
                    )


def _clause_key(clause: ViewerClause) -> Hashable:
    """A Clause, alike in both runs when it translates the same words said at the same moment."""
    return (clause.said, clause.from_s)


def _showed(run: ViewerFile) -> dict[tuple[str, Hashable], str]:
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


def _diarization(run: ViewerFile, source: str) -> Iterator[tuple[_Key, _Found]]:
    """A run's Errors of diarization, each by its Clip, kind and Reference turn: one for each kind of word shown wrong in a
    turn, a word shown as another person's counted a Voice split when that voice is one of its speaker's two or more."""
    for clip in run.clips:
        # Words of a language scored in characters are its characters, written with no space between.
        scored_in = languages.scoring_unit(source)
        apart = "" if scored_in is languages.ScoredIn.CHARACTERS else " "
        split = {(whose.speaker, voice) for whose in clip.who_is_who if len(whose.voices) > 1 for voice in whose.voices}
        found: dict[tuple[int, DiarizationErrorKind], list[WrongWord]] = {}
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
