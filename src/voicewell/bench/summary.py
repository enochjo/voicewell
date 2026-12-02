"""A Bench run's or Quick look's summary (ADR 140): the run in plain English for the owner, a scoreboard per Scenario with
no average across them, and nothing passing or failing. It only words what the run found, as its Findings hold it; the
Report keeps the words in the run's folder."""

from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

from voicewell.bench.findings import (
    AgainstMain,
    FullRunFound,
    LookedAtClip,
    MarkedMove,
    Move,
    NotOnMain,
    NotScored,
    QuickLookFound,
    ScenarioComparison,
)
from voicewell.bench.replaying import (
    Remade,
    COST,
    DOLLARS_AN_HOUR_ALLOWED,
    HEADLINE,
    MARKED,
    MEASURES,
    ROOM_PHONES,
    UNMARKED,
    ClipResult,
    Measure,
    NoMainsResult,
    NotMainsLatest,
    Reused,
    ScenarioResult,
    WayOfHearing,
    beside_the_headline,
    speed_said,
    speeds_said,
)
from voicewell.bench.bench_rental import counted
from voicewell.hearing import PLACE_LIMIT_SAMPLES

# Past this many bytes on the Home shelf, the summary warns of its cost (ADR 120).
HOME_SHELF_WARNING_BYTES = 15_000_000_000
# Why main was played, as the first line of a branch's summary says it, for want of a main's newest result.
MAIN_PLAYED_BECAUSE = {
    NoMainsResult.NONE_KEPT: "Main was played: no earlier full run on this Mac played main's code.",
    NoMainsResult.ON_ANOTHER_SET: "Main was played: main's newest result was played on another Test clip set.",
    NoMainsResult.IN_AN_OLDER_LAYOUT: (
        "Main was played: main's newest result is in an older layout of the results file, which is no longer read."
    ),
    NoMainsResult.MADE_WITH_OTHER_MEASURES: (
        "Main was played: main's newest result was made by code with other Measures than this code's, so it isn't read."
    ),
}
# Why main was played, as a Quick look's summary says it after its first hint line, for want of a main's newest
# result: a Quick look reads Quick looks' results too.
QUICK_LOOKS_MAIN_PLAYED_BECAUSE = MAIN_PLAYED_BECAUSE | {
    NoMainsResult.NONE_KEPT: "Main was played: no earlier full run or Quick look on this Mac played main's code.",
}
# The first line of the summary of a run on main whose side isn't kept, as it isn't main's code (spec #359, story 10).
NOT_MAINS_LATEST = (
    "This run isn't kept as main's newest result: this checkout isn't main's latest commit on GitHub, as it has "
    "commits or edits main doesn't."
)
# What a Quick look's summary opens and closes with, so the label is there however its output is cut (#116).
HINT = "Quick look: a hint, not a verdict. Only a full Bench run judges a change."


def when_said(ran_at: datetime) -> str:
    """When a run started at `ran_at`, as a person reads a time, as "2 December 2026 at 14:05 UTC"."""
    return f"{ran_at.day} {ran_at:%B %Y at %H:%M} UTC"


def full_run_said(when: str, found: FullRunFound, home_shelf_bytes: int, deleted: Sequence[WayOfHearing]) -> str:
    """The summary of a full run that started `when`, as it `found`: first, why main was played, when it was for want of
    a main's newest result to reuse, or, on main, that its side isn't kept as main's newest result, when it isn't
    main's latest commit; its remake, if any, of how many of the Test clips in the set for each side; each Scenario's scores, or against main's when main played or was reused, which
    main's newest result it was and how far behind main it is, the headline's and speed's moves marked real or not as the comparison marks them, and whether that
    makes a trade, the owner's call (spec #58), with "—" for a measure main's code doesn't have yet, named once (ADR
    142); what a room of Phones would cost an hour (ADR 100); how full the Home shelf is, `home_shelf_bytes`, and how
    many hearing versions were `deleted` from it; then warnings: Bench bugs first, then the clips not scored and why,
    place gaps past half the limit (ADR 141), each clip the two sides played from different Cards' hearings, the
    remake's own warnings, and the Home shelf past 15 GB (ADR 120)."""
    branch, main, remake, in_set = found.branch, found.main, found.remake, found.in_set
    if main is None:
        lines = [
            *([NOT_MAINS_LATEST, ""] if isinstance(branch.kept, NotMainsLatest) else []),
            *_scoreboard(branch.name, when, remake, branch.clips_remade, in_set, branch.scenarios),
            *_cost(branch.scenarios, None),
        ]
    else:
        lines = [
            *([] if main.played_because is None else [MAIN_PLAYED_BECAUSE[main.played_because], ""]),
            *_comparison(branch.name, when, remake, branch.clips_remade, in_set, main),
            *_cost(branch.scenarios, main.comparison),
        ]
    card_noise = [
        f"- {clip.name} was played from a hearing made on {_a(clip.mains)} for main and on {_a(clip.branchs)} for "
        f"{branch.name}, so its move holds the two Cards' noise."
        for clip in found.on_other_cards
    ]
    return _summary(
        lines,
        [*branch.scenarios, *([] if main is None else main.side.scenarios)],
        found.not_scored,
        card_noise,
        [] if remake is None else remake.receipt.warnings(),
        home_shelf_bytes,
        deleted,
    )


