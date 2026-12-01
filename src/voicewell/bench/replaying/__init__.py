"""Replaying, a module inside the Bench (ADR 72): playing each Test clip through a session from its Recorded hearing and
scoring its Transcript by tcpWER, so a Bench run is told one thing, each side's scores on the Test clips it asks for.

Its one ask is `scores`: the scores of these sides, main's and the branch's, or the branch's alone, on these Test
clips, each side Labelled with what it played so later runs can show it again, or main's Reused from a side an earlier
run kept, Main's kept scores (ADR 72); or Unchanged, with nothing played, when the branch would play just what Main's
kept scores were played with; or Stale, with nothing played, naming every clip on any side whose Recorded hearing is
stale or missing, which the Bench remakes on rented GPUs and asks again; or Stopped when the Test clip set can't be
opened. Runs on one machine take turns to play, one at a time in each lane, full runs' or Quick looks' (`Lane`),
each ask waiting for its `TurnToPlay` only once nothing it asks for is stale. A side is played by this process's code
(`SideHere`), or by the code of another checkout that answers the same ask for one side, its answer handed over as
`written` writes it and `read_played` or `read_stale` reads it.

Beside the ask, it offers the Bench what remaking and clearing Recorded hearings share with replaying them: playing a
clip through a session (`play`), where a clip's hearings are kept on the Home shelf, and the Test clip set, which it
opens and the set's own command remakes. It never imports Renting or any adapter, so the code it loads is only code
that can move a score.
"""

# First, so every file of Voicewell's code loaded after it is noted, the files Replaying's own modules open as they
# load among them (ADR 72).
from voicewell.bench.replaying import files_loaded  # noqa: F401  # isort: skip
from voicewell.bench.replaying.playing import play
from voicewell.bench.replaying.recorded_hearings import (
    DOLLARS_AN_HOUR_ALLOWED,
    HEARINGS,
    ROOM_PHONES,
    Unheard,
    hearing_folder,
    kept_name,
    version_of,
)
from voicewell.bench.replaying.sides import (
    COST,
    MEASURES,
    ClipResult,
    Edited,
    Kept,
    KeptSide,
    Label,
    Labelled,
    Played,
    Reused,
    ScenarioResult,
    Scores,
    Side,
    SideHere,
    Stale,
    Unchanged,
    Unlabelled,
    Unscored,
    clip_as_results,
    lacking,
    mains_scores_as_results,
    measuring_too,
    not_measured,
    read_kept,
    read_played,
    read_stale,
    scores,
    scores_as_results,
    written,
)
from voicewell.bench.replaying.turns import Lane, TurnToPlay
from voicewell.bench.replaying.test_clip_set import (
    SOURCE_RATE,
    AnswerLine,
    Ready,
    Recipe,
    SimulatedPhone,
    SourcePerson,
    Span,
    Stopped,
    TestClip,
    Turn,
    Word,
    open_test_clip_set,
    open_test_clips,
    remake_test_clip_set,
)

__all__ = [
    "COST",
    "DOLLARS_AN_HOUR_ALLOWED",
    "ROOM_PHONES",
    "HEARINGS",
    "MEASURES",
    "SOURCE_RATE",
    "AnswerLine",
    "ClipResult",
    "Edited",
    "Kept",
    "KeptSide",
    "Label",
    "Lane",
    "Labelled",
    "Played",
    "Ready",
    "Recipe",
    "Reused",
    "ScenarioResult",
    "Scores",
    "Side",
    "SideHere",
    "SimulatedPhone",
    "SourcePerson",
    "Span",
    "Stale",
    "Stopped",
    "TestClip",
    "Turn",
    "TurnToPlay",
    "Unchanged",
    "Unheard",
    "Unlabelled",
    "Unscored",
    "Word",
    "clip_as_results",
    "hearing_folder",
    "kept_name",
    "lacking",
    "mains_scores_as_results",
    "measuring_too",
    "not_measured",
    "open_test_clip_set",
    "open_test_clips",
    "play",
    "read_kept",
    "read_played",
    "read_stale",
    "remake_test_clip_set",
    "scores",
    "scores_as_results",
    "version_of",
    "written",
]
