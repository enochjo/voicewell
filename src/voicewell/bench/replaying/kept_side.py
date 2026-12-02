"""A side's kept scores (ADR 75): the one way a side's scores are written down and read back, how it `Played` with its
`Label`, as one block. A side's answer to the Bench run that asked it is that block, and a results file holds one for
each side it played, so the one reader reads both, by measure name, whichever version of the code wrote them:

- a measure the block lacks, or a count behind it, or that it names not measured, is not measured;
- a measure this code doesn't know is left out;
- a block without what every version writes, as its clips or a clip's name or Card, can't be read: `Unreadable`.

Whoever reads it decides what an Unreadable block means: a past results file is skipped, and a live answer stops the
run as a Bench bug.

The block is read by every version of this code still played as main, so whoever changes it keeps older and newer
versions able to read each other (ADR 75)."""

from collections.abc import Mapping
from typing import Any

from voicewell.bench.replaying.hearings_shelf import WayOfHearing
from voicewell.bench.replaying.measures import MEASURES, ClipResult
from voicewell.bench.replaying.replay import Unheard
from voicewell.bench.replaying.sides import Label, Played, Unscored


class Unreadable(Exception):
    """A side's scores were written without what this code must read in them, as a Test clip's name or Card, so they
    can't be read at all (ADR 75)."""


def side_kept(played: Played, label: Label | None) -> dict[str, object]:
    """How a side `played`, and its `label`, None when it isn't kept, as one block of plain values, which `read_kept`
    reads back."""
    return {
        "played_with": played.played_with,
        "loaded": sorted(played.loaded),
        "heard_from": sorted(played.heard_from),
        "clips": {
            name: {"scored": _clip_kept(outcome)}
            if isinstance(outcome, ClipResult)
            else {"unheard" if isinstance(outcome, Unheard) else "unscored": outcome.why}
            for name, outcome in played.clips.items()
        },
        "label": None
        if label is None
        else {"code": label.code, "lock": label.lock, "test_clip_set": label.test_clip_set},
    }


def read_kept(block: Any) -> tuple[Played, Label | None]:
    """How a side played, and its label, None when it wasn't kept, from a block `side_kept` wrote, by any version of this
    code: played from no way of hearing when an older version, which named none, wrote it, and with no label when one
    wrote none. Raises Unreadable when it lacks what every version writes."""
    match block:
        case {"played_with": dict(played_with), "loaded": list(loaded), "clips": dict(clips)}:
            pass
        case _:
            raise Unreadable(f"a side's scores written as {block!r:.200}")
    played: dict[str, ClipResult | Unheard | Unscored] = {}
    for name, outcome in clips.items():
        match outcome:
            case {"scored": dict(measures)}:
                played[name] = _clip_read(measures)
            case {"unheard": str(why)}:
                played[name] = Unheard(why)
            case {"unscored": str(why)}:
                played[name] = Unscored(why)
            case _:
                raise Unreadable(f"{name} written as {outcome!r}")
    heard_from = frozenset(map(WayOfHearing, block.get("heard_from", ())))
    return Played(played_with, played, frozenset(loaded), heard_from), _label_read(block.get("label"))


def _label_read(label: Any) -> Label | None:
    """A side's label, as `kept` wrote it, or None when none was."""
    match label:
        case None:
            return None
        case {"code": dict(code), "lock": str(lock), "test_clip_set": str(test_clip_set)}:
            return Label(code, lock, test_clip_set)
        case _:
            raise Unreadable(f"a side's label written as {label!r:.200}")


def _clip_kept(clip: ClipResult) -> dict[str, object]:
    """A scored Test clip's results as a block holds them: as a results file shows them, with the names of the
    measures not measured (ADR 75)."""
    return clip.as_results() | {"not_measured": [measure.name for measure in clip.not_measured]}


# What a clip's results hold besides its measures, which every version of this code writes.
_BESIDE_THE_MEASURES = {"name", "words_said", "largest_place_gap_samples", "place_gap_warning", "card"}


def _clip_read(written: Mapping[str, Any]) -> ClipResult:
    """A scored Test clip's results, as `_clip_kept` writes them, by any version of this code (ADR 75): each measure it lacks, or a count behind it, or names not measured, is not
    measured; whatever this code doesn't know is left out. Raises Unreadable when it lacks anything else a result
    holds."""
    listed = written.get("not_measured", ())
    unmeasured = tuple(
        measure for measure in MEASURES if measure.name in listed or not set(measure.fields) <= written.keys()
    )
    if missing := sorted(_BESIDE_THE_MEASURES - written.keys()):
        raise Unreadable(f"a Test clip's result without {missing}")
    return ClipResult(
        name=written["name"],
        measures={measure: None if measure in unmeasured else written[measure.name] for measure in MEASURES},
        words_said=written["words_said"],
        counts={
            count: None if measure in unmeasured else written[count] for measure in MEASURES for count in measure.counts
        },
        largest_place_gap_samples=written["largest_place_gap_samples"],
        place_gap_warning=written["place_gap_warning"],
        card=written["card"],
        not_measured=unmeasured,
    )
