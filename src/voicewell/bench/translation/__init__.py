"""The Translation route: the real AMI transcripts of the Test meetings read with no audio, a reader's screen scored
by rule and by the Meaning scorer, its turns given meaning labels once by Opus. Its labels are one file here, and a
side's results, its Measures among them, another."""

from voicewell.bench.translation.kept_labels import MEANING_LABELS
from voicewell.bench.translation.labelling import Labelling, label_meetings
from voicewell.bench.translation.reading import Translation
from voicewell.bench.translation.transcripts import TEST_MEETINGS

__all__ = [
    "MEANING_LABELS",
    "TEST_MEETINGS",
    "Labelling",
    "Translation",
    "label_meetings",
]
