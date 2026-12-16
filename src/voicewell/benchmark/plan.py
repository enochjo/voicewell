"""The Benchmark plan, read and checked from its Markdown file, and the Picked section the Benchmark writes into it. A
plan is settings between `---` lines (`benchmark`, `languages`, `labels`, `utterances`), then prose: a title question,
What is tested and why, What to look at, Not tested. A benchmark's folder holds what it offers; one with no labels
takes no plan, playing every Clip whole."""

import importlib
import re
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from voicewell import languages as languages_known
from voicewell.benchmark.stopped import Stopped

_BENCHMARK = Path(__file__).parent

# Fewer utterances than this say too little to mean anything.
_FEWEST_UTTERANCES = 100
_SETTINGS = re.compile(r"\A---\n(.*?)\n---\n", re.DOTALL)
_PICKED = "## Picked"
_PICKED_NOTE = (
    "Written by the Benchmark; delete this section to pick again. Utterances are numbered from 1, in {order}."
)
# The benchmarks that read what was said in a Reading language, so whose plans name a Language pair; the rest hear one
# spoken language. Known here alone: past the plan, a run's languages say which it is.
_READ_IN = frozenset({"translation"})
# Between a Language pair's spoken language and its Reading language, as a plan may write it.
_ARROW = re.compile(r"\s*(?:→|->)\s*")
_UNREADABLE = (
    "The plan's languages can't be read: give one pair or language, a list of them, or a set, such as a + b + c."
)


@dataclass(frozen=True)
class PickedFrom:
    """What a benchmark picks utterances from, as the Picked section heads them, such as "Meeting", and the `order`
    its utterances are numbered in."""

    source: str
    order: str


@dataclass(frozen=True)
class Languages:
    """The languages a reading plays, by their codes: the one `spoken`, and the Reading language it is read in on a
    benchmark that reads, else None."""

    spoken: str
    reading: str | None

    def __str__(self) -> str:
        """As a plan writes it: "<spoken> → <reading>" by their codes, or on a benchmark that hears the spoken alone."""
        return self.spoken if self.reading is None else f"{self.spoken} → {self.reading}"

    @property
    def folder(self) -> str:
        """The name of the folder its sides are kept in within a run: "<spoken>-<reading>", or the spoken code alone."""
        return self.spoken if self.reading is None else f"{self.spoken}-{self.reading}"

    @property
    def said(self) -> str:
        """It as the owner reads it, by English names: "English read in Korean", or the language heard, "English"."""
        spoken = spoken_said(self.spoken)
        return spoken if self.reading is None else f"{spoken} read in {languages_known.english_name(self.reading)}"


def spoken_said(spoken: str) -> str:
    """The spoken language `spoken` by its English name, such as "English"."""
    return languages_known.english_name(spoken)


def languages_of(written: Any, benchmark: str) -> Languages:
    """The languages `written` names on the benchmark `benchmark`: one pair, or one spoken language. Raises Stopped, in one
    sentence, for none, a set, a misplaced or missing arrow, a pair of one language, or an unknown code."""
    if written is None:
        raise Stopped(
            "The plan names no languages: give its Language pair, spoken → reading, on Translation, or its spoken "
            "language on Diarization."
        )
    if not isinstance(written, str):
        raise Stopped(_UNREADABLE)
    if benchmark not in _READ_IN and "+" in written:
        raise Stopped(f"{benchmark.capitalize()} hears one spoken language at a time.")
    if "+" in written:
        raise Stopped(_UNREADABLE)
    codes = _ARROW.split(written.strip())
    if benchmark not in _READ_IN and len(codes) > 1:
        raise Stopped(f"{benchmark.capitalize()} hears one spoken language, so its plan names it with no arrow.")
    if benchmark in _READ_IN and len(codes) != 2:
        raise Stopped(f"{benchmark.capitalize()} reads a Language pair, so its plan names it as spoken → reading.")
    _stop_if_unknown(codes)
    if len(codes) == 2 and codes[0] == codes[1]:
        name = languages_known.english_name(codes[0])
        raise Stopped(f"{name} → {name} is no Language pair: nothing would be translated.")
    return Languages(codes[0], codes[1] if len(codes) == 2 else None)


