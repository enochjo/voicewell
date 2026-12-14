"""The comparison of a reading's two sides: for agents, only what moved, pointing at both results files; for the owner,
about six plain sentences, each with its before → after number, always saying what happened to plain turns. Where
before played more than once, each change is marked within noise or beyond it. Neither ever says pass or fail."""

import re
from collections.abc import Mapping, Sequence
from typing import Any

from voicewell.bench.plan import PLAIN, PLAIN_ROW, BenchPlan

# The plain turns' row, as a reading beside picked Moments names it, or as a plan picking plain turns does.
_PLAIN_ROWS = (PLAIN_ROW, PLAIN)
# What each row's headline sentence says already, so the sentence of other moved figures leaves them out.
_HEADLINE = (
    *("turns", "words_said", "wrong_words", "saved_lines", "saved_words", "tcpWER.share"),
    *("clauses", "Understood at.typical_s", "Misleading shown.per_100_clauses"),
)
_TIMED = ("First shown", "Final")
# More moved figures than this are left to comparison.json, so the sentence stays short.
_MOST_SAID = 4
_TITLE = re.compile(r"^# (.+)$", re.MULTILINE)


def compared(
    befores: Mapping[str, dict[str, Any]], after: dict[str, Any], commit: str, kept_from: str | None
) -> dict[str, Any]:
    """Every figure differing between the first of `befores` (each before side's results by its folder) and `after`,
    by row and Test clip, marked against the gap between several befores; with before's `commit` and `kept_from` run."""
    played = list(befores.values())
    before = played[0]
    rows = [{row["row"]: _figures(row) for row in results["rows"]} for results in played]
    clips = {clip["name"]: clip for clip in before.get("test_clips", [])}
    side_figures = [_figures(_whole_side(results)) for results in played]
    comparison: dict[str, Any] = {
        "before": {"commit": commit, "results": "before/results.json", "kept_from": kept_from},
        "after": {"results": "after/results.json"},
        "rows": [
            {"row": row["row"], "moved": moved}
            for row in after["rows"]
            if (moved := _moved([each.get(row["row"], {}) for each in rows], _figures(row)))
        ],
        "test_clips": [
            {"name": clip["name"], "moved": moved}
            for clip in after.get("test_clips", [])
            if (moved := _moved([_figures(clips.get(clip["name"], {}))], _figures(clip)))
        ],
        "whole_side": _moved(side_figures, _figures(_whole_side(after))),
    }
    if len(befores) > 1:
        comparison["before"]["repeats"] = [f"{side}/results.json" for side in befores]
    return comparison


def said(plan: BenchPlan, before: dict[str, Any], after: dict[str, Any], comparison: dict[str, Any]) -> str:
    """comparison.md: what the reading compared, then a sentence on each row's wrong words and timing, one on what
    else moved, and where before came from."""
    titled = _TITLE.search(plan.file.read_text())
    rows = {row["row"]: row for row in before["rows"]}
    picked, *plain = after["rows"]
    if "test_clips" in after:
        counts = [f"{len(after['test_clips'])} Test clip{'s' * (len(after['test_clips']) != 1)}"]
    else:
        meetings = len({stretch["meeting"] for stretch in after["stretches"]})
        counts = [f"{meetings} meeting{'s' * (meetings != 1)}"]
    counts.append(f"{picked['turns']} picked turns carrying {' + '.join(plan.labels)}")
    counts += [f"{row['turns']} plain turns" for row in plain]
    lines = [f"**{titled.group(1) if titled else plan.name}** ({', '.join(counts)})", ""]
    moved = {row["row"]: row["moved"] for row in comparison["rows"]}
    lines += [f"- {_headline(rows[row['row']], row, moved.get(row['row'], {}))}" for row in after["rows"]]
    if not any(row["row"] in _PLAIN_ROWS for row in after["rows"]):
        lines.append(
            "- No plain turns were played beside the picked ones, so this reading can't show whether ordinary talk "
            "moved."
        )
    lines.append(f"- {_also_moved(comparison)}")
    kept_from = comparison["before"]["kept_from"]
    where = f"- Before is commit {comparison['before']['commit'][:7]}; after is the working copy as it was."
    if kept_from is not None:
        where += f" The before side was kept from run {kept_from}, which played the same turns on that commit."
    lines.append(where)
    if "test_clips" in after:
        lines.append("- Recordings were replayed on both sides, so every difference comes from the code.")
    else:
        seeded = plan.dials.get("random_seed") is not None
        lines.append(
            "- The transcripts' words were played on both sides with the same made-up mistakes, so a difference comes "
            "from the code, or from Haiku and the Judge answering a little differently each time."
            if seeded
            else "- The transcripts' words were played on both sides with different made-up mistakes, as the plan sets "
            "no random_seed, so a difference may come from those, from the code, or from Haiku and the Judge."
        )
        repeats = len(comparison["before"].get("repeats", [None]))
        lines.append(
            f"- Before was played {repeats} times, and a change no bigger than the gap between them is within noise."
            if repeats > 1
            else "- Before was played once, so nothing tells a change from Haiku's and the Judge's wobble."
        )
    return "\n".join(lines) + "\n"


