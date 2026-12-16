"""The scorers' learned numbers, learned from the Training set labelled from the Reference. They are made by
scripts/fit-scorers: rerun it rather than edit them."""

from voicewell.transcript.speaker_scorer import SpeakerScorerNumbers, VoiceVsVoiceNumbers
from voicewell.transcript.word_scorer import WordScorerNumbers

# The Clustering threshold: a turn or voice goes into the voice likeliest the same person, if at least this likely.
# The owner's pick (#701), kept at the refit on plain likeness: less speech under someone else at every table (#946).
CLUSTERING_THRESHOLD = 0.8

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
    start=-1.6356,
    likeness=8.1117,
    log_seconds_since=-1.5303,
    someone_else_talking=1.7341,
    same_moment=-0.448,
    overlap=1.5054,
    log_shorter_seconds=-0.2608,
    likeness_by_seconds_since=1.6487,
    likeness_by_someone_else=-8.6425,
)

# The numbers for whether two whole voices are the same person.
VOICE_VS_VOICE = VoiceVsVoiceNumbers(
    start=-5.2995,
    likeness=12.275,
)
