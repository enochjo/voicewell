"""A Bench run (ADR 22): every Scenario's Test clips played through the session from their Recorded hearings and
scored, with a results file for agents and a plain-English summary for the owner. Nothing passes or fails."""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Protocol

from voicewell.bench.comparing import MarkedMove, NotOnMain, ScenarioComparison, compare
from voicewell.bench.home_shelf import HomeShelf
from voicewell.bench.recorded_hearings import clear_unused_hearing_versions
from voicewell.bench.bench_rental import Receipt
from voicewell.bench.fresh_scores import MAY_NOT_RENT, FreshSide, MayRent, NotRemade, fresh_scores
from voicewell.bench.remaking import Remaking, counted
from voicewell.bench.stopped import Stopped
from voicewell.bench.replaying import (
    DOLLARS_AN_HOUR_ALLOWED,
    ROOM_PHONES,
    ClipResult,
    Edited,
    Lane,
    Playing,
    Recipe,
    Side,
    TestClip,
    TurnToPlay,
    Unchanged,
    Unheard,
    Unscored,
    open_test_clip_set,
)
from voicewell.bench.replaying.mains_kept_scores import (
    FinishedRun,
    FinishedSide,
    LookedAtBoth,
    LookedAtClip,
    MainsKeptScores,
    NotScored,
    keep,
    keep_quick_look,
    keep_unchanged,
    quick_look_folder,
    run_folder,
)
from voicewell.bench.replaying.measures import (
    COST,
    HEADLINE,
    MARKED,
    MEASURES,
    UNMARKED,
    Measure,
    ScenarioResult,
    beside_the_headline,
    not_measured,
    speed_said,
    speeds_said,
)
from voicewell.clock import Clock
from voicewell.hearing import PLACE_LIMIT_SAMPLES

__all__ = ["Machine", "Scoreboard", "compare_with_main", "play_the_scenarios", "quick_look"]


class OwnSide(Side, Protocol):
    """A Bench run's own side, whose code hears with a Listener whose models are at `builds`."""

    builds: tuple[str, ...]


# Past this many bytes on the Home shelf, the summary warns of its cost (ADR 67).
HOME_SHELF_WARNING_BYTES = 15_000_000_000
SUMMARY = "summary.md"
# What a Quick look's summary opens and closes with, so the label is there however its output is cut (#116).
HINT = "Quick look: a hint, not a verdict. Only a full Bench run judges a change."


@dataclass(frozen=True)
class Scoreboard:
    """A finished Bench run: the `folder` holding its results file and summary, and the `summary` itself."""

    folder: Path
    summary: str


@dataclass(frozen=True)
class Machine:
    """Where a Bench run plays: the Home shelf, `shelf`; the folder of this machine's copies of Test clip sets,
    `local_copies`; the folder each run writes its results file and summary to, in a new folder of its own, `runs`;
    the clock; and the folder, shared by every checkout on this machine, where its runs take turns to play, `turns`."""

    shelf: HomeShelf
    local_copies: Path
    runs: Path
    clock: Clock
    turns: Path


