"""Main's newest result (ADR 142), decided in this one place: finding it among earlier runs' Reports, judging whether
it can be used and why not, and wording why main was played without it and how far behind main it is. A full run
reads only full runs' main's results, as a Quick look's holds only a few clips; a Quick look reads both. Each results
file is read as the results file's module reads it."""

from collections.abc import Sequence
from pathlib import Path

from voicewell.bench import results_file
from voicewell.bench.replaying import Reused
from voicewell.bench.results_file import MainsResult
from voicewell.bench.run_record import Clips, NoMainsResult, counted
from voicewell.bench.surroundings import Surroundings


def mains_newest_result(
    earlier: Sequence[Path], fingerprint: str, clips: Clips, surroundings: Surroundings
) -> Reused | NoMainsResult:
    """Main's newest result for a run choosing `clips`: main's side as the newest of the runs whose Reports' folders are
    `earlier`, newest first, that kept one played it, a Quick look's only when `clips` are a Quick look's too; with the
    title of each commit main has gained since, as `surroundings` finds them. NoMainsResult, saying why, when no such
    run kept one, or the newest one was played on another set than the one kept under `fingerprint`, or a results
    file newer than any that kept one is in an older layout, or it holds other Measures than this code scores."""
    for folder in earlier:
        match results_file.mains_result_in(folder):
            case None:
                # This run kept no main's result: an older run may have.
                continue
            case NoMainsResult() as unreadable:
                return unreadable
            case MainsResult(kept_of, test_clip_set, kept):
                if kept_of is Clips.FIRST_OF_EACH_SCENARIO and clips is Clips.EVERY_CLIP:
                    continue
                if test_clip_set != fingerprint:
                    return NoMainsResult.ON_ANOTHER_SET
                if isinstance(kept, NoMainsResult):
                    return kept
                return Reused(kept, surroundings.mains_commits_since(str(kept.played_with["commit"])))
    return NoMainsResult.NONE_KEPT


def why_main_was_played(why: NoMainsResult, clips: Clips) -> str:
    """Why main was played on a run choosing `clips`, for want of a usable main's newest result, as `why` says, in a
    line of the summary."""
    match why:
        case NoMainsResult.NONE_KEPT if clips is Clips.FIRST_OF_EACH_SCENARIO:
            return "Main was played: no earlier full run or Quick look on this Mac played main's code."
        case NoMainsResult.NONE_KEPT:
            return "Main was played: no earlier full run on this Mac played main's code."
        case NoMainsResult.ON_ANOTHER_SET:
            return "Main was played: main's newest result was played on another Test clip set."
        case NoMainsResult.IN_AN_OLDER_LAYOUT:
            return (
                "Main was played: main's newest result is in an older layout of the results file, which is no longer "
                "read."
            )
        case NoMainsResult.MADE_WITH_OTHER_MEASURES:
            return (
                "Main was played: main's newest result was made by code with other Measures than this code's, so it "
                "isn't read."
            )


def how_far_behind(reused: Reused) -> list[str]:
    """The summary's lines saying main's scores are main's newest result, `reused`: the commit it was played from, and
    the title of each commit main has gained since, so the reader can judge whether one could have moved a score; and
    a blank line after."""
    played_from = f"Main's scores are main's newest result, played from {reused.commit}"
    if reused.since is None:
        return [f"{played_from}, which git can't find on main, so how far behind main it is isn't known.", ""]
    if not reused.since:
        return [f"{played_from}, main's latest commit.", ""]
    return [
        f"{played_from}; main has gained {counted(len(reused.since), 'commit')} since:",
        "",
        *(f"- {title}" for title in reused.since),
        "",
    ]
