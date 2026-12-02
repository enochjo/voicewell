"""Sides, a module inside Replaying: both sides' scores on the Test clips a Bench run or a Quick look asks for. A Side
is main's code or a branch's, played through a Bench run on the same Test clips.

Its one ask is `both_sides`: given the Test clip set and its clips, this run's own side, and whether to play main, it
hands back each side's scores (`BothSides`), each with what it was played with and played from. The branch's side is
played here; main's beside it is played now from main's own copy of the code, as `MainsCode` (the Surroundings port)
hands it out, or `Reused` from main's newest result, as a past run kept it, with nothing played for it: main's latest
commit plays when asked to, or when there is no usable result, saying why (`NoMainsResult`). Stale Recorded hearings
are remade on rented GPUs first when renting is allowed (`MayRent`), or not (`MAY_NOT_RENT`, `NotRemade`). Each side
played now is `Kept` as main's newest result only when it is main's own code, every clip heard; a branch's scores
never count as main's.

A side is played by the code of a checkout of its own in a process of its own (`PlayedInCheckout`), whose
`bench-side` answers with `bench_side` played by a `SideHere`, the side command a separate checkout runs; it is asked
one question and hands its answer over as one text. A checkout's code, as a rented GPU is sent it, is `code_of` it.

Its fake, a side played in the test's process as another version of the code would hand its answer over, sits beside
it in `voicewell.bench.replaying.sides.fake`."""

from voicewell.bench.replaying.sides.both_sides import (
    MAY_NOT_RENT,
    BothSides,
    MayRent,
    NotRemade,
    SideScores,
    both_sides,
)
from voicewell.bench.replaying.sides.in_checkout import CHECKOUT, PlayedInCheckout, SideHere, bench_side, code_of
from voicewell.bench.replaying.sides.playing import (
    MAIN,
    Kept,
    KeptAsMains,
    MainsCode,
    NoMainsResult,
    NotKept,
    NotMainsLatest,
    Played,
    Reused,
    Side,
)

__all__ = [
    "CHECKOUT",
    "MAIN",
    "MAY_NOT_RENT",
    "BothSides",
    "Kept",
    "KeptAsMains",
    "MainsCode",
    "MayRent",
    "NoMainsResult",
    "NotKept",
    "NotMainsLatest",
    "NotRemade",
    "Played",
    "PlayedInCheckout",
    "Reused",
    "Side",
    "SideHere",
    "SideScores",
    "bench_side",
    "both_sides",
    "code_of",
]
