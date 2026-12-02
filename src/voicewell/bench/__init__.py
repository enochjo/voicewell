"""The Bench (ADR 22): plays the Scenarios' Test clip set, which is remade only by its own command.

A Bench run opens the set the code names, fetching it when this machine has none, and checks it against the
Scenarios' recipes; then asks Replaying, a module inside it, for every Test clip played through a session from its
Recorded hearing and scored by tcpWER, or for Main's kept scores (ADR 72), remaking on rented GPUs the hearings
Replaying finds stale and asking again, and keeps a results file and a plain-English summary in its Report. Its commands are in
`voicewell.bench.commands`, the Install trial's (ADR 62) among them.

This interface is the Bench's seam (ADR 70): its commands' entry points, with every outside system handed in rather
than built, so a test enters exactly where `voicewell.bench.commands` does. They are the Mac's run, a full one or a
Quick look (`start_a_bench_run` or `start_a_quick_look`), on the `Mac` it starts on (its Home shelf, its Bench folder,
its copies of Test clip sets and its clock), of what it plays (`ToPlay`), from what it finds around it, through the
Surroundings port: the branch, this run's side, main's latest commit as a side, the open branches and the owner's yes;
a full run's remakes each a Bench rental from its `GpuRenting` (RunPod, the GPU's secrets, and the `Limits` handed
in, the owner's own `OWNERS_LIMITS` on the Mac). Then the command a rented GPU runs for a remake
(`hear_on_this_gpu`), and the Install trial (`try_install`), held to its `Limits` too; with the Test clip set's own
command, its recipes and what a run ends in. Beside the Home shelf's fake, it offers the GPU end of every job it sends
a GPU (`on_a_rented_gpu`), which a test hands RunPod's fake with a Listener for each side; the Surroundings' fake
(`FakeSurroundings`), which hands out this checkout's code as this run's side and as main's by default, or each side
as its `Commit` says, played in the test's process, its Listener at `BUILDS` unless a test stands in for others,
lacking some measures as another version of the code would (ADR 75), or main's played for real by its own checkout's
`bench-side`, as `CheckedOut` says; and the Hearings shelf (`HearingsShelf`), through which a test sees, and sets up,
the Recorded hearings the Bench left on the Home shelf's fake, in the Bench's own terms rather than its folder names
(spec #300).
"""

import importlib
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from voicewell.bench.home_shelf.fake import FakeHomeShelf
    from voicewell.bench.bench_rental import OWNERS_LIMITS, GpuRenting, Limits
    from voicewell.bench.install_trial import try_install
    from voicewell.bench.remaking import hear_on_this_gpu, on_a_rented_gpu
    from voicewell.bench.replaying import (
        HearingsShelf,
        KeptHearing,
        Recipe,
        TestClip,
        open_test_clip_set,
    )
    from voicewell.bench.replaying.test_clip_set import Word
    from voicewell.bench.test_clip_set_remaking import SourcePerson, Turn, remake_test_clip_set
    from voicewell.bench.start_up import ToPlay, start_a_bench_run, start_a_quick_look
    from voicewell.bench.the_mac import Mac
    from voicewell.bench.surroundings.fake import BUILDS, CheckedOut, Commit, FakeSurroundings
    from voicewell.bench.stopped import Stopped
    from voicewell.bench.scenarios import NOISY_ROOM, SCENARIOS, TALKING_OVER_EACH_OTHER, TEST_CLIP_SET, TYPICAL_TABLE
    from voicewell.bench.report import Report

# Loaded only when asked for, so a side's label never holds the rest of the Bench (ADR 72).
_DEFINED_IN = {
    "FakeHomeShelf": "voicewell.bench.home_shelf.fake",
    **dict.fromkeys(["OWNERS_LIMITS", "GpuRenting", "Limits"], "voicewell.bench.bench_rental"),
    "try_install": "voicewell.bench.install_trial",
    **dict.fromkeys(["hear_on_this_gpu", "on_a_rented_gpu"], "voicewell.bench.remaking"),
    **dict.fromkeys(
        ["HearingsShelf", "KeptHearing", "Recipe", "TestClip", "open_test_clip_set"],
        "voicewell.bench.replaying",
    ),
    "Word": "voicewell.bench.replaying.test_clip_set",
    **dict.fromkeys(["SourcePerson", "Turn", "remake_test_clip_set"], "voicewell.bench.test_clip_set_remaking"),
    **dict.fromkeys(
        ["NOISY_ROOM", "SCENARIOS", "TALKING_OVER_EACH_OTHER", "TEST_CLIP_SET", "TYPICAL_TABLE"],
        "voicewell.bench.scenarios",
    ),
    **dict.fromkeys(["ToPlay", "start_a_bench_run", "start_a_quick_look"], "voicewell.bench.start_up"),
    "Mac": "voicewell.bench.the_mac",
    **dict.fromkeys(["BUILDS", "CheckedOut", "Commit", "FakeSurroundings"], "voicewell.bench.surroundings.fake"),
    "Stopped": "voicewell.bench.stopped",
    "Report": "voicewell.bench.report",
}


def __getattr__(name: str) -> object:
    """The name `name` this interface offers, loaded from where it is defined."""
    if name not in _DEFINED_IN:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    return getattr(importlib.import_module(_DEFINED_IN[name]), name)


__all__ = [
    "BUILDS",
    "NOISY_ROOM",
    "OWNERS_LIMITS",
    "SCENARIOS",
    "TALKING_OVER_EACH_OTHER",
    "TEST_CLIP_SET",
    "TYPICAL_TABLE",
    "CheckedOut",
    "Commit",
    "FakeHomeShelf",
    "FakeSurroundings",
    "GpuRenting",
    "HearingsShelf",
    "KeptHearing",
    "Limits",
    "Mac",
    "Recipe",
    "Report",
    "SourcePerson",
    "Stopped",
    "TestClip",
    "ToPlay",
    "Turn",
    "Word",
    "hear_on_this_gpu",
    "on_a_rented_gpu",
    "open_test_clip_set",
    "remake_test_clip_set",
    "start_a_bench_run",
    "start_a_quick_look",
    "try_install",
]
