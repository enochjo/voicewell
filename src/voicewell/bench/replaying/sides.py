"""The sides a Bench run plays (spec #58, story 80): main's code and the branch's, each playing the same Test clips from
its own Recorded hearings and scoring them by its own code, and asked first whether any of its hearings are stale;
each labelled with what it played, so main's can be kept and shown again while nothing it plays changes (ADR 72)."""

import hashlib
import json
import multiprocessing
import os
import statistics
import threading
import traceback
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from contextlib import closing
from dataclasses import asdict, dataclass, fields
from multiprocessing.connection import Connection
from pathlib import Path
from typing import Any, Protocol

import torch

from voicewell.bench.home_shelf import HomeShelf
from voicewell.bench.replaying.files_loaded import files_loaded, modules_loaded
from voicewell.bench.replaying.recorded_hearings import PlayedBack, Unheard, replay, unkept
from voicewell.bench.replaying.scoring import ClipScore, score
from voicewell.bench.replaying.turns import TurnToPlay, taking
from voicewell.bench.replaying.test_clip_set import (
    FETCHES_AT_ONCE,
    Recipe,
    Span,
    Stopped,
    TestClip,
    open_test_clip_set,
)
from voicewell.hearing import heard_with

# Every measure a Test clip's Transcript is scored by (ADRs 66, 71): the headline, greedy tcORC-WER, what makes up the
# headline, then speed.
_SCORED = (
    "tcpwer",
    "greedy_tcorc_wer",
    "wrong_person",
    "missed",
    "extra",
    "misheard",
    "overheard_copies",
    "wrong_phone",
    "speed_median_s",
    "speed_90th_percentile_s",
)
# What a room of ROOM_PHONES Phones costs an hour on one rented GPU, held to ADR 76's limit.
COST = "dollars_an_hour_for_a_room"
# Every measure of a Test clip, each a field of its ClipResult that a Scenario's mean is taken of and a comparison
# moves on: those its Transcript is scored by, then the cost.
MEASURES = (*_SCORED, COST)
# The counts behind each measure that has any, which code that doesn't have the measure doesn't have either (ADR 75).
_COUNTS_BEHIND = {
    "tcpwer": ("wrong_words",),
    "missed": ("missed_words",),
    "extra": ("extra_words",),
    "misheard": ("misheard_words",),
    "overheard_copies": ("overheard_copy_words",),
    "wrong_phone": ("wrong_phone_words",),
}


def _fields_of(measure: str) -> tuple[str, ...]:
    """Measure `measure`'s fields in a ClipResult: the measure, and the counts behind it."""
    return (measure, *_COUNTS_BEHIND.get(measure, ()))


@dataclass(frozen=True)
class Unscored:
    """A Test clip whose Recorded hearing replayed but whose Transcript couldn't be scored, and why (ADR 71)."""

    why: str


@dataclass(frozen=True)
class ClipResult:
    """One Test clip's measures, as the results file holds them (ADR 66): tcpWER, greedy tcORC-WER (ADR 71) and the wrong
    share, and the words missed, extra, Overheard copies within extra, and misheard by tcpWER, and taken from a Phone other
    than the one that heard whoever said them best, each as a share of the words said; speed, the median and 90th
    percentile delay in seconds from a word being said to it becoming final, of the words tcpWER counts as right, or
    None when none was; what a room of ROOM_PHONES Phones would cost an hour, in dollars, on one GPU of the kind of
    Card that heard the clip, or None when its Recorded hearing doesn't say; and the counts behind the shares. Each measure named
    in `not_measured`, and each count behind it, is None, as the code that played the clip doesn't have it yet (ADR 75).
    Only a scored clip read back from what a side wrote has any not measured."""

    name: str
    tcpwer: float | None
    greedy_tcorc_wer: float | None
    wrong_person: float | None
    missed: float | None
    extra: float | None
    misheard: float | None
    overheard_copies: float | None
    wrong_phone: float | None
    speed_median_s: float | None
    speed_90th_percentile_s: float | None
    dollars_an_hour_for_a_room: float | None
    words_said: int
    wrong_words: int | None
    missed_words: int | None
    extra_words: int | None
    misheard_words: int | None
    overheard_copy_words: int | None
    wrong_phone_words: int | None
    # The largest gap, in samples, between where a beat fell and where the clip's Recorded hearing kept it, whether
    # it passed half the limit (ADR 68), and the kind of Card that heard the clip.
    largest_place_gap_samples: int
    place_gap_warning: bool
    card: str
    not_measured: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        # A measure not measured has no value, nor does a count behind it (ADR 75).
        assert all(getattr(self, field) is None for measure in self.not_measured for field in _fields_of(measure)), self

    @classmethod
    def of(cls, name: str, scored: ClipScore, played_back: PlayedBack) -> "ClipResult":
        """Test clip `name`'s measures from its score and how it was `played_back` from its Recorded hearing."""
        replayed = played_back.replayed
        return cls(
            name=name,
            **{measure: getattr(scored, measure) for measure in _SCORED},
            dollars_an_hour_for_a_room=played_back.dollars_an_hour_for_a_room,
            words_said=scored.words_said,
            wrong_words=scored.wrong_words,
            missed_words=scored.missed_words,
            extra_words=scored.extra_words,
            misheard_words=scored.misheard_words,
            overheard_copy_words=scored.overheard_copy_words,
            wrong_phone_words=scored.wrong_phone_words,
            largest_place_gap_samples=replayed.largest_place_gap,
            place_gap_warning=replayed.near_the_limit,
            card=played_back.card,
        )


