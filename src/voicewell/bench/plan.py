"""The Bench plan, read and checked from its Markdown file, and the Picked section the Bench writes into it. A plan is
a settings block between `---` lines (`route`, `labels`, `moments`, and on a route with dials `measures` and `dials`),
then prose: a title question, What is tested and why, What to look at, Not tested. A route's folder holds what it
offers; one with no dials file takes no dials or Measures, showing every Measure it scores, with no limits."""

import importlib
import re
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from voicewell.bench.measure import Measure
from voicewell.bench.stopped import Stopped

_BENCH = Path(__file__).parent

# The label of a turn carrying no other, and the row of such turns a reading plays beside any other pick.
PLAIN = "plain"
PLAIN_ROW = "plain turns"
# Fewer Moments than this say too little to mean anything.
_FEWEST_MOMENTS = 100
_SETTINGS = re.compile(r"\A---\n(.*?)\n---\n", re.DOTALL)
_PICKED = "## Picked"
_PICKED_NOTE = "Written by the Bench; delete this section to pick again. Turns are numbered from 1, in {order}."
_LIMITS_NOTE = "Each Measure shown, and the limit beside it:"


@dataclass(frozen=True)
class PickedFrom:
    """What a route picks Moments from, as the Picked section heads them, such as "Test clip", and the `order` their
    turns are numbered in."""

    source: str
    order: str


@dataclass(frozen=True)
class AskedMeasure:
    """A Measure the plan shows, with the limit it gives, in the Measure's own unit, or None for today's."""

    name: str
    limit: float | None


@dataclass(frozen=True)
class Picked:
    """One Test clip or meeting a plan picked, by its name, with its picked turns, numbered from 0 in order."""

    name: str
    turns: tuple[int, ...]


@dataclass(frozen=True)
class BenchPlan:
    """A plan as read from `file`, whose name its run folder shares. `picked` is None when it has no Picked
    section."""

    file: Path
    route: str
    labels: tuple[str, ...]
    moments: int
    measures: tuple[AskedMeasure, ...]
    dials: dict[str, Any]
    picked: tuple[Picked, ...] | None

    @property
    def name(self) -> str:
        """As `<date>-<time>-<a few words>`."""
        return self.file.stem

    @property
    def picked_row(self) -> str:
        """The name of the row of picked Moments: its labels, joined by " + "."""
        return " + ".join(self.labels)

    @property
    def plain_beside(self) -> bool:
        """Whether a row of plain turns is played beside the picked Moments, which it is unless they are plain."""
        return self.labels != (PLAIN,)

    def measures_shown[Of](self, measures: Mapping[str, Measure[Of]], of: Of) -> dict[str, Any]:
        """Each of its Measures that `measures` holds, by its name: its figures read from `of`, beside its limit."""
        return {each.name: measures[each.name].shown(of, each.limit) for each in self.measures if each.name in measures}

    def carried_by(self, labels: Sequence[frozenset[str]]) -> tuple[int, ...]:
        """The number of each turn carrying every one of its labels, by `labels`, each turn's labels in order."""
        return tuple(number for number, carried in enumerate(labels) if set(self.labels) <= carried)

    def picked_again(self, carrying: Mapping[str, Collection[int]]) -> tuple[Picked, ...] | None:
        """Its Picked section, if its turns still carry its labels, by `carrying`, the turns of each Test clip or
        meeting that do, and number at least its `moments`; else None, to pick again."""
        if self.picked is None or sum(len(each.turns) for each in self.picked) < self.moments:
            return None
        if all(set(each.turns) <= set(carrying.get(each.name, ())) for each in self.picked):
            return self.picked
        return None

    def write_picked(self, picked: tuple[Picked, ...], picked_from: PickedFrom, expected: str | None) -> "BenchPlan":
        """Writes `picked`, from its route's `picked_from`, into its file as its Picked section, with `expected` where
        its route foretells it and each Measure it shows with its limit; returns the plan as now kept."""
        text = self.file.read_text()
        kept = text[: text.index(_PICKED)].rstrip() if _PICKED in text else text.rstrip()
        rows = "".join(
            f"| {each.name} | {', '.join(str(turn + 1) for turn in each.turns)} | {', '.join(self.labels)} |\n"
            for each in picked
        )
        table = f"| {picked_from.source} | Turns | Labels |\n| --- | --- | --- |\n{rows}"
        note = _PICKED_NOTE.format(order=picked_from.order)
        section = f"{kept}\n\n{_PICKED}\n\n{note}\n\n{table}\n" + ("" if expected is None else f"{expected}\n")
        # Only a route taking dials takes Measures, so a plan shows some only there.
        if self.measures:
            scored = _pieces(f"voicewell.bench.{self.route}.measures")
            limits = "".join(
                f"- {asked.name}: {scored[asked.name].limit_said(asked.limit)}\n" for asked in self.measures
            )
            section += f"\n{_LIMITS_NOTE}\n\n{limits}"
        self.file.write_text(section)
        return read_plan(self.file)


