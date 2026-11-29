"""A Bench run (ADR 22): every Scenario's Test clips played through the session from their Recorded hearings and
scored, with a results file for agents and a plain-English summary for the owner. Nothing passes or fails."""

import dataclasses
import json
import statistics
from concurrent.futures import ThreadPoolExecutor
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from voicewell.bench.comparing import MARKED, UNMARKED, MarkedMove, ScenarioComparison, compare
from voicewell.bench.home_shelf import HomeShelf
from voicewell.bench.recorded_hearings import Unheard, clear_unused_hearing_versions
from voicewell.bench.remaking import Order, Remaking, counted
from voicewell.bench.sides import MEASURES, ClipResult, PlayedHere, Side, Unscored
from voicewell.bench.test_clip_set import Recipe, Stopped, TestClip, open_test_clip_set
from voicewell.clock import Clock
from voicewell.hearing import PLACE_LIMIT_SAMPLES

__all__ = ["Machine", "Scoreboard", "compare_with_main", "play_the_scenarios"]

# Past this many bytes on the Home shelf, the summary warns of its cost (ADR 67).
HOME_SHELF_WARNING_BYTES = 15_000_000_000
RESULTS = "results.json"
SUMMARY = "summary.md"


@dataclass(frozen=True)
class Scoreboard:
    """A finished Bench run: the `folder` holding its results file and summary, and the `summary` itself."""

    folder: Path
    summary: str


@dataclass(frozen=True)
class Machine:
    """Where a Bench run plays: the Home shelf, `shelf`; the folder of this machine's copies of Test clip sets,
    `local_copies`; the folder each run writes its results file and summary to, in a new folder of its own, `runs`;
    and the clock."""

    shelf: HomeShelf
    local_copies: Path
    runs: Path
    clock: Clock


def play_the_scenarios(
    machine: Machine,
    scenarios: Sequence[Recipe],
    fingerprint: str,
    card_kind: str | None,
    here: PlayedHere,
    open_branches: Collection[str],
    remaking: Remaking,
) -> Scoreboard | Stopped:
    """A Bench run on main, or on a branch played alone: plays every Test clip of `scenarios` in the set kept under
    `fingerprint`, opened as `open_test_clip_set` opens it, each by `here` from a Recorded hearing on the Home shelf, on
    the kind of Card named `card_kind` when it names one, and scores each clip's Transcript by tcpWER against its Answer
    key (ADR 66), however many people and Temporary voices it has; a clip whose Transcript still can't be scored is
    named unscored with why, marked a Bench bug in the results file and first among the summary's warnings, and the run
    goes on (ADR 71). A Scenario's score is the mean of its scored clips', and no score is averaged across Scenarios.

    Every clip is replayed on this machine first, and only the clips with no Recorded hearing that replays are
    remade, all in one rental through `remaking`, on GPUs of that kind if one is named, by `here`'s code; then
    replayed again (ADR 46). Stopped, naming each such clip and why, when the remake stops; or when a hearing it
    brought home still won't replay, naming each clip and Phone. A remake that stopped at its quote leaves the clips
    it didn't reach unscored, each named, for the next run to remake.

    Writes the run's results file, `results.json`, and its summary, `summary.md`, to a new folder in the machine's
    `runs` named by the time on its clock and `here`'s branch. Both say how many clips were remade, what the rental cost
    (ADR 45), and whether it stopped at its quote; beside them, `gpu-1.log` and on, what each GPU the remake rented
    printed, its App log entries among it (ADR 36), in the order they were rented. The results file says what each side
    played with: its commit, its models' builds, window, Times heard and converter, and each kind of Card that heard a
    clip it scored; and holds each scored clip's largest place gap and the kind of Card that heard it, and both warn of
    a gap past half the limit (ADR 68). Then clears the Home shelf of hearing versions unused for 30 days, as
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
    here: PlayedHere,
    main: Side,
    open_branches: Collection[str],
    remaking: Remaking,
) -> Scoreboard | Stopped:
    """A Bench run on a branch: as `play_the_scenarios`, but `main` plays the same Test clips too, from its own
    Recorded hearings, its stale ones remade in the same rental by its own code, and each Scenario is compared with
    main's clip by clip, the headline's and speed's moves marked real or not as `compare` marks them (spec #58,
    stories 80 to 84). Both sides play at once, and the branch plays each clip from a hearing made on the Card main's
    was, where it has one, the summary warning of each clip the two played from different Cards' hearings. Stopped, with
    nothing played, when the set can't be opened on either side."""
    return _run(machine, scenarios, fingerprint, card_kind, here, main, open_branches, remaking)


