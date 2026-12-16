"""The Translation benchmark's utterance labels, which utterances are picked by; every utterance of a Test meeting
may be picked. Every utterance played is read, so no plain label is needed. Some labels follow a rule over the
utterance's timings and words; the meaning labels are decided once by the labelling command and kept in the repo."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from voicewell.benchmark.stopped import Stopped
from voicewell.benchmark.timed_turns import talked_over
from voicewell.benchmark.translation.kept_labels import LABELLING_VERSION, KeptLabels, read_kept
from voicewell.benchmark.translation.transcripts import Meeting

# What the rest of the Translation benchmark reads; the plan check reads OFFERED.
__all__ = ["OFFERED", "labels_of", "meaning_labels", "what_meaning_labels_mark"]


@dataclass(frozen=True)
class TurnLabel:
    """A label a turn carries by its own rule: whether the turn numbered `number` of `meeting` carries it."""

    name: str
    carried_by: Callable[[Meeting, int], bool]


@dataclass(frozen=True)
class MeaningLabel:
    """A label decided once for every turn by the labelling command: what a turn carrying it `decides` to be, as the
    labelling command is told."""

    name: str
    decides: str


# The most seconds a turn not long lasts: the 30 English words it once counted, in seconds, as languages share meaning
# per second (branch research/scoring-across-languages).
_LONGEST_SHORT_TURN_SECONDS = 12.0


def _long_turn(meeting: Meeting, number: int) -> bool:
    """long turn: a turn lasting over 12 s, whatever its words."""
    turn = meeting.turns[number]
    return turn.end_s - turn.start_s > _LONGEST_SHORT_TURN_SECONDS


def _short_reply(meeting: Meeting, number: int) -> bool:
    """short reply: a turn lasting 1 s or less, whatever its words, by the Diarization benchmark's rule."""
    return meeting.turns[number].short_reply


def _talked_over(meeting: Meeting, number: int) -> bool:
    """talked over: a turn lasting over 1 s, at least half of whose words share some time with another talker's turn of
    over 1 s, by the Diarization benchmark's rule."""
    return talked_over(meeting.turns, number)


_LABELS = (
    MeaningLabel(
        "half sentence",
        "It breaks off unfinished, restarts part way through, or trails away, so some of its words lead nowhere.",
    ),
    MeaningLabel(
        "idiom",
        "It uses figurative wording, slang, or a set phrase whose meaning isn't its words', such as \"on the same "
        'page", "a ballpark figure" or "go for it". Not an everyday phrase that means just what its words say, such as '
        '"put on my microphone" or "go to the next slide".',
    ),
    TurnLabel("long turn", _long_turn),
    MeaningLabel(
        "name",
        "It names a particular person, product, company, organisation or place by its own name, such as Ruth, Sony, "
        "the RC-23 or Paris. Not a role or job title, such as the Industrial Designer or the User Interface person; "
        "not a day, month, holiday or currency; not a common thing spelled as letters, such as T_V_ or C_D_; not a "
        "pronoun.",
    ),
    MeaningLabel(
        "number",
        "It says a count, price, date, time, share or measurement, in figures or words, such as twelve euros, half "
        'past two, three buttons or a fifth. Not "one" meaning someone or something, or "a".',
    ),
    MeaningLabel(
        "points back",
        'It can\'t be understood without earlier talk: it leans on something said before, such as "that one", "the '
        'other idea", "as I said", or a bare answer such as "number two". Not a turn whose point is clear alone, '
        'though it starts with "so" or "yeah", or uses "it" for a thing it names itself.',
    ),
    MeaningLabel(
        "question",
        "It asks something, of the others or aloud, including a question said in a statement's word order, such as "
        '"you\'ve got the slides". Not a request worded as an order.',
    ),
    TurnLabel("short reply", _short_reply),
    TurnLabel("talked over", _talked_over),
    MeaningLabel(
        "turns on one word",
        "Its point flips on one small word such as not, never, except, only or without, so a reader who missed that "
        "word would take a decision, fact or answer the wrong way round. Not every turn holding a not: only when that "
        "word carries what the turn is for.",
    ),
)

# Every label, by its name.
OFFERED = {label.name: label for label in _LABELS}


def meaning_labels(file: Path, meetings: Sequence[str], spoken: str, so: str) -> KeptLabels:
    """The meaning labels kept in `file` for the meetings said in `spoken`. Raises Stopped, saying that `so`, unless
    they were made at this labelling version, for every meeting of `meetings`, with every meaning label."""
    kept = read_kept(file)
    unmade = [meeting for meeting in meetings if kept is None or meeting not in kept.meetings]
    if kept is None or unmade:
        first = unmade[0] if unmade else "any meeting"
        raise Stopped(
            f"The meaning labels aren't made for {first}, so {so}: make them with scripts/bench label {spoken}."
        )
    again = f"so {so}: make them again with scripts/bench label {spoken}."
    if kept.version != LABELLING_VERSION:
        raise Stopped(
            f"The meaning labels were made at labelling version {kept.version}, not {LABELLING_VERSION}, {again}"
        )
    if lacking := sorted(what_meaning_labels_mark().keys() - kept.labels):
        raise Stopped(f'The meaning labels hold no "{lacking[0]}", {again}')
    return kept


def labels_of(meeting: Meeting, kept: KeptLabels) -> tuple[frozenset[str], ...]:
    """The labels each turn of `meeting` carries, in order, its meaning labels as `kept`, which hold the meeting."""
    turn_labels = [label for label in _LABELS if isinstance(label, TurnLabel)]
    meaning = [label.name for label in _LABELS if isinstance(label, MeaningLabel)]
    decided = kept.meetings[meeting.name]
    carried = [
        frozenset(label.name for label in turn_labels if label.carried_by(meeting, number))
        | {label for label in meaning if number in decided[label]}
        for number in range(len(meeting.turns))
    ]
    return tuple(carried)


def what_meaning_labels_mark() -> dict[str, str]:
    """What a turn carrying each meaning label is, as the labelling command is told, by the label's name."""
    return {label.name: label.decides for label in _LABELS if isinstance(label, MeaningLabel)}
