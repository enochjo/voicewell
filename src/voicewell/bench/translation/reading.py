"""The Translation route: picking Moments at random across the Test meetings, playing the stretches around them
through Bubbles translated live, and judging the picked Moments, and as many plain turns played beside them, by
meaning against the answer sheet."""

import asyncio
import json
import math
import random
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, ClassVar

from voicewell.bench.mac import Mac
from voicewell.bench.plan import PLAIN, PLAIN_ROW, BenchPlan, Picked, PickedFrom
from voicewell.bench.route import Expected, PlayedSide, playing_seconds
from voicewell.bench.stopped import Stopped
from voicewell.bench.translation.answer_sheet import SheetTurn, kept_answer_sheet
from voicewell.bench.translation.dials import dials_set
from voicewell.bench.translation.judging import ToJudge, judged, judging_seconds
from voicewell.bench.translation.kept_labels import KeptLabels
from voicewell.bench.translation.labels import labels_of, meaning_labels
from voicewell.bench.translation.measures import OFFERED, RowMeasure, SideMeasure, WholeSide
from voicewell.bench.translation.mistakes import Mistakes, Tally
from voicewell.bench.translation.opus_forms import OpusForms
from voicewell.bench.translation.playing import AT_ONCE as PLAYED_AT_ONCE
from voicewell.bench.translation.playing import played
from voicewell.bench.translation.stretches import Stretch, bubble_closed_at, stretches
from voicewell.bench.translation.transcripts import read_meetings
from voicewell.bubbles.translator import Translator
from voicewell.claude_code import ClaudeCode
from voicewell.played_table import timed_on

# A plain turn judged beside the picked Moments has at least this much of its stretch played before it, so the
# translator remembers as much as it would live. Guessed.
_PLAYED_BEFORE_SECONDS = 60.0
# Real seconds a second of transcript takes to play, its clock pausing while Haiku answers: 35 min for a 2,035 s stretch.
_SECONDS_A_PLAYED_SECOND = 35 * 60 / 2035


@dataclass(frozen=True)
class Translation:
    """The Translation route, playing with: the Test meetings by AMI's names, the translator translating live as in a
    session, the way to the Judge, and the meaning labels file."""

    name: ClassVar[str] = "translation"
    picked_from: ClassVar[PickedFrom] = PickedFrom("Meeting", "the order begun")
    # A side translates live and is judged afresh, so reads a little differently each time.
    replays_recordings: ClassVar[bool] = False

    meetings: tuple[str, ...]
    translator: Translator
    claude_code: ClaudeCode
    labels_file: Path

    def picked(self, plan: BenchPlan, mac: Mac) -> tuple[Picked, ...]:
        """The plan's own pick when it still fits; else `moments` Moments picked at random, seeded by the plan, across
        the Test meetings. Raises Stopped when the Stock is short."""
        labelled = meaning_labels(self.labels_file, self.meetings, "nothing was picked")
        meetings = read_meetings(mac.bench_folder, self.meetings)
        matching = {meeting.name: plan.carried_by(labels_of(meeting, labelled)) for meeting in meetings}
        if (again := plan.picked_again(matching)) is not None:
            return again
        every = [(meeting.name, number) for meeting in meetings for number in sorted(matching[meeting.name])]
        if len(every) < plan.moments:
            raise Stopped(_short(plan, len(every), len(meetings)))
        chosen = set(random.Random(dials_set(plan.dials)["random_seed"]).sample(every, plan.moments))
        return tuple(
            Picked(meeting.name, turns)
            for meeting in meetings
            if (turns := tuple(number for name, number in every if name == meeting.name and (name, number) in chosen))
        )

    def prepared(self, plan: BenchPlan, chosen: Sequence[Picked], mac: Mac) -> Expected:
        """What playing `chosen` is expected to take, warning when the plan sets no seed. Raises Stopped, playing
        nothing, when a picked meeting's answer sheet isn't made or the Judge isn't on the subscription."""
        sheets = [_sheet(mac, each.name) for each in chosen]
        asyncio.run(OpusForms(self.claude_code).stop_unless_through_the_subscription("nothing played"))
        played_from = self._stretches(chosen, mac)
        lengths = [stretch.end_s - stretch.start_s for stretch in played_from]
        # Stretches play a few at once; the Moments' clauses, and about as many plain turns', are then judged.
        playing = playing_seconds(lengths, PLAYED_AT_ONCE, _SECONDS_A_PLAYED_SECOND)
        clauses = 2 * sum(
            len(sheet[turn].clauses) for sheet, each in zip(sheets, chosen, strict=True) for turn in each.turns
        )
        a_side = round((playing + judging_seconds(clauses)) / 60)
        befores = self.repeats(plan)
        said = (
            f"Expected: {sum(lengths) / 60:.1f} min of transcript in {len(played_from)} "
            f"stretch{'es' * (len(played_from) != 1)} from {len(chosen)} meeting{'s' * (len(chosen) != 1)}, played "
            f"through Haiku and judged by Opus, about {a_side} min a side; before plays "
            f"{'once' if befores == 1 else f'{befores} times'}, so about {(befores + 1) * a_side} min in all."
        )
        if dials_set(plan.dials)["random_seed"] is not None:
            return Expected(said, None)
        return Expected(
            said,
            "The plan sets no random_seed, so before and after get different made-up mistakes: it plays anyway. "
            "Set random_seed to give them the same.",
        )

    def repeats(self, plan: BenchPlan) -> int:
        """As many as the plan's repeats dial, so a change can be told from the translator's and the Judge's wobble."""
        return int(dials_set(plan.dials)["repeats"] or 1)

    def unheard(self, chosen: Sequence[Picked], mac: Mac) -> list[str]:
        """None: a meeting's words are played as transcribed, never heard."""
        return []

    def played(self, plan: BenchPlan, chosen: Sequence[Picked], mac: Mac, started: datetime) -> PlayedSide:
        """The stretches around the picked Moments played, and the picked Moments and as many plain turns beside them
        judged: results by row, and of the whole side. Raises Stopped when the Judge never answers a batch whole."""
        played_from = self._stretches(chosen, mac)
        sheets = {each.name: _sheet(mac, each.name) for each in chosen}
        picked_turns = {(each.name, turn) for each in chosen for turn in each.turns}
        labelled = meaning_labels(self.labels_file, tuple(sheets), "nothing was played")
        control = _control(plan, chosen, played_from, picked_turns, labelled) if plan.plain_beside else []
        plays = played(played_from, timed_on(mac.clock, self.translator), Mistakes.set_by(dials_set(plan.dials)))
        by_turn = {(play.stretch.meeting.name, number): play for play in plays for number in play.stretch.played}
        rows = [(plan.picked_row, sorted(picked_turns))]
        if control:
            rows.append((PLAIN_ROW, control))
        forms = OpusForms(self.claude_code)
        to_judge = [ToJudge(by_turn[turn], turn[1], sheets[turn[0]][turn[1]]) for _, turns in rows for turn in turns]
        judged_turns = iter(judged(to_judge, forms))
        whole = WholeSide(
            sum(stretch.end_s - stretch.start_s for stretch in played_from),
            sum(play.asks for play in plays),
            sum(play.unseen for play in plays),
            forms.asks,
            forms.dollars,
        )
        row_measures = {name: measure for name, measure in OFFERED.items() if isinstance(measure, RowMeasure)}
        side_measures = {name: measure for name, measure in OFFERED.items() if isinstance(measure, SideMeasure)}
        made_up = Tally()
        for play in plays:
            made_up.add(play.mistakes)
        results: dict[str, Any] = {
            "stretches": [
                {
                    "meeting": stretch.meeting.name,
                    "from_s": round(stretch.start_s, 2),
                    "to_s": round(stretch.end_s, 2),
                    "moments": len(stretch.moments),
                }
                for stretch in played_from
            ],
            "Made-up hearing": made_up.figures(),
            "rows": [],
        }
        for name, turns in rows:
            row = [next(judged_turns) for _ in turns]
            figures: dict[str, Any] = {
                "row": name,
                "turns": len(row),
                "clauses": sum(len(turn.clauses) for turn in row),
            }
            results["rows"].append(figures | plan.measures_shown(row_measures, row))
        return PlayedSide(results | plan.measures_shown(side_measures, whole), {})

    def _stretches(self, chosen: Sequence[Picked], mac: Mac) -> list[Stretch]:
        names = tuple(name for name in self.meetings if name in {each.name for each in chosen})
        meetings = {meeting.name: meeting for meeting in read_meetings(mac.bench_folder, names)}
        return [stretch for each in chosen for stretch in stretches(meetings[each.name], each.turns)]


