"""Stage 1, Test clip set remaking (ADRs 120, 140 and 152); see CONTEXT.md."""

from voicewell.bench.stage1_remake_test_clips.composing import compose
from voicewell.bench.stage1_remake_test_clips.definitions import SOURCE_RATE, SourcePerson, Turn
from voicewell.bench.stage1_remake_test_clips.source_meetings import count_people, read_source_meetings

__all__ = ["SOURCE_RATE", "SourcePerson", "Turn", "compose", "count_people", "read_source_meetings"]
