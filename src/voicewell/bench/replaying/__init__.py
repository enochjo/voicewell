"""Replaying, a module inside the Bench: playing each Test clip through a session from its Recorded hearing and
scoring its Transcript by tcpWER, so a Bench command is told one thing, how the Test clips it asks for played.

Its main ask is `played_here`: the Test clips played by the code of this process (`Here`), one clip at a time, never
renting; or NotPlayed, naming the clips with no Recorded hearing that replays and the command that remakes them. That
command's ask is `remade_here`: the clips' missing Recorded hearings remade on a rented GPU, as `Remaking` remakes them
(`HearingsRemade`), or Stopped. Runs on one machine take turns to play, one at a time, translated or not,
each holding its `TurnToPlay` only while it plays. A rented GPU's end of a remake is `hear_on_this_gpu`, and
`on_a_rented_gpu` the same for a test's fake RunPod.

Each Bench command opens the Test clip set once, at its start (`open_test_clip_set`), checking it against the code's
recipes there alone, and passes on the opened set, which gives all its Test clips or some named ones; each clip is
played through a session as Replaying plays it (`TestClip.play`) and its Recorded hearings kept on the Hearings shelf
(`HearingsShelf`), the one part of the Bench that knows where Recorded hearings sit on the Home shelf, which keeps
beside each hearing what it was heard on: the Card, its price and the GPU time, for the cost.

Every Measure a Test clip is scored on, each described once, how the summary words it (`unmarked` picks those shown
beside the headline), and the results that hold them (`ClipResult`, `ScenarioResult`), and what a run found
(`Found`, which knows its run's Measures, translated or read as heard), are offered here, so the results file
and the summary reach them only through this interface, with the Measures that carry an ADR 100 limit
(`held_to_a_limit` picks them), each carrying it.
`voicewell.bench.replaying.test_clip_set`, the set itself, what it is made from and holds, and how a composed set is
kept, is used through an interface of its own, composing being outside Replaying.

How a run's Stand-in Phones read is `AS_HEARD`, or `Translating`, into Korean, live, through the translator handed
in, after its first, small translation is `checked`, knowing each clip's reference translation, made once and kept
beside the set, its all-at-once ceiling and its live translation of the true words (`with_references`, making it
`TranslatingWithReferences`); each clip's translation `Translated`, `ClosenessUnscored` or `TranslationUnscored`.

It never imports any adapter; the ports it uses are handed in.
"""

from voicewell.bench.replaying.measures import (
    COST,
    HEADLINE,
    held_to_a_limit,
    ClipResult,
    Found,
    Measure,
    NamesFound,
    NotScored,
    ScenarioResult,
    TRANSLATION_CEILING,
    TRANSLATION_CLOSENESS,
    TRANSLATION_TRUE_WORDS,
    Unscored,
    unmarked,
)
from voicewell.bench.replaying.hearings_shelf import HearingsShelf, KeptHearing, WayOfHearing
from voicewell.bench.replaying.remaking import GpuRenting, Remaking, hear_on_this_gpu, on_a_rented_gpu
from voicewell.bench.replaying.playing_here import (
    HearingsRemade,
    Here,
    NotPlayed,
    Played,
    a_card,
    played_here,
    remade_here,
)
from voicewell.bench.replaying.test_clip_set import Recipe, TestClip, TestClipSet, open_test_clip_set
from voicewell.bench.replaying.translating import (
    AS_HEARD,
    KOREAN,
    AsHeard,
    ClosenessUnscored,
    Translated,
    Translating,
    TranslatingWithReferences,
    TranslationUnscored,
    checked,
    with_references,
)
from voicewell.bench.replaying.turns import TurnToPlay

__all__ = [
    "AS_HEARD",
    "COST",
    "TRANSLATION_CEILING",
    "TRANSLATION_CLOSENESS",
    "TRANSLATION_TRUE_WORDS",
    "KOREAN",
    "AsHeard",
    "ClosenessUnscored",
    "Translated",
    "Translating",
    "TranslatingWithReferences",
    "TranslationUnscored",
    "checked",
    "with_references",
    "HEADLINE",
    "held_to_a_limit",
    "unmarked",
    "ClipResult",
    "Found",
    "GpuRenting",
    "HearingsRemade",
    "HearingsShelf",
    "Here",
    "KeptHearing",
    "Measure",
    "NamesFound",
    "NotPlayed",
    "NotScored",
    "Played",
    "Recipe",
    "Remaking",
    "ScenarioResult",
    "TestClip",
    "TestClipSet",
    "TurnToPlay",
    "Unscored",
    "WayOfHearing",
    "hear_on_this_gpu",
    "on_a_rented_gpu",
    "open_test_clip_set",
    "played_here",
    "remade_here",
    "a_card",
]