def quick_look_said(branch: str, when: str, looked: QuickLookFound, folder: Path) -> str:
    """The summary of a Quick look on `branch` that started `when`, kept in `folder`: as it `looked`, why main was
    played, when it was for want of a main's newest result to reuse; each Scenario's clip it looked at, the branch's
    headline and speed beside main's, which main's newest result main's are, when reused, as a full run's summary says
    it, and how many of them got better, marking no move real, as so few clips can't tell one apart (ADR 142), and
    naming a measure main's code doesn't have yet, showing it as "—" (ADR 142). It opens and closes with the line saying
    it is a hint, not a verdict, and says inside them where it is kept (#116)."""
    because = looked.mains_played_because
    lines = [
        *([] if because is None else [QUICK_LOOKS_MAIN_PLAYED_BECAUSE[because], ""]),
        *_looked_at_both(f"# Quick look on {branch} against main, {when}", looked),
    ]
    where = f"The results file and this summary are in {folder}."
    return "\n".join([HINT, "", *lines, "", where, "", HINT]) + "\n"


def _scoreboard(
    branch: str, ran_at: str, remake: Remade | None, remade: int, in_set: int, results: Sequence[ScenarioResult]
) -> list[str]:
    """The run's scoreboard in plain English, as main's runs give it: its remake, if any, of `remade` of the `in_set`
    Test clips in the set, and what it really cost (ADR 132); then one line per Scenario and no average across them (ADR 140)."""
    lines = [
        f"# The Bench on {branch}, {ran_at}",
        "",
        "Right words from the right person: of the words really said in each Scenario's Test clips, the share the "
        "Transcript got wrong, by tcpWER (ADR 142). Lower is better. Beside it, what makes it up, each as a share of "
        "the words said; and speed, how long after a word is said it becomes final, for the words it got right. Each "
        "Scenario is scored on its own; nothing passes or fails.",
        "",
    ]
    if remake is not None:
        lines += [
            remake.remade(f"{remade} of {in_set} Test clips"),
            "",
        ]
    for result in results:
        if result[HEADLINE] is None:
            lines.append(f"- {result.scenario}: not scored, as none of its Test clips could be scored")
            continue
        clips = counted(len(result.test_clips), "Test clip")
        # Beside the headline, a check reported but not limited.
        totals = "".join(
            f", with {measure.total.counted(total)}"
            for measure in MEASURES
            if measure.total is not None and (total := result.totals[measure.total.count]) is not None
        )
        lines.append(
            f"- {result.scenario}: {HEADLINE.said(result[HEADLINE])}, over {clips}{totals}. "
            f"{beside_the_headline(result)}. {speed_said(result)}"
        )
    return lines


def _a(card: str) -> str:
    """The kind of Card named `card` with its article, as "an NVIDIA L4"."""
    # RunPod's names begin with the maker's, said letter by letter or, as NVIDIA, from a vowel sound.
    return f"{'an' if card[0] in 'AEFHILMNORSX' else 'a'} {card}"


