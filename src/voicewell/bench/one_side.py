"""scripts/bench side: one side of a reading, played by the code of the checkout it runs in, before or after a change.
The reading asks it, inside the Mac's turn, so it never takes the turn itself. `side unheard <plan> <file>` writes into
the file, as a JSON list, each picked Test clip this code can't play until heard again; `side play <plan> <folder>`
plays the plan's Picked section, keeping its results.json, and any file its route keeps beside it, in the folder."""

import json
from collections.abc import Sequence
from pathlib import Path

from voicewell.bench.mac import Mac
from voicewell.bench.plan import BenchPlan, Picked, read_plan
from voicewell.bench.route import Route, route_of
from voicewell.bench.stopped import Stopped


def side(asked: Sequence[str], mac: Mac, routes: Sequence[Route]) -> None:
    """Does what `asked` says, as scripts/bench side is given it, by whichever of `routes` the plan names. Raises Stopped, in one short line, when it can't."""
    match asked:
        case ["unheard", plan_file, answer]:
            plan = read_plan(Path(plan_file))
            unheard = route_of(plan, routes).unheard(plan, _picked(plan), mac)
            Path(answer).write_text(json.dumps(unheard))
        case ["play", plan_file, folder]:
            plan = read_plan(Path(plan_file))
            # The clock starts once the side starts, inside the reading's turn, so waiting for it isn't counted.
            started = mac.clock.now()
            played = route_of(plan, routes).played(plan, _picked(plan), mac, started)
            took = (mac.clock.now() - started).total_seconds()
            kept = {
                "plan": plan.name,
                "route": plan.route,
                "languages": str(plan.languages),
                "started_at": started.isoformat(),
                "took_seconds": took,
            }
            Path(folder).mkdir(parents=True, exist_ok=True)
            (Path(folder) / "results.json").write_text(json.dumps({**kept, **played.results}, indent=1) + "\n")
            for name, text in played.beside.items():
                (Path(folder) / name).write_text(text)
        case _:
            raise Stopped(f"scripts/bench side can't {' '.join(asked)}.")


def _picked(plan: BenchPlan) -> tuple[Picked, ...]:
    if plan.picked is None:
        raise Stopped("The plan has no Picked section for a side to play.")
    return plan.picked
