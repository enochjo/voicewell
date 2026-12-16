"""The Translation benchmark: utterances picked at random across the Test meetings said in the plan's spoken language,
the stretches around them played through Bubbles translated live into its Reading language, and every utterance played
scored by rule and by the Quality estimator, with no Opus and no judge. A plan sets only its labels and how many
utterances: hearing's mistakes are made up at real hearing's rates, and every random choice starts from one fixed seed."""

import math
import random
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import ClassVar

from voicewell.benchmark.language_material import BenchmarkMaterial
from voicewell.benchmark.mac import Mac
from voicewell.benchmark.remembered import kept_replies
from voicewell.benchmark.plan import BenchmarkPlan, Picked, PickedFrom
from voicewell.benchmark.planned_benchmark import Expected, PlayedSide
from voicewell.benchmark.stopped import Stopped
from voicewell.benchmark.viewer_file import VIEWER_FILE, ViewerTranslationSide, written
from voicewell.benchmark.translation.labels import labels_of, meaning_labels
from voicewell.benchmark.translation.quality_estimator import QualityEstimator
from voicewell.benchmark.translation.results import side_results, stretches_of, viewed_stretches
from voicewell.benchmark.translation.mistakes import REAL_HEARING
from voicewell.benchmark.translation.playing import played
from voicewell.benchmark.translation.remembered_estimates import RememberedEstimates
from voicewell.benchmark.translation.stretches import Stretch, stretches
from voicewell.benchmark.translation.transcripts import read_meetings
from voicewell.bubbles.translator import Ask, Translator
from voicewell.bubbles.translator.replay import Replay

# What utterances are picked by, so every reading of a plan picks the same.
PICKING_SEED = 7


@dataclass(frozen=True)
class Translation:
    """The Translation benchmark, playing with: the Benchmark's material, holding each spoken language's Test meetings and
    meaning labels, the translator translating live as in a session, its replies remembered on the Mac by each
    Translation request whole as `sent` says it, and the Quality estimator."""

    name: ClassVar[str] = "translation"
    picked_from: ClassVar[PickedFrom] = PickedFrom("Meeting", "the order begun")

    material: BenchmarkMaterial
    translator: Translator
    sent: Callable[[Ask], str]
    quality_estimator: QualityEstimator

    def picked(self, plan: BenchmarkPlan, mac: Mac) -> tuple[Picked, ...]:
        """The plan's own pick when it still fits; else `utterances` utterances picked at random, from the fixed seed,
        across its spoken language's Test meetings. Raises Stopped when it has no meetings or labels, or the Stock is short."""
        spoken = plan.languages.spoken
        said = self.material.test_meetings(spoken)
        labelled = meaning_labels(self.material.labels_file(spoken), said.names, spoken, "nothing was picked")
        meetings = read_meetings(mac.benchmark_folder, said.source, said.spoken, said.names)
        matching = {meeting.name: plan.carried_by(labels_of(meeting, labelled)) for meeting in meetings}
        if (again := plan.picked_again(matching)) is not None:
            return again
        every = [(meeting.name, number) for meeting in meetings for number in sorted(matching[meeting.name])]
        if len(every) < plan.utterances:
            raise Stopped(_short(plan, len(every), len(meetings)))
        chosen = set(random.Random(PICKING_SEED).sample(every, plan.utterances))
        return tuple(
            Picked(meeting.name, utterances)
            for meeting in meetings
            if (
                utterances := tuple(
                    number for name, number in every if name == meeting.name and (name, number) in chosen
                )
            )
        )

    def prepared(self, plan: BenchmarkPlan, chosen: Sequence[Picked], mac: Mac) -> Expected:
        """Nothing to ready, and no time foretold: a reading takes about a minute."""
        return Expected(None, None)

    def played(self, plan: BenchmarkPlan, chosen: Sequence[Picked], mac: Mac, started: datetime) -> PlayedSide:
        """The stretches around the picked utterances played, then each Clause scored: each Metric, beside each stretch's
        raw values. Raises Stopped, in one line, when the Quality estimator can't be loaded or playing never ends."""
        played_from = self._stretches(plan, chosen, mac)
        asking = Replay(self.translator, self.sent, kept_replies(mac.remembered_replies))
        reading = plan.languages.reading
        assert reading is not None, "a Translation plan names a Language pair"
        plays = played(played_from, plan.languages.spoken, reading, asking, REAL_HEARING)
        estimating = RememberedEstimates(self.quality_estimator, mac.remembered_estimates)
        results = side_results(plays, asking, estimating)
        viewed = ViewerTranslationSide(
            plan.name,
            started.isoformat(),
            viewed_stretches(plays, stretches_of(results), plan.languages.spoken, reading),
        )
        return PlayedSide(results, {VIEWER_FILE: written(viewed)})

    def _stretches(self, plan: BenchmarkPlan, chosen: Sequence[Picked], mac: Mac) -> list[Stretch]:
        meetings_said = self.material.test_meetings(plan.languages.spoken)
        names = tuple(name for name in meetings_said.names if name in {each.name for each in chosen})
        meetings = {
            meeting.name: meeting
            for meeting in read_meetings(mac.benchmark_folder, meetings_said.source, meetings_said.spoken, names)
        }
        return [stretch for each in chosen for stretch in stretches(meetings[each.name], each.utterances)]


def _short(plan: BenchmarkPlan, found: int, meetings: int) -> str:
    """One line: how many utterances to pick the Test meetings hold, and how many Test meetings would make up the
    plan's."""
    carrying = (
        f"Only {found} utterances in the {meetings} Test meetings carry {' + '.join(plan.labels)}, short of "
        f"{plan.utterances}"
    )
    if not found:
        return f"{carrying}; no number of Test meetings would make {plan.utterances}."
    needed = math.ceil(plan.utterances * meetings / found)
    return f"{carrying}; at that rate {plan.utterances} would take {needed} Test meetings."