def play_the_scenarios(
    machine: Machine,
    scenarios: Sequence[Recipe],
    fingerprint: str,
    card_kind: str | None,
    here: OwnSide,
    open_branches: Collection[str],
    remaking: Remaking,
) -> Scoreboard | Stopped:
    """A Bench run on main, or on a branch played alone: plays every Test clip of `scenarios` in the set kept under
    `fingerprint`, opened as `open_test_clip_set` opens it, each by `here` from a Recorded hearing on the Home shelf, on
    the kind of Card named `card_kind` when it names one, and scores each clip's Transcript by tcpWER against its Answer
    key (ADR 66), however many people and Temporary voices it has; a clip whose Transcript still can't be scored is
    named unscored with why, marked a Bench bug in the results file and first among the summary's warnings, and the run
    goes on (ADR 71). A Scenario's score is the mean of its scored clips', and no score is averaged across Scenarios.

    Before any clip is played, the clips with no Recorded hearing kept are found, and only they are remade, all in
    one rental through `remaking`, on GPUs of that kind if one is named, by `here`'s code; then every clip is played
    (ADR 46). A clip whose hearing is kept but refuses to replay is remade the same way once played, and played again;
    when one is first found so after the clips with none were remade, it is left unscored, named with why, for the
    next run to remake. Stopped, naming each clip remade and why, when the remake stops; or when a hearing it brought
    home still won't replay, naming each clip and Phone. A remake that stopped at its quote leaves the clips it didn't
    reach unscored, each named, for the next run to remake.

    Full runs on the machine take turns to play, first come first served, in the machine's `turns` (#117): a turn is
    taken only to play, never while GPUs remake, once every full run that came earlier has ended, and held for every
    side at once. A run whose kept hearing refuses once played gives its turn up while GPUs remake it, and takes
    another to play it again. A run that has to wait first prints at once, flushed, whose run it waits for and when
    that started, then plays by itself; a run that ended however it did, killed too, never holds up the next.

    Writes the run's results file, `results.json`, and its summary, `summary.md`, to a new folder in the machine's
    `runs` named by the time on its clock and `here`'s branch. Both say how many clips were remade, what the rental cost
    (ADR 45), and whether it stopped at its quote; beside them, what each GPU the remake rented printed and its Runpod
    log, as Remaking's `remake` keeps them, the results file and summary naming each GPU whose Runpod log couldn't be
    kept. The results file says what each side
    played with: its commit, its models' builds, window, Times heard and converter, and each kind of Card that heard a
    clip it scored; and holds each scored clip's largest place gap and the kind of Card that heard it, and both warn of
    a gap past half the limit (ADR 68). It labels each side with what it played, as Replaying's `scores` does, the
    label null when the side isn't kept, and says whether its scores were "played" or "reused"; the summary warns of a
    side not kept because its code was edited while the run played, and reads alike whether a side's scores were played
    or reused. Then clears the Home shelf of hearing versions unused for 30 days, as
    `clear_unused_hearing_versions` does, `here`'s branch needing the versions it played from while `open_branches` are
    open; both files name each version deleted, and say how full the Home shelf is, the summary warning past 15 GB
    (ADR 67). Stopped, with nothing played, when the set can't be opened.
    """
    return _run(machine, scenarios, fingerprint, card_kind, here, None, open_branches, remaking)


def compare_with_main(
    machine: Machine,
    scenarios: Sequence[Recipe],
    fingerprint: str,
    card_kind: str | None,
    here: OwnSide,
    main: Side,
    open_branches: Collection[str],
    remaking: Remaking,
) -> Scoreboard | Stopped:
    """A Bench run on a branch: as `play_the_scenarios`, but `main` plays the same Test clips too, from its own
    Recorded hearings, its stale ones remade in the same rental by its own code, and each Scenario is compared with
    main's clip by clip, the headline's and speed's moves marked real or not as `compare` marks them (spec #58,
    stories 80 to 84). Both sides play at once, and the branch plays each clip from a hearing made on the Card main's
    was, where it has one, the summary warning of each clip the two played from different Cards' hearings. Stopped, with
    nothing played, when the set can't be opened on either side.

    Unless the run names a kind of Card, main's side is shown from Main's kept scores (ADR 72) when a side kept by an
    earlier run, main's or a branch's, in a results file in the machine's `runs`, holds for `main`'s code now, the
    newest such; and when it holds for `here`'s code too, nothing is played, looked up or rented, and the summary, as
    the run's results file, says nothing the Bench plays changed.

    A measure main's code doesn't have yet, as its answer or Main's kept scores lack it, is shown as "—" on main, and
    named once in the summary, and held as null on main's side in the results file, which lists such measures; every
    other measure is compared as usual, and nothing more is played or rented for it. A measure main's code has that
    this code doesn't know is left out (ADR 75)."""
    return _run(machine, scenarios, fingerprint, card_kind, here, main, open_branches, remaking)