def _short(plan: BenchPlan, found: int, meetings: int) -> str:
    """One line: how many Moments the Test meetings hold, and how many Test meetings would make up the plan's."""
    carrying = (
        f"Only {found} Moments in the {meetings} Test meetings carry {' + '.join(plan.labels)}, short of {plan.moments}"
    )
    if not found:
        return f"{carrying}; no number of Test meetings would make {plan.moments}."
    return f"{carrying}; at that rate {plan.moments} would take {math.ceil(plan.moments * meetings / found)} Test meetings."


def _sheet(mac: Mac, meeting: str) -> tuple[SheetTurn, ...]:
    sheet = kept_answer_sheet(mac.shelf, meeting)
    if sheet is None:
        raise Stopped(
            f"The answer sheet isn't made for {meeting}, so nothing played: make it with scripts/bench answer-sheet."
        )
    return sheet


def _control(
    plan: BenchPlan,
    chosen: Sequence[Picked],
    played_from: Sequence[Stretch],
    picked_turns: set[tuple[str, int]],
    labelled: KeptLabels,
) -> list[tuple[str, int]]:
    """As many plain turns as picked Moments, or every one there is if fewer, drawn at random, seeded by the plan and
    its pick, from the stretches played, each with enough played before it and its Bubble closed within its stretch."""
    plain = []
    for stretch in played_from:
        labels = labels_of(stretch.meeting, labelled)
        plain += [
            (stretch.meeting.name, number)
            for number in stretch.played
            if labels[number] == {PLAIN}
            and (stretch.meeting.name, number) not in picked_turns
            and stretch.meeting.turns[number].start_s - stretch.start_s >= _PLAYED_BEFORE_SECONDS
            and bubble_closed_at(stretch.meeting, number) <= stretch.end_s
        ]
    seed = json.dumps([dials_set(plan.dials)["random_seed"], [[each.name, each.turns] for each in chosen]])
    count = min(len(picked_turns), len(plain))
    return sorted(random.Random(seed).sample(plain, count))
