"""The scorers' learned numbers (spec #709), made by scripts/fit-scorers from the training examples on the
Fitting clip set, labelled from the Answer key; rerun it rather than edit them. The script prints each scorer's
honesty on the settings meetings for the pull request that changes them."""

from voicewell.transcript.speaker_scorer import SpeakerScorerNumbers, VoiceVsVoiceNumbers
from voicewell.transcript.word_scorer import WordScorerNumbers

# A turn joins the voice, or another Phone's turn at the same moment, it is likeliest the same person as, if that chance
# is at least this; else it starts a voice of its own; and two whole voices join at it too: the join dial. The owner's
# pick from the prototype's replay of the Fitting clips (#701), which scripts/fit-scorers keeps as it is: at 0.8 the
# least speech under the wrong person and the fewest people merged that still keeps most people in about two voices.
JOIN_DIAL = 0.8

# The word scorer (#711), taught on the speaker scorer's rows (#717): a starting point per kind of candidate, a
# weight per input in the input's own units, and the nudge to "…" when picking, the owner's +1 (#702), which
# scripts/fit-scorers keeps as it is.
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

# The speaker scorer (#714): a starting point and a weight per input, in the input's own units, for "same person?"
# (#701).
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

# The voice-vs-voice question (#715): a starting point and a weight on two whole voices' room-removed likeness, for
# "same person?" (#704).
VOICE_VS_VOICE = VoiceVsVoiceNumbers(
    start=-2.136,
    room_removed_likeness=7.5731,
)