def pairs_of(written: Any, benchmark: str) -> tuple[Languages, ...]:
    """Each Language pair's languages `written` names on `benchmark`, in order: one, a list, or a set "a + b + c", read as
    each pair of two of them, spoken by spoken, where read. Raises Stopped, in one sentence, for any unread or twice."""
    if isinstance(written, list) and written:
        pairs = tuple(languages_of(each, benchmark) for each in written)
    elif isinstance(written, str) and "+" in written and benchmark in _READ_IN:
        codes = _set_of(written)
        pairs = tuple(Languages(spoken, reading) for spoken in codes for reading in codes if reading != spoken)
    else:
        pairs = (languages_of(written, benchmark),)
    if len(set(pairs)) != len(pairs):
        raise Stopped("The plan's languages name one Language pair twice.")
    return pairs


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
    """One meeting a plan picked from, by its name, with the utterances it picked, numbered from 0 in order."""

    name: str
    utterances: tuple[int, ...]


@dataclass(frozen=True)
class BenchmarkPlan:
    """A plan as read from `file`, whose name its run folder shares, of the benchmark `benchmark` names; on a
    benchmark with no labels, `labels` is empty and `utterances`, how many utterances to pick, 0. `picked` is None when it has no
    Picked section."""

    file: Path
    benchmark: str
    languages: Languages
    labels: tuple[str, ...]
    utterances: int
    picked: tuple[Picked, ...] | None

    @property
    def name(self) -> str:
        """As `<date>-<time>-<a few words>`."""
        return self.file.stem

    def carried_by(self, labels: Sequence[frozenset[str]]) -> tuple[int, ...]:
        """The number of each utterance carrying every one of its labels, by `labels`, each utterance's labels in
        order."""
        return tuple(number for number, carried in enumerate(labels) if set(self.labels) <= carried)

    def picked_again(self, carrying: Mapping[str, Collection[int]]) -> tuple[Picked, ...] | None:
        """Its Picked section, if its utterances still carry its labels, by `carrying`, the utterances of each meeting
        that do, and number at least its `utterances`; else None, to pick again."""
        if self.picked is None or sum(len(each.utterances) for each in self.picked) < self.utterances:
            return None
        if all(set(each.utterances) <= set(carrying.get(each.name, ())) for each in self.picked):
            return self.picked
        return None

    def alone(self) -> str:
        """The text of a plan of this Language pair alone, with its own Picked section, as a side plays it."""
        text = self.file.read_text()
        found = _SETTINGS.match(text)
        assert found is not None, "a plan read has its settings"
        settings = yaml.safe_load(found.group(1)) | {"languages": str(self.languages)}
        block = yaml.safe_dump(settings, allow_unicode=True, sort_keys=False)
        prose = text[found.end() :].split(f"{_PICKED}\n")[0].rstrip()
        picked = "" if self.picked is None else f"\n\n{_PICKED}\n\n{_table(self.picked, self.labels, 'Picked')}"
        return f"---\n{block}---\n{prose}{picked}\n"


def picked_written(
    pairs: Sequence[BenchmarkPlan],
    chosen: Sequence[tuple[Picked, ...]],
    picked_from: PickedFrom,
    expected: Sequence[str | None],
) -> tuple[BenchmarkPlan, ...]:
    """Writes `pairs`' Picked section into their plan: each one's `chosen` and `expected`, under its languages if
    several; returns the Language pairs as now kept."""
    first = pairs[0]
    text = first.file.read_text()
    kept = text[: text.index(_PICKED)].rstrip() if _PICKED in text else text.rstrip()
    several = len(pairs) > 1
    tables = []
    for pair, picked, said in zip(pairs, chosen, expected, strict=True):
        table = _table(picked, pair.labels, picked_from.source) + ("" if said is None else f"{said}\n")
        tables.append(f"### {pair.languages}\n\n{table}" if several else table)
    note = _PICKED_NOTE.format(order=picked_from.order)
    section = f"{kept}\n\n{_PICKED}\n\n{note}\n\n" + "\n".join(tables)
    first.file.write_text(section)
    return read_pairs(first.file)