@dataclass(frozen=True)
class Played:
    """How one side played its Test clips: what it `played_with`, as the results file holds it, its `commit` and
    everything besides the audio that changes what the models hear (ADRs 46, 68); each clip's outcome, by its name;
    and every file of its code `loaded` to play them, each by its path in its checkout."""

    played_with: dict[str, object]
    clips: dict[str, ClipResult | Unheard | Unscored]
    loaded: frozenset[str]


# The lock file, by its path in a checkout, which pins every library's version.
LOCK_FILE = "uv.lock"


@dataclass(frozen=True)
class Label:
    """What a side's scores were played with (ADR 72): the contents of every file of its code loaded to play them, by
    its path in the checkout, the lock file's, and the Test clip set's fingerprint. Two labels are equal only when
    every file's contents are, byte for byte."""

    code: dict[str, str]
    lock: str
    test_clip_set: str

    @classmethod
    def of(cls, loaded: Collection[str], code: Mapping[str, bytes], fingerprint: str) -> "Label | None":
        """The label of the files `loaded` of `code`, each file by its path in the checkout, played on the set kept
        under `fingerprint`; None when `code` lacks one of them."""
        if not set(loaded) <= set(code):
            return None
        return cls({path: _contents(code[path]) for path in sorted(loaded)}, _contents(code[LOCK_FILE]), fingerprint)

    def holds_for(self, code: Mapping[str, bytes], fingerprint: str) -> bool:
        """Whether `code`, played on the set kept under `fingerprint`, would play exactly what this label says: the
        same set, the same lock file, and every file it names the same, so the same files are loaded too."""
        return Label.of(self.code, code, fingerprint) == self


def _contents(file: bytes) -> str:
    """A file's contents, as a label holds them."""
    return hashlib.sha256(file).hexdigest()


@dataclass(frozen=True)
class KeptSide:
    """A side an earlier run kept: how it played, and its `label`."""

    played: Played
    label: Label


@dataclass(frozen=True)
class Labelled:
    """A side played in this ask, its scores to keep for later runs by its `label`."""

    label: Label


@dataclass(frozen=True)
class Reused:
    """Main's side shown from a kept side whose `label` holds for main's code now, with nothing played: Main's kept
    scores."""

    label: Label


@dataclass(frozen=True)
class Unlabelled:
    """A side played in this ask whose scores aren't kept: the run named a kind of Card, or a clip wasn't heard."""


@dataclass(frozen=True)
class Edited:
    """A side played in this ask whose scores aren't kept, as a file of its code it loaded, or the lock file, changed
    between the start of the run and the end of its playing."""


# How a side's scores are kept for later runs, as `scores` promises.
type Kept = Labelled | Reused | Unlabelled | Edited


@dataclass(frozen=True)
class Scores:
    """Every side's scores: how each played, by its name, and how each is `kept`."""

    sides: dict[str, Played]
    kept: dict[str, Kept]


