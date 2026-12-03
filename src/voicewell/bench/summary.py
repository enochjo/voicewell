"""A Bench run's summary (ADR 140), a full run's or a Quick look's alike: the run in plain English for the owner, each
Scenario on its own with no average or verdict across them, no move passing or failing, and each ADR 100 limit marked
passed or broken Scenario by Scenario; a Quick look's worded as a hint. It
only words what the run found, as its Findings hold it; the Report keeps the words in the run's folder. It also words
one side played alone, never compared with main, as tuning reports each value tried (`said_alone`)."""

from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

from voicewell.bench.findings import AgainstMain, Found, MarkedMove, Move, NotOnMain, NotScored, ScenarioComparison
from voicewell.bench.mains_newest_result import how_far_behind, why_main_was_played
from voicewell.bench.replaying import (
    HEADLINE,
    HELD_TO_A_LIMIT,
    MARKED,
    UNMARKED,
    Measure,
    Remade,
    Reused,
    ScenarioResult,
    WayOfHearing,
)
from voicewell.bench.run_record import Clips, counted
from voicewell.hearing import PLACE_LIMIT_SAMPLES

# Past this many bytes on the Home shelf, the summary warns of its cost (ADR 120).
HOME_SHELF_WARNING_BYTES = 15_000_000_000
# What a Quick look's summary opens and closes with, so the label is there however its output is cut (#116).
HINT = "Quick look: a hint, not a verdict. Only a full Bench run judges a change."


def when_said(ran_at: datetime) -> str:
    """When a run started at `ran_at`, as a person reads a time, as "2 December 2026 at 14:05 UTC"."""
    return f"{ran_at.day} {ran_at:%B %Y at %H:%M} UTC"


def said(when: str, found: Found, home_shelf_bytes: int, deleted: Sequence[WayOfHearing], folder: Path) -> str:
    """The summary of a run that started `when`, kept in `folder`, as it `found`: first, why main was played, when it
    was for want of a main's newest result to reuse; its remake, if any, of how many of the Test clips played for
    each side; each Scenario against main's, which main's newest result it was and how far behind main it is, the
    headline's and Final's moves marked real or not as the comparison marks them, and whether that makes a trade, the
    owner's call (spec #58), with "—" for a measure main's code doesn't have yet, named once (ADR 142); each Measure
    that carries an ADR 100 limit beside it, as the cost; how full the Home shelf is, `home_shelf_bytes`, and how many hearing versions
    were `deleted` from it; then warnings: Bench bugs first, then the clips not scored and why, place gaps past half
    the limit (ADR 141), each clip the two sides played from different Cards' hearings, the remake's own warnings, and
    the Home shelf past 15 GB (ADR 120); and last, where it is kept.

    A Quick look's says its moves are a hint, marking none real, as so few clips can't tell a real move from luck, and
    how many Scenarios got better (ADR 142); it opens and closes with the line saying it is a hint, not a verdict
    (#116), so its line saying why main was played is its second."""
    branch, main, remake = found.branch, found.main, found.remake
    hint = found.clips is Clips.FIRST_OF_EACH_SCENARIO
    lines = [
        *_why_main_is_shown_as_it_is(main, found.clips),
        *(
            _hinted_against(branch.name, when, main)
            if hint
            else _against(branch.name, when, remake, branch.clips_remade, found.played, main)
        ),
        *_unmarked(main),
        *_beside_their_limits(branch.scenarios, main.comparison),
    ]
    card_noise = [
        f"- {clip.name} was played from a hearing made on {_a(clip.mains)} for main and on {_a(clip.branchs)} for "
        f"{branch.name}, so its move holds the two Cards' noise."
        for clip in found.on_other_cards
    ]
    summary = _summary(
        lines,
        [*branch.scenarios, *main.side.scenarios],
        found.not_scored,
        card_noise,
        [] if remake is None else remake.receipt.warnings(),
        home_shelf_bytes,
        deleted,
    )
    summary += f"\nThe results file and this summary are in {folder}.\n"
    return f"{HINT}\n\n{summary}\n{HINT}\n" if hint else summary


def said_alone(results: Sequence[ScenarioResult], unscored: Sequence[NotScored]) -> list[str]:
    """The lines saying how one side played, Scenario by Scenario as `results` hold them, never compared with main, as
    a tuning report words each value tried: each Scenario's headline, then its other Measures, unmarked; each Measure
    held to an ADR 100 limit beside it, passed or broken, as a run's summary says them; and warnings, as a run's
    summary words them: the clips not scored, `unscored`, Bench bugs first, and each beat replayed past half the place
    limit (ADR 141)."""
    lines = []
    for result in results:
        lines.append(f"- {result.scenario}: {HEADLINE.said(result[HEADLINE])}.")
        lines.append(f"- {result.scenario}: {', '.join(measure.said(result[measure]) for measure in UNMARKED)}.")
    lines += ["", "Held to ADR 100's limits:", ""]
    lines += [
        f"- {result.scenario}: {_on_its_cards(measure, result)}; {measure.held_said(result[measure])}."
        for measure in HELD_TO_A_LIMIT
        for result in results
        if result.test_clips
    ]
    if warned := _warned(results, unscored):
        lines += ["", "Warnings:", "", *warned]
    return lines


