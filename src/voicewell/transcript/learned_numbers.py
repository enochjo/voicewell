"""The scorers' learned numbers. The speaker scorer's are fitted by scripts/fit-scorers on every Clip of English's Test
set, labelled from the Reference: rerun it rather than edit them. The word scorer's are kept as they were last fitted,
and are not fitted again."""

from voicewell.transcript.speaker_scorer import SpeakerScorerNumbers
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

# The speaker scorer's numbers for "same person?", each weight by the input it was fitted on, in its own units.
SPEAKER_SCORER = SpeakerScorerNumbers(
    start=-3.3466,
    weights={"likeness": 9.7933},
)
