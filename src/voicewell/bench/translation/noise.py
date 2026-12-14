"""Whether each Translation figure's change from before to after is within or beyond noise: a paired bootstrap that
reshuffles the stretches both sides played, 1,000 times with one fixed seed, so the same two sides always get the same
marks. A 95% range of the change that includes zero is within noise."""

from typing import Any

import numpy as np

from voicewell.bench.translation.results import measured, place, stretches_of

# How many times the stretches are reshuffled, and the seed they are reshuffled by.
RESHUFFLES = 1000
RESHUFFLING_SEED = 842
# The share of reshuffled changes the range holds, cut evenly from both ends.
_HELD = 0.95


def marked(before_side: dict[str, Any], after_side: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Each figure of both sides' Measures, by their results, as `<Measure>.<figure>`: its value on each side, and
    where both have one, the change, the range chance alone gives it and whether that range includes zero."""
    before, after = stretches_of(before_side), stretches_of(after_side)
    picks = np.random.default_rng(RESHUFFLING_SEED)
    # Both sides play the same stretches unless the change altered which, and then each side's reshuffle on their own.
    paired = [place(stretch) for stretch in before] == [place(stretch) for stretch in after]
    changes: dict[str, list[float]] = {}
    for _ in range(RESHUFFLES):
        some_after = _reshuffled(picks, len(after))
        some_before = some_after if paired else _reshuffled(picks, len(before))
        was = _figures(measured([before[index] for index in some_before]))
        now = _figures(measured([after[index] for index in some_after]))
        for name, (old, new) in _both(was, now).items():
            changes.setdefault(name, []).append(new - old)
    was, now = _figures(measured(before)), _figures(measured(after))
    marks: dict[str, dict[str, Any]] = {name: {"before": was.get(name), "after": value} for name, value in now.items()}
    for name, (old, new) in _both(was, now).items():
        if changes.get(name):
            cut = 100 * (1 - _HELD) / 2
            low, high = (round(float(end), 4) for end in np.percentile(changes[name], [cut, 100 - cut]))
            marks[name] |= {"change": round(new - old, 4), "range": [low, high], "within_noise": low <= 0 <= high}
    return marks


def _reshuffled(picks: np.random.Generator, count: int) -> list[int]:
    """`count` stretches' places drawn by `picks`, each any of them, so a stretch may be drawn twice or not at all."""
    return [int(place) for place in picks.integers(count, size=count)] if count else []


def _both(was: dict[str, float | None], now: dict[str, float | None]) -> dict[str, tuple[float, float]]:
    """Each figure both sides have a value of, by name."""
    return {name: (old, new) for name, new in now.items() if new is not None and (old := was.get(name)) is not None}


def _figures(measures: dict[str, dict[str, float | None]]) -> dict[str, float | None]:
    return {f"{measure}.{figure}": value for measure, figures in measures.items() for figure, value in figures.items()}