def read_plan(file: Path) -> BenchPlan:
    """The plan in `file`. Raises Stopped, in one short line, when it can't be measured: an unknown route, a label,
    Measure or dial its route lacks or won't take, a dial it can't set so, or too few Moments asked for."""
    text = file.read_text()
    found = _SETTINGS.match(text)
    if found is None:
        raise Stopped("The plan has no settings block between --- lines at its top.")
    settings = yaml.safe_load(found.group(1))
    if not isinstance(settings, dict):
        raise Stopped("The plan's settings block holds no settings.")
    if unknown := sorted(set(settings) - {"route", "labels", "moments", "measures", "dials"}):
        raise Stopped(f'A plan has no setting "{unknown[0]}".')
    route = _setting(settings, "route", str)
    if route not in _routes():
        raise Stopped(f'"{route}" is no Bench route.')
    labels = tuple(_listed(settings, "labels"))
    offered = _pieces(f"voicewell.bench.{route}.labels")
    if missing := [label for label in labels if label not in offered]:
        raise Stopped(f'The {route} route has no label "{missing[0]}".')
    if _offers(route, "dials"):
        measures, dials = _measures_and_dials(settings, route)
    elif "dials" in settings:
        raise Stopped(
            f"The {route} route takes no dials: its made-up hearing mistakes are fixed at real hearing's rates."
        )
    elif "measures" in settings:
        raise Stopped(f"The {route} route takes no Measures: it shows every one it scores, with no limits.")
    else:
        measures, dials = (), {}
    moments = _setting(settings, "moments", int)
    if moments < _FEWEST_MOMENTS:
        raise Stopped(f"The plan asks for {moments} Moments; a reading needs at least {_FEWEST_MOMENTS}.")
    return BenchPlan(file, route, labels, moments, measures, dials, _picked(text))


def _measures_and_dials(settings: dict[Any, Any], route: str) -> tuple[tuple[AskedMeasure, ...], dict[str, Any]]:
    """The Measures and dials the plan's `settings` give on `route`, which has dials. Raises Stopped, in one short
    line, at a Measure or dial the route lacks or a dial it can't set so."""
    measures = tuple(_measure(asked) for asked in _listed(settings, "measures"))
    scored = _pieces(f"voicewell.bench.{route}.measures")
    if missing := [measure.name for measure in measures if measure.name not in scored]:
        raise Stopped(f'The {route} route scores no Measure "{missing[0]}".')
    dials = settings.get("dials") or {}
    if not isinstance(dials, dict):
        raise Stopped("The plan's dials can't be read: give each as its name, a colon and its setting.")
    turned = _pieces(f"voicewell.bench.{route}.dials")
    if missing := [dial for dial in dials if dial not in turned]:
        raise Stopped(f'The {route} route has no dial "{missing[0]}".')
    if refusals := [refusal for name, value in dials.items() if (refusal := turned[name].refusal(value)) is not None]:
        raise Stopped(refusals[0])
    return measures, dials


def _setting[T](settings: dict[Any, Any], key: str, kind: type[T]) -> T:
    value = settings.get(key)
    if not isinstance(value, kind) or isinstance(value, bool):
        raise Stopped(f"The plan's {key} can't be read.")
    return value


def _listed(settings: dict[Any, Any], key: str) -> list[Any]:
    value = settings.get(key)
    if not isinstance(value, list) or not value:
        raise Stopped(f"The plan's {key} can't be read: give them as a list.")
    return value


def _measure(asked: Any) -> AskedMeasure:
    if isinstance(asked, str):
        return AskedMeasure(asked, None)
    if isinstance(asked, dict) and len(asked) == 1:
        [(name, limit)] = asked.items()
        if isinstance(name, str) and isinstance(limit, int | float) and not isinstance(limit, bool):
            return AskedMeasure(name, float(limit))
    raise Stopped(f"The plan's Measure {asked} can't be read: give its name, or its name, a colon and its limit.")


def _picked(text: str) -> tuple[Picked, ...] | None:
    if _PICKED not in text:
        return None
    section = text[text.index(_PICKED) + len(_PICKED) :].split("\n## ")[0]
    rows = [line.strip().strip("|").split("|") for line in section.splitlines() if line.strip().startswith("|")]
    picked = []
    for cells in rows[2:]:
        try:
            turns = tuple(int(turn) - 1 for turn in cells[1].split(","))
        except (ValueError, IndexError):
            # A row the owner spoiled by hand makes the Picked section no pick at all, so the Bench picks again.
            return None
        picked.append(Picked(cells[0].strip(), turns))
    return tuple(picked)


# A route's labels, Measures and dials are found by the route's name alone, so a new route is offered to plans by its own
# folder with no change anywhere else.
def _routes() -> frozenset[str]:
    """Every Bench route, by its folder's name: a folder holding labels."""
    return frozenset(folder.name for folder in _BENCH.iterdir() if (folder / "labels.py").is_file())


def _offers(route: str, piece: str) -> bool:
    """Whether `route` has a file of `piece`, such as "dials"."""
    return (_BENCH / route / f"{piece}.py").is_file()


def _pieces(file: str) -> dict[str, Any]:
    """Every label, Measure or dial the file `file`, a module's dotted name, offers, by the name a plan calls it."""
    offered: dict[str, Any] = importlib.import_module(file).OFFERED
    return offered
