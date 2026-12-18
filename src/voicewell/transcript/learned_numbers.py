"""The learned numbers. The Voice decision's are fitted by scripts/fit-scorers on every Clip of English's Test set,
labelled from the Reference: rerun it rather than edit them. The word scorer's are kept as they were last fitted,
and are not fitted again."""

from voicewell.transcript.voice_decision import VoiceDecisionNumbers
from voicewell.transcript.word_scorer import WordScorerNumbers

# The word scorer's numbers, each weight in its input's own units.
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
)

# The Voice decision's numbers: the weight of "someone new", and each input's weight, in its own units.
VOICE_DECISION = VoiceDecisionNumbers(
    someone_new=5.0901,
    likeness=14.7617,
    speech=-0.5428,
)
