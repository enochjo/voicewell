"""A Bench run's or Quick look's summary (ADR 22): the run in plain English for the owner, a scoreboard per Scenario with
no average across them, and nothing passing or failing. It only writes the words; the Report keeps them in the run's
folder."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from voicewell.bench.bench_rental import Receipt
from voicewell.bench.comparing import MarkedMove, NotOnMain, ScenarioComparison
from voicewell.bench.replaying import (
    DOLLARS_AN_HOUR_ALLOWED,
    ROOM_PHONES,
    ClipResult,
    Edited,
    Kept,
    Unchanged,
    Unheard,
    Unscored,
    WayOfHearing,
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
from voicewell.bench.said import counted
from voicewell.hearing import PLACE_LIMIT_SAMPLES

# Past this many bytes on the Home shelf, the summary warns of its cost (ADR 67).
HOME_SHELF_WARNING_BYTES = 15_000_000_000
# What a Quick look's summary opens and closes with, so the label is there however its output is cut (#116).
HINT = "Quick look: a hint, not a verdict. Only a full Bench run judges a change."


@dataclass(frozen=True)
class ScoredSide:
    """One side of a full run, as its summary says it: its `name`; how it `played` each Test clip, by name; how many
    of them the run's remake brought home for it, `clips_remade`; its `scenarios`' scores, of the clips it scored; and
    how it is `kept`."""

    name: str
    played: Mapping[str, ClipResult | Unheard | Unscored]
    clips_remade: int
    scenarios: Sequence[ScenarioResult]
    kept: Kept


@dataclass(frozen=True)
class NotScored:
    """A Test clip of a Scenario a `side` didn't score, and why: for want of a Recorded hearing that replays, or, a
    `bench_bug`, because its Transcript couldn't be scored, which correct scoring never meets (ADR 71)."""

    name: str
    scenario: str
    side: str
    why: str
    bench_bug: bool


@dataclass(frozen=True)
class AgainstMain:
    """Main's side, played beside the branch's in a full run, and each Scenario's `comparison` with it."""

    side: ScoredSide
    comparison: Sequence[ScenarioComparison]


@dataclass(frozen=True)
class LookedAtClip:
    """The one Test clip of a Scenario a Quick look played: its `scenario` and `name`, and how it played on `main` and
    on the `branch`."""

    scenario: str
    name: str
    main: ClipResult | Unheard | Unscored
    branch: ClipResult | Unheard | Unscored

    @property
    def better(self) -> bool:
        """Whether it got better on the branch: its headline down, scored on both."""
        return (
            isinstance(self.branch, ClipResult)
            and isinstance(self.main, ClipResult)
            and (my_headline := self.branch[HEADLINE]) is not None
            and (their_headline := self.main[HEADLINE]) is not None
            and my_headline < their_headline
        )


def when_said(ran_at: datetime) -> str:
    """When a run started at `ran_at`, as a person reads a time, as "2 December 2026 at 14:05 UTC"."""
    return f"{ran_at.day} {ran_at:%B %Y at %H:%M} UTC"


def full_run_said(
    when: str,
    remake: Receipt | None,
    in_set: int,
    branch: ScoredSide,
    main: AgainstMain | None,
    not_scored: Sequence[NotScored],
    home_shelf_bytes: int,
    deleted: Sequence[WayOfHearing],
) -> str:
    """The summary of a full run that started `when` on the `branch`'s side, and on `main`'s beside it when main
    played, each Scenario compared with main's: its remake's rental, as its receipt `remake` says
    it, of how many of the `in_set` Test clips for each side, None when there was none; each Scenario's scores, or
    against main's, the headline's and speed's moves marked real or not as the comparison marks them, and whether that
    makes a trade, the owner's call (spec #58), with "—" for a measure main's code doesn't have yet, named once (ADR
    75); what a room of Phones would cost an hour (ADR 76); how full the Home shelf is, `home_shelf_bytes`, and how many
    hearing versions were `deleted` from it; then warnings: Bench bugs first, then the clips `not_scored` and why, place
    gaps past half the limit (ADR 68), each clip the two sides played from different Cards' hearings, each side whose
    code was edited while the run played (ADR 72), the remake's own warnings, and the Home shelf past 15 GB (ADR 67)."""
    if main is None:
        lines = [
            *_scoreboard(branch.name, when, remake, branch.clips_remade, in_set, branch.scenarios),
            *_cost(branch.scenarios, None),
        ]
        card_noise: list[str] = []
    else:
        mains, comparison = main.side, main.comparison
        lines = [
            *_comparison(
                branch.name,
                when,
                remake,
                branch.clips_remade,
                in_set,
                mains.clips_remade,
                comparison,
                not_measured(mains.played.values()),
            ),
            *_cost(branch.scenarios, comparison),
        ]
        card_noise = [
            f"- {name} was played from a hearing made on {_a(mine.card)} for main and on {_a(theirs.card)} for "
            f"{branch.name}, so its move holds the two Cards' noise."
            for name, mine in mains.played.items()
            if isinstance(mine, ClipResult)
            and isinstance(theirs := branch.played[name], ClipResult)
            and mine.card != theirs.card
        ]
    # Main's side first, as it plays first.
    sides = [branch] if main is None else [main.side, branch]
    return _summary(
        lines,
        [*branch.scenarios, *([] if main is None else main.side.scenarios)],
        not_scored,
        card_noise,
        [side.name for side in sides if isinstance(side.kept, Edited)],
        [] if remake is None else remake.warnings(),
        home_shelf_bytes,
        deleted,
    )