@dataclass(frozen=True)
class Unchanged:
    """Nothing was played, as the branch's code would play exactly what a kept side of main's did: nothing the Bench
    plays changed."""


@dataclass(frozen=True)
class Stale:
    """Nothing was played, as some Test clips' Recorded hearings are stale or missing: on each side, by its name, each
    such clip's name with why it is Unheard; none for a side whose hearings are all kept."""

    sides: dict[str, dict[str, Unheard]]


class Side(Protocol):
    """The code one side of a Bench run plays, main's or the branch's, as its `name` says, such as "main"."""

    name: str

    def code(self) -> Mapping[str, bytes]:
        """This side's code as it was when the run started, each file by its path in its checkout: the Python project,
        its lock file and its source. A GPU remaking its Recorded hearings is sent it, and its label is made of it."""
        ...

    def code_now(self) -> Mapping[str, bytes]:
        """This side's code as it is now, as `code` gives it."""
        ...

    def stale(
        self, fingerprint: str, test_clips: Collection[str], card_kind: str | None
    ) -> dict[str, Unheard] | Stopped:
        """Each Test clip named in `test_clips`, of the set kept under `fingerprint`, for which the Home shelf keeps no
        Recorded hearing made as this side's code would hear it, on the kind of Card named `card_kind` when it names
        one: Unheard, saying why, by the clip's name; none when every clip has one. Nothing is played. Stopped when the
        set can't be opened."""
        ...

    def play(self, fingerprint: str, test_clips: Mapping[str, str | None], card_kind: str | None) -> Played | Stopped:
        """What this side played with, and each Test clip named in `test_clips`, of the set kept under `fingerprint`,
        played on this machine from this side's Recorded hearing, made on the kind of Card named `card_kind` when it
        names one, as `replay` picks it, trying first those made on the kind `test_clips` gives the clip, when it
        gives one; and scored by tcpWER against its Answer key (ADR 66), by its name; Unheard, saying why, when it has
        no Recorded hearing that replays; Unscored, saying why, when its Transcript can't be scored, its traceback
        printed; with every file of its code loaded to play them. Stopped when the set can't be opened."""
        ...


def scores(
    sides: Sequence[Side],
    fingerprint: str,
    test_clips: Mapping[str, Collection[str]],
    card_kind: str | None,
    kept: Sequence[KeptSide],
    turn: TurnToPlay,
) -> Scores | Stale | Unchanged | Stopped:
    """Each of `sides`, main's first when it plays, playing the Test clips `test_clips` names for it, by its name, of
    the set kept under `fingerprint`, from hearings on the kind of Card named `card_kind` when it names one, as `Side`
    promises; or, with nothing played, Stale, naming every clip on any side with no Recorded hearing kept. Stopped,
    saying which side, when one can't open the set.

    Every side plays at once (#105). A branch's clip is played from a hearing made on the Card main played it from
    where it has one, so both sides' moves hold one Card's noise (spec #58, story 64): one that first played from
    another Card's is played again, once main's has played, just as when the branch played after main.

    When main's side plays beside a branch and no kind of Card is named, main's is Reused from the first of `kept`,
    newest first, whose label holds for main's code now, with nothing played or looked up for it: Main's kept scores
    (ADR 72). When that label holds for the branch's code too, the answer is Unchanged, and nothing is played or looked
    up on either side. Every side played is Labelled with what it played, unless a kind of Card is named or a clip it
    plays is Unheard; or unless, by the end of its playing, a file its label would hold, or the lock file, isn't as its
    `code` was at the start of the run: Edited.

    Sides are played only in `turn`, taken as `taking` takes it once nothing is Stale or Unchanged, so a run waits for
    every earlier run in its lane on this machine, and held for every side until the answer is given (#117)."""
    reused = None
    main_beside_a_branch = len(sides) == 2
    if card_kind is None and main_beside_a_branch:
        mains, branchs = sides
        reused = next((side for side in kept if side.label.holds_for(mains.code(), fingerprint)), None)
        if reused is not None and reused.label.holds_for(branchs.code(), fingerprint):
            return Unchanged()
    playing = sides[1:] if reused is not None else sides
    stale = _at_once(playing, lambda side: side.stale(fingerprint, test_clips[side.name], card_kind))
    if isinstance(stale, Stopped):
        return stale
    if any(stale.values()):
        return Stale({side.name: {} for side in sides} | stale)
    # Taken once every hearing is found kept, so never while GPUs remake.
    with taking(turn):
        played: dict[str, Played] = {}
        # A branch beside Main's kept scores plays each clip first from a hearing on the Card main's was played from.
        first_on: dict[str, str] = {}
        if reused is not None:
            kept_clips = reused.played.clips
            played[sides[0].name] = Played(
                reused.played.played_with,
                {name: kept_clips[name] for name in test_clips[sides[0].name]},
                reused.played.loaded,
            )
            first_on = {name: outcome.card for name, outcome in kept_clips.items() if isinstance(outcome, ClipResult)}
        played_now = _at_once(
            playing,
            lambda side: side.play(
                fingerprint, {name: first_on.get(name) for name in test_clips[side.name]}, card_kind
            ),
        )
        if isinstance(played_now, Stopped):
            return played_now
        played |= played_now
        mains_name = sides[0].name
        for side in sides[1:]:
            again = {
                name: outcome.card
                for name in test_clips[side.name]
                if isinstance(outcome := played[mains_name].clips.get(name), ClipResult)
                and not (
                    isinstance(theirs := played[side.name].clips[name], ClipResult) and theirs.card == outcome.card
                )
            }
            if again:
                replayed = side.play(fingerprint, again, card_kind)
                assert not isinstance(replayed, Stopped), "the set opened a moment ago"
                before = played[side.name]
                played[side.name] = Played(
                    before.played_with, before.clips | replayed.clips, before.loaded | replayed.loaded
                )
        kept_as: dict[str, Kept] = {
            side.name: _kept_as(side, played[side.name], fingerprint, card_kind) for side in playing
        }
        if reused is not None:
            kept_as[mains_name] = Reused(reused.label)
        return Scores(played, kept_as)


