"""Playing here: a Bench run on the Mac, never renting a GPU."""

import asyncio
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass

from voicewell.bench.hearings import (
    AS_HEARD,
    AsHeard,
    PlayedBack,
    TestClipHearings,
    Translating,
    stop_unless_the_translator_answers,
)
from voicewell.bench.clip_set import QuickLook, TestClip
from voicewell.bench.scoring.measures import ClipResult
from voicewell.bench.scoring.scoring import score
from voicewell.bench.scoring.translation_closeness import (
    Translated,
    TranslatingWithReferences,
    Unanswered,
    TranslationScores,
    translation_closeness,
)
from voicewell.bench.stopped import Stopped
from voicewell.claude_code import ClaudeCode
from voicewell.hearing import HeardWith
from voicewell.candidates import Candidate
from voicewell.hearing.timeline import hearing_times
from voicewell.home_shelf import HomeShelf
from voicewell.played_table import PlayedTable


@dataclass(frozen=True)
class ToPlay:
    """A Quick look, from the Recorded hearings `candidate` needs, its Listener's models at `builds`."""

    quick_look: QuickLook
    reading: AsHeard | TranslatingWithReferences
    candidate: Candidate
    builds: tuple[str, ...]

    @property
    def test_clips(self) -> dict[str, tuple[TestClip, ...]]:
        """The Quick look's Test clips this run plays, by Scenario: read as heard, all of them; translated, its plain
        talk alone."""
        match self.reading:
            case AsHeard():
                return self.quick_look.test_clips
            case TranslatingWithReferences():
                return self.quick_look.plain_talk

    @property
    def read(self) -> AsHeard | Translating:
        """How each Test clip is read: as heard, or translated."""
        match self.reading:
            case AsHeard():
                return self.reading
            case TranslatingWithReferences():
                return self.reading.translating


@dataclass(frozen=True)
class Played:
    """`played_with` is everything besides the audio that changes what the models hear; `judge_dollars`, what judging a
    translated run's readers used of the Claude subscription, in US dollars, None for a run read as heard."""

    played_with: HeardWith
    clips: dict[str, ClipResult]
    judge_dollars: float | None
    # Each Test clip's played table, by its name, kept for Watching: what each Phone received, and its Intestines.
    tables: dict[str, PlayedTable]


def played_here(shelf: HomeShelf, to_play: ToPlay, turn: AbstractContextManager[None]) -> Played:
    """Every Test clip of `to_play` played back in `turn` from its Recorded hearings on `shelf`, and scored. Stops,
    playing nothing, when a translated reading can't reach its yardsticks' maker or translate, or a hearing fails."""
    candidate = to_play.candidate
    scores_made: AbstractContextManager[AsHeard | TranslationScores]
    match to_play.reading:
        case AsHeard():
            scores_made = nullcontext(AS_HEARD)
        case TranslatingWithReferences():
            stop_unless_through_the_subscription(to_play.reading.claude_code)
            answer_keys = {clip.name: clip.answer_key for clips in to_play.test_clips.values() for clip in clips}
            # The true words are translated live at the candidate's Beat, as its system plays.
            with hearing_times(candidate.times_heard):
                closeness = translation_closeness(to_play.reading, answer_keys, to_play.quick_look.test_clip_set)
            scores_made = closeness.made_while_playing()
    stop_unless_the_translator_answers(to_play.read)
    hearings = TestClipHearings(to_play.test_clips, candidate, to_play.builds, shelf)
    played, tables = {}, {}
    with scores_made as reading:
        for clip, played_back in hearings.played_back(to_play.read, turn):
            played[clip.name] = _scored(clip, played_back, reading)
            tables[clip.name] = played_back.played
    judge_dollars: float | None
    match to_play.reading:
        case AsHeard():
            judge_dollars = None
        case TranslatingWithReferences(judge=judge):
            judge_dollars = judge.dollars_used
    return Played(hearings.heard_with, played, judge_dollars, tables)


def stop_unless_through_the_subscription(claude_code: ClaudeCode) -> None:
    """Raises Stopped unless `claude_code` says it is logged in through the Claude subscription, never using the key."""
    if not asyncio.run(claude_code.through_the_subscription()):
        raise Stopped(
            "Nothing was played: Claude Code isn't logged in through the Claude subscription, so Opus can't judge. Run "
            "claude auth login, then scripts/check-accounts, then run the Bench again."
        )


def _scored(clip: TestClip, played_back: PlayedBack, reading: AsHeard | TranslationScores) -> ClipResult:
    scored = score(played_back.played, clip)
    translation: AsHeard | Translated | Unanswered
    match reading:
        case AsHeard():
            translation = AS_HEARD
        case TranslationScores():
            translation = reading.of(clip.name, played_back)
    replayed = played_back.replayed
    return ClipResult(
        clip.name,
        scored,
        replayed.largest_place_gap,
        replayed.near_the_limit,
        played_back.card,
        translation,
    )
