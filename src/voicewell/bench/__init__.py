"""The Bench (ADR 22): plays the Scenarios' Test clip set, which is remade only by its own command.

A Bench run opens the set the code names, fetching it when this machine has none, and checks it against the
Scenarios' recipes; then asks Replaying, a module inside it, for every Test clip played through a session from its
Recorded hearing and scored by tcpWER, or for Main's kept scores (ADR 72), remaking on rented GPUs the hearings
Replaying finds stale and asking again, and writes a results file and a plain-English summary. Its commands are in
`voicewell.bench.commands`, the Install trial's (ADR 62) among them.

This interface is the Bench's seam (ADR 70): its four commands, with every outside system handed in rather than built,
so a test enters exactly where `voicewell.bench.commands` does. They are the Mac's run (`play_the_scenarios`, or
`compare_with_main` when main is played beside the branch, both on a `Machine` and remaking through a `Remaking`, each
remake a Bench rental held to `Limits`), a side of a run (`PlayedHere`, played as `bench-side` plays one in its
checkout, its answer handed over as one is, and able to stand in for code lacking some measures or having ones this
code doesn't know), the command a rented GPU runs (`hear_on_this_gpu`) and the Install trial (`try_install`), its one
GPU a Bench rental from `BenchRentals`; with the Test clip set's own command, its recipes and what a run ends in.
"""

import importlib
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from voicewell.bench.home_shelf.fake import FakeHomeShelf
    from voicewell.bench.bench_rental import OWNERS_LIMITS, BenchRentals, Limits
    from voicewell.bench.install_trial import try_install
    from voicewell.bench.remaking import Remaking, hear_on_this_gpu
    from voicewell.bench.replaying import (
        AnswerLine,
        Ready,
        Recipe,
        SimulatedPhone,
        SourcePerson,
        Stopped,
        TestClip,
        Turn,
        Word,
        open_test_clip_set,
        remake_test_clip_set,
    )
    from voicewell.bench.scenarios import NOISY_ROOM, SCENARIOS, TALKING_OVER_EACH_OTHER, TEST_CLIP_SET, TYPICAL_TABLE
    from voicewell.bench.scoreboard import (
        Machine,
        PlayedHere,
        Scoreboard,
        compare_with_main,
        play_the_scenarios,
        quick_look,
    )

# Loaded only when asked for, so a side's label never holds the rest of the Bench (ADR 72).
_DEFINED_IN = {
    "FakeHomeShelf": "voicewell.bench.home_shelf.fake",
    **dict.fromkeys(["OWNERS_LIMITS", "BenchRentals", "Limits"], "voicewell.bench.bench_rental"),
    "try_install": "voicewell.bench.install_trial",
    **dict.fromkeys(["Remaking", "hear_on_this_gpu"], "voicewell.bench.remaking"),
    **dict.fromkeys(
        [
            "AnswerLine",
            "Ready",
            "Recipe",
            "SimulatedPhone",
            "SourcePerson",
            "Stopped",
            "TestClip",
            "Turn",
            "Word",
            "open_test_clip_set",
            "remake_test_clip_set",
        ],
        "voicewell.bench.replaying",
    ),
    **dict.fromkeys(
        ["NOISY_ROOM", "SCENARIOS", "TALKING_OVER_EACH_OTHER", "TEST_CLIP_SET", "TYPICAL_TABLE"],
        "voicewell.bench.scenarios",
    ),
    **dict.fromkeys(
        ["Machine", "PlayedHere", "Scoreboard", "compare_with_main", "play_the_scenarios", "quick_look"],
        "voicewell.bench.scoreboard",
    ),
}


def __getattr__(name: str) -> object:
    """The name `name` this interface offers, loaded from where it is defined."""
    if name not in _DEFINED_IN:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    return getattr(importlib.import_module(_DEFINED_IN[name]), name)


__all__ = [
    "NOISY_ROOM",
    "OWNERS_LIMITS",
    "SCENARIOS",
    "TALKING_OVER_EACH_OTHER",
    "TEST_CLIP_SET",
    "TYPICAL_TABLE",
    "AnswerLine",
    "BenchRentals",
    "FakeHomeShelf",
    "Limits",
    "Machine",
    "PlayedHere",
    "Ready",
    "Recipe",
    "Remaking",
    "Scoreboard",
    "SimulatedPhone",
    "SourcePerson",
    "Stopped",
    "TestClip",
    "Turn",
    "Word",
    "compare_with_main",
    "hear_on_this_gpu",
    "open_test_clip_set",
    "play_the_scenarios",
    "quick_look",
    "remake_test_clip_set",
    "try_install",
]
