"""The Translation route: the real AMI transcripts of the Test meetings read with no audio, a reader judged by meaning
against an answer sheet the Judge makes once, its turns given meaning labels once. Its labels, Measures and dials are
each one file here, listing every one."""

from voicewell.bench.translation.answer_sheet import AnswerSheetMaking, kept_answer_sheet, make_answer_sheet
from voicewell.bench.translation.kept_labels import MEANING_LABELS
from voicewell.bench.translation.labelling import Labelling, label_meetings
from voicewell.bench.translation.reading import Translation
from voicewell.bench.translation.transcripts import TEST_MEETINGS

__all__ = [
    "MEANING_LABELS",
    "TEST_MEETINGS",
    "AnswerSheetMaking",
    "Labelling",
    "Translation",
    "kept_answer_sheet",
    "label_meetings",
    "make_answer_sheet",
]
