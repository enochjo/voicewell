"""Replaying, a module inside the Bench: playing each Test clip through a session from its Recorded hearing and
scoring its Transcript by tcpWER, so a Bench run is told one thing, both sides' scores on the Test clips it asks for.

Its one ask is `both_sides`, which Sides (`voicewell.bench.replaying.sides`) answers: the branch's side and main's
beside it, main's played now or reused from main's newest result, as Sides' own interface says, the clips whose
Recorded hearings are stale or missing (Unheard) remade first on rented GPUs, as `Remaking` remakes them, when renting
is allowed (`MayRent`); or Stopped. Runs on one machine take turns to play, one at a time in each lane, full runs' or
Quick looks' (`Lane`), each waiting for its `TurnToPlay` only once nothing it asks for is stale. A rented GPU's end of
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
this interface; so is ADR 100's limit on cost, set where a played-back clip is priced: a room of `ROOM_PHONES` Phones at no more
than `DOLLARS_AN_HOUR_ALLOWED` an hour. `voicewell.bench.replaying.test_clip_set`, the set itself, what it is made
from and holds, and how a composed set is kept, is used through an interface of its own, composing being outside
Replaying.

It never imports any adapter; the ports it uses are handed in.
"""

from voicewell.bench.replaying.measures import (
    COST,
    HEADLINE,
    MARKED,
    MEASURES,
    UNMARKED,
    ClipResult,
    Measure,
    ScenarioResult,
    Unscored,
    beside_the_headline,
    not_measured,
    speed_said,
    speeds_said,
)
from voicewell.bench.replaying.hearings_shelf import HearingsShelf, KeptHearing, WayOfHearing
from voicewell.bench.replaying.replay import DOLLARS_AN_HOUR_ALLOWED, ROOM_PHONES, Unheard
from voicewell.bench.replaying.remaking import Remade, Remaking, hear_on_this_gpu, on_a_rented_gpu
from voicewell.bench.replaying.sides import (
    CHECKOUT,
    MAIN,
    MAY_NOT_RENT,
    BothSides,
    Kept,
    KeptAsMains,
    MainsCode,
    MayRent,
    NoMainsResult,
    NotKept,
    NotMainsLatest,
    NotRemade,
    Played,
    PlayedInCheckout,
    Reused,
    Side,
    SideHere,
    SideScores,
    bench_side,
    both_sides,
    code_of,
)
from voicewell.bench.replaying.test_clip_set import Recipe, TestClip, open_test_clip_set
from voicewell.bench.replaying.turns import Lane, TurnToPlay

__all__ = [
    "CHECKOUT",
    "COST",
    "DOLLARS_AN_HOUR_ALLOWED",
    "HEADLINE",
    "MAIN",
    "MARKED",
    "MAY_NOT_RENT",
    "MEASURES",
    "ROOM_PHONES",
    "UNMARKED",
    "BothSides",
    "ClipResult",
    "HearingsShelf",
    "Kept",
    "KeptAsMains",
    "KeptHearing",
    "Lane",
    "MainsCode",
    "MayRent",
    "Measure",
    "NoMainsResult",
    "NotKept",
    "NotMainsLatest",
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
    "TurnToPlay",
    "Unheard",
    "Unscored",
    "WayOfHearing",
    "bench_side",
    "beside_the_headline",
    "both_sides",
    "code_of",
    "hear_on_this_gpu",
    "not_measured",
    "on_a_rented_gpu",
    "open_test_clip_set",
    "speed_said",
    "speeds_said",
]
