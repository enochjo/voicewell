"""The comparison of a reading's two sides: for agents, only what moved, pointing at both results files; for the owner,
about six plain sentences, each with its before → after number: on Hearing always saying what happened to plain turns,
on Translation each figure's own line, marked within or beyond noise, with how long the reading took and what the
route can't see. Changes are marked against the gap of several befores; a first reading, with none, says after's."""

import re
from collections.abc import Mapping, Sequence
from typing import Any

from voicewell import languages
from voicewell.bench.hearing.guessing import GUESSES, guesses_asked
from voicewell.bench.hearing.route import DECODING
from voicewell.bench.hearing.wrong_language import WRONG_LANGUAGE, wrong_language_said
from voicewell.bench.measure import number_said
from voicewell.bench.plan import PLAIN, PLAIN_ROW, BenchPlan, row_named
from voicewell.bench.translation.noise import marked
from voicewell.bench.translation.results import FIGURES_SAID, SAID_APART, asked, is_translation, played_from, scored

# The plain turns' row, as a reading beside picked Moments names it, or as a plan picking plain turns does.
_PLAIN_ROWS = (PLAIN_ROW, PLAIN)
# What each row's headline sentence says already, so the sentence of other moved figures leaves them out.
_HEADLINE = ("turns", "words_said", "wrong_words", "saved_lines", "saved_words", "tcpWER.share")
# What the Translation route can't see, as ADR 170 names its losses.
_TRANSLATION_UNSEEN = (
    "- What this route can't see: how the translator uses long memory, a faster or slower translator, a single wrong "
    "number or name, a slight lean toward textbook Korean order, invented content as its own count, and hearing "
    "getting worse."
)
_TIMED = ("First shown", "Final")
# More moved figures than this are left to comparison.json, so the sentence stays short.
_MOST_SAID = 4
_TITLE = re.compile(r"^# (.+)$", re.MULTILINE)
# What a first reading is, after a reading's name, as the Bench says it while playing and its first view notes it.
FIRST_READING = "a first reading, with nothing before to compare."


def compared(
    befores: Mapping[str, dict[str, Any]],
    after: dict[str, Any],
    commit: str,
    kept_from: str | None,
    played_fresh_seconds: float | None,
) -> dict[str, Any]:
    """Every figure differing between the first of `befores` (each before side's results by its folder, none on a first
    reading) and `after`, by row and Test clip, marked against several befores' gap; with where before came from."""
    if not befores:
        first: dict[str, Any] = {
            "before": {
                "commit": commit,
                "first_reading": True,
                "results": None,
                "kept_from": None,
                "played_fresh_seconds": None,
            },
            "after": {"results": "after/results.json"},
            "rows": [],
            "test_clips": [],
            "whole_side": {},
        }
        if is_translation(after):
            first["figures"] = marked({"stretches": []}, after)
        return first
    played = list(befores.values())
    before = played[0]
    rows = [{row_named(row): _figures(row) for row in results.get("rows", [])} for results in played]
    clips = {clip["name"]: clip for clip in before.get("test_clips", [])}
    side_figures = [_figures(_whole_side(results)) for results in played]
    comparison: dict[str, Any] = {
        "before": {
            "commit": commit,
            "results": "before/results.json",
            "kept_from": kept_from,
            "played_fresh_seconds": played_fresh_seconds,
        },
        "after": {"results": "after/results.json"},
        "rows": [
            {"row": row_named(row), "moved": moved}
            for row in after.get("rows", [])
            if (moved := _moved([each.get(row_named(row), {}) for each in rows], _figures(row)))
        ],
        "test_clips": [
            {"name": clip["name"], "moved": moved}
            for clip in after.get("test_clips", [])
            if (moved := _moved([_figures(clips.get(clip["name"], {}))], _figures(clip)))
        ],
        "whole_side": _moved(side_figures, _figures(_whole_side(after))),
    }
    if is_translation(after):
        comparison["figures"] = marked(before, after)
    if len(befores) > 1:
        comparison["before"]["repeats"] = [f"{side}/results.json" for side in befores]
    return comparison