def _figures(results: dict[str, Any]) -> dict[str, Any]:
    """Each figure of a row or Test clip by its name, a Measure's as `<Measure>.<figure>`; limits are no figures."""
    figures: dict[str, Any] = {}
    for name, value in results.items():
        if isinstance(value, dict):
            figures |= {f"{name}.{figure}": each for figure, each in value.items() if figure != "limit"}
        elif isinstance(value, int | float) and not isinstance(value, bool):
            figures[name] = value
    return figures


def _whole_side(results: dict[str, Any]) -> dict[str, Any]:
    """Figures of the whole side, as the Translation route keeps beside its rows."""
    return {name: value for name, value in results.items() if isinstance(value, dict)}


def _moved(befores: Sequence[dict[str, Any]], after: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Each figure of `after` differing from the first of `befores`, marked against the gap between them all when
    there are several."""
    moved: dict[str, dict[str, Any]] = {}
    for name, value in after.items():
        was = befores[0].get(name)
        if was == value:
            continue
        moved[name] = {"before": was, "after": value}
        if len(befores) > 1:
            moved[name] |= _noise([each.get(name) for each in befores], was, value)
    return moved


def _noise(befores: Sequence[float | None], was: float | None, now: float | None) -> dict[str, Any]:
    """The gap between the before sides' values of a figure, and whether the change from `was` to `now` is no bigger.
    Befores disagreeing on whether it has a value at all put any change within noise, the gap being unknown."""
    values = [value for value in befores if value is not None]
    if values and len(values) < len(befores):
        return {"noise": None, "within_noise": True}
    gap = max(values) - min(values) if values else 0
    within = was is not None and now is not None and abs(now - was) <= gap
    return {"noise": round(gap, 6), "within_noise": within}


def _marked(change: dict[str, Any] | None) -> str:
    """How a change stands against the gap between the before sides, if they were several, as a sentence says it."""
    if change is None or "within_noise" not in change:
        return ""
    where = "within" if change["within_noise"] else "beyond"
    if change["noise"] is None:
        return f" ({where} noise: before's runs disagreed on whether it had a value)"
    return f" ({where} noise: before's runs were {_number(change['noise'])} apart)"


def _headline(before: dict[str, Any], after: dict[str, Any], moved: dict[str, Any]) -> str:
    name = "Plain turns" if after["row"] in _PLAIN_ROWS else f"{after['row'].capitalize()} turns"
    if "words_said" not in after:
        return _meaning(name, before, after, moved)
    was, now = (_per_100(row) for row in (before, after))
    if was is None or now is None or was == now:
        change = "unchanged"
    else:
        change = f"{_number(abs(now - was))} {'fewer' if now < was else 'more'}"
    sentence = f"{name}: {_number(was)} → {_number(now)} wrong words per 100 said, {change}"
    timed = [
        f"{measure} typical {_number(before[measure]['typical_s'])} → {_number(after[measure]['typical_s'])} s"
        for measure in _TIMED
        if measure in after
    ]
    return f"{sentence}{'; ' if timed else ''}{', '.join(timed)}."


def _meaning(name: str, before: dict[str, Any], after: dict[str, Any], moved: dict[str, Any]) -> str:
    """A Translation row's headline: when its clauses were understood, and how many misled, each change marked
    against noise where it can be."""
    said = [f"{name}: {after['clauses']} Judged clauses"]
    if "Understood at" in after:
        was, now = before["Understood at"]["typical_s"], after["Understood at"]["typical_s"]
        marked = _marked(moved.get("Understood at.typical_s"))
        said.append(f"understood typically {_number(was)} → {_number(now)} s after said{marked}")
    if "Misleading shown" in after:
        was, now = before["Misleading shown"]["per_100_clauses"], after["Misleading shown"]["per_100_clauses"]
        said.append(
            f"{_number(was)} → {_number(now)} in 100 misleading{_marked(moved.get('Misleading shown.per_100_clauses'))}"
        )
    return f"{', '.join(said)}."


def _also_moved(comparison: dict[str, Any]) -> str:
    moved = [
        f"{figure.replace('.', ' ').replace('_', ' ')} on {row['row']} {_number(change['before'])} → "
        f"{_number(change['after'])}{_marked(change)}"
        for row in comparison["rows"]
        for figure, change in row["moved"].items()
        if figure not in _HEADLINE and not any(figure == f"{measure}.typical_s" for measure in _TIMED)
    ]
    moved += [
        f"{figure.replace('.', ' ').replace('_', ' ')} {_number(change['before'])} → {_number(change['after'])}"
        f"{_marked(change)}"
        for figure, change in comparison.get("whole_side", {}).items()
    ]
    if not moved:
        return "No other figure moved."
    more = len(moved) - _MOST_SAID
    return f"Also moved: {'; '.join(moved[:_MOST_SAID])}{f'; and {more} more in comparison.json' if more > 0 else ''}."


def _per_100(row: dict[str, Any]) -> float | None:
    return 100 * row["wrong_words"] / row["words_said"] if row.get("words_said") else None


def _number(value: float | None) -> str:
    return "none" if value is None else f"{round(value, 2):g}"