def _kept_as(side: Side, played: Played, fingerprint: str, card_kind: str | None) -> Labelled | Unlabelled | Edited:
    """How `side`, which `played` on the set kept under `fingerprint`, on the kind of Card named `card_kind` if any,
    is kept, as `scores` promises."""
    unheard = any(isinstance(outcome, Unheard) for outcome in played.clips.values())
    if card_kind is not None or unheard:
        return Unlabelled()
    # Replaying's own modules are always loaded, so a side that played loaded some file; a label of none would hold
    # for any code with the same lock file.
    assert played.loaded, f"{side.name} played having loaded no file of its code"
    label = Label.of(played.loaded, side.code(), fingerprint)
    # Every file a side loaded is in its checkout, whose code was read whole at the start of the run.
    assert label is not None, sorted(played.loaded - set(side.code()))
    if not label.holds_for(side.code_now(), fingerprint):
        return Edited()
    return Labelled(label)


def _at_once[T](sides: Sequence[Side], ask: Callable[[Side], T | Stopped]) -> dict[str, T] | Stopped:
    """What `ask` answers for each of `sides`, all asked at once, by the side's name; Stopped, saying which side, when
    one can't open the set."""
    with ThreadPoolExecutor(len(sides)) as sides_at_once:
        asking = {side.name: sides_at_once.submit(ask, side) for side in sides}
    answers = {}
    for side_name, answering in asking.items():
        if isinstance(answer := answering.result(), Stopped):
            return Stopped(f"{side_name} can't be played: {answer.reason}")
        answers[side_name] = answer
    return answers


def written(answer: Played | dict[str, Unheard]) -> str:
    """One side's answer, as one side hands it to the Bench run that asked: how it played, or which of its Test clips'
    hearings are stale, as `Side` promises; `read_played` or `read_stale` reads it back."""
    if not isinstance(answer, Played):
        return json.dumps({"stale": {name: unheard.why for name, unheard in answer.items()}})
    return json.dumps(
        {
            "played_with": answer.played_with,
            "loaded": sorted(answer.loaded),
            "clips": {
                name: {"scored": asdict(outcome)}
                if isinstance(outcome, ClipResult)
                else {"unheard" if isinstance(outcome, Unheard) else "unscored": outcome.why}
                for name, outcome in answer.clips.items()
            },
        }
    )


