"""The Bench plan, read and checked from its Markdown file, and the Picked section the Bench writes into it. A plan is
settings between `---` lines (`route`, `languages`, `labels`, `moments`; on a route with dials `measures`, `dials`),
then prose: a title question, What is tested and why, What to look at, Not tested. A route's folder holds what it
offers; one with no dials file takes no dials or Measures, showing every Measure it scores, with no limits."""

import importlib
import re
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from voicewell import languages as languages_known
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
# The routes that read what was said in a Reading language, so whose plans name a Language pair; the rest hear it, a
# set of languages being one mixed table. Known here alone: past the plan, a reading's languages say which it is.
_READ_IN = frozenset({"translation"})
# Between the codes of a mixed table, as its reading's folder and its material's are named.
_TABLE = "+"
# Between the code and the name of a mixed table's Test clip.
_CLIP_OF = ":"
# Between a Language pair's spoken language and its Reading language, as a plan may write it.
_ARROW = re.compile(r"\s*(?:→|->)\s*")
_UNREADABLE = (
    "The plan's languages can't be read: give one pair or language, a list of them, or a set, such as a + b + c."
)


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
class Languages:
    """The languages a reading plays, by their codes: the one `spoken`, or on a route that hears, the table's, those of
    a mixed table joined by "+"; and the Reading language it is read in on a route that reads, else None."""

    spoken: str
    reading: str | None

    def __str__(self) -> str:
        """As a plan writes it: "<spoken> → <reading>" by their codes, or on a route that hears the table's alone, a
        mixed table's as a set, "<code> + <code>"."""
        spoken = " + ".join(self.codes)
        return spoken if self.reading is None else f"{spoken} → {self.reading}"

    @property
    def codes(self) -> list[str]:
        """The codes of its spoken language, or of each language of its mixed table."""
        return self.spoken.split(_TABLE)

    @property
    def mixed(self) -> bool:
        """Whether it is a mixed table: several languages heard at one table."""
        return len(self.codes) > 1

    @property
    def folder(self) -> str:
        """The name of the folder its reading is kept in within a run: "<spoken>-<reading>", or the spoken code alone."""
        return self.spoken if self.reading is None else f"{self.spoken}-{self.reading}"

    @property
    def said(self) -> str:
        """It as the owner reads it, by English names: "English read in Korean", or the table heard, "English", or a
        mixed table, "English + Korean"."""
        spoken = spoken_said(self.spoken)
        return spoken if self.reading is None else f"{spoken} read in {languages_known.english_name(self.reading)}"


def spoken_said(spoken: str) -> str:
    """The spoken language of `spoken`, or a mixed table's, by English names: "English", or "English + Korean"."""
    return " + ".join(languages_known.english_name(code) for code in Languages(spoken, None).codes)


def table_clip_named(code: str, name: str) -> str:
    """The name a mixed table plays the Test clip `name` of its language `code` by, as two sets may name clips alike."""
    return f"{code}{_CLIP_OF}{name}"


def clip_said_in(name: str, played: Languages) -> str:
    """The language the Test clip named `name`, played by a table of `played`, was said in."""
    return name.split(_CLIP_OF)[0] if played.mixed else played.spoken


def row_named(row: dict[str, Any]) -> str:
    """A Hearing results row's name; a mixed table's names its language after, as in "plain turns, Korean"."""
    language = row.get("language")
    return row["row"] if language is None else f"{row['row']}, {languages_known.english_name(language)}"


def languages_of(written: Any, route: str) -> Languages:
    """The languages `written` names on `route`: one pair, or one table, a set heard as a mixed table. Raises Stopped,
    in one sentence, for none, a misplaced or missing arrow, a pair of one language, or an unknown or repeated code."""
    if written is None:
        raise Stopped(
            "The plan names no languages: give its Language pair, spoken → reading, on Translation, or its spoken "
            "language on Hearing."
        )
    if not isinstance(written, str):
        raise Stopped(_UNREADABLE)
    if route not in _READ_IN and "+" in written:
        return Languages(_TABLE.join(_set_of(written)), None)
    if "+" in written:
        raise Stopped(_UNREADABLE)
    codes = _ARROW.split(written.strip())
    if route not in _READ_IN and len(codes) > 1:
        raise Stopped(f"{route.capitalize()} hears one spoken language, so its plan names it with no arrow.")
    if route in _READ_IN and len(codes) != 2:
        raise Stopped(f"{route.capitalize()} reads a Language pair, so its plan names it as spoken → reading.")
    _stop_if_unknown(codes)
    if len(codes) == 2 and codes[0] == codes[1]:
        name = languages_known.english_name(codes[0])
        raise Stopped(f"{name} → {name} is no Language pair: nothing would be translated.")
    return Languages(codes[0], codes[1] if len(codes) == 2 else None)


def readings_of(written: Any, route: str) -> tuple[Languages, ...]:
    """Each reading's languages `written` names on `route`, in order: one, a list, or a set "a + b + c", read as each
    pair of two of them, spoken by spoken, where read. Raises Stopped, in one sentence, for any unread or named twice."""
    if isinstance(written, list) and written:
        readings = tuple(languages_of(each, route) for each in written)
    elif isinstance(written, str) and "+" in written and route in _READ_IN:
        codes = _set_of(written)
        readings = tuple(Languages(spoken, reading) for spoken in codes for reading in codes if reading != spoken)
    else:
        readings = (languages_of(written, route),)
    if len(set(readings)) != len(readings):
        raise Stopped("The plan's languages name one reading twice.")
    return readings


