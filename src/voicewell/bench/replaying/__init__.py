"""Replaying, a module inside the Bench: playing each Test clip through a session from its Recorded hearing and
scoring its Transcript by tcpWER, so a Bench run is told one thing, both sides' scores on the Test clips it asks for.

Its main ask is `both_sides`, which Sides (`voicewell.bench.replaying.sides`) answers: the branch's side and main's
beside it, main's played now or reused from main's newest result, as Sides' own interface says, every clip played
first and those that came back without a Recorded hearing that replays (Unheard) remade on rented GPUs, as `Remaking`
remakes them, and played again, when renting is allowed (`MayRent`); or Stopped. Its other, `side_alone`, plays one side alone the same way, never
beside main, as the Tuning clip set's Recorded hearings are remade. Runs on one machine take turns to
play, one at a time in each lane, full runs' or Quick looks' (`Lane`), each holding its `TurnToPlay` only while it
plays, never while GPUs remake. A rented GPU's end of
a remake is `hear_on_this_gpu`, and `on_a_rented_gpu` the same for a test's fake RunPod.

Each Bench command opens the Test clip set once, at its start (`open_test_clip_set`), checking it against the code's
recipes there alone, and passes on the opened set, which gives all its Test clips or some named ones: the sides play
from it, and remaking Recorded hearings plays some of its clips, each clip played through a session as Replaying
plays it (`TestClip.play`) and kept on the Hearings shelf (`HearingsShelf`), the one part of the Bench that knows
where Recorded hearings sit on the Home shelf, where Replaying finds the hearing each clip needs, and which keeps
beside each hearing what it was heard on: the Card, its price and the GPU time, for the cost. Clearing hearings no
branch needs is outside Replaying; it asks the Hearings shelf which ways of hearing (`WayOfHearing`) are kept, and
when each was last, and which each branch needs, as the shelf notes them: each side's scores carry back the ways it
played from (`SideScores.heard_from`), and the run hands them on.

Every Measure a Test clip is scored on (`MEASURES`), each described once, how the summary words it, and the results
that hold them (`ClipResult`, `ScenarioResult`) are offered here, so Findings and the summary reach them only through
this interface, with the Measures that carry an ADR 100 limit (`HELD_TO_A_LIMIT`), each carrying it.
`voicewell.bench.replaying.test_clip_set`, the set itself, what it is made
from and holds, and how a composed set is kept, is used through an interface of its own, composing being outside
Replaying.

It never imports any adapter; the ports it uses are handed in.
"""

from voicewell.bench.replaying.measures import (
    HEADLINE,
    HELD_TO_A_LIMIT,
    MARKED,
    MEASURES,
    UNMARKED,
    ClipResult,
    Measure,
    ScenarioResult,
    Unscored,
    not_measured,
)
from voicewell.bench.replaying.hearings_shelf import HearingsShelf, KeptHearing, WayOfHearing
from voicewell.bench.replaying.replay import Unheard
from voicewell.bench.replaying.remaking import Remade, Remaking, hear_on_this_gpu, on_a_rented_gpu
from voicewell.bench.replaying.sides import (
    CHECKOUT,
    MAIN,
    MAY_NOT_RENT,
    BothSides,
    Kept,
    KeptAsMains,
    MainsCode,
    MayNotRent,
    MayRent,
    NotKept,
    NotRemade,
    Played,
    PlayedInCheckout,
    Reused,
    Side,
    SideHere,
    SideScores,
    Unplayable,
    bench_side,
    both_sides,
    side_alone,
)
from voicewell.bench.replaying.test_clip_set import Recipe, TestClip, TestClipSet, open_test_clip_set
from voicewell.bench.replaying.turns import Lane, TurnToPlay

__all__ = [
    "CHECKOUT",
    "HEADLINE",
    "HELD_TO_A_LIMIT",
    "MAIN",
    "MARKED",
    "MAY_NOT_RENT",
    "MEASURES",
    "UNMARKED",
    "BothSides",
    "ClipResult",
    "HearingsShelf",
    "Kept",
    "KeptAsMains",
    "KeptHearing",
    "Lane",
    "MainsCode",
    "MayNotRent",
    "MayRent",
    "Measure",
    "NotKept",
    "NotRemade",
    "Played",
    "PlayedInCheckout",
    "Recipe",
    "Remade",
    "Remaking",
    "Reused",
    "ScenarioResult",
    "Side",
    "SideHere",
    "SideScores",
    "TestClip",
    "TestClipSet",
    "TurnToPlay",
    "Unheard",
    "Unplayable",
    "Unscored",
    "WayOfHearing",
    "bench_side",
    "both_sides",
    "hear_on_this_gpu",
    "not_measured",
    "on_a_rented_gpu",
    "open_test_clip_set",
    "side_alone",
]