def _comparison(
    branch: str,
    ran_at: str,
    remake: Remade | None,
    remade: int,
    in_set: int,
    against: AgainstMain,
) -> list[str]:
    """The branch against main in plain English (spec #58, story 84), as the run found it `against` main: which main's
    newest result main's scores are, when reused, as `_reused_said` says it; which measures main's code doesn't have yet, if any, shown as "—" on main (ADR 142); its remake, if any, of `remade` of
    the `in_set` Test clips in the set for the branch and as many as main's side had remade for main, and what it really cost (ADR 132); what got better and
    what got worse beyond what the Test clips can tell apart, and what stayed within, on the headline and speed, saying
    first that no Real move can be judged on whichever of them main lacks, with the branch's figure for it against
    "—"; whether that makes a trade, the owner's call; then the other numbers, unmarked."""
    lines = [
        f"# The Bench on {branch} against main, {ran_at}",
        "",
        "Each Scenario's Test clips are played on both, and each move is the branch's score minus main's, clip by "
        "clip. A move in the words wrong, by tcpWER, or in speed is beyond what the Test clips can tell apart when "
        "the 95% confidence range of that difference excludes no change (ADR 142). Lower is better for both. Nothing "
        "passes or fails.",
        "",
        *(_reused_said(kept) if isinstance(kept := against.side.kept, Reused) else []),
        *_not_on_main_said(against.not_on_main),
    ]
    if remake is not None:
        lines += [
            remake.remade_the_recorded_hearings_of(
                f"{remade} of {in_set} Test clips for {branch} and {against.side.clips_remade} for main"
            ),
            "",
        ]
    better, worse = against.better, against.worse
    if unjudged := against.unjudged:
        them = "it" if len(unjudged) == 1 else "them"
        lines += [
            f"No Real move can be judged on {_named(unjudged)} until main measures {them}"
            + ("." if len(unjudged) == len(MARKED) else f"; the moves below are judged without {them}."),
            *(f"- {one.scenario}: {_marked(one.measure, one.move)}" for one in against.unjudged_moves),
            "",
        ]
    if len(unjudged) < len(MARKED):
        for heading, moves in (("Better", better), ("Worse", worse)):
            title = f"{heading} beyond what the Test clips can tell apart"
            said = [f"- {one.scenario}: {_marked(one.measure, one.move)}" for one in moves]
            lines += [f"{title}: nothing.", ""] if not said else [f"{title}:", "", *said, ""]
        lines += [
            "Within what the Test clips can tell apart:",
            "",
            *(f"- {one.scenario}: {_marked(one.measure, one.move)}" for one in against.within),
            "",
        ]
    if uncompared := against.uncompared:
        lines += [f"Not compared, as no Test clip was scored on both: {', '.join(uncompared)}.", ""]
    if better and worse:
        lines += ["Some moves are better and some worse: a trade, and the owner's call.", ""]
    lines += ["Not marked, since at 95% one number in twenty would be marked by luck (ADR 142):", ""]
    for compared in against.comparison:
        unmarked = [
            f"{measure.said(move.branch)} against {measure.figure_of(_mains(move))}"
            for measure in UNMARKED
            if (move := compared.moves[measure]) is not None and move.branch is not None
        ]
        if unmarked:
            lines.append(f"- {compared.scenario}, the branch against main: {', '.join(unmarked)}.")
    return lines


def _reused_said(reused: Reused) -> list[str]:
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


def _mains(move: Move | NotOnMain | None) -> float | None:
    """Main's mean in `move`: None when there is no move, or main's code doesn't have its measure yet (ADR 142)."""
    return move.main if isinstance(move, Move) else None


def _cost(results: Sequence[ScenarioResult], comparison: Sequence[ScenarioComparison] | None) -> list[str]:
    """What a room of ROOM_PHONES Phones would cost an hour on one rented GPU, in plain English, beside the headline
    (ADR 100): a blank line, then for each Scenario of `results` with a Test clip scored the branch's figure and the
    kinds of Card it was worked out on; and, when the run is `comparison` with main, main's figure beside it,
    "—" when main's code doesn't have it yet (ADR 142)."""
    room = f"{ROOM_PHONES} Phones"
    lines = [
        "",
        f"Cost: what a room of {room} would cost an hour on one rented GPU, from its price and how much of it the "
        f"hearing used. ADR 100 allows ${DOLLARS_AN_HOUR_ALLOWED}.",
        "",
    ]
    for number, result in enumerate(results):
        if not result.test_clips:
            # Said above to be not scored.
            continue
        cards = sorted({clip.card for clip in result.test_clips})
        move = None if comparison is None else comparison[number].moves[COST]
        mains = "" if move is None else f", against {COST.figure_of(_mains(move))} on main"
        lines.append(
            f"- {result.scenario}: {COST.figure_of(result[COST])} an hour for {room}, worked out on "
            f"{' and '.join(_a(card) for card in cards)}{mains}."
        )
    return lines


def _not_on_main_said(not_on_main: Sequence[Measure]) -> list[str]:
    """The summary's line saying which measures main's code doesn't have yet, `not_on_main`, and a blank line after;
    none when it has every one (ADR 142)."""
    if not not_on_main:
        return []
    return [
        f"main doesn't measure {_named(not_on_main)} yet; its column shows —",
        "",
    ]


def _named(measures: Sequence[Measure]) -> str:
    """`measures` as the summary names them when main's code doesn't have them yet, joined by "or"."""
    return " or ".join(measure.named for measure in measures)


