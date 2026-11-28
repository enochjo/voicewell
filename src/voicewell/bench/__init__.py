"""The Bench (ADR 22): plays the Scenarios' Test clip set, which is remade only by its own command.

A Bench run opens the set the code names, fetching it when this machine has none, and checks it against the
Scenarios' recipes; then plays every Test clip through a session from its Recorded hearing, remaking stale hearings on
rented GPUs, and scores its Transcript by tcpWER, writing a results file and a plain-English summary. Its commands are in `voicewell.bench.commands`, and the install trial (ADR 62) sits
beside them.

This interface is the Bench's seam (ADR 70): its three commands, with every outside system handed in rather than built,
so a test enters exactly where `voicewell.bench.commands` does. They are the Mac's run (`play_the_scenarios`, or
`compare_with_main` when main is played beside the branch, both on a `Machine` and remaking through a `Remaking` held
to `Limits`), main's side of a comparison (`PlayedHere`, which `bench-side` plays in main's checkout) and the command a
rented GPU runs (`hear_on_this_gpu`); with the Test clip set's own command, its recipes and what a run ends in.
"""

from voicewell.bench.home_shelf import FakeHomeShelf
from voicewell.bench.scenarios import NOISY_ROOM, SCENARIOS, TALKING_OVER_EACH_OTHER, TEST_CLIP_SET, TYPICAL_TABLE
from voicewell.bench.remaking import OWNERS_LIMITS, Limits, Remaking, hear_on_this_gpu
from voicewell.bench.scoreboard import Machine, Scoreboard, compare_with_main, play_the_scenarios
from voicewell.bench.sides import PlayedHere, Side
from voicewell.bench.test_clip_set import (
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

__all__ = [
    "NOISY_ROOM",
    "OWNERS_LIMITS",
    "SCENARIOS",
    "TALKING_OVER_EACH_OTHER",
    "TEST_CLIP_SET",
    "TYPICAL_TABLE",
    "AnswerLine",
    "FakeHomeShelf",
    "Limits",
    "Machine",
    "PlayedHere",
    "Ready",
    "Recipe",
    "Remaking",
    "Scoreboard",
    "Side",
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
    "remake_test_clip_set",
]
