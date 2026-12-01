"""A Bench run (ADR 22): every Scenario's Test clips played through the session from their Recorded hearings and
scored, with a results file for agents and a plain-English summary for the owner. Nothing passes or fails."""

import dataclasses
import json
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Protocol

from voicewell.bench import replaying
from voicewell.bench.comparing import MARKED, UNMARKED, MarkedMove, NotOnMain, ScenarioComparison, compare
from voicewell.bench.home_shelf import HomeShelf
from voicewell.bench.recorded_hearings import clear_unused_hearing_versions
from voicewell.bench.bench_rental import runpod_logs_not_kept_said, where_gpu_logs_are
from voicewell.bench.remaking import Order, Remaking, code_of, counted
from voicewell.bench.replaying import (
    ClipResult,
    Edited,
    Kept,
    KeptSide,
    Labelled,
    Lane,
    Played,
    Recipe,
    Reused,
    ScenarioResult,
    Scores,
    Side,
    SideHere,
    Stale,
    Stopped,
    TestClip,
    TurnToPlay,
    Unchanged,
    Unheard,
    Unlabelled,
    Unscored,
    clip_as_results,
    mains_scores_as_results,
    not_measured,
    open_test_clip_set,
    read_kept,
    scores_as_results,
)
from voicewell.clock import Clock
from voicewell.hearing import PLACE_LIMIT_SAMPLES

__all__ = ["Machine", "PlayedHere", "Scoreboard", "compare_with_main", "play_the_scenarios", "quick_look"]


class OwnSide(Side, Protocol):
    """A Bench run's own side, whose code hears with a Listener whose models are at `builds`."""

    builds: tuple[str, ...]


class PlayedHere(SideHere):
    """A side played by the code of this process, as Replaying's `SideHere`, named `name`, of the commit named
    `commit`, on `scenarios`, from the Recorded hearings on `shelf` made by a Listener whose models are at `builds`,
    keeping its copies of Test clip sets in `local_copies`; its code is that of `checkout`, read whole when it is made,
    at the start of a run, as a Side's `code` is. Its answer reaches the run just as a side played in its own checkout
    hands one over, lacking the measures named in `lacking`, as an answer from code that doesn't have them yet would,
    as main's may not, and with the measures named in `measuring_too`, as one from code with measures this code
    doesn't know would (ADR 75)."""

    def __init__(
        self,
        name: str,
        commit: str,
        scenarios: Sequence[Recipe],
        shelf: HomeShelf,
        local_copies: Path,
        builds: tuple[str, ...],
        checkout: Path,
        lacking: Collection[str] = (),
        measuring_too: Collection[str] = (),
    ) -> None:
        super().__init__(name, commit, scenarios, shelf, local_copies, builds)
        self._checkout = checkout
        self._code = code_of(checkout)
        self._lacking = lacking
        self._measuring_too = measuring_too

    def code(self) -> Mapping[str, bytes]:
        return self._code

    def code_now(self) -> Mapping[str, bytes]:
        return code_of(self._checkout)

    def stale(
        self, fingerprint: str, test_clips: Collection[str], card_kind: str | None
    ) -> dict[str, Unheard] | Stopped:
        answer = super().stale(fingerprint, test_clips, card_kind)
        if isinstance(answer, Stopped):
            return answer
        return replaying.read_stale(replaying.lacking(replaying.written(answer), self._lacking))

    def play(self, fingerprint: str, test_clips: Mapping[str, str | None], card_kind: str | None) -> Played | Stopped:
        answer = super().play(fingerprint, test_clips, card_kind)
        if isinstance(answer, Stopped):
            return answer
        written = replaying.measuring_too(
            replaying.lacking(replaying.written(answer), self._lacking), self._measuring_too
        )
        return replaying.read_played(written)