def unchanged_said(branch: str, when: str) -> str:
    """The summary of a full run on `branch` that started `when` and played nothing, as nothing the Bench plays
    changed (ADR 72)."""
    return "\n".join(_unchanged(f"# The Bench on {branch} against main, {when}", branch)) + "\n"


def quick_look_said(branch: str, when: str, looked: Sequence[LookedAtClip] | Unchanged, folder: Path) -> str:
    """The summary of a Quick look on `branch` that started `when`, kept in `folder`: each Scenario's clip it `looked`
    at, the branch's headline and speed beside main's, and how many of them got better, marking no move real, as so few
    clips can't tell one apart (ADR 66), and naming a measure main's code doesn't have yet, showing it as "—" (ADR 75);
    or that nothing was played, as nothing the Bench plays changed. It opens and closes with the line saying it is a
    hint, not a verdict, and says inside them where it is kept (#116)."""
    heading = f"# Quick look on {branch} against main, {when}"
    lines = _unchanged(heading, branch) if isinstance(looked, Unchanged) else _looked_at_both(heading, looked)
    where = f"The results file and this summary are in {folder}."
    return "\n".join([HINT, "", *lines, "", where, "", HINT]) + "\n"


def _scoreboard(
    branch: str, ran_at: str, remake: Receipt | None, remade: int, in_set: int, results: Sequence[ScenarioResult]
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
    remake: Receipt | None,
    remade: int,
    in_set: int,
    mains_remade: int,
    comparison: Sequence[ScenarioComparison],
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
            remake.remade_the_recorded_hearings_of(
                f"{remade} of {in_set} Test clips for {branch} and {mains_remade} for main"
            ),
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
    kinds of Card it was worked out on; and, when the run is `comparison` with main, main's figure beside it,
    "—" when main's code doesn't have it yet (ADR 75)."""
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
        cards = sorted({clip.card for clip in result.test_clips})
        mains = "" if move is None else f", against {COST.figure_of(move.main)} on main"
        lines.append(
            f"- {result.scenario}: {COST.figure_of(result[COST])} an hour for {room}, worked out on "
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
    results: Sequence[ScenarioResult],
    unscored: Sequence[NotScored],
    card_noise: list[str],
    edited: list[str],
    rental_warnings: list[str],
    home_shelf_bytes: int,
    deleted: Sequence[WayOfHearing],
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


def _looked_at_both(heading: str, looked: Sequence[LookedAtClip]) -> list[str]:
    """A Quick look's summary, under `heading` and before its hint lines, of the clips it `looked` at on both sides."""
    not_on_main = not_measured(clip.main for clip in looked)
    better = sum(clip.better for clip in looked)
    return [
        heading,
        "",
        "The first Test clip of each Scenario, played on both. Each line gives the branch's words wrong, by tcpWER, and "
        "its speed, beside main's; lower is better for both. So few clips can't tell a real move from luck (ADR 66), "
        "so none is marked.",
        "",
        *_not_on_main_said(not_on_main),
        *(_looked_at(clip) for clip in looked),
        # Better is counted on the headline, so not while main's code doesn't have it (ADR 75).
        *([] if HEADLINE in not_on_main else ["", f"{better} of {len(looked)} better."]),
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
