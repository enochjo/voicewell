"""A Bench route's labels, Measures and dials, found by the route's name alone, so a new route is offered to plans by
its own folder with no change anywhere else."""

import importlib
from pathlib import Path
from typing import Any

_BENCH = Path(__file__).parent


def routes() -> frozenset[str]:
    """Every Bench route, by its folder's name: a folder holding labels."""
    return frozenset(folder.name for folder in _BENCH.iterdir() if (folder / "labels.py").is_file())


def offers(route: str, piece: str) -> bool:
    """Whether `route` has a file of `piece`, such as "dials"."""
    return (_BENCH / route / f"{piece}.py").is_file()


def pieces(file: str) -> dict[str, Any]:
    """Every label, Measure or dial the file `file`, a module's dotted name, offers, by the name a plan calls it."""
    offered: dict[str, Any] = importlib.import_module(file).OFFERED
    return offered
