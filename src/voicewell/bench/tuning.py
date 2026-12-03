"""Tuning (spec #423): the Tuning clip set replayed on the Mac at values of the seven guessed dials the Transcript is
made by, each value's Measures and limits reported as a Bench summary reports them, never compared with main and never
renting, so trying a value costs only the Mac's time."""

import dataclasses
import itertools
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from voicewell.bench.findings import scored
from voicewell.bench.replaying import MAY_NOT_RENT, NotRemade, Recipe, side_alone
from voicewell.bench.run_record import Stopped
from voicewell.bench.start_up import Mac
from voicewell.bench.summary import said_alone, when_said
from voicewell.bench.surroundings import Surroundings
from voicewell.bench.tuning_clip_set import tuning_clips_here
from voicewell.hearing import GUESSES
from voicewell.transcript import TODAYS_DIALS, Dials


@dataclass(frozen=True)
class _Dial:
    """One dial the tuning command takes: its `field` of Dials, how a person `named` it, the `unit` written after its
    values, if any, and whether its values are whole numbers, `whole`, of at least 1; and the most it can be, `most`,
    with why, `why_most`, when it has a most."""

    field: str
    named: str
    unit: str = ""
    whole: bool = False
    most: float | None = None
    why_most: str = ""


# Each dial the tuning command takes, by the name it is given by: word statistics' four (ADR 122), the two margins
# (ADR 120) and the Joining line (ADR 121).
DIALS = {
    "word-weight": _Dial("word_weight", "word statistics' weight"),
    "word-bonus": _Dial("word_bonus", "word bonus"),
    "kept-guesses": _Dial(
        "kept_guesses",
        "kept guesses",
        whole=True,
        most=GUESSES,
        why_most=(
            f"each Recorded hearing keeps only the speech model's {GUESSES} likeliest guesses, so no more can be kept "
            "without remaking every one"
        ),
    ),
    "beam": _Dial("beam", "beam", whole=True),
    "clearly-further": _Dial("clearly_further", "clearly further margin", " dB"),
    "close-call": _Dial("close_call", "close-call margin", " dB"),
    "joining-line": _Dial("joining_line", "Joining line"),
}

# How the tuning command is given its values, as its refusals say.
GIVEN_AS = (
    "Give each dial as name=value, or name=value,value,... to try several, such as word-bonus=1,1.5,2; each "
    f"combination of the values given is tried. The dials: {', '.join(DIALS)}."
)


@dataclass(frozen=True)
class TuningValues:
    """The values to try on the Tuning clip set `made` from `recipes`: `values`, as the tuning command is given them,
    each "<dial>=<value>[,<value>...]", the dial one of DIALS."""

    recipes: Sequence[Recipe]
    made: str
    values: Sequence[str]


def tune(mac: Mac, tuning: TuningValues, surroundings: Surroundings) -> str | Stopped:
    """The Tuning clip set `tuning` names replayed on `mac` by this run's side, as `surroundings` hands it out, once at
    each combination of the values given, every other dial at today's value, or once at today's values when none are
    given; and the report, in plain English, of each combination's Measures and ADR 100's limits, Scenario by Scenario,
    as a Bench summary words them, never compared with main. Each replay plays from the Tuning clips' Recorded hearings
    in the Quick looks' lane, as a Quick look does; nothing is rented, kept as a result or compared.

    Stopped, with nothing played, when a value is given for no dial, isn't a number, or is a dial's whole number that
    isn't one of at least 1, or kept guesses past the GUESSES a Recorded hearing keeps, each saying why; on main; when
    the set can't be opened against the code's recipes; and, with nothing rented, when a Tuning clip has no Recorded
    hearing that replays, saying to remake them first."""
    tried = _combinations(tuning.values)
    if isinstance(tried, Stopped):
        return tried
    tuning_here = tuning_clips_here(mac, tuning.recipes, tuning.made, surroundings)
    if isinstance(tuning_here, Stopped):
        return tuning_here
    opened, here = tuning_here.opened, tuning_here.here
    clips = opened.test_clips()
    lines = [
        f"# Tuning on {here.name}, {when_said(tuning_here.now)}",
        "",
        f"The {len(clips)} Tuning clips, played at each value from their Recorded hearings on this Mac, renting "
        "nothing, every dial not named at today's value. Played only to tune values, never compared with main or "
        "kept as a result. Lower is better on the headline.",
    ]
    for given in tried:
        at_dials = opened.played_at(_dials(given))
        played = side_alone(at_dials, clips, here, turn=tuning_here.turn, may_rent=MAY_NOT_RENT)
        if isinstance(played, NotRemade):
            return Stopped(
                f"Not every Tuning clip has a Recorded hearing that replays with this code: {played.why}. Remake "
                "them first with scripts/bench remake-tuning-hearings. Nothing was tuned, and nothing rented."
            )
        if isinstance(played, Stopped):
            return played
        side, unscored = scored(here.name, played.sides[here.name], opened.by_scenario())
        lines += ["", f"## {_heading(given)}", "", *said_alone(side.scenarios, unscored)]
    return "\n".join(lines) + "\n"


def _combinations(values: Sequence[str]) -> list[dict[str, tuple[str, float]]] | Stopped:
    """Each combination of `values`, as `TuningValues` holds them, of each dial named, by its name, its value as given
    and as a number, in the order given; one combination of none when none are given. Stopped, saying why, when a value
    can't be tried, as `tune` says."""
    tried: dict[str, list[tuple[str, float]]] = {}
    for value in values:
        name, _, written = value.partition("=")
        dial = DIALS.get(name)
        if dial is None or not written:
            return Stopped(f"The Bench can't tune {value}. {GIVEN_AS}")
        each = []
        for one in written.split(","):
            try:
                number = float(one)
            except ValueError:
                return Stopped(f"{dial.named.capitalize()} can't be {one}: not a number. {GIVEN_AS}")
            if dial.whole and (number != int(number) or number < 1):
                return Stopped(f"{dial.named.capitalize()} can't be {one}: it is a whole number of at least 1.")
            if dial.most is not None and number > dial.most:
                return Stopped(f"{dial.named.capitalize()} can't be {one}: {dial.why_most}.")
            each.append((one, number))
        tried[name] = each
    return [dict(zip(tried, chosen, strict=True)) for chosen in itertools.product(*tried.values())]


def _dials(given: Mapping[str, tuple[str, float]]) -> Dials:
    """Today's Dials with each of `given` in its place, as `_combinations` gives them."""
    changes: dict[str, Any] = {
        DIALS[name].field: int(number) if DIALS[name].whole else number for name, (_, number) in given.items()
    }
    return dataclasses.replace(TODAYS_DIALS, **changes)


def _heading(given: Mapping[str, tuple[str, float]]) -> str:
    """The heading of the part of the report at `given`'s values, each dial named with its value and today's beside
    it, as "Word bonus 2 (today's 1.5)"; "Today's values" when none is given."""
    if not given:
        return "Today's values"
    named = []
    for name, (written, number) in given.items():
        dial = DIALS[name]
        today = getattr(TODAYS_DIALS, dial.field)
        beside = "today's" if number == today else f"today's {today:g}{dial.unit}"
        named.append(f"{dial.named} {written}{dial.unit} ({beside})")
    heading = ", ".join(named)
    return heading[0].upper() + heading[1:]
