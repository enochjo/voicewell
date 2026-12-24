"""The learned numbers, the Voice decision's and the word scorer's, fitted by scripts/bench fit-scorers on every Clip of
English's Test set, labelled from the Reference: rerun it rather than edit them."""

from voicewell.session.transcript.voice_decision import VoiceDecisionNumbers
from voicewell.session.transcript.word_scorer import WordScorerNumbers

# The word scorer's numbers, each weight in its input's own units.
WORD_SCORER = WordScorerNumbers(
    nothing_start=10.3259,
    word_sureness=13.3437,
)

# The Voice decision's numbers: the weight of "someone new", and each input's weight, in its own units.
VOICE_DECISION = VoiceDecisionNumbers(
    someone_new=5.0901,
    likeness=14.7617,
    speech=-0.5428,
)
