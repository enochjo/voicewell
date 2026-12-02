"""Replaying, a module inside the Bench (ADR 72): playing each Test clip through a session from its Recorded hearing and
scoring its Transcript by tcpWER, so a Bench run is told one thing, each side's scores on the Test clips it asks for.

Its one ask is `scores`: what is `Playing`, the scores of these sides, main's and the branch's, or the branch's alone,
on these Test clips, each side's `Played` clips kept as Labelled with what it played so later runs can show it again,
or main's Reused from a side an earlier run kept, Main's kept scores (ADR 72); or Unchanged, with nothing played, when
the branch would play just what Main's kept scores were played with; or Stale, with nothing played, naming every clip
on any side whose Recorded hearing is stale or missing (Unheard), which the Bench remakes on rented GPUs and asks
again; or Stopped when the Test clip set can't be opened. Runs on one machine take turns to play, one at a time in
each lane, full runs' or Quick looks' (`Lane`), each ask waiting for its `TurnToPlay` only once nothing it asks for is
stale. A side is played by the code of a checkout of its own in a process of its own (`PlayedInCheckout`), whose
`bench-side` answers with `bench_side` played by a `SideHere`; it is asked one question and hands its answer over as
one text. A checkout's code, as a side's is read and a rented GPU is sent it, is `code_of` it.

A side's scores are written down one way, as one block (`side_kept`), read back by measure name by whichever version of the
code reads them (`read_kept`, ADR 75): a side's answer is that block, and the Report places one for each side in a
results file, with its label, which Main's kept scores are read from. A block that can't be read is `Unreadable`: a past results file is then skipped, and a live answer stops the
run as a Bench bug.

Each Bench command opens the Test clip set once, at its start (`open_test_clip_set`), checking it against the code's
recipes there alone, and passes on the opened `TestClipSet`, which gives all its Test clips or some named ones: the
sides play from it, and making Recorded hearings plays some of its clips, each clip played through a session as
Replaying plays it (`TestClip.play`) and kept on the Hearings shelf (`HearingsShelf`), the one part of the Bench that
knows where Recorded hearings sit on the Home shelf, where Replaying finds the hearing each clip needs, and which keeps
beside each hearing what it was heard on (`HeardOn`): the Card, its price and the GPU time, for the cost. Clearing
hearings no branch needs is outside Replaying, so its rule is in no side's label (ADR 72); it asks the Hearings shelf
which ways of hearing (`WayOfHearing`) are kept, and when each was last, and which each branch needs, as the shelf
notes them: each side's answer carries back the ways it played from (`Played.heard_from`), and the run hands them on.

Three modules inside it are used through interfaces of their own: `voicewell.bench.replaying.measures`, every Measure
a Test clip is scored on, described once, and the results that hold them, which comparing and the summary go through;
`voicewell.bench.replaying.test_clip_set`, the set itself, what it is made from and holds, and how a composed set is
kept, composing being outside Replaying so it is in no side's label (ADR 72); and
`voicewell.bench.replaying.mains_kept_scores`, the sides past runs kept, which the Report reads back from their results
files, each as `read_kept` reads it (ADR 75). It is imported by that path alone, so a side's process, which loads this
interface, never loads it, and its label never holds it (ADR 72).

The summary reads ADR 76's limit on cost from here, as `measures` sets it beside the cost Measure: a room of
`ROOM_PHONES` Phones at no more than `DOLLARS_AN_HOUR_ALLOWED` an hour.

It never imports Renting or any adapter, so the code it loads is only code that can move a score.
"""

# First, so every file of Voicewell's code loaded after it is noted, the files Replaying's own modules open as they
# load among them (ADR 72).
from voicewell.bench.replaying import files_loaded  # noqa: F401  # isort: skip
from voicewell.bench.replaying.measures import DOLLARS_AN_HOUR_ALLOWED, ROOM_PHONES, ClipResult
from voicewell.bench.replaying.hearings_shelf import HeardOn, HearingsShelf, KeptHearing, WayOfHearing
from voicewell.bench.replaying.kept_side import Unreadable, read_kept, side_kept
from voicewell.bench.replaying.replay import Unheard
from voicewell.bench.replaying.side_playing import (
    CHECKOUT,
    PlayedInCheckout,
    SideHere,
    bench_side,
    code_of,
)
from voicewell.bench.replaying.sides import (
    Edited,
    Kept,
    Labelled,
    Played,
    Playing,
    Reused,
    Scores,
    Side,
    Stale,
    Unchanged,
    Unlabelled,
    Unscored,
    scores,
)
from voicewell.bench.replaying.test_clip_set import Recipe, TestClip, TestClipSet, open_test_clip_set
from voicewell.bench.replaying.turns import Lane, TurnToPlay

__all__ = [
    "CHECKOUT",
    "DOLLARS_AN_HOUR_ALLOWED",
    "ROOM_PHONES",
    "ClipResult",
    "Edited",
    "HeardOn",
    "HearingsShelf",
    "Kept",
    "Labelled",
    "KeptHearing",
    "Lane",
    "Played",
    "PlayedInCheckout",
    "Playing",
    "Recipe",
    "Reused",
    "Scores",
    "Side",
    "SideHere",
    "Stale",
    "TestClip",
    "TestClipSet",
    "TurnToPlay",
    "Unchanged",
    "Unheard",
    "Unlabelled",
    "Unreadable",
    "Unscored",
    "WayOfHearing",
    "bench_side",
    "code_of",
    "side_kept",
    "open_test_clip_set",
    "read_kept",
    "scores",
]
