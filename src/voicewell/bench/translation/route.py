"""The Translation route: picking Moments at random across the Test meetings said in the plan's spoken language,
playing the stretches around them through Bubbles translated live into its Reading language, and scoring every turn played by rule and by the Meaning scorer, with no Opus and no
judge. A plan sets nothing more than its labels and how many Moments: hearing's mistakes are made up at real hearing's
rates, and every random choice starts from one fixed seed."""

import math
import random
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import ClassVar

from voicewell.bench.language_material import BenchMaterial
from voicewell.bench.mac import Mac
from voicewell.bench.remembered import kept_replies
from voicewell.bench.plan import BenchPlan, Picked, PickedFrom
from voicewell.bench.route import Expected, PlayedSide
from voicewell.bench.stopped import Stopped
from voicewell.bench.watching_file import WATCHING_FILE, WatchedTranslationSide, written
from voicewell.bench.translation.labels import labels_of, meaning_labels
from voicewell.bench.translation.meaning_scorer import MeaningScorer
from voicewell.bench.translation.results import side_results, stretches_of, watched_stretches
from voicewell.bench.translation.mistakes import REAL_HEARING
from voicewell.bench.translation.playing import played
from voicewell.bench.translation.remembered_scores import RememberedScores
from voicewell.bench.translation.stretches import Stretch, stretches
from voicewell.bench.translation.transcripts import read_meetings
from voicewell.bubbles.translator import Ask, Translator
from voicewell.bubbles.translator.replay import Replay

# What Moments are picked by, so every reading of a plan picks the same.
PICKING_SEED = 7


@dataclass(frozen=True)
class Translation:
    """The Translation route, playing with: the Bench material, holding each spoken language's Test meetings and
    meaning labels, the translator translating live as in a session, its replies remembered on the Mac by each
    Translation ask whole as `sent` says it, and the Meaning scorer."""

    name: ClassVar[str] = "translation"
    picked_from: ClassVar[PickedFrom] = PickedFrom("Meeting", "the order begun")
    # A side plays transcripts, never heard.
    replays_recordings: ClassVar[bool] = False

    material: BenchMaterial
    translator: Translator
    sent: Callable[[Ask], str]
    meaning_scorer: MeaningScorer

    def picked(self, plan: BenchPlan, mac: Mac) -> tuple[Picked, ...]:
        """The plan's own pick when it still fits; else `moments` Moments picked at random, from the fixed seed, across
        its spoken language's Test meetings. Raises Stopped when it has no meetings or labels, or the Stock is short."""
        spoken = plan.languages.spoken
        said = self.material.test_meetings(spoken)
        labelled = meaning_labels(self.material.labels_file(spoken), said.names, spoken, "nothing was picked")
        meetings = read_meetings(mac.bench_folder, said.source, said.spoken, said.names)
        matching = {meeting.name: plan.carried_by(labels_of(meeting, labelled)) for meeting in meetings}
        if (again := plan.picked_again(matching)) is not None:
            return again
        every = [(meeting.name, number) for meeting in meetings for number in sorted(matching[meeting.name])]
        if len(every) < plan.moments:
            raise Stopped(_short(plan, len(every), len(meetings)))
        chosen = set(random.Random(PICKING_SEED).sample(every, plan.moments))
        return tuple(
            Picked(meeting.name, turns)
            for meeting in meetings
            if (turns := tuple(number for name, number in every if name == meeting.name and (name, number) in chosen))
        )

    def prepared(self, plan: BenchPlan, chosen: Sequence[Picked], mac: Mac) -> Expected:
        """Nothing to ready, and no time foretold: a reading takes about a minute."""
        return Expected(None, None)

    def repeats(self, plan: BenchPlan) -> int:
        """Once."""
        return 1

    def lacked_by(self, material: BenchMaterial, plan: BenchPlan, chosen: Sequence[Picked], mac: Mac) -> bool:
        """Never: code with a language's Test meetings reads every one of them."""
        return False

    def unheard(self, plan: BenchPlan, chosen: Sequence[Picked], mac: Mac) -> list[str]:
        """None: a meeting's words are played as transcribed, never heard."""
        return []

    def played(self, plan: BenchPlan, chosen: Sequence[Picked], mac: Mac, started: datetime) -> PlayedSide:
        """The stretches around the picked Moments played, then each Clause scored: each Measure, beside each stretch's
        raw values. Raises Stopped, in one line, when the Meaning scorer can't be loaded or playing never ends."""
        played_from = self._stretches(plan, chosen, mac)
        asking = Replay(self.translator, self.sent, kept_replies(mac.remembered_replies))
        reading = plan.languages.reading
        assert reading is not None, "a Translation plan names a Language pair"
        plays = played(played_from, plan.languages.spoken, reading, asking, REAL_HEARING)
        scoring = RememberedScores(self.meaning_scorer, mac.remembered_scores)
        results = side_results(plays, asking, scoring)
        watching = WatchedTranslationSide(
            plan.name,
            started.isoformat(),
            watched_stretches(plays, stretches_of(results), plan.languages.spoken, reading),
        )
        return PlayedSide(results, {WATCHING_FILE: written(watching)})

    def _stretches(self, plan: BenchPlan, chosen: Sequence[Picked], mac: Mac) -> list[Stretch]:
        meetings_said = self.material.test_meetings(plan.languages.spoken)
        names = tuple(name for name in meetings_said.names if name in {each.name for each in chosen})
        meetings = {
            meeting.name: meeting
            for meeting in read_meetings(mac.bench_folder, meetings_said.source, meetings_said.spoken, names)
        }
        return [stretch for each in chosen for stretch in stretches(meetings[each.name], each.turns)]


def _short(plan: BenchPlan, found: int, meetings: int) -> str:
    """One line: how many Moments the Test meetings hold, and how many Test meetings would make up the plan's."""
    carrying = (
        f"Only {found} Moments in the {meetings} Test meetings carry {' + '.join(plan.labels)}, short of {plan.moments}"
    )
    if not found:
        return f"{carrying}; no number of Test meetings would make {plan.moments}."
    return f"{carrying}; at that rate {plan.moments} would take {math.ceil(plan.moments * meetings / found)} Test meetings."
