"""Remaking the Test clip set (ADRs 140 and 120): reading the Source meetings, fetching from AMI's mirror any audio the
Mac lacks, and composing every Scenario's Test clips from them, in a simulated room heard by Simulated Phones, for the
remaking command to keep as the set Replaying opens. It is outside Replaying: it can only move a score through a new
set's fingerprint."""

from voicewell.bench.test_clip_set_remaking.composing import compose
from voicewell.bench.test_clip_set_remaking.definitions import SOURCE_RATE, SourcePerson, Turn
from voicewell.bench.test_clip_set_remaking.source_meetings import count_people, read_source_meetings

__all__ = ["SOURCE_RATE", "SourcePerson", "Turn", "compose", "count_people", "read_source_meetings"]
