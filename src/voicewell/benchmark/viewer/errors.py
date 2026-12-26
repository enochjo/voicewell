import itertools
from collections.abc import Hashable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

from voicewell.benchmark.parts.part import Identity, ReadClause
from voicewell.benchmark.scoring import WrongWord
from voicewell.benchmark.viewer.clause_errors import ClauseRule, rules_for
from voicewell.benchmark.viewer.kept import ViewerClip, ViewerFile
from voicewell.benchmark.viewer.kinds import ERROR_KINDS, ClauseErrorKey, ErrorKey
from voicewell.shared.languages import LANGUAGES, ScoredIn

type ErrorStatus = Literal["new", "still there", "fixed", "found"]


@dataclass(frozen=True)
class ErrorFound:
    error: ErrorKey
    status: ErrorStatus
    english_name: str | None
    place: str
    at: float
    said: str
    last_run: str | None
    this_run: str | None


@dataclass(frozen=True)
class _Found:
    at: float
    said: str
    shown: str


type _Key = tuple[str, ErrorKey, Hashable]


_IN_ORDER = list(ERROR_KINDS)


@dataclass(frozen=True)
class _LookedThrough:
    errors: Mapping[_Key, _Found]
    showed: Mapping[tuple[str, Hashable], str]

    def shown(self, key: _Key) -> str | None:
        place, _, where = key
        return self.errors[key].shown if key in self.errors else self.showed.get((place, where))


def errors_found(last_run: ViewerFile | None, *, this_run: ViewerFile, identity: Identity) -> tuple[ErrorFound, ...]:
    direction = identity.direction
    rules = {} if direction is None else rules_for(direction.source, target=direction.target)
    read_in = None if direction is None else LANGUAGES[direction.target].english_name
    places = [clip.name for clip in this_run.clips]
    this = _looked_through(this_run, identity.source, rules)
    last = _LookedThrough({}, {})
    if last_run is not None:
        played_again = tuple(clip for clip in last_run.clips if clip.name in places)
        last = _looked_through(ViewerFile(played_again), identity.source, rules)

    def error(key: _Key) -> ErrorFound:
        place, kind, _ = key
        found = this.errors[key] if key in this.errors else last.errors[key]
        return ErrorFound(
            kind,
            "found" if last_run is None else _status(was=key in last.errors, now=key in this.errors),
            read_in if kind in rules else None,
            place,
            found.at,
            found.said,
            last.shown(key),
            this.shown(key),
        )

    errors = [error(key) for key in dict.fromkeys([*this.errors, *last.errors])]
    return tuple(sorted(errors, key=lambda error: (error.at, places.index(error.place))))


def _status(*, was: bool, now: bool) -> ErrorStatus:
    if was and now:
        return "still there"
    return "new" if now else "fixed"


def _looked_through(run: ViewerFile, source: str, rules: Mapping[ClauseErrorKey, ClauseRule]) -> _LookedThrough:
    return _LookedThrough(dict(_diarization(run, source)) | dict(_translation(run, rules)), _showed(run))


def _translation(run: ViewerFile, rules: Mapping[ClauseErrorKey, ClauseRule]) -> Iterator[tuple[_Key, _Found]]:
    for clip in run.clips:
        for clause in clip.clauses:
            for kind, breaks in rules.items():
                if breaks(clause):
                    yield (
                        (clip.name, kind, _clause_key(clause)),
                        _Found(clause.shown_at, clause.said, clause.final),
                    )


def _clause_key(clause: ReadClause) -> Hashable:
    return (clause.said, clause.from_s)


def _showed(run: ViewerFile) -> dict[tuple[str, Hashable], str]:
    return {
        **{
            (clip.name, turn): _lines_over(clip, said.start_s, end_s=said.end_s)
            for clip in run.clips
            for turn, said in enumerate(clip.reference)
        },
        **{(clip.name, _clause_key(clause)): clause.final for clip in run.clips for clause in clip.clauses},
    }


def _lines_over(clip: ViewerClip, start_s: float, *, end_s: float) -> str:
    return " · ".join(
        f"voice {line.voice}: {line.words}"
        for line in clip.score.lines
        if line.start_s < end_s and start_s < line.end_s
    )


def _diarization(run: ViewerFile, source: str) -> Iterator[tuple[_Key, _Found]]:
    for clip in run.clips:
        scored_in = LANGUAGES[source].scored_in
        apart = "" if scored_in is ScoredIn.CHARACTERS else " "
        split = {
            (whose.speaker, voice) for whose in clip.score.who_is_who if len(whose.voices) > 1 for voice in whose.voices
        }
        found: dict[tuple[int, ErrorKey], list[WrongWord]] = {}
        for word in clip.score.said_wrong:
            split_off = word.by == "speaker_confusion" and (clip.reference[word.turn].speaker, word.voice) in split
            found.setdefault((word.turn, "voice_split" if split_off else word.by), []).append(word)
        for (turn, kind), said in sorted(found.items(), key=lambda each: (each[0][0], _IN_ORDER.index(each[0][1]))):
            yield (
                (clip.name, kind, turn),
                _Found(
                    said[0].start_s,
                    f"{clip.reference[turn].speaker}: {apart.join(word.said for word in said)}",
                    _shown(said, apart),
                ),
            )


def _shown(words: Sequence[WrongWord], apart: str) -> str:
    return " · ".join(
        f"voice {voice}: {apart.join(word.shown for word in run)}"
        for voice, run in itertools.groupby(words, key=lambda word: word.voice)
        if voice is not None
    )
