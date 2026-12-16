"""The Hearing route's Measures, each read from the turns of one row of a reading. A share is counted over everything in
the row; where today's Measure takes the worst Phone, it does so within each clip's part of the row, those then added
up across clips."""

from collections import Counter
from collections.abc import Callable, Mapping, Sequence

import numpy as np

from voicewell.bench.hearing.scoring import TurnScore
from voicewell.bench.measure import Figures, Measure, typical_and_slowest

# What the rest of the route reads; the plan check reads OFFERED.
__all__ = ["OFFERED"]

# A row's turns, clip by clip.
type Row = Sequence[Sequence[TurnScore]]


def _every_turn(row: Row) -> list[TurnScore]:
    """The row's turns, from every clip."""
    return [turn for clip in row for turn in clip]


def _share(count: int, out_of: int, per: int = 1) -> float | None:
    """`count` per `per` of `out_of`, rounded; none out of none is no figure."""
    return round(per * count / out_of, 4) if out_of else None


def _of_words_said(row: Row, count: Callable[[TurnScore], int]) -> Figures:
    """`count`, added up over the row's turns, as a share of the words said in them."""
    turns = _every_turn(row)
    return {"share": _share(sum(count(turn) for turn in turns), sum(turn.words_said for turn in turns))}


def _worst_phone(row: Row, count: Callable[[TurnScore], Mapping[str, int]]) -> int:
    """`count` of the Phone with the most in each clip's part of the row, added up across clips."""
    return sum(max(sum((Counter(count(turn)) for turn in clip), Counter[str]()).values(), default=0) for clip in row)


def _erasure(row: Row) -> Figures:
    """Erasure: the visible characters of the shown words of the row's lines a reader lost, the worst Phone's, for each
    visible character of its Saved lines."""
    return {
        "per_saved_character": _share(
            _worst_phone(row, lambda turn: turn.erased_characters),
            sum(turn.saved_characters for turn in _every_turn(row)),
        )
    }


def _extra(row: Row) -> Figures:
    """extra: the row's words the Transcript holds that no one said, Overheard copies among them, over all the words
    said in it."""
    return _of_words_said(row, lambda turn: turn.extra_words)


def _final(row: Row) -> Figures:
    """Final: how long after the row's right words were said Phones showed them final, typical and slowest."""
    return typical_and_slowest([seconds for turn in _every_turn(row) for seconds in turn.finals])


def _first_shown(row: Row) -> Figures:
    """First shown: how long after the row's right words were said Phones first showed them, typical and slowest."""
    return typical_and_slowest([seconds for turn in _every_turn(row) for seconds in turn.firsts])


def _guessing(row: Row) -> Figures:
    """guessing: of the row's Guessed words, those right, the word said there by the person whose voice it shows in;
    and the Guessed words wrong, misheard or extra, over all the words said in it."""
    turns = _every_turn(row)
    guessed = sum(turn.guessed_words for turn in turns)
    right = sum(turn.guessed_right_words for turn in turns)
    return {
        "right_share": _share(right, guessed),
        "wrong_share": _share(guessed - right, sum(turn.words_said for turn in turns)),
    }


def _misheard(row: Row) -> Figures:
    """misheard: the row's said words the Transcript holds as another word, over all the words said in it; and of
    those, the ones shown as heard, not guessed: a wrong word that looks sure."""
    return {
        "share": _of_words_said(row, lambda turn: turn.misheard_words)["share"],
        "shown_as_heard_share": _of_words_said(row, lambda turn: turn.misheard_as_heard_words)["share"],
    }


def _missed(row: Row) -> Figures:
    """missed: the row's said words the Transcript doesn't hold, over all the words said in it."""
    return _of_words_said(row, lambda turn: turn.missed_words)


def _overheard_copies(row: Row) -> Figures:
    """Overheard copies: the row's extra words that copy a word said then, kept more than once by the Transcript, over
    all the words said in it."""
    return _of_words_said(row, lambda turn: turn.overheard_copy_words)


def _renamings(row: Row) -> Figures:
    """renamings: the row's Saved lines renamed by a join of two voices, per 100 Saved lines, and their words per 100
    saved words; and how long from a renamed line's last word to its renaming, typical and slowest."""
    turns = _every_turn(row)
    waits = [waited for turn in turns for waited in turn.renaming_waits]
    return {
        "lines_per_100_lines": _share(
            sum(len(turn.renamed_words) for turn in turns), sum(turn.saved_lines for turn in turns), 100
        ),
        "words_per_100_words": _share(
            sum(sum(turn.renamed_words) for turn in turns), sum(turn.saved_words for turn in turns), 100
        ),
        "typical_s": round(float(np.median(waits)), 3) if waits else None,
        "slowest_s": round(max(waits), 3) if waits else None,
    }