def lacking(text: str, measures: Collection[str]) -> str:
    """A side's answer that `written` wrote, as code that doesn't have the measures named in `measures` would write it:
    each scored clip lacks them and the counts behind them."""
    assert set(measures) <= set(MEASURES), sorted(set(measures) - set(MEASURES))
    answer = json.loads(text)
    for outcome in answer.get("clips", {}).values():
        for measure in measures:
            for field in _fields_of(measure):
                outcome.get("scored", {}).pop(field, None)
    return json.dumps(answer)


# Everything a ClipResult holds that a side writes of it, by its name.
_WRITTEN_FIELDS = frozenset(field.name for field in fields(ClipResult)) - {"not_measured"}


class Unreadable(Exception):
    """A side's scores were written without what this code must read in them, as a Test clip's name or Card, so they
    can't be read at all (ADR 75)."""


def _read_clip(written: Mapping[str, Any]) -> ClipResult:
    """A scored Test clip's result, from what `written` wrote of it, by any version of this code (ADR 75): each measure
    it lacks, or a count behind it, or names not measured, is not measured; whatever this code doesn't know is left
    out. Raises Unreadable when it lacks anything else a result holds."""
    listed = written.get("not_measured", ())
    unmeasured = tuple(
        measure for measure in MEASURES if measure in listed or not set(_fields_of(measure)) <= written.keys()
    )
    known = {key: value for key, value in written.items() if key in _WRITTEN_FIELDS}
    known |= dict.fromkeys(field for measure in unmeasured for field in _fields_of(measure))
    if missing := _WRITTEN_FIELDS - known.keys():
        raise Unreadable(f"a Test clip's result without {sorted(missing)}")
    return ClipResult(**known, not_measured=unmeasured)


def measuring_too(text: str, measures: Collection[str]) -> str:
    """A side's answer that `written` wrote, as code that has the measures named in `measures` as well, which this
    code doesn't know, would write it: each scored clip has them too."""
    assert not _WRITTEN_FIELDS & set(measures), sorted(_WRITTEN_FIELDS & set(measures))
    answer = json.loads(text)
    for outcome in answer.get("clips", {}).values():
        if "scored" in outcome:
            # Any value will do: this code never reads it.
            outcome["scored"] |= dict.fromkeys(measures, 0.5)
    return json.dumps(answer)


def read_stale(text: str) -> dict[str, Unheard]:
    """One side's answer to which of its Test clips' hearings are stale, from what `written` wrote."""
    return {name: Unheard(why) for name, why in json.loads(text)["stale"].items()}


def read_played(text: str) -> Played:
    """How one side played, from what `written` wrote."""
    kept = json.loads(text)
    played: dict[str, ClipResult | Unheard | Unscored] = {}
    for name, outcome in kept["clips"].items():
        match outcome:
            case {"scored": measures}:
                played[name] = _read_clip(measures)
            case {"unheard": why}:
                played[name] = Unheard(why)
            case {"unscored": why}:
                played[name] = Unscored(why)
            case _:
                raise AssertionError(f"{name} was written as no side writes: {outcome}")
    return Played(kept["played_with"], played, frozenset(kept["loaded"]))


@dataclass(frozen=True)
class ScenarioResult:
    """One Scenario's measures, each the mean of its scored clips' so every clip weighs the same, or None when no
    clip was scored, as the results file holds them: tcpWER, greedy tcORC-WER (ADR 71) and the wrong person's share,
    and the shares of the words said that were missed, extra, Overheard copies within extra, misheard, and taken from a
    Phone other than the one that heard whoever said them best; speed's median and 90th percentile, each the mean of
    the clips with any right words, or None when none had any; what a room of ROOM_PHONES Phones costs an hour, the
    mean of the clips whose hearings say, or None when none does; the Overheard copies counted over the clips, or
    None when none counted them; and each scored clip's."""

    scenario: str
    tcpwer: float | None
    greedy_tcorc_wer: float | None
    wrong_person: float | None
    missed: float | None
    extra: float | None
    misheard: float | None
    overheard_copies: float | None
    wrong_phone: float | None
    speed_median_s: float | None
    speed_90th_percentile_s: float | None
    dollars_an_hour_for_a_room: float | None
    overheard_copy_words: int | None
    test_clips: list[ClipResult]

    @classmethod
    def of(cls, scenario: str, clips: list[ClipResult]) -> "ScenarioResult":
        """Scenario `scenario`'s measures from its `clips`'."""
        copies = [clip.overheard_copy_words for clip in clips if clip.overheard_copy_words is not None]
        return cls(
            scenario=scenario,
            **{measure: _mean_of(measure, clips) for measure in MEASURES},
            overheard_copy_words=sum(copies) if copies else None,
            test_clips=clips,
        )