def _run(
    machine: Machine,
    scenarios: Sequence[Recipe],
    fingerprint: str,
    card_kind: str | None,
    here: PlayedHere,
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
    played: _Played = {side.name: {} for side in sides}
    every_name = [clip.name for clip in opened.test_clips]
    played_with = _play(sides, fingerprint, {side.name: every_name for side in sides}, card_kind, played)
    if isinstance(played_with, Stopped):
        return played_with
    remade = _remake_stale(sides, fingerprint, opened.test_clips, card_kind, remaking, played)
    if isinstance(remade, Stopped):
        return remade
    remake, clips_remade, printed = remade.remake, remade.clips_remade, remade.printed
    results, unscored = _scored(scenarios, opened.test_clips, played[branch], branch)
    when = f"{ran_at.day} {ran_at:%B %Y at %H:%M} UTC"
    # Every side's results, for the warnings.
    every_result = list(results)
    mains = None
    comparison = None
    card_noise: list[str] = []
    if main is None:
        lines = _scoreboard(branch, when, remake, results)
    else:
        main_results, main_unscored = _scored(scenarios, opened.test_clips, played[main.name], main.name)
        unscored += main_unscored
        every_result += main_results
        mains = {
            "played": main.name,
            "played_with": _with_cards(played_with[main.name], played[main.name]),
            # Main's share of the one rental both sides' clips were remade in, as the branch's "remake" gives its own.
            "remake": None
            if remake is None
            else dataclasses.asdict(replace(remake, test_clips_remade=clips_remade[main.name])),
            "scenarios": [dataclasses.asdict(scenario) for scenario in main_results],
        }
        comparison = [
            compare(mine.scenario, theirs.test_clips, mine.test_clips)
            for mine, theirs in zip(results, main_results, strict=True)
        ]
        lines = _comparison(branch, when, remake, clips_remade[main.name], comparison)
        card_noise = [
            f"- {name} was played from a hearing made on {_a(mine.card)} for main and on {_a(theirs.card)} for "
            f"{branch}, so its move holds the two Cards' noise."
            for name, mine in played[main.name].items()
            if isinstance(mine, ClipResult)
            and isinstance(theirs := played[branch][name], ClipResult)
            and mine.card != theirs.card
        ]
    deleted = clear_unused_hearing_versions(
        machine.shelf, opened.test_clips, here.builds, branch, open_branches, ran_at
    )
    home_shelf_bytes = machine.shelf.size_in_bytes()
    folder = machine.runs / f"{ran_at:%Y-%m-%d-%H%M%S}-{branch.replace('/', '-')}"
    folder.mkdir(parents=True)
    (folder / RESULTS).write_text(
        json.dumps(
            {
                "branch": branch,
                "ran_at": ran_at.isoformat(),
                "test_clip_set": fingerprint,
                "place_limit_samples": PLACE_LIMIT_SAMPLES,
                "played_with": _with_cards(played_with[branch], played[branch]),
                "remake": None if remake is None else dataclasses.asdict(remake),
                "scenarios": [dataclasses.asdict(scenario) for scenario in results],
                "main": mains,
                "comparison": None
                if comparison is None
                else {"scenarios": [_comparison_as_results(compared) for compared in comparison]},
                "not_scored": [dataclasses.asdict(clip) for clip in unscored],
                "home_shelf_bytes": home_shelf_bytes,
                "hearing_versions_deleted": deleted,
            },
            indent=1,
        )
    )
    summary = _summary(lines, every_result, unscored, card_noise, home_shelf_bytes, deleted)
    (folder / SUMMARY).write_text(summary)
    for number, gpus_output in enumerate(printed, start=1):
        (folder / f"gpu-{number}.log").write_text(gpus_output)
    return Scoreboard(folder, summary)


# How each side played each Test clip, by the side's name and then the clip's.
_Played = dict[str, dict[str, ClipResult | Unheard | Unscored]]


def _play(
    sides: Sequence[Side],
    fingerprint: str,
    names: Mapping[str, Collection[str]],
    card_kind: str | None,
    played: _Played,
) -> dict[str, dict[str, object]] | Stopped:
    """Plays each Test clip named in `names` for its side, by the side's name, of the set kept under `fingerprint`,
    from hearings on the kind of Card named `card_kind` when it names one, into `played`; and what each side that
    played played with, by its name. Stopped, saying which side, when one can't play.

    Every side plays at once, main's among them, first of `sides` (#105). A branch's clip is played from a hearing
    made on the Card main played it from where it has one (`_first_on`), so one that first played from another Card's
    is played again, once main's has played: just as when the branch played after main."""
    with ThreadPoolExecutor(len(sides)) as sides_at_once:
        playing = {
            side.name: sides_at_once.submit(side.play, fingerprint, dict.fromkeys(names[side.name]), card_kind)
            for side in sides
            if names[side.name]
        }
    played_with = {}
    for side_name, future in playing.items():
        if isinstance(playing_side := future.result(), Stopped):
            return Stopped(f"{side_name} can't be played: {playing_side.reason}")
        played[side_name] |= playing_side.clips
        played_with[side_name] = playing_side.played_with
    for side in sides[1:]:
        first_on = _first_on(played, sides[0], side, names[side.name])
        again = {
            name: card
            for name, card in first_on.items()
            if card is not None
            and not (isinstance(outcome := played[side.name][name], ClipResult) and outcome.card == card)
        }
        if again:
            replayed = side.play(fingerprint, again, card_kind)
            assert not isinstance(replayed, Stopped), "the set opened a moment ago"
            played[side.name] |= replayed.clips
    return played_with


def _with_cards(
    played_with: dict[str, object], played: Mapping[str, ClipResult | Unheard | Unscored]
) -> dict[str, object]:
    """What a side `played_with`, as the results file holds it, with every kind of Card that heard a clip it scored,
    as `played` says."""
    return {
        **played_with,
        "cards": sorted({outcome.card for outcome in played.values() if isinstance(outcome, ClipResult)}),
    }


def _first_on(played: _Played, main: Side, side: Side, names: Collection[str]) -> dict[str, str | None]:
    """Each Test clip named in `names` with the kind of Card whose hearing `side` tries first: on a branch's side,
    the one main's side played it from, as `played` says, so both sides' moves hold one Card's noise (spec #58,
    story 64); none on main's, which is the one the branch follows."""
    return {
        name: outcome.card
        if side is not main and isinstance(outcome := played[main.name].get(name), ClipResult)
        else None
        for name in names
    }


def _remake_stale(
    sides: Sequence[Side],
    fingerprint: str,
    clips: Sequence[TestClip],
    card_kind: str | None,
    remaking: Remaking,
    played: _Played,
) -> "_Remade | Stopped":
    """Remakes, in one rental through `remaking`, every Test clip of `clips` that a side `played` with no Recorded
    hearing that replays, each by its own side's code, the last of `sides` being this run's, and replays them into
    `played`. A clip the remake didn't reach, having stopped at its quote, is left unheard, saying so. Stopped, saying
    why, when the remake stops, or when a hearing it brought home still won't replay."""
    by_name = {clip.name: clip for clip in clips}
    stale = {
        side.name: [name for name, outcome in played[side.name].items() if isinstance(outcome, Unheard)]
        for side in sides
    }
    clips_remade = dict.fromkeys(stale, 0)
    if not any(stale.values()):
        return _Remade(None, clips_remade, ())
    orders = [Order(side.code(), [by_name[name] for name in stale[side.name]]) for side in sides]
    rental = remaking.remake(fingerprint, orders, card_kind)
    if isinstance(rental, Stopped):
        return Stopped(f"{_whys(stale, played)}. Remaking them stopped: {rental.reason}")
    before = {side: dict(outcomes) for side, outcomes in played.items()}
    replayed = _play(sides, fingerprint, stale, card_kind, played)
    assert not isinstance(replayed, Stopped), "the set opened a moment ago"
    still = {side: [name for name in stale[side] if isinstance(played[side][name], Unheard)] for side in stale}
    # A clip the remake didn't reach is refused just as before; one it brought home is refused anew.
    unreached = {
        side: [name for name in refused if rental.stopped_at_its_quote and played[side][name] == before[side][name]]
        for side, refused in still.items()
    }
    brought_home = {side: [name for name in refused if name not in unreached[side]] for side, refused in still.items()}
    clips_remade = {side: len(stale[side]) - len(still[side]) for side in stale}
    remake = _RemakeResults(
        clips_remade[sides[-1].name],
        len(clips),
        rental.gpus,
        f"{rental.cost:.2f}",
        f"{rental.billed_so_far:.2f}",
        f"{rental.quote:.2f}",
        rental.stopped_at_its_quote,
    )
    if any(brought_home.values()):
        return Stopped(
            f"Recorded hearings just remade on rented GPUs, about ${remake.cost_dollars} spent by price × time, still "
            "won't replay on this "
            f"machine: {_whys(brought_home, played)}"
        )
    # Clips a remake stopped at its quote didn't reach stay unscored, and the next remake hears them.
    for side_name, unreached_here in unreached.items():
        played[side_name] |= {
            name: Unheard(
                f"{name} wasn't reached by the remake, which stopped at its ${remake.quote_dollars} quote; the next "
                "Bench run remakes it"
            )
            for name in unreached_here
        }
    return _Remade(remake, clips_remade, rental.printed)


def _scored(
    scenarios: Sequence[Recipe],
    clips: Sequence[TestClip],
    played: Mapping[str, ClipResult | Unheard | Unscored],
    side: str,
) -> tuple[list["_ScenarioResult"], list["_NotScored"]]:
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
                    unscored.append(_NotScored(clip.name, clip.scenario, side, why, bench_bug=False))
                case Unscored(why):
                    unscored.append(_NotScored(clip.name, clip.scenario, side, why, bench_bug=True))
                case ClipResult() as result:
                    scored.append(result)
        results.append(_ScenarioResult.of(recipe.scenario, scored))
    return results, unscored


def _whys(clips: Mapping[str, list[str]], played: Mapping[str, Mapping[str, ClipResult | Unheard | Unscored]]) -> str:
    """Why each of `clips`, by the side that played it, has no Recorded hearing that replays, as `played` says."""
    return "; ".join(
        f"on {side}, {outcome.why}"
        for side, names in clips.items()
        for name in names
        if isinstance(outcome := played[side][name], Unheard)
    )


@dataclass(frozen=True)
class _RemakeResults:
    """The run's remake, as the results file holds it: how many Test clips it remade for one side, of how many in the
    set, on how many GPUs; what the whole rental cost by each GPU's price and the time the Bench measured, what RunPod
    had billed for it when asked straight after, often less as RunPod bills late, and what it was quoted, in dollars;
    and whether it stopped at its quote."""

    test_clips_remade: int
    test_clips: int
    gpus: int
    cost_dollars: str
    runpod_billed_dollars_so_far: str
    quote_dollars: str
    stopped_at_its_quote: bool


@dataclass(frozen=True)
class _Remade:
    """What remaking a run's stale Recorded hearings came to: `remake`, the remake as the results file holds it, None
    when none was needed; `clips_remade`, how many clips it brought home for each side, by the side's name; and
    `printed`, what each GPU it rented printed, in the order they were rented."""

    remake: _RemakeResults | None
    clips_remade: dict[str, int]
    printed: tuple[str, ...]


@dataclass(frozen=True)
class _NotScored:
    """A Test clip not scored, and why, as the results file holds it: for want of a Recorded hearing that replays,
    or, a `bench_bug`, because its Transcript couldn't be scored, which correct scoring never meets (ADR 71)."""

    name: str
    scenario: str
    side: str
    why: str
    bench_bug: bool


@dataclass(frozen=True)
class _ScenarioResult:
    """One Scenario's measures, each the mean of its scored clips' so every clip weighs the same, or None when no
    clip was scored, as the results file holds them: tcpWER, greedy tcORC-WER (ADR 71) and the wrong person's share, and the shares of
    the words said that were missed, extra, Overheard within extra, and misheard; speed's median and 90th percentile,
    each the mean of the clips with any right words, or None when none had any; and each scored clip's."""

    scenario: str
    tcpwer: float | None
    greedy_tcorc_wer: float | None
    wrong_person: float | None
    missed: float | None
    extra: float | None
    misheard: float | None
    overheard: float | None
    speed_median_s: float | None
    speed_90th_percentile_s: float | None
    test_clips: list[ClipResult]

    @classmethod
    def of(cls, scenario: str, clips: list[ClipResult]) -> "_ScenarioResult":
        """Scenario `scenario`'s measures from its `clips`'."""

        return cls(scenario=scenario, **{measure: _mean_of(measure, clips) for measure in MEASURES}, test_clips=clips)


def _mean_of(measure: str, clips: list[ClipResult]) -> float | None:
    """The mean of `measure` over the `clips` that have it, or None when none has."""
    there = [value for clip in clips if (value := getattr(clip, measure)) is not None]
    return statistics.mean(there) if there else None


def _scoreboard(branch: str, ran_at: str, remake: _RemakeResults | None, results: list[_ScenarioResult]) -> list[str]:
    """The run's scoreboard in plain English, as main's runs give it: its remake, if any, and what it really cost
    (ADR 45); then one line per Scenario and no average across them (ADR 22)."""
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
            f"Remade {remake.test_clips_remade} of {remake.test_clips} Test clips on {_gpus(remake)}, "
            + _what_it_cost(remake),
            "",
        ]
    for result in results:
        if result.tcpwer is None:
            lines.append(f"- {result.scenario}: not scored, as none of its Test clips could be scored")
            continue
        clips = counted(len(result.test_clips), "Test clip")
        speed = (
            "No word was right, so speed can't be told."
            if result.speed_median_s is None
            else f"Words became final typically {result.speed_median_s:.2f} s after being said, and the slowest one "
            f"in ten {result.speed_90th_percentile_s:.2f} s after."
        )
        lines.append(
            f"- {result.scenario}: {result.tcpwer:.1%} of words wrong, over {clips}. {result.greedy_tcorc_wer:.1%} wrong "
            f"whoever said them (greedy tcORC-WER), {result.wrong_person:.1%} credited to the wrong person; "
            f"{result.missed:.1%} missed, {result.extra:.1%} extra ({result.overheard:.1%} Overheard), "
            f"{result.misheard:.1%} misheard. {speed}"
        )
    return lines