def _short_reply_credit(row: Row) -> Figures:
    """short-reply credit: of the row's short replies with words, those with every word in their speaker's voice, right
    or misheard."""
    replies = [turn for turn in _every_turn(row) if turn.short_reply and turn.words_said]
    return {"share": _share(sum(not turn.missed_words for turn in replies), len(replies))}


def _tcpwer(row: Row) -> Figures:
    """tcpWER: all the row's wrong words over all the words said in it."""
    return _of_words_said(row, lambda turn: turn.wrong_words)


def _voice_changes(row: Row) -> Figures:
    """voice changes: the row's shown lines' voice changes, the worst Phone's, per 100 of its Saved lines; and the
    longest from a line first shown to a voice change, on any Phone."""
    turns = _every_turn(row)
    waits = [waited for turn in turns for waited in turn.voice_change_waits]
    return {
        "per_100_lines": _share(
            _worst_phone(row, lambda turn: turn.voice_changes), sum(turn.saved_lines for turn in turns), 100
        ),
        "last_s": round(max(waits), 3) if waits else None,
    }


def _voices_a_person(row: Row) -> Figures:
    """voices a person: how many voices each person's words in the row were shown right under, each voice theirs who
    said most of it, clip by clip: each clip's main speaker's, typical and most, and everyone's average."""
    mains: list[int] = []
    everyone: list[int] = []
    for clip in row:
        shown = Counter[tuple[str, str]]()
        said = Counter[str]()
        for turn in clip:
            said[turn.speaker] += turn.words_said
            shown.update({(turn.speaker, voice): words for voice, words in turn.shown_under.items()})
        whose = {
            voice: max((words, speaker) for (speaker, under), words in shown.items() if under == voice)[1]
            for _, voice in shown
        }
        voices = Counter(whose.values())
        people = [speaker for speaker in said if said[speaker]]
        if not people:
            continue
        everyone += [voices[speaker] for speaker in people]
        mains.append(voices[max(people, key=lambda speaker: (said[speaker], speaker))])
    return {
        "main_speaker_typical": round(float(np.median(mains)), 2) if mains else None,
        "main_speaker_most": float(max(mains)) if mains else None,
        "everyone_average": round(float(np.mean(everyone)), 2) if everyone else None,
    }


def _wrong_person(row: Row) -> Figures:
    """wrong person: the row's words wrong only as credited to the wrong person, over all the words said in it: tcpWER
    less the wrong words were any word free to be any voice's (greedy tcORC-WER)."""
    return _of_words_said(row, lambda turn: turn.wrong_words - turn.wrong_words_whoever_said_them)


_MEASURES: tuple[Measure[Row], ...] = (
    Measure(
        "Erasure",
        "Characters shown and then taken back off the screen, for each character that stayed.",
        _erasure,
        0.2,
        lambda limit: f"under {limit:g}",
    ),
    Measure("extra", "Words shown that no one said, for each word said.", _extra),
    Measure(
        "Final",
        "Typical wait from saying a word until it stops changing on the screen.",
        _final,
        3.0,
        lambda limit: f"{limit:g} s or less, typical and slowest",
    ),
    Measure(
        "First shown",
        "Typical wait from saying a word to its first appearing on the screen.",
        _first_shown,
        1.0,
        lambda limit: f"{limit:g} s or less, typical and slowest",
    ),
    Measure(
        "guessing",
        "Of the words the app guessed, how many were right; and wrong guesses per word said.",
        _guessing,
        higher_better=("right_share",),
    ),
    Measure("misheard", "Words said that were shown as another word, for each word said.", _misheard),
    Measure("missed", "Words said that never reached the screen, for each word said.", _missed),
    Measure(
        "Overheard copies",
        "Words shown twice because more than one Phone heard them, per word said.",
        _overheard_copies,
    ),
    Measure(
        "renamings",
        "Saved lines renamed when two Temporary voices were found to be one person, per 100 Saved lines, and how long "
        "that took.",
        _renamings,
    ),
    Measure(
        "short-reply credit",
        'Short replies, like "yes", with every word shown in the right person\'s Temporary voice.',
        _short_reply_credit,
        higher_better=("share",),
    ),
    Measure(
        "tcpWER",
        "Wrong words: the share of words said that came out wrong, missed, misheard, extra or under the wrong person.",
        _tcpwer,
    ),
    Measure(
        "voice changes",
        "Saved lines that switched Temporary voice after being shown, per 100 Saved lines, and the longest wait for a "
        "switch.",
        _voice_changes,
    ),
    Measure(
        "voices a person",
        "How many voices one person's words were shown under: the main speaker's, typical and most across clips, and "
        "everyone's on average. One is one person kept as one voice.",
        _voices_a_person,
    ),
    Measure("wrong person", "Words right but shown under the wrong person, for each word said.", _wrong_person),
)

# Every Measure, by its name.
OFFERED = {measure.name: measure for measure in _MEASURES}
