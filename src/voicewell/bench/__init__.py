"""The Bench (ADR 140): plays the Scenarios' Test clip set, which is remade only by its own command; and keeps the
Tuning clip set, played only to tune values, never by a Bench run or a Quick look.

A Bench run opens the set the code names, fetching it when this machine has none, and checks it against the
Scenarios' recipes; then asks Replaying, a module inside it, for the Test clips it chose, every one or the first of
each Scenario, played through a session from its Recorded hearing and scored by tcpWER, beside main's newest result or
main's own played now, a full run remaking on rented GPUs the hearings of the clips that came back unheard and playing
those again, and keeps a results file and a plain-English summary in its Report. Its commands are in
`voicewell.bench.commands`.

This interface is the Bench's seam (ADR 150): its commands' entry points, with every outside system handed in rather
than built, so a test enters exactly where `voicewell.bench.commands` does. They are the Mac's run
(`start_a_bench_run`), on the `Mac` it starts on (its Home shelf, its Bench folder, its copies of Test clip sets and
its clock), of what it plays (`ToPlay`), a full run of `EveryClip` or a Quick look of the `FIRST_OF_EACH_SCENARIO`,
from what it finds around it, through the Surroundings port: the branch, this run's side, main's latest commit as a
side, the commits main has gained, the open branches; a full run's remakes each a Bench rental from its `GpuRenting`
(RunPod, the GPU's secrets, and the `Limits` handed in, the owner's own `OWNERS_LIMITS` on the Mac). Then the command a rented GPU runs for a remake (`hear_on_this_gpu`); with
the Test clip set's own command's call, keeping (`keep_test_clip_set`) the Test clips that remaking composes
(`compose`), its recipes and what a run ends in. Beside the Home shelf's fake, it offers the GPU end of every job it
sends a GPU (`on_a_rented_gpu`), which a test hands RunPod's fake with a Listener for each side; the Surroundings' fake
(`FakeSurroundings`), which hands out this checkout's code as this run's side and as main's by default, or each side as its `Commit` says, played in the test's process, its Listener at `BUILDS` unless a test stands
in for others, lacking some measures as another version of the code would (ADR 142), or main's played for real by its
own checkout's `bench-side`, as `CheckedOut` says; and the Hearings shelf (`HearingsShelf`), through which a test sees,
and sets up, the Recorded hearings the Bench left on the Home shelf's fake, in the Bench's own terms rather than its
folder names (spec #300). Beside them, the Tuning clip set's commands' entry points: keeping it
(`keep_tuning_clip_set`), from Source meetings none of whose people is seated in a Test clip, its recipes
`TUNING_SCENARIOS` and fingerprint `TUNING_CLIP_SET`; and remaking the Recorded hearings it lacks
(`remake_tuning_hearings`), of the set `TuningClips` names, on GPUs rented as a Bench run's are; and tuning
(`tune`), replaying it on the Mac at the values `TuningValues` gives, renting nothing.
"""

from voicewell.bench.bench_rental import OWNERS_LIMITS, GpuRenting, Limits
from voicewell.bench.home_shelf.fake import FakeHomeShelf
from voicewell.bench.replaying import (
    HearingsShelf,
    KeptHearing,
    Recipe,
    TestClip,
    hear_on_this_gpu,
    on_a_rented_gpu,
    open_test_clip_set,
)
from voicewell.bench.replaying.test_clip_set import Word, keep_test_clip_set
from voicewell.bench.report import Report
from voicewell.bench.run_record import Stopped
from voicewell.bench.scenarios import (
    NOISY_ROOM,
    SCENARIOS,
    SHORT_REPLIES,
    TALKING_OVER_EACH_OTHER,
    TEST_CLIP_SET,
    TUNING_CLIP_SET,
    TUNING_SCENARIOS,
    TUNING_TABLE,
    TYPICAL_TABLE,
)
from voicewell.bench.start_up import FIRST_OF_EACH_SCENARIO, EveryClip, Mac, ToPlay, start_a_bench_run
from voicewell.bench.surroundings.fake import BUILDS, CheckedOut, Commit, FakeSurroundings
from voicewell.bench.test_clip_set_remaking import SourcePerson, Turn, compose
from voicewell.bench.tuning import TuningValues, tune
from voicewell.bench.tuning_clip_set import TuningClips, keep_tuning_clip_set, remake_tuning_hearings

__all__ = [
    "BUILDS",
    "FIRST_OF_EACH_SCENARIO",
    "NOISY_ROOM",
    "OWNERS_LIMITS",
    "SCENARIOS",
    "SHORT_REPLIES",
    "TALKING_OVER_EACH_OTHER",
    "TEST_CLIP_SET",
    "TUNING_CLIP_SET",
    "TUNING_SCENARIOS",
    "TUNING_TABLE",
    "TYPICAL_TABLE",
    "CheckedOut",
    "Commit",
    "EveryClip",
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
    "TuningClips",
    "TuningValues",
    "Turn",
    "Word",
    "hear_on_this_gpu",
    "compose",
    "keep_test_clip_set",
    "keep_tuning_clip_set",
    "on_a_rented_gpu",
    "open_test_clip_set",
    "remake_tuning_hearings",
    "start_a_bench_run",
    "tune",
]
