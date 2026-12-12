"""The scorers' learned numbers, learned from the Fitting clip set labelled from the Answer key. They are made by
scripts/fit-scorers: rerun it rather than edit them."""

from voicewell.transcript.speaker_scorer import SpeakerScorerNumbers, VoiceVsVoiceNumbers
from voicewell.transcript.word_scorer import WordScorerNumbers

# The join dial: a turn or voice joins the one it is likeliest the same person as if that chance is at least this.
# The owner's pick on the Fitting clips (prototype #701): least speech under the wrong person, most in two voices.
JOIN_DIAL = 0.8

# The word scorer's numbers, each weight in its input's own units. The nudge to "…" is the owner's pick, not learned.
WORD_SCORER = WordScorerNumbers(
    word_start=-5.6772,
    nothing_start=1.0653,
    drowned_start=-1.3404,
    word_top_guess_share=1.8374,
    word_sureness=0.5489,
    word_phones_hearing_share=1.2498,
    word_lead_over_other_rows=2.1842,
    nothing_grid_runs_hearing=-0.2533,
    drowned_surest_top_guess=-0.434,
    drowned_two_at_once=0.59,
    drowned_nudge=1.0,
)

# The speaker scorer's numbers for "same person?", each weight in its input's own units.
SPEAKER_SCORER = SpeakerScorerNumbers(
    start=-0.101,
    room_removed_likeness=7.041,
    log_seconds_since=-1.2607,
    someone_else_talking=0.3168,
    same_moment=-0.8723,
    overlap=1.5562,
    log_shorter_seconds=-0.2306,
    likeness_by_seconds_since=1.6818,
    likeness_by_someone_else=-7.3573,
)

# The numbers for whether two whole voices are the same person.
VOICE_VS_VOICE = VoiceVsVoiceNumbers(
    start=-2.136,
    room_removed_likeness=7.5731,
)