def _marked(measure: Measure, move: MarkedMove | NotOnMain) -> str:
    """A marked measure's `move` in words: the branch's figure, then main's and the difference with its range, or "—"
    when main's code doesn't have the measure yet (ADR 142)."""
    branch_figure = measure.said(move.branch)
    if isinstance(move, NotOnMain):
        return f"{branch_figure} against — on main"
    if move.difference == 0:
        return f"{branch_figure}, as on main"
    return (
        f"{branch_figure}, {'down' if move.difference < 0 else 'up'} from {measure.figure_of(move.main)} on main "
        f"{measure.moved_said(move.difference, *move.range)}"
    )


def _summary(
    lines: list[str],
    results: Sequence[ScenarioResult],
    unscored: Sequence[NotScored],
    card_noise: list[str],
    rental_warnings: list[str],
    home_shelf_bytes: int,
    deleted: Sequence[WayOfHearing],
) -> str:
    """The run in plain English for the owner, `lines` followed by how full the Home shelf is and how many hearing
    versions unused for 30 days were deleted from it; then warnings: Bench bugs first, then clips not scored and why, place gaps past half
    the limit in `results`, the `card_noise` lines of clips the two sides played from different Cards' hearings, the
    remake's `rental_warnings`, as its receipt gives them, and the Home shelf past 15 GB."""
    full = home_shelf_bytes > HOME_SHELF_WARNING_BYTES
    limit = f"{HOME_SHELF_WARNING_BYTES / 1e9:.0f} GB"
    held = f"The Home shelf holds {home_shelf_bytes / 1e9:.1f} GB"
    lines = [*lines, "", f"{held}."]
    if deleted:
        lines.append(
            f"Deleted {counted(len(deleted), 'version')} of Recorded hearings that neither main "
            "nor an open branch had needed for 30 days."
        )
    near = [clip for result in results for clip in result.test_clips if clip.place_gap_warning]
    if unscored or near or card_noise or rental_warnings or full:
        lines += ["", "Warnings:", ""]
    # A Bench bug comes first: the run kept its other scores and its remake, but the bug wants fixing.
    lines += [
        f"- A Bench bug, to fix before trusting this run: on {clip.side}, {clip.why}; its traceback was printed, and "
        "the clip is left unscored."
        for clip in unscored
        if clip.bench_bug
    ]
    lines += [f"- Not scored on {clip.side}: {clip.why}." for clip in unscored if not clip.bench_bug]
    lines += [
        f"- {clip.name} replayed with a beat {clip.largest_place_gap_samples} samples from where its Recorded hearing "
        f"kept it, past half the limit of {PLACE_LIMIT_SAMPLES}."
        for clip in near
    ]
    lines += card_noise
    lines += [f"- {warning}" for warning in rental_warnings]
    if full:
        lines.append(
            # Tigris's price, as ADR 120 gives it.
            f"- {held}, past {limit}: at about 2 cents a GB a month, it costs about "
            f"${home_shelf_bytes / 1e9 * 0.02:.2f} a month (ADR 120)."
        )
    return "\n".join(lines) + "\n"


def _looked_at_both(heading: str, looked: QuickLookFound) -> list[str]:
    """A Quick look's summary, under `heading` and before its hint lines, of the clips it `looked` at on both sides."""
    not_on_main = looked.not_on_main
    return [
        heading,
        "",
        "The first Test clip of each Scenario, played on both. Each line gives the branch's words wrong, by tcpWER, and "
        "its speed, beside main's; lower is better for both. So few clips can't tell a real move from luck (ADR 142), "
        "so none is marked.",
        "",
        *(_reused_said(kept) if isinstance(kept := looked.mains_kept, Reused) else []),
        *_not_on_main_said(not_on_main),
        *(_looked_at(clip) for clip in looked.clips),
        # Better is counted on the headline, so not while main's code doesn't have it (ADR 142).
        *([] if HEADLINE in not_on_main else ["", f"{looked.better} of {len(looked.clips)} better."]),
    ]


def _looked_at(clip: LookedAtClip) -> str:
    """One Scenario's line in a Quick look's summary: how its `clip` played on the branch beside how it played on main,
    "—" for a measure main's code doesn't have yet (ADR 142)."""
    mine, theirs = clip.branch, clip.main
    if not isinstance(mine, ClipResult) or not isinstance(theirs, ClipResult):
        why = "; ".join(outcome.why for outcome in (theirs, mine) if not isinstance(outcome, ClipResult))
        return f"- {clip.scenario} ({clip.name}): not scored, as {why}."
    return (
        f"- {clip.scenario} ({clip.name}): {HEADLINE.said(mine[HEADLINE])} against "
        f"{HEADLINE.figure_of(theirs[HEADLINE])} on main. {speeds_said(mine, theirs)}"
    )