def _run(
    machine: Machine,
    scenarios: Sequence[Recipe],
    fingerprint: str,
    card_kind: str | None,
    here: OwnSide,
    main: Side | None,
    open_branches: Collection[str],
    remaking: Remaking,
) -> Scoreboard | Stopped:
    opened = open_test_clip_set(scenarios, fingerprint, machine.shelf, machine.local_copies)
    if isinstance(opened, Stopped):
        return opened
    ran_at = machine.clock.now()
    branch = here.name
    sides: list[Side] = [here] if main is None else [main, here]
    when = _when(ran_at)
    folder = run_folder(machine.runs, ran_at, branch)
    turn = TurnToPlay(machine.turns, Lane.FULL_RUNS, branch, when)
    fresh = fresh_scores(
        Playing(sides, fingerprint, card_kind, MainsKeptScores.read(machine.runs), turn),
        opened.test_clips,
        MayRent(remaking, folder),
    )
    if isinstance(fresh, Stopped):
        return fresh
    if isinstance(fresh, Unchanged):
        keep_unchanged(folder, ran_at, branch, fingerprint)
        return _with_summary_kept(
            folder, "\n".join(_unchanged(f"# The Bench on {branch} against main, {when}", branch)) + "\n"
        )
    remake = fresh.remake
    every_clip = len(opened.test_clips)
    branchs_side = fresh.sides[branch]
    results, unscored = _scored(scenarios, opened.test_clips, branchs_side.played, branch)
    # Every side's results, for the warnings.
    every_result = list(results)
    mains: FinishedSide | None = None
    comparison = None
    card_noise: list[str] = []
    if main is None:
        lines = [
            *_scoreboard(branch, when, remake, branchs_side.clips_remade, every_clip, results),
            *_cost(results, None),
        ]
    else:
        mains_side = fresh.sides[main.name]
        main_results, main_unscored = _scored(scenarios, opened.test_clips, mains_side.played, main.name)
        unscored += main_unscored
        every_result += main_results
        mains = _finished(main.name, mains_side, main_results)
        comparison = [
            compare(mine.scenario, theirs.test_clips, mine.test_clips)
            for mine, theirs in zip(results, main_results, strict=True)
        ]
        lines = [
            *_comparison(
                branch,
                when,
                remake,
                branchs_side.clips_remade,
                every_clip,
                mains_side.clips_remade,
                comparison,
                not_measured(mains_side.played.values()),
            ),
            *_cost(results, comparison),
        ]
        card_noise = [
            f"- {name} was played from a hearing made on {_a(mine.card)} for main and on {_a(theirs.card)} for "
            f"{branch}, so its move holds the two Cards' noise."
            for name, mine in mains_side.played.items()
            if isinstance(mine, ClipResult)
            and isinstance(theirs := branchs_side.played[name], ClipResult)
            and mine.card != theirs.card
        ]
    deleted = clear_unused_hearing_versions(
        machine.shelf, opened.test_clips, here.builds, branch, open_branches, ran_at
    )
    home_shelf_bytes = machine.shelf.size_in_bytes()
    keep(
        folder,
        FinishedRun(
            ran_at,
            fingerprint,
            every_clip,
            remake,
            _finished(branch, branchs_side, results),
            mains,
            unscored,
            comparison,
            home_shelf_bytes,
            deleted,
        ),
    )
    edited = [name for name, side in fresh.sides.items() if isinstance(side.kept, Edited)]
    rental_warnings = [] if remake is None else remake.warnings()
    summary = _summary(lines, every_result, unscored, card_noise, edited, rental_warnings, home_shelf_bytes, deleted)
    return _with_summary_kept(folder, summary)


