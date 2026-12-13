"""Whether a translated reader understood what was said, clause by clause: when each clause's key questions were first
answered rightly for good, which clauses misled the reader on the way, and which the final translation lost, got
wrong or invented, as the judge says; and the same of its best case, the reference translation. A clip's clauses, key
questions and best case are made once and kept beside its Test clip set for every later run."""

import asyncio
import json
from collections import Counter
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from functools import partial
from typing import Literal, cast

from voicewell.bench.clip_set import AnswerLine, TestClipSet
from voicewell.judge import Clause, Judge, KeyQuestion, Turn, Verdict

# How long after a clause is said a Bubble's Korean may first change and still be taken as carrying it, and how long
# after it every change is judged, in seconds. Guessed: over twice the 6 s Understood at allows the slowest clauses.
CARRIED_FOR_SECONDS = 15
# The most calls to the judge one play of a Test clip may make, retries and making its key questions among them;
# past it, the play is Unscored, so a fault never runs up a bill. Guessed: twice what a clip of 50 clauses needs.
JUDGE_CALLS_ALLOWED = 300
# How many of one play's calls to the judge are out at once. Guessed, to stay inside the subscription's limits.
_AT_ONCE = 4


@dataclass(frozen=True)
class Unscored:
    """Why a score wasn't made, so a failure never reads as a broken limit."""

    why: str


@dataclass(frozen=True)
class Screen:
    """What a reader's Phone showed from `at`, in seconds of the clip: each Bubble's id and its translation, in order."""

    at: float
    bubbles: tuple[tuple[int, str], ...]


@dataclass(frozen=True)
class Understanding:
    """How a reader understood a clip's `clauses`: seconds from said to understood, for each understood; how many ever
    `misled`, and seconds from misleading to put right, for each put right; `reworded`, Rewordings; and of the final
    translation, clauses `lost`, unanswered with none wrong, clauses `wrong`, and things `invented`. A clause not
    understood is lost or wrong."""

    clauses: int
    understood_after: tuple[float, ...]
    misled: int
    misled_for: tuple[float, ...]
    reworded: int
    lost: int
    wrong: int
    invented: int


@dataclass(frozen=True)
class BestCase:
    """A clip's best case: of its `clauses`, those its reference translation, made all at once, `lost` and got `wrong`,
    and the things it `invented`, judged by the same key questions as its readers."""

    clauses: int
    lost: int
    wrong: int
    invented: int


class _NoVerdict(Exception):
    def __init__(self, why: str) -> None:
        self.why = why


# How a change on screen bore on one Judged clause: it moved the clause's answers, or changed what a reader could
# answer it from before, or after, it was understood.
_ChangeSeen = Literal["moved", "before understood", "after understood"]
# How a translation ends a Judged clause.
_Ending = Literal["understood", "lost", "wrong"]


@dataclass(frozen=True)
class _ClauseJudged:
    """One clause: seconds from when it was said to when it was understood; whether it misled, and for how long
    once put right; how the final translation ends it; and, by its screen's place, each change on screen that moved
    its answers, or that changed Korean a reader could answer it from, before or after it was understood."""

    understood_after: float | None
    misled: bool
    misled_for: float | None
    ending: _Ending
    changes: Mapping[int, _ChangeSeen]


@dataclass(frozen=True)
class _Version:
    at: float
    text: str


