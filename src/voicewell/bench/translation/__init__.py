"""The Translation route: the real transcripts of a spoken language's Test meetings read with no audio, a reader's
screen scored by rule and by the Meaning scorer, its turns given meaning labels once per spoken language by Opus. Its
labels are one file here, and a side's results, its Measures among them, another."""

from voicewell.bench.translation.labelling import Labelling, label_meetings
from voicewell.bench.translation.route import Translation

__all__ = [
    "Labelling",
    "Translation",
    "label_meetings",
]