def _table(picked: Sequence[Picked], labels: Sequence[str], source: str) -> str:
    """`picked` as a Picked section's table, headed by what it was picked from, `source`."""
    rows = "".join(
        f"| {each.name} | {', '.join(str(utterance + 1) for utterance in each.utterances)} | {', '.join(labels)} |\n"
        for each in picked
    )
    return f"| {source} | Utterances | Labels |\n| --- | --- | --- |\n{rows}"


def read_plan(file: Path) -> BenchmarkPlan:
    """The plan in `file`, as a side plays it: one Language pair. Raises Stopped, in one short line, when it can't be
    measured, as `read_pairs` does, or names more than one Language pair."""
    pairs = read_pairs(file)
    if len(pairs) > 1:
        raise Stopped(f"A side plays one Language pair, and the plan names {len(pairs)}.")
    return pairs[0]


def read_pairs(file: Path) -> tuple[BenchmarkPlan, ...]:
    """Each Language pair of the plan in `file`, in the order it names them. Raises Stopped, in one short line, when it can't
    be measured: an unknown benchmark, one taking no plan, unknown languages, a label it lacks, or too few to pick."""
    text = file.read_text()
    found = _SETTINGS.match(text)
    if found is None:
        raise Stopped("The plan has no settings block between --- lines at its top.")
    settings = yaml.safe_load(found.group(1))
    if not isinstance(settings, dict):
        raise Stopped("The plan's settings block holds no settings.")
    if unknown := sorted(set(settings) - {"benchmark", "languages", "labels", "utterances"}):
        raise Stopped(f'A plan has no setting "{unknown[0]}".')
    benchmark = _setting(settings, "benchmark", str)
    if benchmark not in _benchmarks():
        raise Stopped(f'The Benchmark has no "{benchmark}" benchmark.')
    if not (_BENCHMARK / benchmark / "labels.py").is_file():
        raise Stopped(f"The {benchmark.capitalize()} benchmark takes no plan: run scripts/bench alone.")
    pairs = pairs_of(settings.get("languages"), benchmark)
    labels, utterances = _labels_and_utterances(settings, benchmark)
    several = len(pairs) > 1
    return tuple(
        BenchmarkPlan(file, benchmark, languages, labels, utterances, _picked(text, languages, several))
        for languages in pairs
    )


def _labels_and_utterances(settings: dict[Any, Any], benchmark: str) -> tuple[tuple[str, ...], int]:
    """The labels and how many utterances to pick the plan's `settings` give on `benchmark`. Raises Stopped, in one
    short line, at a label it lacks or too few."""
    labels = tuple(_listed(settings, "labels"))
    offered = _pieces(f"voicewell.benchmark.{benchmark}.labels")
    if missing := [label for label in labels if label not in offered]:
        raise Stopped(f'The {benchmark} benchmark has no label "{missing[0]}".')
    utterances = _setting(settings, "utterances", int)
    if utterances < _FEWEST_UTTERANCES:
        raise Stopped(f"The plan asks for {utterances} utterances; a run needs at least {_FEWEST_UTTERANCES}.")
    return labels, utterances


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


def _picked(text: str, languages: Languages, several: bool) -> tuple[Picked, ...] | None:
    """The utterances the Picked section in `text` gives the Language pair `languages`: under its languages' heading when
    the plan names `several` Language pairs, else its one table; None when it gives none."""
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
            utterances = tuple(int(utterance) - 1 for utterance in cells[1].split(","))
        except (ValueError, IndexError):
            # A row the owner spoiled by hand makes the Picked section no pick at all, so the Benchmark picks again.
            return None
        picked.append(Picked(cells[0].strip(), utterances))
    return tuple(picked)


# A benchmark and its labels are found by the benchmark's name alone, so a new benchmark is offered to plans by its
# own folder with no change anywhere else.
def _benchmarks() -> frozenset[str]:
    """Every benchmark of the Benchmark, by its folder's name: a folder holding its benchmark's module."""
    return frozenset(
        folder.name for folder in _BENCHMARK.iterdir() if (folder / f"{folder.name}_benchmark.py").is_file()
    )


def _pieces(file: str) -> dict[str, Any]:
    """Every label the file `file`, a module's dotted name, offers, by the name a plan calls it."""
    offered: dict[str, Any] = importlib.import_module(file).OFFERED
    return offered
