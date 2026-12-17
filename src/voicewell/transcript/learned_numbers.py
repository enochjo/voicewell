"""The scorers' learned numbers. The speaker scorer's are fitted by scripts/fit-scorers on every Clip of English's Test
set, labelled from the Reference: rerun it rather than edit them. The word scorer's are kept as they were last fitted,
and are not fitted again."""

from voicewell.transcript.speaker_scorer import SpeakerScorerNumbers, VoiceDecisions
from voicewell.transcript.word_scorer import WordScorerNumbers

# The Clustering threshold: a turn goes into the voice likeliest the same person, if at least this likely: more likely
# the same person than not, a pick no tuning made (#992).
CLUSTERING_THRESHOLD = 0.5

# The word scorer's numbers, each weight in its input's own units. The nudge to "…" is the owner's pick, not learned.
WORD_SCORER = WordScorerNumbers(
    word_start=-5.6729,
    nothing_start=0.6137,
    drowned_start=-1.1124,
    word_top_guess_share=2.2532,
    word_sureness=0.6052,
    word_phones_hearing_share=1.2499,
    word_lead_over_other_rows=1.4868,
    nothing_grid_runs_hearing=-0.2645,
    drowned_surest_top_guess=-0.5049,
    drowned_two_at_once=0.7351,
    drowned_nudge=1.0,
)

# The speaker scorer's numbers for "same person?", each weight in its input's own units.
SPEAKER_SCORER = SpeakerScorerNumbers(
    start=-3.3466,
    likeness=9.7933,
)

# The Voice decisions' numbers above, together, as the app ships them.
VOICE_DECISIONS = VoiceDecisions(SPEAKER_SCORER, CLUSTERING_THRESHOLD)