def _finished(name: str, side: FreshSide, results: Sequence[ScenarioResult]) -> FinishedSide:
    """The side named `name`, as its `side`'s fresh scores played it, with its Scenarios' `results`, as its run's
    results file keeps it."""
    return FinishedSide(name, side.played_with, side.played, side.clips_remade, results, side.kept)


def _scored(
    scenarios: Sequence[Recipe],
    clips: Sequence[TestClip],
    played: Mapping[str, ClipResult | Unheard | Unscored],
    side: str,
) -> tuple[list[ScenarioResult], list[NotScored]]:
    """Each Scenario's results on `side`, from how its clips `played`, and the clips it didn't score and why."""
    results = []
    unscored = []
    for recipe in scenarios:
        scored = []
        for clip in clips:
            if clip.scenario != recipe.scenario:
                continue
            match played[clip.name]:
                case Unheard(why):
                    unscored.append(NotScored(clip.name, clip.scenario, side, why, bench_bug=False))
                case Unscored(why):
                    unscored.append(NotScored(clip.name, clip.scenario, side, why, bench_bug=True))
                case ClipResult() as result:
                    scored.append(result)
        results.append(ScenarioResult.of(recipe.scenario, scored))
    return results, unscored


def _scoreboard(
    branch: str, ran_at: str, remake: Receipt | None, remade: int, in_set: int, results: list[ScenarioResult]
) -> list[str]:
    """The run's scoreboard in plain English, as main's runs give it: its remake, if any, of `remade` of the `in_set`
    Test clips in the set, and what it really cost (ADR 45); then one line per Scenario and no average across them (ADR 22)."""
    lines = [
        f"# The Bench on {branch}, {ran_at}",
        "",
        "Right words from the right person: of the words really said in each Scenario's Test clips, the share the "
        "Transcript got wrong, by tcpWER (ADR 66). Lower is better. Beside it, what makes it up, each as a share of "
        "the words said; and speed, how long after a word is said it becomes final, for the words it got right. Each "
        "Scenario is scored on its own; nothing passes or fails.",
        "",
    ]
    if remake is not None:
        lines += [
            f"Remade {remade} of {in_set} Test clips on {remake.on_gpus()}, {remake.what_it_cost()}",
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
    remake: Receipt | None,
    remade: int,
    in_set: int,
    mains_remade: int,
    comparison: list[ScenarioComparison],
    not_on_main: Sequence[Measure],
) -> list[str]:
    """The branch against main in plain English (spec #58, story 84): which measures main's code doesn't have yet,
    `not_on_main`, if any, shown as "—" on main (ADR 75); its remake, if any, of `remade` of the `in_set` Test clips
    in the set for the branch and `mains_remade` for main, and what it really cost (ADR 45); what got better and what got worse beyond what the Test clips can tell apart, and what stayed within, on the headline
    and speed, saying first that no Real move can be judged on whichever of them main lacks, with the branch's figure
    for it against "—"; whether that makes a trade, the owner's call; then the other numbers, unmarked."""
    lines = [
        f"# The Bench on {branch} against main, {ran_at}",
        "",
        "Each Scenario's Test clips are played on both, and each move is the branch's score minus main's, clip by "
        "clip. A move in the words wrong, by tcpWER, or in speed is beyond what the Test clips can tell apart when "
        "the 95% confidence range of that difference excludes no change (ADR 66). Lower is better for both. Nothing "
        "passes or fails.",
        "",
        *_not_on_main_said(not_on_main),
    ]
    if remake is not None:
        lines += [
            f"Remade on {remake.on_gpus()} the Recorded hearings of {remade} of {in_set} Test clips for {branch} and "
            f"{mains_remade} for main, {remake.what_it_cost()}",
            "",
        ]
    better: list[str] = []
    worse: list[str] = []
    within: list[str] = []
    for compared in comparison:
        for measure in MARKED:
            if not isinstance(move := compared.moves[measure], MarkedMove):
                continue
            line = f"- {compared.scenario}: {_marked(measure, move)}"
            if not move.real:
                within.append(line)
            elif move.difference < 0:
                better.append(line)
            else:
                worse.append(line)
    if unjudged := [measure for measure in MARKED if measure in not_on_main]:
        them = "it" if len(unjudged) == 1 else "them"
        lines += [
            f"No Real move can be judged on {_named(unjudged)} until main measures {them}"
            + ("." if len(unjudged) == len(MARKED) else f"; the moves below are judged without {them}."),
            *(
                f"- {compared.scenario}: {_marked(measure, move)}"
                for compared in comparison
                for measure in unjudged
                if isinstance(move := compared.moves[measure], NotOnMain) and move.branch is not None
            ),
            "",
        ]
    if len(unjudged) < len(MARKED):
        for heading, moves in (("Better", better), ("Worse", worse)):
            title = f"{heading} beyond what the Test clips can tell apart"
            lines += [f"{title}: nothing.", ""] if not moves else [f"{title}:", "", *moves, ""]
        lines += ["Within what the Test clips can tell apart:", "", *within, ""]
    if uncompared := [compared.scenario for compared in comparison if not compared.test_clips]:
        lines += [f"Not compared, as no Test clip was scored on both: {', '.join(uncompared)}.", ""]
    if better and worse:
        lines += ["Some moves are better and some worse: a trade, and the owner's call.", ""]
    lines += ["Not marked, since at 95% one number in twenty would be marked by luck (ADR 66):", ""]
    for compared in comparison:
        unmarked = [
            f"{measure.said(move.branch)} against {measure.figure_of(move.main)}"
            for measure in UNMARKED
            if (move := compared.moves[measure]) is not None and move.branch is not None
        ]
        if unmarked:
            lines.append(f"- {compared.scenario}, the branch against main: {', '.join(unmarked)}.")
    return lines


