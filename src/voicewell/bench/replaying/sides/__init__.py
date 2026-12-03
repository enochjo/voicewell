"""Sides, a module inside Replaying: both sides' scores on the Test clips a Bench run or a Quick look asks for. A Side
is main's code or a branch's, played through a Bench run on the same Test clips.

Its main ask is `both_sides`: given the Test clip set and its clips, this run's own side, and main's, it hands back
each side's scores (`BothSides`), each with what it was played with and played from. The branch's side is played
here; main's beside it is played now from main's own copy of the code, as `MainsCode` (the Surroundings port) hands it
out, or `Reused` from main's newest result, as a past run kept it and the run found it, with nothing played for it, or
`Unplayable` when main's code can't play the set the branch names, the branch then played alone.
Every clip is played first; those with no Recorded hearing that replays are remade on rented GPUs and played again
when renting is allowed (`MayRent`), or not (`MAY_NOT_RENT`, a `MayNotRent`, and `NotRemade`). Each side played now is `Kept` as main's newest result only when it
is main's own code, every clip heard; a branch's scores never count as main's.

A side is played by the code of a checkout of its own in a process of its own (`PlayedInCheckout`), whose
`bench-side` answers with `bench_side` played by a `SideHere`, the side command a separate checkout runs; it is asked
one question and hands its answer over as one text.

Its fake, a side played in the test's process as another version of the code would hand its answer over, sits beside
it in `voicewell.bench.replaying.sides.fake`."""

from voicewell.bench.replaying.sides.both_sides import (
    MAY_NOT_RENT,
    BothSides,
    MayNotRent,
    MayRent,
    NotRemade,
    SideScores,
    both_sides,
    side_alone,
)
from voicewell.bench.replaying.sides.in_checkout import CHECKOUT, PlayedInCheckout, SideHere, bench_side
from voicewell.bench.replaying.sides.playing import (
    MAIN,
    Kept,
    KeptAsMains,
    MainsCode,
    NotKept,
    Played,
    Reused,
    Side,
    Unplayable,
)

__all__ = [
    "CHECKOUT",
    "MAIN",
    "MAY_NOT_RENT",
    "BothSides",
    "Kept",
    "KeptAsMains",
    "MainsCode",
    "MayNotRent",
    "MayRent",
    "NotKept",
    "NotRemade",
    "Played",
    "PlayedInCheckout",
    "Reused",
    "Side",
    "SideHere",
    "SideScores",
    "Unplayable",
    "bench_side",
    "both_sides",
    "side_alone",
]