def said(
    plan: BenchPlan, before: dict[str, Any], after: dict[str, Any], comparison: dict[str, Any], took_seconds: float
) -> str:
    """comparison.md: what the reading compared, a line on each row or Measure, then what else moved, where before came
    from, and on Translation how long the reading took, `took_seconds`, before played fresh left out."""
    titled = _TITLE.search(plan.file.read_text())
    title = titled.group(1) if titled else plan.name
    translation = is_translation(after)
    first = bool(comparison["before"].get("first_reading"))
    if translation:
        lines = _translation_said(plan, title, after, comparison)
    else:
        lines = _hearing_said(plan, title, before, after)
    if first:
        lines.append(
            f"- This is a first reading: the code before this change, commit {comparison['before']['commit'][:7]}, "
            f"can't play {plan.languages.said}, so only after played, with nothing before to compare."
        )
    else:
        lines.append(f"- {_also_moved(comparison)}")
        kept_from = comparison["before"]["kept_from"]
        where = f"- Before is commit {comparison['before']['commit'][:7]}; after is the working copy as it was."
        if kept_from is not None:
            where += f" The before side was kept from run {kept_from}, which played the same turns on that commit."
        lines.append(where)
    if not translation:
        lines += _hearing_guesses_said(before, after)
        if (wrong_language := wrong_language_said(before, after)) is not None:
            lines.append(wrong_language)
    else:
        lines.append(
            "- The transcripts' words were played with made-up hearing mistakes, as real hearing makes them."
            if first
            else "- The transcripts' words were played on both sides with the same made-up mistakes, so a difference "
            "comes from the code, or from Haiku answering a little differently each time."
        )
        lines.append(
            f"- The reading took {round(took_seconds):d} s, {round(after['took_seconds']):d} s of it playing and "
            "scoring after."
        )
        if (fresh := comparison["before"]["played_fresh_seconds"]) is not None:
            lines.append(
                f"- This reading played before fresh, as none was kept for this commit and plan; that took "
                f"{round(fresh):d} s, which isn't part of the minute."
            )
        asks = asked(after)
        lines.append(
            f"- After asked Haiku {asks.fresh} asks fresh, for ${number_said(asks.dollars)}, and answered "
            f"{asks.remembered} from remembered replies."
        )
        failed_before = asked(before).failed if before else None
        if failed_before or asks.failed:
            of_before = "" if failed_before is None else f"{failed_before} of before's fresh asks and "
            lines.append(
                f"- Haiku gave no reply to {of_before}{asks.failed} of after's; their words waited for the next "
                "ask, so showed later."
            )
        scores = scored(after)
        loaded = ", so it wasn't loaded," if not scores.fresh else ","
        lines.append(
            f"- The Meaning score model scored {scores.fresh} Clauses fresh for after{loaded} and took "
            f"{scores.remembered} scores from earlier readings."
        )
        lines.append(_TRANSLATION_UNSEEN)
    return "\n".join(lines) + "\n"


def _hearing_said(plan: BenchPlan, title: str, before: dict[str, Any], after: dict[str, Any]) -> list[str]:
    """A Hearing reading's first lines: what it compared, then a sentence on each row's wrong words, or characters in
    a language scored in them, and timing."""
    rows = {row_named(row): row for row in before.get("rows", [])}
    picked = [row for row in after["rows"] if row["row"] not in _PLAIN_ROWS or plan.labels == (PLAIN,)]
    plain = [row for row in after["rows"] if row not in picked]
    counts = [f"{len(after['test_clips'])} Test clip{'s' * (len(after['test_clips']) != 1)}"]
    counts.append(f"{sum(row['turns'] for row in picked)} picked turns carrying {' + '.join(plan.labels)}")
    if plain:
        counts.append(f"{sum(row['turns'] for row in plain)} plain turns")
    lines = [f"**{title}** ({', '.join(counts)})", ""]
    # Each row in the unit its own language is scored in, a mixed table's rows each language's own.
    lines += [
        f"- {_headline(rows.get(row_named(row)), row, languages.scoring_unit(row.get('language', plan.languages.spoken)).value)}"
        for row in after["rows"]
    ]
    # A mixed table's language with no Test clips yet is only heard as spoken; its rows say which played.
    played_in = {row.get("language") for row in after["rows"]}
    if unplayed := [code for code in plan.languages.codes if None not in played_in and code not in played_in]:
        lines.append(
            f"- {' and '.join(languages.english_name(code) for code in unplayed)} had no Test clips yet, so none were "
            "played, though it was a Spoken language of every Test clip played."
        )
    if not any(row["row"] in _PLAIN_ROWS for row in after["rows"]):
        lines.append(
            "- No plain turns were played beside the picked ones, so this reading can't show whether ordinary talk "
            "moved."
        )
    return lines


def _hearing_guesses_said(before: dict[str, Any], after: dict[str, Any]) -> list[str]:
    """Where a Hearing reading's differences come from: the code alone when both sides remembered Haiku's guesses and
    gave each the same fixed wait, or after's alone with no `before`; then how many guesses were asked fresh."""
    was, now = guesses_asked(before), guesses_asked(after)
    assert now is not None, "after runs this code, which remembers its guesses"
    wait = f"each arriving {number_said(now.wait_s)} s after it was asked for"
    if not before:
        lines = [f"- Recordings were replayed, and Haiku's guesses were remembered, {wait}."]
    elif was is None:
        lines = [
            f"- Recordings were replayed on both sides. After's guesses were remembered, {wait}, but before's code "
            "asked Haiku live, with its real wait, so a difference may come from Haiku rather than the code."
        ]
    elif was.wait_s != now.wait_s:
        lines = [
            f"- Recordings were replayed on both sides and Haiku's guesses remembered, but before gave each answer "
            f"{number_said(was.wait_s)} s and after {number_said(now.wait_s)} s, so a difference may come from that "
            "wait rather than the code."
        ]
    else:
        lines = [
            f"- Recordings were replayed on both sides, and Haiku's guesses were remembered, {wait} on both, so every "
            "difference comes from the code."
        ]
    if (was is not None and was.fresh) or now.fresh:
        of_before = "" if was is None else f"{was.fresh} fresh for before, answering {was.remembered} from memory, and "
        lines.append(
            f"- Haiku was asked {of_before}{now.fresh} fresh for after, answering {now.remembered} from remembered "
            "replies."
        )
    if (was is not None and was.failed) or now.failed:
        of_before = "" if was is None else f"{was.failed} of before's fresh asks and "
        lines.append(f'- Haiku gave no reply to {of_before}{now.failed} of after\'s; those "…" stayed unguessed.')
    return lines