# Past this many bytes on the Home shelf, the summary warns of its cost (ADR 67).
HOME_SHELF_WARNING_BYTES = 15_000_000_000
RESULTS = "results.json"
SUMMARY = "summary.md"
# The folder in a machine's `runs` holding Quick looks' results, which no run looks in for kept scores (ADR 72).
QUICK_LOOKS = "quick-looks"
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
    folder = _run_folder(machine.runs, ran_at, branch)
    turn = TurnToPlay(machine.turns, Lane.FULL_RUNS, branch, when)
    fresh = _played_fresh(
        sides, fingerprint, opened.test_clips, card_kind, remaking, _kept_sides(machine.runs), turn, folder
    )
    if isinstance(fresh, Stopped):
        return fresh
    if isinstance(fresh, Unchanged):
        return _kept_in(
            folder,
            {
                "branch": branch,
                "ran_at": ran_at.isoformat(),
                "test_clip_set": fingerprint,
                "nothing_the_bench_plays_changed": True,
            },
            "\n".join(_unchanged(f"# The Bench on {branch} against main, {when}", branch)) + "\n",
        )
    played, played_with = fresh.played, fresh.played_with
    remake, clips_remade = fresh.remake, fresh.clips_remade
    results, unscored = _scored(scenarios, opened.test_clips, played[branch], branch)
    # Every side's results, for the warnings.
    every_result = list(results)
    mains = None
    comparison = None
    card_noise: list[str] = []
    if main is None:
        lines = [*_scoreboard(branch, when, remake, results), *_cost(results, None)]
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
            **mains_scores_as_results(main_results),
            **_kept_as_results(fresh.kept[main.name]),
        }
        comparison = [
            compare(mine.scenario, theirs.test_clips, mine.test_clips)
            for mine, theirs in zip(results, main_results, strict=True)
        ]
        lines = [
            *_comparison(
                branch, when, remake, clips_remade[main.name], comparison, not_measured(played[main.name].values())
            ),
            *_cost(results, comparison),
        ]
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
    # The remake may have made it already, to keep its GPUs' logs in.
    folder.mkdir(parents=True, exist_ok=True)
    (folder / RESULTS).write_text(
        json.dumps(
            {
                "branch": branch,
                "ran_at": ran_at.isoformat(),
                "test_clip_set": fingerprint,
                "place_limit_samples": PLACE_LIMIT_SAMPLES,
                "played_with": _with_cards(played_with[branch], played[branch]),
                "remake": None if remake is None else dataclasses.asdict(remake),
                **scores_as_results(results),
                **_kept_as_results(fresh.kept[branch]),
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
    edited = [side for side, kept in fresh.kept.items() if isinstance(kept, Edited)]
    not_kept = [] if remake is None else remake.runpod_logs_not_kept
    summary = _summary(lines, every_result, unscored, card_noise, edited, not_kept, home_shelf_bytes, deleted)
    (folder / SUMMARY).write_text(summary)
    return Scoreboard(folder, summary)


# How each side played each Test clip, by the side's name and then the clip's.
_Played = dict[str, dict[str, ClipResult | Unheard | Unscored]]


def _played_fresh(
    sides: Sequence[Side],
    fingerprint: str,
    clips: Sequence[TestClip],
    card_kind: str | None,
    remaking: Remaking,
    kept: Sequence[KeptSide],
    turn: TurnToPlay,
    logs: Path,
) -> "_Fresh | Unchanged | Stopped":
    """Every Test clip of `clips`, of the set kept under `fingerprint`, played on every one of `sides`, main's first,
    as Replaying's `scores` plays them, from hearings on the kind of Card named `card_kind` when it names one, main's
    shown from `kept` when one holds; Unchanged, with nothing played, when the branch's code would play just what it
    was played with. A side left with a clip unheard isn't kept, so the next run plays it.

    Clips whose Recorded hearings Replaying finds stale, before anything plays, or that are refused once played, are
    remade in one rental through `remaking`, each by its own side's code, the last of `sides` being this run's, and
    Replaying is asked again (ADR 46), what each GPU left kept in the folder `logs`. A clip the remake didn't reach,
    having stopped at its quote, is left unheard, saying so, for the next run to remake, as is a clip first found
    refused once the clips found stale were remade. Stopped, saying why, when a side can't be played, when the remake
    stops, or when a hearing it brought home still won't replay, saying where the GPUs' logs are."""
    every_name = [clip.name for clip in clips]
    asked = replaying.scores(sides, fingerprint, {side.name: every_name for side in sides}, card_kind, kept, turn)
    if isinstance(asked, Stopped | Unchanged):
        return asked
    if isinstance(asked, Stale):
        played: _Played = {side.name: {} for side in sides}
        played_with: dict[str, dict[str, object]] = {}
        stale = asked.sides
        again = every_name
    else:
        played = {name: dict(side.clips) for name, side in asked.sides.items()}
        played_with = {name: side.played_with for name, side in asked.sides.items()}
        stale = {name: _unheard(outcomes) for name, outcomes in played.items()}
        if not any(stale.values()):
            return _Fresh(played, played_with, asked.kept, None, dict.fromkeys(played, 0))
        # Each refused clip is played again on every side, so the branch's still follows main's Card.
        again = sorted({name for refused in stale.values() for name in refused})
    by_name = {clip.name: clip for clip in clips}
    orders = [Order(side.code(), [by_name[name] for name in stale[side.name]]) for side in sides]
    rental = remaking.remake(fingerprint, orders, card_kind, logs)
    if isinstance(rental, Stopped):
        return Stopped(f"{_whys(stale)}. Remaking them stopped: {rental.reason}")
    played_again = _played_where_kept(sides, fingerprint, again, card_kind, kept, turn)
    for side_name, side_played in played_again.sides.items():
        played[side_name] |= side_played.clips
        played_with[side_name] = side_played.played_with
    still = {side: _unheard({name: played[side][name] for name in remade}) for side, remade in stale.items()}
    # A clip the remake didn't reach is refused just as before; one it brought home is refused anew.
    unreached = {
        side: [
            name for name, unheard in refused.items() if rental.stopped_at_its_quote and unheard == stale[side][name]
        ]
        for side, refused in still.items()
    }
    brought_home = {
        side: {name: unheard for name, unheard in refused.items() if name not in unreached[side]}
        for side, refused in still.items()
    }
    clips_remade = {side: len(stale[side]) - len(still[side]) for side in stale}
    remake = _RemakeResults(
        clips_remade[sides[-1].name],
        len(clips),
        rental.gpus,
        f"{rental.cost:.2f}",
        f"{rental.billed_so_far:.2f}",
        f"{rental.quote:.2f}",
        rental.stopped_at_its_quote,
        list(rental.runpod_logs_not_kept),
    )
    if any(brought_home.values()):
        return Stopped(
            f"Recorded hearings just remade on rented GPUs, about ${remake.cost_dollars} spent by price × time, still "
            f"won't replay on this machine: {_whys(brought_home)}. "
            + where_gpu_logs_are(logs, rental.runpod_logs_not_kept)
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
    kept_as = {
        side: Unlabelled() if _unheard(played[side]) else kept_now for side, kept_now in played_again.kept.items()
    }
    return _Fresh(played, played_with, kept_as, remake, clips_remade)


def _played_where_kept(
    sides: Sequence[Side],
    fingerprint: str,
    names: Collection[str],
    card_kind: str | None,
    kept: Sequence[KeptSide],
    turn: TurnToPlay,
) -> Scores:
    """How each of `sides` played the Test clips named in `names`, as Replaying's `scores` plays them, main's shown
    from `kept` when one holds; each clip whose Recorded hearing is still stale on a side, as after a remake that
    stopped at its quote, Unheard there, saying why, and the rest played."""
    asked = replaying.scores(sides, fingerprint, {side.name: names for side in sides}, card_kind, kept, turn)
    stale = asked.sides if isinstance(asked, Stale) else {}
    if stale:
        heard = {side: [name for name in names if name not in stale[side]] for side in stale}
        asked = replaying.scores(sides, fingerprint, heard, card_kind, kept, turn)
    # Nothing is stale now, the set opened a moment ago, and Unchanged was ruled out before the remake.
    assert isinstance(asked, Scores), asked
    return Scores(
        {
            name: Played(side.played_with, side.clips | stale.get(name, {}), side.loaded)
            for name, side in asked.sides.items()
        },
        asked.kept,
    )


def _unheard(outcomes: Mapping[str, ClipResult | Unheard | Unscored]) -> dict[str, Unheard]:
    """Each of `outcomes` that is Unheard, by its clip's name."""
    return {name: outcome for name, outcome in outcomes.items() if isinstance(outcome, Unheard)}


def _with_cards(
    played_with: dict[str, object], played: Mapping[str, ClipResult | Unheard | Unscored]
) -> dict[str, object]:
    """What a side `played_with`, as the results file holds it, with every kind of Card that heard a clip it scored,
    as `played` says."""
    return {
        **played_with,
        "cards": sorted({outcome.card for outcome in played.values() if isinstance(outcome, ClipResult)}),
    }


def _scored(
    scenarios: Sequence[Recipe],
    clips: Sequence[TestClip],
    played: Mapping[str, ClipResult | Unheard | Unscored],
    side: str,
) -> tuple[list[ScenarioResult], list["_NotScored"]]:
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
        results.append(ScenarioResult.of(recipe.scenario, scored))
    return results, unscored


def _whys(unheard: Mapping[str, Mapping[str, Unheard]]) -> str:
    """Why each `unheard` Test clip, by its side's name and then its own, has no Recorded hearing that replays."""
    return "; ".join(f"on {side}, {clip.why}" for side, clips in unheard.items() for clip in clips.values())


@dataclass(frozen=True)
class _RemakeResults:
    """The run's remake, as the results file holds it: how many Test clips it remade for one side, of how many in the
    set, on how many GPUs; what the whole rental cost by each GPU's price and the time the Bench measured, what RunPod
    had billed for it when asked straight after, often less as RunPod bills late, and what it was quoted, in dollars;
    and whether it stopped at its quote; and each GPU whose Runpod log couldn't be kept, as Remaking names it."""

    test_clips_remade: int
    test_clips: int
    gpus: int
    cost_dollars: str
    runpod_billed_dollars_so_far: str
    quote_dollars: str
    stopped_at_its_quote: bool
    runpod_logs_not_kept: list[str]


@dataclass(frozen=True)
class _Fresh:
    """Every side's Test clips played, once their stale Recorded hearings were remade: how each side `played` each
    clip, what it `played_with`, and how it is `kept`, by the side's name; `remake`, the remake as the results file
    holds it, None when none was needed; `clips_remade`, how many clips it brought home for each side, by the side's
    name."""

    played: "_Played"
    played_with: dict[str, dict[str, object]]
    kept: dict[str, Kept]
    remake: _RemakeResults | None
    clips_remade: dict[str, int]


@dataclass(frozen=True)
class _NotScored:
    """A Test clip not scored, and why, as the results file holds it: for want of a Recorded hearing that replays,
    or, a `bench_bug`, because its Transcript couldn't be scored, which correct scoring never meets (ADR 71)."""

    name: str
    scenario: str
    side: str
    why: str
    bench_bug: bool


def _scoreboard(branch: str, ran_at: str, remake: _RemakeResults | None, results: list[ScenarioResult]) -> list[str]:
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
        # Beside the headline, a check reported but not limited.
        copies = "" if result.overheard_copy_words is None else f", with {_counted_copies(result.overheard_copy_words)}"
        lines.append(
            f"- {result.scenario}: {result.tcpwer:.1%} of words wrong, over {clips}{copies}. "
            f"{result.greedy_tcorc_wer:.1%} wrong "
            f"whoever said them (greedy tcORC-WER), {result.wrong_person:.1%} credited to the wrong person; "
            f"{result.missed:.1%} missed, {result.extra:.1%} extra ({result.overheard_copies:.1%} Overheard copies), "
            f"{result.misheard:.1%} misheard; {result.wrong_phone:.1%} {_UNMARKED_AS['wrong_phone']}. {speed}"
        )
    return lines


def _counted_copies(copies: int) -> str:
    """`copies` Overheard copies, in words, as "1 Overheard copy" or "6 Overheard copies"."""
    return f"{copies} Overheard {'copy' if copies == 1 else 'copies'}"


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
    "overheard_copies": "Overheard copies",
    "wrong_phone": "taken from a Phone other than the one that heard its speaker best",
}


def _comparison(
    branch: str,
    ran_at: str,
    remake: _RemakeResults | None,
    mains_remade: int,
    comparison: list[ScenarioComparison],
    not_on_main: Sequence[str],
) -> list[str]:
    """The branch against main in plain English (spec #58, story 84): which measures main's code doesn't have yet,
    `not_on_main`, if any, shown as "—" on main (ADR 75); its remake, if any, and what it really cost (ADR 45); what
    got better and what got worse beyond what the Test clips can tell apart, and what stayed within, on the headline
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
            f"{move.branch:.1%} {_UNMARKED_AS[measure]} against {_or_dash(move.main, '{:.1%}')}"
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
    room = f"{replaying.ROOM_PHONES} Phones"
    lines = [
        "",
        f"Cost: what a room of {room} would cost an hour on one rented GPU, from its price and how much of it the "
        f"hearing used. ADR 76 allows ${replaying.DOLLARS_AN_HOUR_ALLOWED}.",
        "",
    ]
    moves = [None] * len(results) if comparison is None else [c.moves[replaying.COST] for c in comparison]
    for result, move in zip(results, moves, strict=True):
        if not result.test_clips:
            # Said above to be not scored.
            continue
        if result.dollars_an_hour_for_a_room is None:
            lines.append(
                f"- {result.scenario}: can't be told, as its Recorded hearings don't say how busy the GPU was."
            )
            continue
        cards = sorted({clip.card for clip in result.test_clips if clip.dollars_an_hour_for_a_room is not None})
        mains = "" if move is None else f", against {_or_dash(move.main, '${:.2f}')} on main"
        lines.append(
            f"- {result.scenario}: ${result.dollars_an_hour_for_a_room:.2f} an hour for {room}, worked out on "
            f"{' and '.join(_a(card) for card in cards)}{mains}."
        )
    return lines


# How the summary names each measure when it says main's code doesn't have it yet.
_NAMED = {
    "tcpwer": "the words wrong by tcpWER",
    "greedy_tcorc_wer": "greedy tcORC-WER",
    "wrong_person": "the words credited to the wrong person",
    "missed": "the words missed",
    "extra": "the extra words",
    "misheard": "the words misheard",
    "overheard_copies": "the Overheard copies",
    "wrong_phone": "wrong Phone choices",
    "speed_median_s": "typical speed",
    "speed_90th_percentile_s": "the slowest one word in ten's speed",
    "dollars_an_hour_for_a_room": "the cost per hour for a room",
}


def _not_on_main_said(not_on_main: Sequence[str]) -> list[str]:
    """The summary's line saying which measures main's code doesn't have yet, `not_on_main`, and a blank line after;
    none when it has every one (ADR 75)."""
    if not not_on_main:
        return []
    return [
        f"main doesn't measure {_named(not_on_main)} yet; its column shows —",
        "",
    ]


def _named(measures: Sequence[str]) -> str:
    """`measures` as the summary names them when main's code doesn't have them yet, joined by "or"."""
    return " or ".join(_NAMED[measure] for measure in measures)


def _marked(measure: str, move: MarkedMove | NotOnMain) -> str:
    """A marked measure's `move` in words: the branch's figure, then main's and the difference with its range, or "—"
    when main's code doesn't have the measure yet (ADR 75)."""
    sentence, figure, difference, unit = _MARKED_AS[measure]
    branch_figure = sentence.format(figure.format(move.branch))
    if isinstance(move, NotOnMain):
        return f"{branch_figure} against — on main"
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
    results: list[ScenarioResult],
    unscored: list[_NotScored],
    card_noise: list[str],
    edited: list[str],
    runpod_logs_not_kept: list[str],
    home_shelf_bytes: int,
    deleted: list[str],
) -> str:
    """The run in plain English for the owner, `lines` followed by how full the Home shelf is and how many hearing
    versions unused for 30 days were deleted from it; then warnings: Bench bugs first, then clips not scored and why, place gaps past half
    the limit in `results`, the `card_noise` lines of clips the two sides played from different Cards' hearings, each
    side whose code was `edited` while the run played, each GPU whose Runpod log couldn't be kept, named in
    `runpod_logs_not_kept`, and the Home shelf past 15 GB."""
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
    if unscored or near or card_noise or edited or runpod_logs_not_kept or full:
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
    if runpod_logs_not_kept:
        lines.append(f"- {runpod_logs_not_kept_said(runpod_logs_not_kept)}")
    if full:
        lines.append(
            # Tigris's price, as ADR 67 gives it.
            f"- {held}, past {limit}: at about 2 cents a GB a month, it costs about "
            f"${home_shelf_bytes / 1e9 * 0.02:.2f} a month (ADR 67)."
        )
    return "\n".join(lines) + "\n"


def _kept_sides(runs: Path) -> list[KeptSide]:
    """Every side kept by a run whose results file is in `runs`, as `read_kept` reads them."""
    return read_kept(path.read_bytes() for path in runs.glob(f"*/{RESULTS}"))


def _kept_as_results(kept: Kept) -> dict[str, object]:
    """How a side is kept, as the results file holds it beside its scores: its label, null when it isn't kept, and
    whether its scores were played in this run or reused, Main's kept scores (ADR 72)."""
    match kept:
        case Labelled(label):
            return {"label": dataclasses.asdict(label), "scores": "played"}
        case Reused(label):
            return {"label": dataclasses.asdict(label), "scores": "reused"}
        case Unlabelled() | Edited():
            return {"label": None, "scores": "played"}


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
    names = [clip.name for clip in firsts]
    ran_at = machine.clock.now()
    branch = here.name
    when = _when(ran_at)
    heading = f"# Quick look on {branch} against main, {when}"
    turn = TurnToPlay(machine.turns, Lane.QUICK_LOOKS, branch, when)
    asked = replaying.scores(
        [main, here], fingerprint, {main.name: names, here.name: names}, None, _kept_sides(machine.runs), turn
    )
    if isinstance(asked, Stopped):
        return asked
    if isinstance(asked, Unchanged):
        results: dict[str, object] = {"nothing_the_bench_plays_changed": True}
        lines = _unchanged(heading, branch)
    else:
        # Missing hearings are found before anything plays, and refused ones once played.
        stale = (
            asked.sides
            if isinstance(asked, Stale)
            else {name: _unheard(side.clips) for name, side in asked.sides.items()}
        )
        if any(stale.values()):
            return Stopped(f"Quick look: this change needs a full Bench run, as {_whys(stale)}.")
        assert isinstance(asked, Scores)
        lines, results = _looked_at_both(heading, asked, main.name, branch, firsts)
    folder = _run_folder(machine.runs / QUICK_LOOKS, ran_at, branch)
    # Where it is kept is said inside the hint lines, so they open and close all a Quick look prints (#116).
    where = f"The results file and this summary are in {folder}."
    return _kept_in(
        folder,
        {"quick_look": True, "branch": branch, "ran_at": ran_at.isoformat(), "test_clip_set": fingerprint} | results,
        "\n".join([HINT, "", *lines, "", where, "", HINT]) + "\n",
    )


def _when(ran_at: datetime) -> str:
    """When a run started at `ran_at`, as a person reads a time."""
    return f"{ran_at.day} {ran_at:%B %Y at %H:%M} UTC"


def _run_folder(runs: Path, ran_at: datetime, branch: str) -> Path:
    """The folder in `runs` of the run on `branch` that started at `ran_at`, named by both."""
    return runs / f"{ran_at:%Y-%m-%d-%H%M%S}-{branch.replace('/', '-')}"


def _kept_in(folder: Path, results: dict[str, object], summary: str) -> Scoreboard:
    """A run whose `results` and `summary` are written to its new `folder`, as the results file and summary."""
    folder.mkdir(parents=True)
    (folder / RESULTS).write_text(json.dumps(results, indent=1))
    (folder / SUMMARY).write_text(summary)
    return Scoreboard(folder, summary)


def _looked_at_both(
    heading: str, scores: Scores, main: str, branch: str, firsts: Sequence[TestClip]
) -> tuple[list[str], dict[str, object]]:
    """A Quick look's summary, under `heading` and before its hint lines, and its results file, before what names the
    run, from the `scores` of the sides named `main` and `branch` on `firsts`, the first Test clip of each Scenario."""
    mains, branches = scores.sides[main].clips, scores.sides[branch].clips
    better = [
        clip.name
        for clip in firsts
        if isinstance(mine := branches[clip.name], ClipResult)
        and isinstance(theirs := mains[clip.name], ClipResult)
        and mine.tcpwer is not None
        and theirs.tcpwer is not None
        and mine.tcpwer < theirs.tcpwer
    ]
    not_on_main = not_measured(mains.values())
    lines = [
        heading,
        "",
        "The first Test clip of each Scenario, played on both. Each line gives the branch's words wrong, by tcpWER, and "
        "its speed, beside main's; lower is better for both. So few clips can't tell a real move from luck (ADR 66), "
        "so none is marked.",
        "",
        *_not_on_main_said(not_on_main),
        *(_looked_at(clip, mains, branches) for clip in firsts),
        # Better is counted on the headline, so not while main's code doesn't have it (ADR 75).
        *([] if "tcpwer" in not_on_main else ["", f"{len(better)} of {len(firsts)} better."]),
    ]
    results = {
        "played_with": scores.sides[branch].played_with,
        "main": {
            "played_with": scores.sides[main].played_with,
            "scores": "reused" if isinstance(scores.kept[main], Reused) else "played",
            "not_measured": not_on_main,
        },
        "scenarios": [
            {
                "scenario": clip.scenario,
                "test_clip": clip.name,
                "main": _as_results(mains[clip.name]),
                "branch": _as_results(branches[clip.name]),
                "better": clip.name in better,
            }
            for clip in firsts
        ],
    }
    return lines, results


def _looked_at(
    clip: TestClip,
    mains: Mapping[str, ClipResult | Unheard | Unscored],
    branches: Mapping[str, ClipResult | Unheard | Unscored],
) -> str:
    """One Scenario's line in a Quick look's summary: how its `clip` played on the branch, as `branches` says, beside
    how it played on main, as `mains` says, "—" for a measure main's code doesn't have yet (ADR 75)."""
    mine, theirs = branches[clip.name], mains[clip.name]
    if not isinstance(mine, ClipResult) or not isinstance(theirs, ClipResult):
        why = "; ".join(outcome.why for outcome in (theirs, mine) if not isinstance(outcome, ClipResult))
        return f"- {clip.scenario} ({clip.name}): not scored, as {why}."
    if mine.speed_median_s is None or (theirs.speed_median_s is None and "speed_median_s" not in theirs.not_measured):
        speed = "No word was right on one side, so speed can't be told apart."
    else:
        speed = (
            f"Words became final typically {mine.speed_median_s:.2f} s after being said against "
            f"{_or_dash(theirs.speed_median_s, '{:.2f} s')}, and the slowest one in ten "
            f"{mine.speed_90th_percentile_s:.2f} s against {_or_dash(theirs.speed_90th_percentile_s, '{:.2f} s')}."
        )
    return (
        f"- {clip.scenario} ({clip.name}): {_or_dash(mine.tcpwer, '{:.1%}')} of words wrong against "
        f"{_or_dash(theirs.tcpwer, '{:.1%}')} on main. {speed}"
    )


def _or_dash(value: float | None, figure: str) -> str:
    """`value` written as `figure` writes it, or "—" when it isn't measured."""
    return "—" if value is None else figure.format(value)


def _as_results(outcome: ClipResult | Unheard | Unscored) -> dict[str, object]:
    """How a Quick look's clip played on one side, as its results file holds it: its measures, or why it wasn't
    scored."""
    if isinstance(outcome, ClipResult):
        return clip_as_results(outcome)
    return {"why_not_scored": outcome.why}
