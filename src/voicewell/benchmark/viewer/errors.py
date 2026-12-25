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
    from_s: float
    to_s: float
    said: str
    last_run: str | None
    this_run: str | None


@dataclass(frozen=True)
class _Found:
    from_s: float
    to_s: float
    said: str
    shown: str


type _Key = tuple[str, ErrorKey, Hashable]


_IN_ORDER = list(ERROR_KINDS)


def errors_found(last_run: ViewerFile | None, this_run: ViewerFile, identity: Identity) -> tuple[ErrorFound, ...]:
    if last_run is not None:
        played = {clip.name for clip in this_run.clips}
        last_run = ViewerFile(tuple(clip for clip in last_run.clips if clip.name in played))
    source, direction = identity.source, identity.direction
    rules = {} if direction is None else rules_for(direction.source, direction.target)
    last = {} if last_run is None else dict(_diarization(last_run, source)) | dict(_translation(last_run, rules))
    this = dict(_diarization(this_run, source)) | dict(_translation(this_run, rules))
    showed_last = {} if last_run is None else _showed(last_run)
    showed_this = _showed(this_run)
    places = [clip.name for clip in this_run.clips]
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
                LANGUAGES[direction.target].english_name if direction is not None and kind in rules else None,
                place,
                found.from_s,
                found.to_s,
                found.said,
                showed_last.get((place, where)) if was is None else was.shown,
                showed_this.get((place, where)) if now is None else now.shown,
            )
        )
    return tuple(
        sorted(errors, key=lambda error: (places.index(error.place), error.from_s, _IN_ORDER.index(error.error)))
    )


def _translation(run: ViewerFile, rules: Mapping[ClauseErrorKey, ClauseRule]) -> Iterator[tuple[_Key, _Found]]:
    for clip in run.clips:
        for clause in clip.clauses:
            shown_s = clip.phones[0].recording_at(clause.shown_at)
            for kind, breaks in rules.items():
                if breaks(clause.said, clause.final, clause.latency_s):
                    yield (
                        (clip.name, kind, _clause_key(clause)),
                        _Found(clause.from_s, round(shown_s, 3), clause.said, clause.final),
                    )


def _clause_key(clause: ReadClause) -> Hashable:
    return (clause.said, clause.from_s)


def _showed(run: ViewerFile) -> dict[tuple[str, Hashable], str]:
    return {
        **{
            (clip.name, turn): _lines_over(clip, said.start_s, said.end_s)
            for clip in run.clips
            for turn, said in enumerate(clip.reference)
        },
        **{(clip.name, _clause_key(clause)): clause.final for clip in run.clips for clause in clip.clauses},
    }


def _lines_over(clip: ViewerClip, start_s: float, end_s: float) -> str:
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
                    said[-1].end_s,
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