def _a(card: str) -> str:
    """The kind of Card named `card` with its article, as "an NVIDIA L4"."""
    # RunPod's names begin with the maker's, said letter by letter or, as NVIDIA, from a vowel sound.
    return f"{'an' if card[0] in 'AEFHILMNORSX' else 'a'} {card}"


def _gpus(remake: _RemakeResults) -> str:
    """How many GPUs `remake` rented, in words."""
    return counted(remake.gpus, "rented GPU")


def _what_it_cost(remake: _RemakeResults) -> str:
    """What `remake` cost, as the summary says it, to the end of a sentence: by price and time, as RunPod bills late
    (ADR 45), and whether it stopped at its quote."""
    return f"about ${remake.cost_dollars} by price × time" + (
        f", stopping at its ${remake.quote_dollars} quote." if remake.stopped_at_its_quote else "."
    )


# How the summary words each marked measure: the branch's figure in a sentence, how a figure is written, and how a
# difference is, with its unit.
_MARKED_AS = {
    "tcpwer": ("{} of words wrong", "{:.1%}", "{:+.1f}", "points"),
    "speed_median_s": ("words became final typically {} after being said", "{:.2f} s", "{:+.2f}", "s"),
    "speed_90th_percentile_s": (
        "the slowest one word in ten became final {} after being said",
        "{:.2f} s",
        "{:+.2f}",
        "s",
    ),
}
# How the summary names each measure it shows without a mark.
_UNMARKED_AS = {
    "greedy_tcorc_wer": "wrong whoever said them (greedy tcORC-WER)",
    "wrong_person": "credited to the wrong person",
    "missed": "missed",
    "extra": "extra",
    "misheard": "misheard",
    "overheard": "Overheard",
}