def _mean_of(measure: str, clips: list[ClipResult]) -> float | None:
    """The mean of `measure` over the `clips` that have it, or None when none has."""
    there = [value for clip in clips if (value := getattr(clip, measure)) is not None]
    return statistics.mean(there) if there else None


def not_measured(outcomes: Iterable[ClipResult | Unheard | Unscored]) -> list[str]:
    """Each measure the code that played `outcomes`, one side's, doesn't have yet, as its scored clips say, in the
    order of `MEASURES` (ADR 75)."""
    missing = {measure for outcome in outcomes if isinstance(outcome, ClipResult) for measure in outcome.not_measured}
    return [measure for measure in MEASURES if measure in missing]


def clip_as_results(clip: ClipResult) -> dict[str, object]:
    """One Test clip's measures as a results file holds them, each one its side's code doesn't have yet, and each
    count behind it, as null (ADR 75)."""
    return {key: value for key, value in asdict(clip).items() if key != "not_measured"}


def scores_as_results(scenarios: Sequence[ScenarioResult]) -> dict[str, object]:
    """A side's scores on `scenarios`, as the results file holds them for the branch, which `read_kept` reads: each
    Scenario's measures, and each of its clips' as `clip_as_results` writes them."""
    return {
        "scenarios": [
            {**asdict(scenario), "test_clips": [clip_as_results(clip) for clip in scenario.test_clips]}
            for scenario in scenarios
        ]
    }


def mains_scores_as_results(scenarios: Sequence[ScenarioResult]) -> dict[str, object]:
    """Main's scores on `scenarios`, as `scores_as_results` writes a side's, and each measure main's code doesn't have
    yet, as `not_measured` lists them (ADR 75)."""
    return scores_as_results(scenarios) | {
        "not_measured": not_measured(clip for scenario in scenarios for clip in scenario.test_clips)
    }


def _read_scores(side: Mapping[str, Any]) -> dict[str, ClipResult]:
    """Each scored clip's result, by its name, from a side's scores as `scores_as_results` or
    `mains_scores_as_results` wrote them, by any version of this code, as `_read_clip` reads each; raises Unreadable
    when they lack their Scenarios or clips, or list what wasn't measured as no side writes it."""
    match side:
        # Older results files lack a measure rather than name it, so a null speed in them is one with no word right.
        case {"not_measured": list(names)} if all(isinstance(name, str) for name in names):
            listed = {"not_measured": names}
        case {"not_measured": written_as}:
            raise Unreadable(f"a side's scores listing what wasn't measured as {written_as!r}")
        case _:
            listed = {}
    match side:
        case {"scenarios": list(scenarios)}:
            pass
        case _:
            raise Unreadable("a side's scores without their Scenarios")
    read = {}
    for scenario in scenarios:
        match scenario:
            case {"test_clips": list(clips)}:
                pass
            case _:
                raise Unreadable("a Scenario's scores without their clips")
        for clip in clips:
            match clip:
                case {"name": str(clip_name)}:
                    read[clip_name] = _read_clip(clip | listed)
                case _:
                    raise Unreadable(f"a Test clip's result written as {clip!r}")
    return read


def read_kept(results_files: Iterable[bytes]) -> list[KeptSide]:
    """Every side kept by a run whose results file is one of `results_files`, main's or a branch's, newest first: how
    each played, as its results file holds it, read as `read_played` reads a side's answer (ADR 75), and its label. A
    results file that can't be read, as what isn't valid text or lacks what a results file must hold, holds none."""
    kept: list[tuple[str, list[KeptSide]]] = []
    for results_file in results_files:
        # Whatever older code, or a branch never merged, wrote: a run never stops for it (ADR 75). A ValueError is
        # what isn't valid text or JSON.
        try:
            kept.append(_kept_by(json.loads(results_file)))
        except (ValueError, Unreadable):
            continue
    return [side for _, sides in sorted(kept, key=lambda run: run[0], reverse=True) for side in sides]