def _set_of(written: str) -> list[str]:
    """The codes of the set `written`, "a + b + c", in order. Raises Stopped, in one sentence, for one it can't read,
    names an unknown code, or names one twice."""
    codes = [code.strip() for code in written.split("+")]
    if not all(codes) or any(_ARROW.search(code) for code in codes):
        raise Stopped(_UNREADABLE)
    _stop_if_unknown(codes)
    if len(set(codes)) != len(codes):
        raise Stopped("The plan's set of languages names one twice.")
    return codes


def _stop_if_unknown(codes: Sequence[str]) -> None:
    if unknown := [code for code in codes if not languages_known.known(code)]:
        raise Stopped(f'"{unknown[0]}" is no language Voicewell knows.')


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
    languages: Languages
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

    def alone(self) -> str:
        """The text of a plan of this reading alone, with its own Picked section, as a side plays it."""
        return self._alone(str(self.languages))

    def alone_naming_no_languages(self) -> str:
        """The text of a plan of this reading alone as `alone` gives it, but naming no languages, for code older than
        plans naming them."""
        return self._alone(None)

    def _alone(self, languages: str | None) -> str:
        text = self.file.read_text()
        found = _SETTINGS.match(text)
        assert found is not None, "a plan read has its settings"
        settings = yaml.safe_load(found.group(1))
        settings.pop("languages", None)
        if languages is not None:
            settings["languages"] = languages
        block = yaml.safe_dump(settings, allow_unicode=True, sort_keys=False)
        prose = text[found.end() :].split(f"{_PICKED}\n")[0].rstrip()
        picked = "" if self.picked is None else f"\n\n{_PICKED}\n\n{_table(self.picked, self.labels, 'Picked')}"
        return f"---\n{block}---\n{prose}{picked}\n"


def picked_written(
    readings: Sequence[BenchPlan],
    chosen: Sequence[tuple[Picked, ...]],
    picked_from: PickedFrom,
    expected: Sequence[str | None],
) -> tuple[BenchPlan, ...]:
    """Writes `readings`' Picked section into their plan: each one's `chosen` and `expected`, under its languages if
    several, then each Measure with its limit; returns the readings as now kept."""
    first = readings[0]
    text = first.file.read_text()
    kept = text[: text.index(_PICKED)].rstrip() if _PICKED in text else text.rstrip()
    several = len(readings) > 1
    tables = []
    for reading, picked, said in zip(readings, chosen, expected, strict=True):
        table = _table(picked, reading.labels, picked_from.source) + ("" if said is None else f"{said}\n")
        tables.append(f"### {reading.languages}\n\n{table}" if several else table)
    note = _PICKED_NOTE.format(order=picked_from.order)
    section = f"{kept}\n\n{_PICKED}\n\n{note}\n\n" + "\n".join(tables)
    # Only a route taking dials takes Measures, so a plan shows some only there.
    if first.measures:
        scored = _pieces(f"voicewell.bench.{first.route}.measures")
        limits = "".join(f"- {asked.name}: {scored[asked.name].limit_said(asked.limit)}\n" for asked in first.measures)
        section += f"\n{_LIMITS_NOTE}\n\n{limits}"
    first.file.write_text(section)
    return read_readings(first.file)


def _table(picked: Sequence[Picked], labels: Sequence[str], source: str) -> str:
    """`picked` as a Picked section's table, headed by what it was picked from, `source`."""
    rows = "".join(
        f"| {each.name} | {', '.join(str(turn + 1) for turn in each.turns)} | {', '.join(labels)} |\n"
        for each in picked
    )
    return f"| {source} | Turns | Labels |\n| --- | --- | --- |\n{rows}"


def read_plan(file: Path) -> BenchPlan:
    """The plan in `file`, as a side plays it: one reading. Raises Stopped, in one short line, when it can't be
    measured, as `read_readings` does, or names more than one reading."""
    readings = read_readings(file)
    if len(readings) > 1:
        raise Stopped(f"A side plays one reading, and the plan names {len(readings)}.")
    return readings[0]


def read_readings(file: Path) -> tuple[BenchPlan, ...]:
    """Each reading of the plan in `file`, in the order it names them. Raises Stopped, in one short line, when it can't
    be measured: an unknown route or languages, a label, Measure or dial it lacks, or too few Moments."""
    text = file.read_text()
    found = _SETTINGS.match(text)
    if found is None:
        raise Stopped("The plan has no settings block between --- lines at its top.")
    settings = yaml.safe_load(found.group(1))
    if not isinstance(settings, dict):
        raise Stopped("The plan's settings block holds no settings.")
    if unknown := sorted(set(settings) - {"route", "languages", "labels", "moments", "measures", "dials"}):
        raise Stopped(f'A plan has no setting "{unknown[0]}".')
    route = _setting(settings, "route", str)
    if route not in _routes():
        raise Stopped(f'"{route}" is no Bench route.')
    readings = readings_of(settings.get("languages"), route)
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
    several = len(readings) > 1
    return tuple(
        BenchPlan(file, route, languages, labels, moments, measures, dials, _picked(text, languages, several))
        for languages in readings
    )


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


def _picked(text: str, languages: Languages, several: bool) -> tuple[Picked, ...] | None:
    """The Moments the Picked section in `text` gives the reading of `languages`: under its languages' heading when
    the plan names `several` readings, else its one table; None when it gives none."""
    if _PICKED not in text:
        return None
    section = text[text.index(_PICKED) + len(_PICKED) :].split("\n## ")[0]
    parts = re.split(r"^### (.+)$", section, flags=re.MULTILINE)
    if several:
        tables = dict(zip((heading.strip() for heading in parts[1::2]), parts[2::2], strict=True))
        table = tables.get(str(languages))
    else:
        table = parts[0] if len(parts) == 1 else None
    if table is None:
        return None
    rows = [line.strip().strip("|").split("|") for line in table.splitlines() if line.strip().startswith("|")]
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