def _comparison(
    branch: str, ran_at: str, remake: _RemakeResults | None, mains_remade: int, comparison: list[ScenarioComparison]
) -> list[str]:
    """The branch against main in plain English (spec #58, story 84): its remake, if any, and what it really cost
    (ADR 45); what got better and what got worse beyond what the Test clips can tell apart, and what stayed within,
    on the headline and speed; whether that makes a trade, the owner's call; then the other numbers, unmarked."""
    lines = [
        f"# The Bench on {branch} against main, {ran_at}",
        "",
        "Each Scenario's Test clips are played on both, and each move is the branch's score minus main's, clip by "
        "clip. A move in the words wrong, by tcpWER, or in speed is beyond what the Test clips can tell apart when "
        "the 95% confidence range of that difference excludes no change (ADR 66). Lower is better for both. Nothing "
        "passes or fails.",
        "",
    ]
    if remake is not None:
        lines += [
            f"Remade on {_gpus(remake)} the Recorded hearings of {remake.test_clips_remade} of {remake.test_clips} "
            f"Test clips for {branch} and {mains_remade} for main, " + _what_it_cost(remake),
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
            f"{move.branch:.1%} {_UNMARKED_AS[measure]} against {move.main:.1%}"
            for measure in UNMARKED
            if (move := compared.moves[measure]) is not None
        ]
        if unmarked:
            lines.append(f"- {compared.scenario}, the branch against main: {', '.join(unmarked)}.")
    return lines