def _why_main_is_shown_as_it_is(main: AgainstMain, clips: Clips) -> list[str]:
    """The summary's first line, and a blank line after: why main wasn't played, when its code couldn't play the set,
    or why it was played, when it was for want of a main's newest result to reuse; none otherwise."""
    if (unplayable := main.unplayable) is not None:
        return [
            "Main wasn't played: its code can't open this Test clip set, as when the branch adds a Scenario, so the "
            f"branch is shown alone, with — for main. Main's own Bench said: {unplayable.why}",
            "",
        ]
    return [] if main.played_because is None else [why_main_was_played(main.played_because, clips), ""]


def _a(card: str) -> str:
    """The kind of Card named `card` with its article, as "an NVIDIA L4"."""
    # RunPod's names begin with the maker's, said letter by letter or, as NVIDIA, from a vowel sound.
    return f"{'an' if card[0] in 'AEFHILMNORSX' else 'a'} {card}"


def _against(
    branch: str, ran_at: str, remake: Remade | None, remade: int, played: int, against: AgainstMain
) -> list[str]:
    """A full run's branch against main in plain English (spec #58, story 84), as the run found it `against` main:
    which main's newest result main's scores are, when reused, as `how_far_behind` says it; which measures main's code
    doesn't have yet, if any, shown as "—" on main (ADR 142); its remake, if any, of `remade` of the `played` Test
    clips for the branch and as many as main's side had remade for main, and what it really cost (ADR 132); what got
    better and what got worse beyond what the Test clips can tell apart, and what stayed within, on the headline and
    Final, saying first that no Real move can be judged on whichever of them main lacks, with the branch's figure for
    it against "—"; and whether that makes a trade, the owner's call."""
    lines = [
        f"# The Bench on {branch} against main, {ran_at}",
        "",
        "Each Scenario's Test clips are played on both, and each move is the branch's score minus main's, clip by "
        "clip. A move in the words wrong, by tcpWER, or in Final is beyond what the Test clips can tell apart when "
        "the 95% confidence range of that difference excludes no change (ADR 142). Lower is better for both. No move "
        "passes or fails.",
        "",
        *_mains_said(against),
    ]
    if remake is not None:
        lines += [
            remake.remade_the_recorded_hearings_of(
                f"{remade} of {played} Test clips for {branch} and {against.side.clips_remade} for main"
            ),
            "",
        ]
    better, worse, unjudged = against.better, against.worse, against.unjudged
    if against.unplayable:
        lines += [
            "No Real move can be judged, as main wasn't played; the branch's figures:",
            *(f"- {one.scenario}: {_marked(one.measure, one.move)}" for one in against.unjudged_moves),
            "",
        ]
    elif unjudged:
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
            moved = [f"- {one.scenario}: {_marked(one.measure, one.move)}" for one in moves]
            lines += [f"{title}: nothing.", ""] if not moved else [f"{title}:", "", *moved, ""]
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
    return lines


def _hinted_against(branch: str, ran_at: str, against: AgainstMain) -> list[str]:
    """A Quick look's branch against main in plain English, as it found it `against` main: which main's newest result
    main's scores are, and which measures main's code doesn't have yet, as a full run's summary says them; each move
    on the headline and Final, marked neither way, as so few clips can't tell a real move from luck (ADR 142); and how
    many Scenarios got better on the headline, unless main's code doesn't have it yet."""
    headline = against.on_the_headline
    better = sum(one.move.difference < 0 for one in headline)
    return [
        f"# Quick look on {branch} against main, {ran_at}",
        "",
        "The first Test clip of each Scenario, played on both, and each move is the branch's score minus main's. Lower "
        "is better for both. So few clips can't tell a real move from luck (ADR 142), so none is marked.",
        "",
        *_mains_said(against),
        *(f"- {one.scenario}: {_moved(one.measure, one.move)}" for one in against.within),
        *(f"- {one.scenario}: {_moved(one.measure, one.move)}" for one in against.unjudged_moves),
        "",
        *([] if not headline else [f"{better} of {len(headline)} Scenarios better.", ""]),
    ]


def _mains_said(against: AgainstMain) -> list[str]:
    """The lines saying which main's newest result main's scores are, when reused, as `how_far_behind` says it, and
    which measures main's code doesn't have yet, if any."""
    reused = against.side.kept
    if against.unplayable:
        # The summary's first line already says main wasn't played.
        return []
    return [*(how_far_behind(reused) if isinstance(reused, Reused) else []), *_not_on_main_said(against.not_on_main)]