def _translation_said(plan: BenchPlan, title: str, after: dict[str, Any], comparison: dict[str, Any]) -> list[str]:
    """A Translation reading's first lines: what it played, then a line on each figure, before → after with the change,
    marked within or beyond noise beside the range chance alone gives."""
    meetings, moments = played_from(after)
    counts = f"{meetings} meeting{'s' * (meetings != 1)}, {moments} Moments carrying {' + '.join(plan.labels)}"
    lines = [f"**{title}** ({counts}, every turn played around them scored)", ""]
    first = bool(comparison["before"].get("first_reading"))
    for figure, name, unit in FIGURES_SAID:
        mark = comparison["figures"].get(figure, {})
        line = f"- {name}: {number_said(mark.get('after'))}{unit}"
        if not first:
            line = f"- {name}: {number_said(mark.get('before'))}{unit} → {number_said(mark.get('after'))}{unit}"
        if "range" in mark:
            low, high = mark["range"]
            where = "within" if mark["within_noise"] else "beyond"
            line += (
                f" ({_signed(mark['change'])}{unit}), {where} noise (chance alone: {_signed(low)} to {_signed(high)})"
            )
        lines.append(f"{line}.")
    return lines


def _signed(value: float) -> str:
    """`value` as a change is said: with its sign, a minus being a true one, and none on zero."""
    said = number_said(abs(value))
    return said if said == "0" else f"{'+' if value > 0 else '−'}{said}"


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
    """Figures of the whole side, as the Translation route keeps beside its rows; how a Hearing side asked Haiku, how
    often its Bubbles were given a wrong language, said on lines of their own, and how it decoded are no figures."""
    return {
        name: value
        for name, value in results.items()
        if isinstance(value, dict) and name not in (GUESSES, WRONG_LANGUAGE, DECODING)
    }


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
    return f" ({where} noise: before's runs were {number_said(change['noise'])} apart)"


def _headline(before: dict[str, Any] | None, after: dict[str, Any], unit: str) -> str:
    """A row's wrong `unit`s, the words or characters its language is scored in, per 100 said, and its timing: after's
    alone on a first reading, with no row `before`."""
    name = "Plain turns" if after["row"] in _PLAIN_ROWS else f"{after['row'].capitalize()} turns"
    if (language := after.get("language")) is not None:
        name += f" in {languages.english_name(language)}"
    if before is None:
        timed = [
            f"{measure} typical {number_said(after[measure]['typical_s'])} s" for measure in _TIMED if measure in after
        ]
        sentence = f"{name}: {number_said(_per_100(after))} wrong {unit}s per 100 said"
        return f"{sentence}{'; ' if timed else ''}{', '.join(timed)}."
    was, now = (_per_100(row) for row in (before, after))
    if was is None or now is None or was == now:
        change = "unchanged"
    else:
        change = f"{number_said(abs(now - was))} {'fewer' if now < was else 'more'}"
    sentence = f"{name}: {number_said(was)} → {number_said(now)} wrong {unit}s per 100 said, {change}"
    timed = [
        f"{measure} typical {number_said(before[measure]['typical_s'])} → {number_said(after[measure]['typical_s'])} s"
        for measure in _TIMED
        if measure in after
    ]
    return f"{sentence}{'; ' if timed else ''}{', '.join(timed)}."


def _also_moved(comparison: dict[str, Any]) -> str:
    moved = [
        f"{figure.replace('.', ' ').replace('_', ' ')} on {row['row']} {number_said(change['before'])} → "
        f"{number_said(change['after'])}{_marked(change)}"
        for row in comparison["rows"]
        for figure, change in row["moved"].items()
        if figure not in _HEADLINE and not any(figure == f"{measure}.typical_s" for measure in _TIMED)
    ]
    moved += [
        f"{figure.replace('.', ' ').replace('_', ' ')} {number_said(change['before'])} → {number_said(change['after'])}"
        f"{_marked(change)}"
        for figure, change in comparison.get("whole_side", {}).items()
        if figure not in SAID_APART
    ]
    if not moved:
        return "No other figure moved."
    more = len(moved) - _MOST_SAID
    return f"Also moved: {'; '.join(moved[:_MOST_SAID])}{f'; and {more} more in comparison.json' if more > 0 else ''}."


def _per_100(row: dict[str, Any]) -> float | None:
    return 100 * row["wrong_words"] / row["words_said"] if row.get("words_said") else None