def _marked(measure: str, move: MarkedMove) -> str:
    """A marked measure's `move` in words: the branch's figure, then main's and the difference with its range."""
    sentence, figure, difference, unit = _MARKED_AS[measure]
    branch_figure = sentence.format(figure.format(move.branch))
    if move.difference == 0:
        return f"{branch_figure}, as on main"
    # Shares' differences are written in points, as 1.5 points for 0.015.
    scale = 100 if measure == "tcpwer" else 1
    low, high = move.range
    return (
        f"{branch_figure}, {'down' if move.difference < 0 else 'up'} from {figure.format(move.main)} on main "
        f"({difference.format(move.difference * scale)} {unit}; 95% range {difference.format(low * scale)} to "
        f"{difference.format(high * scale)} {unit})"
    )


def _comparison_as_results(compared: ScenarioComparison) -> dict[str, object]:
    """One Scenario's comparison as the results file holds it."""
    return {
        "scenario": compared.scenario,
        "test_clips": compared.test_clips,
        **{measure: None if move is None else dataclasses.asdict(move) for measure, move in compared.moves.items()},
        "differences_by_test_clip": compared.differences,
    }


def _summary(
    lines: list[str],
    results: list[_ScenarioResult],
    unscored: list[_NotScored],
    card_noise: list[str],
    home_shelf_bytes: int,
    deleted: list[str],
) -> str:
    """The run in plain English for the owner, `lines` followed by how full the Home shelf is and how many hearing
    versions unused for 30 days were deleted from it; then warnings: Bench bugs first, then clips not scored and why, place gaps past half
    the limit in `results`, the `card_noise` lines of clips the two sides played from different Cards' hearings, and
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
    if unscored or near or card_noise or full:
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
    if full:
        lines.append(
            # Tigris's price, as ADR 67 gives it.
            f"- {held}, past {limit}: at about 2 cents a GB a month, it costs about "
            f"${home_shelf_bytes / 1e9 * 0.02:.2f} a month (ADR 67)."
        )
    return "\n".join(lines) + "\n"