class ClipUnderstanding:
    """Judges how readers of one Test clip, `name`, understood it, each play judged on its own. Its clauses and key
    questions are those kept beside `test_clip_set`, or made and kept by the first play judged."""

    def __init__(self, name: str, answer_key: Sequence[AnswerLine], judge: Judge, test_clip_set: TestClipSet) -> None:
        self._name = name
        self._turns = sorted(answer_key, key=lambda line: line.start_s)
        self._words = [word for line in self._turns for word in line.words]
        self._judge = judge
        self._test_clip_set = test_clip_set
        self._clauses: tuple[Clause, ...] | None = None

    async def of(self, screens: Sequence[Screen]) -> Understanding | Unscored:
        """How a reader of `screens`, at least one, in the order shown, understood the clip; Unscored, with why, when
        the judge gave no answer to a call and its one retry, or judging this play needed more calls than allowed."""
        try:
            return await self._judged(screens)
        except* _NoVerdict as failed:
            why = cast("_NoVerdict", failed.exceptions[0]).why
        return Unscored(f"{self._name}'s {why}, so how its reader understood it isn't scored")

    async def best_case(self, reference: str) -> BestCase | Unscored:
        """`reference` judged as a reader's final translation is, kept beside the set and reused while it and the key
        questions stay the same; Unscored, with why, kept nowhere, when the judge gave no answer."""
        try:
            return await self._best_case_judged(reference)
        except* _NoVerdict as failed:
            why = cast("_NoVerdict", failed.exceptions[0]).why
        return Unscored(f"{self._name}'s {why}, so its best case isn't scored")

    async def _best_case_judged(self, reference: str) -> BestCase:
        asking = _Asking()
        clauses = await self._clauses_kept(asking)
        judged_from = {"reference": reference, "key_questions": json.loads(_clauses_written(clauses))}
        if (kept := self._test_clip_set.best_case(self._name)) is not None:
            read = json.loads(kept)
            if {name: read.get(name) for name in judged_from} == judged_from:
                return BestCase(read["clauses"], read["lost"], read["wrong"], read["invented"])
        said = " ".join(word.text for word in self._words)
        async with asyncio.TaskGroup() as judging:
            judged = [
                judging.create_task(
                    asking.asked(
                        partial(
                            self._judge.verdicts,
                            " ".join(word.text for word in self._words[clause.first : clause.last + 1]),
                            clause.questions,
                            [reference],
                        )
                    )
                )
                for clause in clauses
            ]
            invented = judging.create_task(asking.asked(lambda: self._judge.invented(said, reference)))
        endings = [_ended(verdicts) for task in judged for verdicts in task.result()]
        best_case = BestCase(
            clauses=len(clauses),
            lost=endings.count("lost"),
            wrong=endings.count("wrong"),
            invented=invented.result(),
        )
        kept_as = judged_from | {
            "clauses": best_case.clauses,
            "lost": best_case.lost,
            "wrong": best_case.wrong,
            "invented": best_case.invented,
        }
        self._test_clip_set.keep_best_case(self._name, json.dumps(kept_as, ensure_ascii=False, indent=1))
        return best_case

    async def _judged(self, screens: Sequence[Screen]) -> Understanding:
        asking = _Asking()
        clauses = await self._clauses_kept(asking)
        said = " ".join(word.text for word in self._words)
        shown_at_the_end = "\n".join(text for _, text in screens[-1].bubbles if text)
        async with asyncio.TaskGroup() as judging:
            judged = [judging.create_task(self._clause_judged(clause, screens, asking)) for clause in clauses]
            invented = judging.create_task(asking.asked(lambda: self._judge.invented(said, shown_at_the_end)))
        results = [task.result() for task in judged]
        return Understanding(
            clauses=len(clauses),
            understood_after=tuple(
                result.understood_after for result in results if result.understood_after is not None
            ),
            misled=sum(result.misled for result in results),
            misled_for=tuple(result.misled_for for result in results if result.misled_for is not None),
            reworded=sum(_a_rewording([result.changes.get(at) for result in results]) for at in _changed(screens)),
            lost=sum(result.ending == "lost" for result in results),
            wrong=sum(result.ending == "wrong" for result in results),
            invented=invented.result(),
        )

    async def _clauses_kept(self, asking: "_Asking") -> tuple[Clause, ...]:
        if self._clauses is None:
            if (kept := self._test_clip_set.key_questions(self._name)) is not None:
                self._clauses = _clauses_read(kept)
            else:
                turns = [Turn(line.speaker, tuple(word.text for word in line.words)) for line in self._turns]
                self._clauses = await asking.asked(lambda: self._judge.clauses(turns))
                self._test_clip_set.keep_key_questions(self._name, _clauses_written(self._clauses))
        return self._clauses

    async def _clause_judged(self, clause: Clause, screens: Sequence[Screen], asking: "_Asking") -> "_ClauseJudged":
        started, said_by = self._words[clause.first].start_s, self._words[clause.last].end_s
        carried = _carried(screens, started, said_by)
        versions = _versions(screens, started, said_by, carried)
        # Each change on screen while the clause was said or soon after, by its screen's place.
        seen = [at for at in _changed(screens) if started <= screens[at].at <= said_by + CARRIED_FOR_SECONDS]
        either_side = {at: (_text(screens[at - 1], carried), _text(screens[at], carried)) for at in seen}
        said = " ".join(word.text for word in self._words[clause.first : clause.last + 1])
        texts = [version.text for version in versions] + [text for pair in either_side.values() for text in pair]
        texts = list(dict.fromkeys(text for text in texts if text))
        by_text: dict[str, tuple[Verdict, ...]] = {"": tuple("unanswered" for _ in clause.questions)}
        if texts:
            verdicts = await asking.asked(lambda: self._judge.verdicts(said, clause.questions, texts))
            by_text |= dict(zip(texts, verdicts, strict=True))
        judged = [by_text[version.text] for version in versions]
        misleading = [at for at, verdicts in enumerate(judged) if "wrong" in verdicts]
        # The first version from which every later one answers every key question rightly, if any.
        understood = len(judged)
        while understood and all(verdict == "right" for verdict in judged[understood - 1]):
            understood -= 1
        understood_at = versions[understood].at if understood < len(judged) else None
        changes: dict[int, _ChangeSeen] = {}
        for at, (before, after) in either_side.items():
            if by_text[before] != by_text[after]:
                changes[at] = "moved"
            elif by_text[before] != by_text[""]:
                understood_then = understood_at is not None and screens[at].at > understood_at
                changes[at] = "after understood" if understood_then else "before understood"
        ending = _ended(judged[-1])
        # Only a clause understood in the end was put right: wrong or lost in the end, it never was.
        if ending != "understood" or understood_at is None:
            return _ClauseJudged(None, bool(misleading), None, ending, changes)
        # Put right by the version after the last that misled.
        misled_for = versions[misleading[-1] + 1].at - versions[misleading[0]].at if misleading else None
        # Understood before the speaker finished the clause is understood as they finish it.
        understood_after = max(understood_at - said_by, 0.0)
        return _ClauseJudged(understood_after, bool(misleading), misled_for, "understood", changes)