def _kept_by(results: Any) -> tuple[str, list[KeptSide]]:
    """When the run whose results file holds `results` ran, and every side it kept, as `read_kept` reads them; raises
    Unreadable when `results` lacks what a results file must hold."""
    match results:
        case {"ran_at": str(ran_at)}:
            pass
        case _:
            raise Unreadable("no time the run ran at")
    kept = []
    # A run's own side is its branch's, at the top of its results file, and main's beside it.
    for name, side in ((results.get("branch"), results), ("main", results.get("main"))):
        match side:
            case None:
                continue
            # Older results files, from before labels, kept no side.
            case dict() if side.get("label") is None:
                continue
            case {
                "label": {"code": dict(code), "lock": str(lock), "test_clip_set": str(test_clip_set)},
                "played_with": dict(played_with),
            }:
                label = Label(code, lock, test_clip_set)
            case _:
                raise Unreadable(f"{name}'s side without its label")
        clips: dict[str, ClipResult | Unheard | Unscored] = dict(_read_scores(side))
        # A kept side has no clip unheard, so every clip it didn't score is a Bench bug's.
        match results:
            case {"not_scored": list(not_scored)}:
                pass
            case _:
                raise Unreadable("no list of the clips not scored")
        for clip in not_scored:
            match clip:
                case {"side": str(side_name), "name": str(clip_name), "why": str(why)}:
                    if side_name == name:
                        clips[clip_name] = Unscored(why)
                case _:
                    raise Unreadable(f"a clip not scored, written as {clip!r}")
        played_with = {key: value for key, value in played_with.items() if key != "cards"}
        kept.append(KeptSide(Played(played_with, clips, frozenset(label.code)), label))
    return ran_at, kept


class SideHere:
    """A side named `name` played by the code of this process, of the commit named `commit`, on `scenarios`, from the
    Recorded hearings on `shelf` made by a Listener whose models are at `builds`, keeping its copies of Test clip sets
    in `local_copies`."""

    def __init__(
        self,
        name: str,
        commit: str,
        scenarios: Sequence[Recipe],
        shelf: HomeShelf,
        local_copies: Path,
        builds: tuple[str, ...],
    ) -> None:
        self.name = name
        self.builds = builds
        self._commit = commit
        self._scenarios = scenarios
        self._shelf = shelf
        self._local_copies = local_copies

    def stale(
        self, fingerprint: str, test_clips: Collection[str], card_kind: str | None
    ) -> dict[str, Unheard] | Stopped:
        opened = open_test_clip_set(self._scenarios, fingerprint, self._shelf, self._local_copies)
        if isinstance(opened, Stopped):
            return opened
        clips = [clip for clip in opened.test_clips if clip.name in test_clips]
        # Each clip's hearings are looked up on the Home shelf at once, as the set's files are fetched.
        with ThreadPoolExecutor(FETCHES_AT_ONCE) as looking_up:
            outcomes = looking_up.map(lambda clip: unkept(clip, self.builds, self._shelf, card_kind), clips)
            return {clip.name: unheard for clip, unheard in zip(clips, outcomes, strict=True) if unheard is not None}

    def play(self, fingerprint: str, test_clips: Mapping[str, str | None], card_kind: str | None) -> Played | Stopped:
        opened = open_test_clip_set(self._scenarios, fingerprint, self._shelf, self._local_copies)
        if isinstance(opened, Stopped):
            return opened
        round_trips = {recipe.scenario: recipe.timing_check_round_trip_seconds for recipe in self._scenarios}
        clips = [clip for clip in opened.test_clips if clip.name in test_clips]
        played = {}
        # The modules this process imported count too: values it hands its clip players, as the Listener's builds
        # and the Scenarios' round trips, come from files they may never load.
        loaded = modules_loaded()
        if clips:
            # Each clip plays in a process of its own, so clips play on all the Mac's cores at once (#105). The end of
            # a pipe this process holds closes however it ends, even killed outright, so its clip players end with it
            # rather than wait forever for clips (#141).
            side_alive, held_by_side = _CLIP_PLAYERS_START.Pipe(duplex=False)
            with (
                closing(side_alive),
                closing(held_by_side),
                ProcessPoolExecutor(
                    min(_CLIP_PLAYERS_EACH, len(clips)), _CLIP_PLAYERS_START, _start_playing, (self._shelf, side_alive)
                ) as players,
            ):
                outcomes = players.map(
                    _clip_played,
                    clips,
                    [self.builds] * len(clips),
                    [round_trips[clip.scenario] for clip in clips],
                    [card_kind] * len(clips),
                    [test_clips[clip.name] for clip in clips],
                )
                for clip, (outcome, loaded_there) in zip(clips, outcomes, strict=True):
                    played[clip.name] = outcome
                    loaded |= loaded_there
        return Played({"commit": self._commit, **asdict(heard_with(self.builds))}, played, loaded)


