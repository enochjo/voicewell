"""Whether a translated reader understood what was said, clause by clause: when each clause's key questions were first
answered rightly for good, which clauses misled the reader on the way, and which the final translation lost, got
wrong or invented, as the judge says. A clip's clauses and key questions are made once and kept beside its Test clip
set for every later run."""

import asyncio
import json
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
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
    """How a reader understood a clip's `clauses`: for each clause understood, seconds from when it was said to when
    it was understood; for each that ever misled, seconds it misled for; how many times an understood clause's
    translation changed and changed no answer, `reworded`; and of the final translation, clauses `lost`, unanswered
    with none wrong, clauses `wrong`, and things `invented`. A clause not understood is lost or wrong."""

    clauses: int
    understood_after: tuple[float, ...]
    misled_for: tuple[float, ...]
    reworded: int
    lost: int
    wrong: int
    invented: int


class _NoVerdict(Exception):
    def __init__(self, why: str) -> None:
        self.why = why


@dataclass(frozen=True)
class _ClauseJudged:
    """One clause: seconds from when it was said to when it was understood, and that it misled; how often it was
    reworded once understood; and how the final translation ends it."""

    understood_after: float | None
    misled_for: float | None
    reworded: int
    ending: Literal["understood", "lost", "wrong"]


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
            misled_for=tuple(result.misled_for for result in results if result.misled_for is not None),
            reworded=sum(result.reworded for result in results),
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
        versions = _versions(screens, started, said_by)
        said = " ".join(word.text for word in self._words[clause.first : clause.last + 1])
        texts = list(dict.fromkeys(version.text for version in versions if version.text))
        by_text: dict[str, tuple[Verdict, ...]] = {"": tuple("unanswered" for _ in clause.questions)}
        if texts:
            verdicts = await asking.asked(lambda: self._judge.verdicts(said, clause.questions, texts))
            by_text |= dict(zip(texts, verdicts, strict=True))
        judged = [by_text[version.text] for version in versions]
        until = [later.at for later in versions[1:]] + [screens[-1].at]
        misled = [
            end - shown.at for shown, end, verdicts in zip(versions, until, judged, strict=True) if "wrong" in verdicts
        ]
        misled_for = sum(misled) if misled else None
        if "wrong" in judged[-1]:
            return _ClauseJudged(None, misled_for, 0, "wrong")
        # The first version from which every later one answers every key question rightly.
        understood = len(judged)
        while understood and all(verdict == "right" for verdict in judged[understood - 1]):
            understood -= 1
        if understood == len(judged):
            return _ClauseJudged(None, misled_for, 0, "lost")
        # Understood before the speaker finished the clause is understood as they finish it.
        understood_after = max(versions[understood].at - said_by, 0.0)
        return _ClauseJudged(understood_after, misled_for, len(versions) - 1 - understood, "understood")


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


def _versions(screens: Sequence[Screen], started: float, said_by: float) -> list[_Version]:
    """Each different translation of the clause said from `started` to `said_by` a reader was shown, with when: the
    Bubbles whose translation changed while it was said or soon after, from when it started, then as shown at the end."""
    carried: set[int] = set()
    before: dict[int, str] = {}
    for screen in screens:
        for bubble, text in screen.bubbles:
            if before.get(bubble) != text and started <= screen.at <= said_by + CARRIED_FOR_SECONDS:
                carried.add(bubble)
            before[bubble] = text
    versions: list[_Version] = []
    for at, screen in enumerate(screens):
        last = at == len(screens) - 1
        if not last and (screen.at > said_by + CARRIED_FOR_SECONDS or screens[at + 1].at <= started):
            continue
        text = "\n".join(text for bubble, text in screen.bubbles if bubble in carried and text)
        if not versions or versions[-1].text != text:
            versions.append(_Version(max(screen.at, started), text))
    return versions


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