def _cost(results: Sequence[ScenarioResult], comparison: Sequence[ScenarioComparison] | None) -> list[str]:
    """What a room of ROOM_PHONES Phones would cost an hour on one rented GPU, in plain English, beside the headline
    (ADR 76): a blank line, then for each Scenario of `results` with a Test clip scored the branch's figure and the
    kinds of Card it was worked out on, or why it can't be told; and, when the run is `comparison` with main, main's figure beside it, "—" when
    main's code doesn't have it yet (ADR 75)."""
    room = f"{ROOM_PHONES} Phones"
    lines = [
        "",
        f"Cost: what a room of {room} would cost an hour on one rented GPU, from its price and how much of it the "
        f"hearing used. ADR 76 allows ${DOLLARS_AN_HOUR_ALLOWED}.",
        "",
    ]
    moves = [None] * len(results) if comparison is None else [c.moves[COST] for c in comparison]
    for result, move in zip(results, moves, strict=True):
        if not result.test_clips:
            # Said above to be not scored.
            continue
        if (cost := result[COST]) is None:
            lines.append(
                f"- {result.scenario}: can't be told, as its Recorded hearings don't say how busy the GPU was."
            )
            continue
        cards = sorted({clip.card for clip in result.test_clips if clip[COST] is not None})
        mains = "" if move is None else f", against {COST.figure_of(move.main)} on main"
        lines.append(
            f"- {result.scenario}: {COST.figure_of(cost)} an hour for {room}, worked out on "
            f"{' and '.join(_a(card) for card in cards)}{mains}."
        )
    return lines