# How many Test clips one side plays at once; both sides of a run on a branch play at once, so it plays twice as many.
# On the owner's Mac (M1, 8 GB), both sides' 180 clips took 12.0 min with 4 each and 13.5 min with 3; the Mac's memory,
# about 700 MB a clip, is what holds it back, so 8 at once already reach into swap (#105;
# docs/research/the-bench-on-the-macs-cores.md).
_CLIP_PLAYERS_EACH = 4
# Each clip player is started as a copy of one process that has already loaded the code a clip is played by, so a
# side starts its players in a moment rather than each loading the code afresh.
_CLIP_PLAYERS_START = multiprocessing.get_context("forkserver")
_CLIP_PLAYERS_START.set_forkserver_preload([__name__])
# The Home shelf a clip player fetches Recorded hearings from, handed to it as it starts.
_shelf: HomeShelf


def _start_playing(shelf: HomeShelf, side_alive: Connection) -> None:
    """Readies a clip player to play clips from Recorded hearings on `shelf` for the side that holds the other end of
    `side_alive`, and to end itself once that side has ended, whether between clips or in the middle of one."""
    global _shelf
    _shelf = shelf
    threading.Thread(target=_end_with, args=(side_alive,), daemon=True).start()
    # The clip players already fill the Mac's cores, so each plays on one.
    torch.set_num_threads(1)


def _end_with(side_alive: Connection) -> None:
    """Ends this clip player once the side holding the other end of `side_alive` has closed it, as its process does
    however it ends. The side never writes to it, so the wait ending any other way is a bug; that too ends the clip
    player, which breaks the side's pool of clip players and so fails its play rather than leave the player unwatched."""
    try:
        side_alive.recv_bytes()
    finally:
        os._exit(1)


def _clip_played(
    clip: TestClip, builds: tuple[str, ...], round_trip_seconds: Span, card_kind: str | None, first_on: str | None
) -> tuple[ClipResult | Unheard | Unscored, frozenset[str]]:
    """`clip` played in a clip player from its Recorded hearing, as `SideHere.play` promises, and every file of
    Voicewell's code the clip player has loaded once it has."""
    return _outcome(clip, builds, round_trip_seconds, card_kind, first_on), files_loaded()


def _outcome(
    clip: TestClip, builds: tuple[str, ...], round_trip_seconds: Span, card_kind: str | None, first_on: str | None
) -> ClipResult | Unheard | Unscored:
    """`clip` played in a clip player from its Recorded hearing, as `SideHere.play` promises."""
    match replay(clip, builds, round_trip_seconds, _shelf, card_kind, first_on):
        case Unheard() as unheard:
            return unheard
        case PlayedBack(transcript, phones=phones) as played_back:
            try:
                scored = score(transcript, clip.answer_key, clip.heard_best(phones))
            # Rather than lose the run's other scores and what its remake cost (ADR 71).
            except Exception as failure:  # noqa: BLE001 - a clip that can't be scored, for whatever reason.
                traceback.print_exc()
                return Unscored(f"{clip.name}'s Transcript couldn't be scored ({failure})")
            return ClipResult.of(clip.name, scored, played_back)
