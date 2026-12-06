"""The Bench (ADR 140): plays the Scenarios' Test clip set, which is remade only by its own command.

A Bench run opens the set the code names, fetching it when this machine has none, and checks it against the
Scenarios' recipes; then asks Replaying, a module inside it, for the Test clips it chose, the first 3 of each Scenario
played, played by the code of the checkout it runs in, one clip at a time, through a session from its Recorded
hearing and scored by tcpWER, and keeps a results file and a plain-English summary in its Report. A Bench run never
rents: Recorded hearings missing of a Quick look's clips are remade on a rented GPU by a command of their own. Its
commands are in `voicewell.bench.commands`.

This interface is the Bench's seam (ADR 150): its commands' entry points, with every outside system handed in rather
than built, so a test enters exactly where `voicewell.bench.commands` does. They are the Mac's run
(`start_a_bench_run`), on the `Mac` it starts on (its Home shelf, its Bench folder, its copies of Test clip sets and
its clock), of what it plays (`ToPlay`), a `QuickLook`, the first 3 Test clips of each Scenario it names, of every
Scenario played (`PLAYED_SCENARIOS`), read `AS_HEARD` or `Translating` with the translator handed in, its Bubbles made by today's `BubbleDials`
(`TODAYS_BUBBLE_DIALS`) unless a test gives others, of the `Checkout` it runs in, whose code
alone it plays. Then remaking missing Recorded hearings
(`remake_hearings`), of what `ToRemake` names, ending in `HearingsRemade`, each remake on one GPU rented as its
`GpuRenting` says (RunPod and the GPU's secrets). Then the command a rented GPU runs for a remake (`hear_on_this_gpu`); with the Test clip set's own command's call, keeping
(`keep_test_clip_set`) the Test clips that remaking composes (`compose`), its recipes and what a run ends in. Beside
the Home shelf's fake, which a test imports from its own module, it offers the GPU end of every job it sends a GPU (`on_a_rented_gpu`), which a test hands
RunPod's fake with a Listener for each Test clip; and the Hearings shelf (`HearingsShelf`), through which a test sees, and
sets up, the Recorded hearings the Bench left on the Home shelf's fake, in the Bench's own terms rather than its folder
names (spec #300).
"""

from voicewell.bench.checkout import Checkout
from voicewell.hearing.candidates import CANDIDATES, TODAY, Candidate
from voicewell.bench.replaying import (
    AS_HEARD,
    GpuRenting,
    HearingsRemade,
    HearingsShelf,
    KeptHearing,
    Recipe,
    TestClip,
    hear_on_this_gpu,
    on_a_rented_gpu,
    open_test_clip_set,
    Translating,
)
from voicewell.bench.replaying.test_clip_set import Word, keep_test_clip_set
from voicewell.bench.report import Report
from voicewell.bench.run_record import Stopped
from voicewell.played_table import TODAYS_BUBBLE_DIALS, BubbleDials
from voicewell.bench.scenarios import (
    NOISY_ROOM,
    PLAYED_SCENARIOS,
    SCENARIOS,
    SHORT_REPLIES,
    TALKING_OVER_EACH_OTHER,
    TEST_CLIP_SET,
    TYPICAL_TABLE,
)
from voicewell.bench.start_up import (
    Mac,
    QuickLook,
    ToPlay,
    ToRemake,
    remake_hearings,
    start_a_bench_run,
)
from voicewell.bench.test_clip_set_remaking import SourcePerson, Turn, compose

__all__ = [
    "AS_HEARD",
    "CANDIDATES",
    "TODAY",
    "Candidate",
    "NOISY_ROOM",
    "PLAYED_SCENARIOS",
    "SCENARIOS",
    "SHORT_REPLIES",
    "TALKING_OVER_EACH_OTHER",
    "TEST_CLIP_SET",
    "TODAYS_BUBBLE_DIALS",
    "TYPICAL_TABLE",
    "BubbleDials",
    "Checkout",
    "GpuRenting",
    "HearingsRemade",
    "HearingsShelf",
    "KeptHearing",
    "Mac",
    "QuickLook",
    "Recipe",
    "Report",
    "SourcePerson",
    "Stopped",
    "TestClip",
    "ToPlay",
    "ToRemake",
    "Translating",
    "Turn",
    "Word",
    "hear_on_this_gpu",
    "compose",
    "keep_test_clip_set",
    "on_a_rented_gpu",
    "open_test_clip_set",
    "remake_hearings",
    "start_a_bench_run",
]