def _unmarked(against: AgainstMain) -> list[str]:
    """The other numbers of each Scenario `against` main, unmarked, the branch's against main's."""
    lines = ["Not marked, since at 95% one number in twenty would be marked by luck (ADR 142):", ""]
    for compared in against.comparison:
        unmarked = [
            f"{measure.said(move.branch)} against {measure.figure_of(_mains(move))}"
            for measure in UNMARKED
            if (move := compared.moves[measure]) is not None and move.branch is not None
        ]
        if unmarked:
            lines.append(f"- {compared.scenario}, the branch against main: {', '.join(unmarked)}.")
    return lines


def _mains(move: Move | NotOnMain | None) -> float | None:
    """Main's mean in `move`: None when there is no move, or main's code doesn't have its measure yet (ADR 142)."""
    return move.main if isinstance(move, Move) else None


def _beside_their_limits(results: Sequence[ScenarioResult], comparison: Sequence[ScenarioComparison]) -> list[str]:
    """Each Measure that carries an ADR 100 limit, shown the same way beside it: a blank line, then for each such
    measure and each Scenario of `results` with a Test clip scored, the branch's figure, main's beside it, as
    `comparison` with main holds it, "—" when main's code doesn't have it yet (ADR 142), and the limit, which marks the
    branch's figure passed or broken, Scenario by Scenario, with no verdict across them (ADR 140); a measure that names
    the Card, as the cost does, names the kinds of Card the branch's clips were heard on after its figure."""
    lines = ["", "Held to ADR 100's limits, the branch against main:", ""]
    for measure in HELD_TO_A_LIMIT:
        for number, result in enumerate(results):
            if not result.test_clips:
                # Said above to be not scored.
                continue
            mains = measure.figure_of(_mains(comparison[number].moves[measure]))
            lines.append(
                f"- {result.scenario}: {_on_its_cards(measure, result)}, against {mains} on main; "
                f"{measure.held_said(result[measure])}."
            )
    return lines


def _on_its_cards(measure: Measure, result: ScenarioResult) -> str:
    """`result`'s figure for `measure`, followed, for a measure that names the Card, as the cost does, by the kinds of
    Card its clips were heard on, as "$0.42 an hour on an NVIDIA RTX A4000"."""
    if not measure.names_the_card:
        return measure.said(result[measure])
    cards = dict.fromkeys(clip.card for clip in result.test_clips)
    return f"{measure.said(result[measure])} on {' and '.join(_a(card) for card in cards)}"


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


def _moved(measure: Measure, move: MarkedMove | NotOnMain) -> str:
    """A marked measure's `move` in words, as a hint: the branch's figure, then main's, or "—" when main's code doesn't
    have the measure yet (ADR 142)."""
    branch_figure = measure.said(move.branch)
    if isinstance(move, NotOnMain):
        return f"{branch_figure} against — on main"
    if move.difference == 0:
        return f"{branch_figure}, as on main"
    return f"{branch_figure}, {'down' if move.difference < 0 else 'up'} from {measure.figure_of(move.main)} on main"


def _marked(measure: Measure, move: MarkedMove | NotOnMain) -> str:
    """A marked measure's `move` in words, as `_moved` says it, with the difference and its range after a move."""
    if isinstance(move, NotOnMain) or move.difference == 0:
        return _moved(measure, move)
    return f"{_moved(measure, move)} {measure.moved_said(move.difference, *move.range)}"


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
    warned = [*_warned(results, unscored), *card_noise]
    if warned or rental_warnings or full:
        lines += ["", "Warnings:", ""]
    lines += warned
    lines += [f"- {warning}" for warning in rental_warnings]
    if full:
        lines.append(
            # Tigris's price, as ADR 120 gives it.
            f"- {held}, past {limit}: at about 2 cents a GB a month, it costs about "
            f"${home_shelf_bytes / 1e9 * 0.02:.2f} a month (ADR 120)."
        )
    return "\n".join(lines) + "\n"


def _warned(results: Sequence[ScenarioResult], unscored: Sequence[NotScored]) -> list[str]:
    """The warnings of what was played, a line each: Bench bugs first, then the clips not scored and why, of
    `unscored`, then each clip of `results` replayed past half the place limit (ADR 141)."""
    # A Bench bug comes first: the run kept its other scores and its remake, but the bug wants fixing.
    return [
        *(
            f"- A Bench bug, to fix before trusting this run: on {clip.side}, {clip.why}; its traceback was printed, "
            "and the clip is left unscored."
            for clip in unscored
            if clip.bench_bug
        ),
        *(f"- Not scored on {clip.side}: {clip.why}." for clip in unscored if not clip.bench_bug),
        *(
            f"- {clip.name} replayed with a beat {clip.largest_place_gap_samples} samples from where its Recorded "
            f"hearing kept it, past half the limit of {PLACE_LIMIT_SAMPLES}."
            for result in results
            for clip in result.test_clips
            if clip.place_gap_warning
        ),
    ]
