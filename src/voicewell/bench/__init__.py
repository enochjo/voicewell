"""The Bench (ADR 22): plays the Scenarios' Test clip set, which is remade only by its own command.

A Bench run opens the set the code names, fetching it when this machine has none, and checks it against the
Scenarios' recipes; then asks Replaying, a module inside it, for every Test clip played through a session from its
Recorded hearing and scored by tcpWER, or for Main's kept scores (ADR 72), remaking on rented GPUs the hearings
Replaying finds stale and asking again, and keeps a results file and a plain-English summary in its Report. Its commands are in
`voicewell.bench.commands`, the Install trial's (ADR 62) among them.

This interface is the Bench's seam (ADR 70): its commands' entry points, with every outside system handed in rather
than built, so a test enters exactly where `voicewell.bench.commands` does. They are the Mac's run, a full one or a
Quick look (`start_a_bench_run` or `start_a_quick_look`), from what it finds around it, through the Surroundings port:
the branch, this run's side, main's latest commit as a side, the open branches and the owner's yes; a full run's
remakes each a Bench rental held to the `Limits` handed in, the owner's own `OWNERS_LIMITS` on the Mac. Then the
command a rented GPU runs (`hear_on_this_gpu`), given the file a remake sent it as `REMAKE_ORDER`, and the Install
trial (`try_install`), held to its `Limits` too; with the Test clip set's own command, its recipes and what a run ends in. Beside the Home shelf's fake, it offers the
Surroundings' fake (`FakeSurroundings`), which hands out each side as its `Commit` says, played in the test's process,
lacking some measures as another version of the code would (ADR 75), or main's played for real by its own checkout's
`bench-side`, as `CheckedOut` says; and the Hearings shelf (`HearingsShelf`), through which a test sees, and sets up, the Recorded hearings
the Bench left on the Home shelf's fake, in the Bench's own terms rather than its folder names (spec #300).
"""

import importlib
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from voicewell.bench.home_shelf.fake import FakeHomeShelf
    from voicewell.bench.bench_rental import OWNERS_LIMITS, Limits
    from voicewell.bench.install_trial import try_install
    from voicewell.bench.remaking import REMAKE_ORDER, hear_on_this_gpu
    from voicewell.bench.replaying import (
        HearingsShelf,
        KeptHearing,
        Recipe,
        TestClip,
        open_test_clip_set,
    )
    from voicewell.bench.replaying.test_clip_set import PhoneNames, SourcePerson, Turn, Word, remake_test_clip_set
    from voicewell.bench.start_up import start_a_bench_run, start_a_quick_look
    from voicewell.bench.surroundings.fake import CheckedOut, Commit, FakeSurroundings
    from voicewell.bench.stopped import Stopped
    from voicewell.bench.scenarios import NOISY_ROOM, SCENARIOS, TALKING_OVER_EACH_OTHER, TEST_CLIP_SET, TYPICAL_TABLE
    from voicewell.bench.report import Report

# Loaded only when asked for, so a side's label never holds the rest of the Bench (ADR 72).
_DEFINED_IN = {
    "FakeHomeShelf": "voicewell.bench.home_shelf.fake",
    **dict.fromkeys(["OWNERS_LIMITS", "Limits"], "voicewell.bench.bench_rental"),
    "try_install": "voicewell.bench.install_trial",
    **dict.fromkeys(["REMAKE_ORDER", "hear_on_this_gpu"], "voicewell.bench.remaking"),
    **dict.fromkeys(
        ["HearingsShelf", "KeptHearing", "Recipe", "TestClip", "open_test_clip_set"],
        "voicewell.bench.replaying",
    ),
    **dict.fromkeys(
        ["PhoneNames", "SourcePerson", "Turn", "Word", "remake_test_clip_set"],
        "voicewell.bench.replaying.test_clip_set",
    ),
    **dict.fromkeys(
        ["NOISY_ROOM", "SCENARIOS", "TALKING_OVER_EACH_OTHER", "TEST_CLIP_SET", "TYPICAL_TABLE"],
        "voicewell.bench.scenarios",
    ),
    **dict.fromkeys(["start_a_bench_run", "start_a_quick_look"], "voicewell.bench.start_up"),
    **dict.fromkeys(["CheckedOut", "Commit", "FakeSurroundings"], "voicewell.bench.surroundings.fake"),
    "Stopped": "voicewell.bench.stopped",
    "Report": "voicewell.bench.report",
}


def __getattr__(name: str) -> object:
    """The name `name` this interface offers, loaded from where it is defined."""
    if name not in _DEFINED_IN:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    return getattr(importlib.import_module(_DEFINED_IN[name]), name)


__all__ = [
    "PhoneNames",
    "NOISY_ROOM",
    "OWNERS_LIMITS",
    "REMAKE_ORDER",
    "SCENARIOS",
    "TALKING_OVER_EACH_OTHER",
    "TEST_CLIP_SET",
    "TYPICAL_TABLE",
    "CheckedOut",
    "Commit",
    "FakeHomeShelf",
    "FakeSurroundings",
    "HearingsShelf",
    "KeptHearing",
    "Limits",
    "Recipe",
    "Report",
    "SourcePerson",
    "Stopped",
    "TestClip",
    "Turn",
    "Word",
    "hear_on_this_gpu",
    "open_test_clip_set",
    "remake_test_clip_set",
    "start_a_bench_run",
    "start_a_quick_look",
    "try_install",
]
