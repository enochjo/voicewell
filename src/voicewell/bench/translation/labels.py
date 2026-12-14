"""The Translation route's Moment labels. Every turn of a Test meeting is a Moment; a turn carrying none of the turn
labels is plain. Some labels follow a rule over the turn's timings and words; the meaning labels are decided once by the
labelling command and kept in the repo. Each says what a key question aimed at it asks, so the answer sheet checks each
label without a checker of its own."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from voicewell.bench.stopped import Stopped
from voicewell.bench.timed_turns import talked_over
from voicewell.bench.translation.kept_labels import LABELLING_VERSION, KeptLabels, read_kept
from voicewell.bench.translation.transcripts import Meeting

# What the rest of the route reads; the plan check reads OFFERED.
__all__ = ["OFFERED", "aimed_questions", "labels_of", "meaning_labels", "what_meaning_labels_mark"]


@dataclass(frozen=True)
class TurnLabel:
    """A label a turn carries by its own rule: whether the turn numbered `number` of `meeting` carries it; and what
    a key question `aimed` at it asks, in a few plain words."""

    name: str
    carried_by: Callable[[Meeting, int], bool]
    aimed: str


@dataclass(frozen=True)
class MeaningLabel:
    """A label decided once for every turn by the labelling command: what a turn carrying it `decides` to be, as the
    labelling command is told, and what a key question `aimed` at it asks, in a few plain words."""

    name: str
    decides: str
    aimed: str


@dataclass(frozen=True)
class NoTurnLabel:
    """The label a turn carries when it carries no turn label; no key question is aimed at it."""

    name: str


_MOST_WORDS_OF_A_SHORT_TURN = 30


def _long_turn(meeting: Meeting, number: int) -> bool:
    """long turn: a turn of over 30 words."""
    return len(meeting.turns[number].words) > _MOST_WORDS_OF_A_SHORT_TURN


def _short_reply(meeting: Meeting, number: int) -> bool:
    """short reply: a turn lasting 1 s or less, whatever its words, by the Hearing route's rule."""
    return meeting.turns[number].short_reply


def _talked_over(meeting: Meeting, number: int) -> bool:
    """talked over: a turn lasting over 1 s, at least half of whose words share some time with another talker's turn of
    over 1 s, by the Hearing route's rule."""
    return talked_over(meeting.turns, number)


_LABELS = (
    MeaningLabel(
        "half sentence",
        "It breaks off unfinished, restarts part way through, or trails away, so some of its words lead nowhere.",
        "what the speaker was getting at, as far as it goes",
    ),
    MeaningLabel(
        "idiom",
        "It uses figurative wording, slang, or a set phrase whose meaning isn't its words', such as \"on the same "
        'page", "a ballpark figure" or "go for it". Not an everyday phrase that means just what its words say, such as '
        '"put on my microphone" or "go to the next slide".',
        "what the idiom means here, in plain words",
    ),
    TurnLabel("long turn", _long_turn, "the point the turn comes to late in it, after its first sentences"),
    MeaningLabel(
        "name",
        "It names a particular person, product, company, organisation or place by its own name, such as Ruth, Sony, "
        "the RC-23 or Paris. Not a role or job title, such as the Industrial Designer or the User Interface person; "
        "not a day, month, holiday or currency; not a common thing spelled as letters, such as T_V_ or C_D_; not a "
        "pronoun.",
        "who or what the name is, by the name",
    ),
    MeaningLabel(
        "number",
        "It says a count, price, date, time, share or measurement, in figures or words, such as twelve euros, half "
        'past two, three buttons or a fifth. Not "one" meaning someone or something, or "a".',
        "the number said, exactly, and what it counts",
    ),
    # plain: a turn carrying none of the turn labels, the control every reading shows beside its pick.
    NoTurnLabel("plain"),
    MeaningLabel(
        "points back",
        'It can\'t be understood without earlier talk: it leans on something said before, such as "that one", "the '
        'other idea", "as I said", or a bare answer such as "number two". Not a turn whose point is clear alone, '
        'though it starts with "so" or "yeah", or uses "it" for a thing it names itself.',
        "what the turn points back to",
    ),
    MeaningLabel(
        "question",
        "It asks something, of the others or aloud, including a question said in a statement's word order, such as "
        '"you\'ve got the slides". Not a request worded as an order.',
        "what is asked",
    ),
    TurnLabel("short reply", _short_reply, "what the reply tells the listener, such as whether the speaker agrees"),
    TurnLabel("talked over", _talked_over, "what this speaker said while another talked at the same time"),
    MeaningLabel(
        "turns on one word",
        "Its point flips on one small word such as not, never, except, only or without, so a reader who missed that "
        "word would take a decision, fact or answer the wrong way round. Not every turn holding a not: only when that "
        "word carries what the turn is for.",
        "which way the turn goes, as the one word makes it",
    ),
)

# Every label, by its name.
OFFERED = {label.name: label for label in _LABELS}


def meaning_labels(file: Path, meetings: Sequence[str], so: str) -> KeptLabels:
    """The meaning labels kept in `file`. Raises Stopped, saying that `so`, unless they were made at this labelling
    version, for every meeting of `meetings`, with every meaning label."""
    kept = read_kept(file)
    unmade = [meeting for meeting in meetings if kept is None or meeting not in kept.meetings]
    if kept is None or unmade:
        first = unmade[0] if unmade else "any meeting"
        raise Stopped(f"The meaning labels aren't made for {first}, so {so}: make them with scripts/bench label.")
    again = f"so {so}: make them again with scripts/bench label."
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
    plain = frozenset(label.name for label in _LABELS if isinstance(label, NoTurnLabel))
    carried = [
        frozenset(label.name for label in turn_labels if label.carried_by(meeting, number))
        | {label for label in meaning if number in decided[label]}
        for number in range(len(meeting.turns))
    ]
    return tuple(labels or plain for labels in carried)


def aimed_questions() -> dict[str, str]:
    """What a key question aimed at each turn or meaning label asks, by the label's name."""
    return {label.name: label.aimed for label in _LABELS if isinstance(label, TurnLabel | MeaningLabel)}


def what_meaning_labels_mark() -> dict[str, str]:
    """What a turn carrying each meaning label is, as the labelling command is told, by the label's name."""
    return {label.name: label.decides for label in _LABELS if isinstance(label, MeaningLabel)}
