"""Remaking the Test clip set (ADRs 120 and 140). It is outside Replaying, so it can move a score only through a new
set's fingerprint."""

from voicewell.bench.test_clip_set_remaking.composing import compose
from voicewell.bench.test_clip_set_remaking.definitions import SOURCE_RATE, SourcePerson, Turn
from voicewell.bench.test_clip_set_remaking.source_meetings import count_people, read_source_meetings

__all__ = ["SOURCE_RATE", "SourcePerson", "Turn", "compose", "count_people", "read_source_meetings"]