def _not_on_main_said(not_on_main: Sequence[Measure]) -> list[str]:
    """The summary's line saying which measures main's code doesn't have yet, `not_on_main`, and a blank line after;
    none when it has every one (ADR 75)."""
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
    when main's code doesn't have the measure yet (ADR 75)."""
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
    results: list[ScenarioResult],
    unscored: list[NotScored],
    card_noise: list[str],
    edited: list[str],
    rental_warnings: list[str],
    home_shelf_bytes: int,
    deleted: list[str],
) -> str:
    """The run in plain English for the owner, `lines` followed by how full the Home shelf is and how many hearing
    versions unused for 30 days were deleted from it; then warnings: Bench bugs first, then clips not scored and why, place gaps past half
    the limit in `results`, the `card_noise` lines of clips the two sides played from different Cards' hearings, each
    side whose code was `edited` while the run played, the remake's `rental_warnings`, as its receipt gives them, and
    the Home shelf past 15 GB."""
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
    if unscored or near or card_noise or edited or rental_warnings or full:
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
    lines += [
        f"- {side}'s code was edited while this run played, so its scores are shown but not kept for later runs (ADR "
        "72). Run the Bench again, without editing while it plays, to keep them."
        for side in edited
    ]
    lines += [f"- {warning}" for warning in rental_warnings]
    if full:
        lines.append(
            # Tigris's price, as ADR 67 gives it.
            f"- {held}, past {limit}: at about 2 cents a GB a month, it costs about "
            f"${home_shelf_bytes / 1e9 * 0.02:.2f} a month (ADR 67)."
        )
    return "\n".join(lines) + "\n"


def _unchanged(heading: str, branch: str) -> list[str]:
    """The run on `branch` in plain English, under `heading`, when nothing the Bench plays changed (ADR 72)."""
    return [
        heading,
        "",
        f"Nothing was played, as nothing the Bench plays changed: {branch} loads the same code to play its Test clips, "
        "with the same libraries, on the same Test clip set, as Main's kept scores were played with, so no score can "
        "have moved. Nothing passes or fails.",
    ]


def quick_look(
    machine: Machine, scenarios: Sequence[Recipe], fingerprint: str, here: Side, main: Side
) -> Scoreboard | Stopped:
    """A Quick look on `here`'s branch (ADR 72): a hint, in about a minute, of which way a change points. Of the set
    kept under `fingerprint`, opened as `open_test_clip_set` opens it, only the first Test clip of each of `scenarios`,
    in the set's order, is played and scored, on `here` and on `main`, as `compare_with_main` plays them, main's shown
    from Main's kept scores when a side a full run kept holds for `main`'s code now; and when that holds for `here`'s
    code too, nothing is played and the summary says nothing the Bench plays changed.

    The summary gives each Scenario's clip, the branch's headline and speed beside main's, and how many of the
    Scenarios got better, their headline down; it marks no move real, as so few clips can't tell one apart (ADR 66); and
    names a measure main's code doesn't have yet, showing it as "—", as `compare_with_main` does. It
    opens and closes with the line saying it is a hint, not a verdict, and says where it is kept. Writes its results
    file and summary to a new folder, named by the time on the machine's clock and the branch, in the `quick-looks`
    folder of the machine's `runs`; keeps no label, so is never shown as Main's kept scores. Quick looks take turns
    among themselves as full runs do, and never wait for a full run (#117).

    Stopped, saying this change needs a full Bench run, when any clip it would play has no Recorded hearing that
    replays, on either side: nothing is remade or rented. Stopped, with nothing played, when the set can't be opened."""
    opened = open_test_clip_set(scenarios, fingerprint, machine.shelf, machine.local_copies)
    if isinstance(opened, Stopped):
        return opened
    firsts = [next(clip for clip in opened.test_clips if clip.scenario == recipe.scenario) for recipe in scenarios]
    ran_at = machine.clock.now()
    branch = here.name
    when = _when(ran_at)
    heading = f"# Quick look on {branch} against main, {when}"
    turn = TurnToPlay(machine.turns, Lane.QUICK_LOOKS, branch, when)
    fresh = fresh_scores(
        Playing([main, here], fingerprint, None, MainsKeptScores.read(machine.runs), turn), firsts, MAY_NOT_RENT
    )
    if isinstance(fresh, Stopped):
        return fresh
    if isinstance(fresh, NotRemade):
        return Stopped(f"Quick look: this change needs a full Bench run, as {fresh.why}.")
    looked: LookedAtBoth | Unchanged
    if isinstance(fresh, Unchanged):
        looked = fresh
        lines = _unchanged(heading, branch)
    else:
        mains_side, branchs_side = fresh.sides[main.name], fresh.sides[branch]
        looked = LookedAtBoth(
            branchs_side.played_with,
            mains_side.played_with,
            mains_side.kept,
            [
                LookedAtClip(
                    clip.scenario,
                    clip.name,
                    mains_side.played[clip.name],
                    branchs_side.played[clip.name],
                    _better(mains_side.played[clip.name], branchs_side.played[clip.name]),
                )
                for clip in firsts
            ],
        )
        lines = _looked_at_both(heading, looked)
    folder = quick_look_folder(machine.runs, ran_at, branch)
    keep_quick_look(folder, ran_at, branch, fingerprint, looked)
    # Where it is kept is said inside the hint lines, so they open and close all a Quick look prints (#116).
    where = f"The results file and this summary are in {folder}."
    return _with_summary_kept(folder, "\n".join([HINT, "", *lines, "", where, "", HINT]) + "\n")


def _when(ran_at: datetime) -> str:
    """When a run started at `ran_at`, as a person reads a time."""
    return f"{ran_at.day} {ran_at:%B %Y at %H:%M} UTC"


def _with_summary_kept(folder: Path, summary: str) -> Scoreboard:
    """Writes `summary` beside the results file in the run's `folder`, and answers the finished run."""
    (folder / SUMMARY).write_text(summary)
    return Scoreboard(folder, summary)


def _better(mains: ClipResult | Unheard | Unscored, branches: ClipResult | Unheard | Unscored) -> bool:
    """Whether a Test clip that played as `branches` on the branch and as `mains` on main got better: its headline
    down, scored on both."""
    return (
        isinstance(branches, ClipResult)
        and isinstance(mains, ClipResult)
        and (my_headline := branches[HEADLINE]) is not None
        and (their_headline := mains[HEADLINE]) is not None
        and my_headline < their_headline
    )


def _looked_at_both(heading: str, looked: LookedAtBoth) -> list[str]:
    """A Quick look's summary, under `heading` and before its hint lines, of what it `looked` at on both sides."""
    not_on_main = not_measured(clip.main for clip in looked.clips)
    better = sum(clip.better for clip in looked.clips)
    return [
        heading,
        "",
        "The first Test clip of each Scenario, played on both. Each line gives the branch's words wrong, by tcpWER, and "
        "its speed, beside main's; lower is better for both. So few clips can't tell a real move from luck (ADR 66), "
        "so none is marked.",
        "",
        *_not_on_main_said(not_on_main),
        *(_looked_at(clip) for clip in looked.clips),
        # Better is counted on the headline, so not while main's code doesn't have it (ADR 75).
        *([] if HEADLINE in not_on_main else ["", f"{better} of {len(looked.clips)} better."]),
    ]


def _looked_at(clip: LookedAtClip) -> str:
    """One Scenario's line in a Quick look's summary: how its `clip` played on the branch beside how it played on main,
    "—" for a measure main's code doesn't have yet (ADR 75)."""
    mine, theirs = clip.branch, clip.main
    if not isinstance(mine, ClipResult) or not isinstance(theirs, ClipResult):
        why = "; ".join(outcome.why for outcome in (theirs, mine) if not isinstance(outcome, ClipResult))
        return f"- {clip.scenario} ({clip.name}): not scored, as {why}."
    return (
        f"- {clip.scenario} ({clip.name}): {HEADLINE.said(mine[HEADLINE])} against "
        f"{HEADLINE.figure_of(theirs[HEADLINE])} on main. {speeds_said(mine, theirs)}"
    )