class _Asking:
    """Asks the judge for one play, a few calls at once, counting them against the play's allowance."""

    def __init__(self) -> None:
        self._at_once = asyncio.Semaphore(_AT_ONCE)
        self._calls = 0

    async def asked[T](self, call: Callable[[], Awaitable[T | None]]) -> T:
        """`call`'s answer, retried once when it gives none; raises _NoVerdict when it still gives none, or the play
        has made all the calls it is allowed."""
        async with self._at_once:
            for _ in range(2):
                if self._calls >= JUDGE_CALLS_ALLOWED:
                    raise _NoVerdict(f"judge reached its {JUDGE_CALLS_ALLOWED} calls")
                self._calls += 1
                if (answer := await call()) is not None:
                    return answer
        raise _NoVerdict("judge gave no answer twice")


def _ended(verdicts: Sequence[Verdict]) -> _Ending:
    """How a final translation answering a clause's key questions so ends it: wrong when any answer is, lost when any
    is unanswered, else understood."""
    return "wrong" if "wrong" in verdicts else "lost" if "unanswered" in verdicts else "understood"


def _carried(screens: Sequence[Screen], started: float, said_by: float) -> set[int]:
    """The Bubbles that may carry the clause said from `started` to `said_by`: those whose translation changed while it
    was said or soon after."""
    carried: set[int] = set()
    before: dict[int, str] = {}
    for screen in screens:
        for bubble, text in screen.bubbles:
            if before.get(bubble) != text and started <= screen.at <= said_by + CARRIED_FOR_SECONDS:
                carried.add(bubble)
            before[bubble] = text
    return carried


def _text(screen: Screen, carried: set[int]) -> str:
    """What `screen` showed of the Bubbles `carried`."""
    return "\n".join(text for bubble, text in screen.bubbles if bubble in carried and text)


def _versions(screens: Sequence[Screen], started: float, said_by: float, carried: set[int]) -> list[_Version]:
    """Each different translation of the clause said from `started` to `said_by` a reader was shown in the Bubbles
    `carried`, with when: while it was said or soon after, from when it started, then as shown at the end."""
    versions: list[_Version] = []
    for at, screen in enumerate(screens):
        last = at == len(screens) - 1
        if not last and (screen.at > said_by + CARRIED_FOR_SECONDS or screens[at + 1].at <= started):
            continue
        text = _text(screen, carried)
        if not versions or versions[-1].text != text:
            versions.append(_Version(max(screen.at, started), text))
    return versions


def _changed(screens: Sequence[Screen]) -> list[int]:
    """The place of each screen that changed Korean already on screen: one that took away a word the screen before it
    showed, wherever it went. Korean added, or moved to another Bubble, changes none."""
    words = [Counter(word for _, text in screen.bubbles for word in text.split()) for screen in screens]
    return [at for at in range(1, len(screens)) if words[at - 1] - words[at]]


def _a_rewording(seen: Sequence[_ChangeSeen | None]) -> bool:
    """Whether a change on screen, as each Judged clause `seen` it, is a Rewording: it moved no clause's answers, and
    every clause a reader could answer from it was understood before it."""
    touched = [status for status in seen if status is not None]
    return bool(touched) and all(status == "after understood" for status in touched)


def _clauses_written(clauses: Sequence[Clause]) -> str:
    return json.dumps(
        [
            {
                "first": clause.first,
                "last": clause.last,
                "questions": [{"question": asked.question, "answer": asked.answer} for asked in clause.questions],
            }
            for clause in clauses
        ],
        ensure_ascii=False,
        indent=1,
    )


def _clauses_read(kept: str) -> tuple[Clause, ...]:
    return tuple(
        Clause(
            clause["first"],
            clause["last"],
            tuple(KeyQuestion(asked["question"], asked["answer"]) for asked in clause["questions"]),
        )
        for clause in json.loads(kept)
    )
