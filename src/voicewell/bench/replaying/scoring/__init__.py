"""Scoring one played Test clip against its Answer key: its Saved lines by tcpWER with a 5-second collar, after the
same English text clean-up on both sides that CHiME-8 uses, so the score means what published ones mean, with the
measures that explain it beside it (ADR 142); and First shown, Final and Erasure, from what its Phones showed,
Live lines included (ADR 143); and, for a translated clip, the reader's First shown, Final and Erasure on
translated words (spec #470)."""

import itertools
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, NamedTuple

import numpy as np
import scipy.optimize
from meeteval.io import SegLST
from meeteval.wer import ErrorRate, combine_error_rates
from meeteval.wer.matching import time_constrained_levenshtein_distance_with_alignment
from meeteval.wer.matching.greedy_combination_matching import (
    greedy_time_constrained_combination_matching,
    initialize_assignment,
)
from meeteval.wer.preprocess import preprocess
from meeteval.wer.wer.time_constrained import align, time_constrained_siso_levenshtein_distance

# CHiME-8's own clean-up, from chime-utils pinned at commit 1528824 (pyproject.toml).
from chime_utils.text_norm.whisper_like import EnglishTextNormalizer

from voicewell.bench.replaying.test_clip_set import TestClip
from voicewell.bubbles import SENTENCE_ENDS
from voicewell.played_table import LineSaved, LiveLine, PlayedTable, Shown

__all__ = ["ClipScore", "NamedWords", "ReaderScore", "score", "scored_for_the_reader"]

# A word counts as right only if the Transcript places it within this many seconds of when it was said (ADR 142).
COLLAR_SECONDS = 5.0

# A turn of the Answer key this long or shorter, in seconds, is a short reply, whose crediting is scored on its own.
SHORT_REPLY_SECONDS = 1.0

# MeetEval scores sessions; each Test clip is scored alone, as one.
SESSION = "test clip"

_clean_up = EnglishTextNormalizer()


@dataclass(frozen=True)
class NamedWords:
    """One person's words in one Test clip's Saved lines, as the Answer key says who said each: how many, `words`;
    how many of them Phones showed under the person's own Voice name at Final, the name their Saved line showed last,
    as a later recognition or join renames lines shown before, Live lines showing none, `named_right`; and how many Phones ever showed under another's
    name, even if it was put right later, `named_wrong` (spec #470)."""

    words: int
    named_right: int
    named_wrong: int


@dataclass(frozen=True)
class ClipScore:
    """One Test clip's score. Of the `words_said` in its Answer key, after the clean-up, the Transcript has
    `wrong_words` by tcpWER and `wrong_words_whoever_said_them` by greedy tcORC-WER, never more than tcpWER's.
    tcpWER's wrong words are the `missed_words` said but not in the Transcript, the `extra_words` in it but not said,
    of which `overheard_copy_words` are Overheard copies, words said at that moment that the Transcript keeps more than
    once, and the `misheard_words` in it as a different word. Each word tcpWER counts as right was first shown
    by a Phone `firsts` seconds after it was said, and first shown final `finals` seconds after, Live lines included,
    each in the same order, which is no particular one (ADR 143). Of the Answer
    key's `short_replies`, its turns of a second or less with a word left after the clean-up, the words of
    `short_replies_credited` are all in the Transcript in their speaker's voice, right or misheard. Of the words its
    Phones showed, `erased_words` were later lost, against the `saved_words` its Saved lines end with (ADR 143). Its
    Phones showed a Saved line's voice change `voice_changes` times, against its `saved_lines`, the last change coming
    `last_voice_change_s` seconds after its line was first shown, or None when none changed (ADR 143). The Correction
    pass re-credited `corrected_lines` of its Saved lines, `corrected_words` words, each re-crediting
    `correction_waits` seconds after its line's last word was said, in order; counted apart from Erasure, as a
    re-credited line's words never change. Each person of its Answer key's words were shown under a name as `names`
    has them, by the person."""

    words_said: int
    wrong_words: int
    wrong_words_whoever_said_them: int
    missed_words: int
    extra_words: int
    misheard_words: int
    overheard_copy_words: int
    firsts: tuple[float, ...]
    finals: tuple[float, ...]
    short_replies: int
    short_replies_credited: int
    erased_words: int
    saved_words: int
    voice_changes: int
    saved_lines: int
    last_voice_change_s: float | None
    corrected_lines: int
    corrected_words: int
    correction_waits: tuple[float, ...]
    names: Mapping[str, NamedWords]

    @property
    def tcpwer(self) -> float:
        """The headline: the share of the words said that the Transcript got wrong or credited to the wrong person."""
        return self.wrong_words / self.words_said

    @property
    def greedy_tcorc_wer(self) -> float:
        """The share of the words said that the Transcript got wrong, whoever it credited them to, by a fast reckoning
        of tcORC-WER that can come out a little above the exact one but never below (ADR 142)."""
        return self.wrong_words_whoever_said_them / self.words_said

    @property
    def wrong_person(self) -> float:
        """The share of the words said that the Transcript got right but credited to the wrong person: tcpWER less
        greedy tcORC-WER."""
        return self.tcpwer - self.greedy_tcorc_wer

    @property
    def missed(self) -> float:
        """The share of the words said that tcpWER counts as missed."""
        return self.missed_words / self.words_said

    @property
    def extra(self) -> float:
        """The extra words tcpWER counts, as a share of the words said."""
        return self.extra_words / self.words_said

    @property
    def misheard(self) -> float:
        """The share of the words said that tcpWER counts as misheard."""
        return self.misheard_words / self.words_said

    @property
    def overheard_copies(self) -> float:
        """The Overheard copies within extra, as a share of the words said."""
        return self.overheard_copy_words / self.words_said

    @property
    def first_shown_typical_s(self) -> float | None:
        """First shown, typically: the median of the `firsts`, in seconds; None when no word was right."""
        return float(np.median(self.firsts)) if self.firsts else None

    @property
    def first_shown_slowest_s(self) -> float | None:
        """First shown, for the slowest one word in ten: the 90th percentile of the `firsts`, in seconds; None when no
        word was right."""
        return float(np.percentile(self.firsts, 90)) if self.firsts else None

    @property
    def final_typical_s(self) -> float | None:
        """Final, typically: the median of the `finals`, in seconds; None when no word was right."""
        return float(np.median(self.finals)) if self.finals else None

    @property
    def final_slowest_s(self) -> float | None:
        """Final, for the slowest one word in ten: the 90th percentile of the `finals`, in seconds; None when no word
        was right."""
        return float(np.percentile(self.finals, 90)) if self.finals else None

    @property
    def short_reply_credit(self) -> float | None:
        """The share of the short replies whose words are all credited to their speaker's voice; None when no short
        reply was said."""
        return self.short_replies_credited / self.short_replies if self.short_replies else None

    @property
    def erasure(self) -> float | None:
        """Erasure: the words Phones showed and later lost, for each word the Saved lines end with; None when they end
        with none."""
        return self.erased_words / self.saved_words if self.saved_words else None

    @property
    def voice_changes_per_100_lines(self) -> float | None:
        """How often a shown Saved line's voice changed, for each 100 Saved lines; None when there are none."""
        return 100 * self.voice_changes / self.saved_lines if self.saved_lines else None

    @property
    def corrected_lines_per_100_lines(self) -> float | None:
        """How many Saved lines the Correction pass re-credited, for each 100 Saved lines; None when there are none."""
        return 100 * self.corrected_lines / self.saved_lines if self.saved_lines else None

    @property
    def corrected_words_per_100_words(self) -> float | None:
        """How many words the Correction pass moved, for each 100 words the Saved lines end with; None with none."""
        return 100 * self.corrected_words / self.saved_words if self.saved_words else None

    @property
    def correction_typical_s(self) -> float | None:
        """How long after its line was said the Correction pass re-credited it, typically: the median of the
        `correction_waits`, in seconds; None when nothing was re-credited."""
        return float(np.median(self.correction_waits)) if self.correction_waits else None

    @property
    def correction_slowest_s(self) -> float | None:
        """The slowest of the `correction_waits`, in seconds; None when nothing was re-credited."""
        return max(self.correction_waits, default=None)


@dataclass(frozen=True)
class ReaderScore:
    """What one translated Test clip's reader saw of its translated words, grey spoken words left out (spec #470).
    Each translated word its Bubbles end with was first shown `firsts` seconds after the spoken word at its place in
    its Bubble was said, and last changed `finals` seconds after, each in the same order, which is no particular one.
    Of the translated words its Phones showed, `erased_words` were later lost, against the `translated_words` its
    Bubbles end with."""

    firsts: tuple[float, ...]
    finals: tuple[float, ...]
    erased_words: int
    translated_words: int

    @property
    def first_shown_typical_s(self) -> float | None:
        """The reader's First shown, typically: the median of the `firsts`, in seconds; None with no translated word."""
        return float(np.median(self.firsts)) if self.firsts else None

    @property
    def first_shown_slowest_s(self) -> float | None:
        """The reader's First shown, for the slowest one word in ten: the 90th percentile of the `firsts`, in seconds;
        None with no translated word."""
        return float(np.percentile(self.firsts, 90)) if self.firsts else None

    @property
    def final_typical_s(self) -> float | None:
        """The reader's Final, typically: the median of the `finals`, in seconds; None with no translated word."""
        return float(np.median(self.finals)) if self.finals else None

    @property
    def final_slowest_s(self) -> float | None:
        """The reader's Final, for the slowest one word in ten: the 90th percentile of the `finals`, in seconds; None
        with no translated word."""
        return float(np.percentile(self.finals, 90)) if self.finals else None

    @property
    def erasure(self) -> float | None:
        """The reader's Erasure: the translated words Phones showed and later lost, for each translated word the
        Bubbles end with; None when they end with none."""
        return self.erased_words / self.translated_words if self.translated_words else None


def scored_for_the_reader(played: PlayedTable) -> ReaderScore:
    """A translated clip `played`, scored for its reader from what its Phones showed of its Bubbles: translated words
    only, as grey spoken words giving way to their translation are no translated words (spec #470).

    A translated word is timed against the spoken word at the same place in its sentence, as Average Lagging times
    it: of a translated sentence of T words and its spoken sentence of S words, the nth translated word against the
    spoken word that the share n / T of the S words reaches, so the 3rd of 10 against the 3rd of 10, and from the end
    of its saying, as its Saved line has it. A Bubble's sentences pair up in order where it ends with as many
    translated sentences as spoken ones; otherwise the whole Bubble is timed as one sentence. Its First shown runs to the first moment any Phone showed a word at its
    place in its Bubble, and its Final to the moment it last changed there, on the first Phone to settle it. A
    Bubble's spoken words are the Saved lines of the Live lines it showed in grey, each known from the last grey
    words it showed as the Live line shown with them that ends with the most of them. Erasure is counted as
    `_erased` counts it, over each Phone's translated words alone, Bubble after Bubble."""
    records = list(played.shown.values())
    spoken = _spoken_in_bubbles(played)
    # Each Bubble's translated words as the Bubbles end, by its id: as the last Phone to look last showed them.
    last = max((record[-1] for record in records), key=lambda shown: shown.at)
    ending = {bubble.id: bubble.translated.split() for bubble in last.bubbles}
    firsts: list[float] = []
    finals: list[float] = []
    for bubble, translated in ending.items():
        said = spoken.get(bubble, [])
        if not said:
            continue
        for place, said_by in enumerate(_said_by(translated, said)):
            firsts.append(_first_shown_at(records, bubble, place) - said_by)
            finals.append(_settled_at(records, bubble, place, translated[place]) - said_by)
    return ReaderScore(
        firsts=tuple(firsts),
        finals=tuple(finals),
        erased_words=max((_lost_by_a_reader(record, _translated_read) for record in records), default=0),
        translated_words=sum(len(words) for words in ending.values()),
    )


def _said_by(translated: Sequence[str], said: Sequence[tuple[str, float]]) -> list[float]:
    """When the spoken word each of a Bubble's `translated` words is timed against ended being said, in order, its
    `said` words each with when it ended being said, as `scored_for_the_reader` pairs them."""
    translated_sentences = _sentences(translated, str)
    said_sentences = _sentences(said, lambda word: word[0])
    if len(translated_sentences) != len(said_sentences):
        translated_sentences, said_sentences = [list(translated)], [list(said)]
    return [
        # The spoken word the share (place + 1) / T of the S spoken words reaches, rounding up.
        spoken[-(-(place + 1) * len(spoken) // len(words)) - 1][1]
        for words, spoken in zip(translated_sentences, said_sentences, strict=True)
        for place in range(len(words))
    ]


def _sentences[T](words: Sequence[T], text: Callable[[T], str]) -> list[list[T]]:
    """`words` cut into sentences, each ending where its `text` ends a sentence, as Bubbles cuts them; the last holds
    the words after the last such word, if any."""
    sentences: list[list[T]] = [[]]
    for word in words:
        if not sentences[-1] or not text(sentences[-1][-1]).endswith(SENTENCE_ENDS):
            sentences[-1].append(word)
        else:
            sentences.append([word])
    return sentences


def _spoken_in_bubbles(played: PlayedTable) -> dict[int, list[tuple[str, float]]]:
    """Each spoken word of each Bubble `played`'s Phones showed, with when it ended being said, by the Bubble's id, in
    the order said: the words of the Saved lines of the Live lines it showed, as `scored_for_the_reader` says."""
    # The Bubble each Live line is of, by the Live line's id: the first it was found in.
    bubble_of: dict[int, int] = {}
    for record in played.shown.values():
        for showing in record:
            shown_lines = [
                (line.id if isinstance(line, LiveLine) else played.saved[line.id].live_line, _words_of(line))
                for line in showing.lines
            ]
            for bubble in showing.bubbles:
                grey = bubble.spoken.split()
                # Of two Live lines ending with as many of its grey words, the later shown.
                alike, line = max(
                    ((_alike_at_the_end(grey, words), line) for line, words in shown_lines), default=(0, 0)
                )
                if alike:
                    bubble_of.setdefault(line, bubble.id)
    spoken: dict[int, list[tuple[str, float]]] = {}
    for saved in sorted(played.saved, key=lambda line: line.words[0].start):
        if saved.live_line in bubble_of:
            spoken.setdefault(bubble_of[saved.live_line], []).extend((word.text, word.end) for word in saved.words)
    return spoken


def _alike_at_the_end(one: Sequence[str], other: Sequence[str]) -> int:
    """How many words `one` and `other` end with alike."""
    alike = 0
    while alike < min(len(one), len(other)) and one[-1 - alike] == other[-1 - alike]:
        alike += 1
    return alike


def _first_shown_at(records: Iterable[Sequence[Shown]], bubble: int, place: int) -> float:
    """The first moment any Phone, by its `records`, showed a translated word at `place` in Bubble `bubble`."""
    return min(
        showing.at
        for record in records
        for showing in record
        for shown in showing.bubbles
        if shown.id == bubble and len(shown.translated.split()) > place
    )


def _settled_at(records: Iterable[Sequence[Shown]], bubble: int, place: int, word: str) -> float:
    """The moment translated `word` last came to show at `place` in Bubble `bubble`, on the first Phone, by its
    `records`, to settle it there, among those that showed it."""
    settled = []
    for record in records:
        before: str | None = None
        changed_at: float | None = None
        for showing in record:
            now = next(
                (
                    words[place] if place < len(words := shown.translated.split()) else None
                    for shown in showing.bubbles
                    if shown.id == bubble
                ),
                None,
            )
            if now != before:
                changed_at, before = showing.at, now
        if before == word and changed_at is not None:
            settled.append(changed_at)
    return min(settled)


def _translated_read(showing: Shown) -> tuple[str, ...]:
    """Every translated word a Phone's reader reads in what it was `showing`, Bubble after Bubble, grey words left
    out."""
    return tuple(word for bubble in showing.bubbles for word in bubble.translated.split())


def score(played: PlayedTable, clip: TestClip) -> ClipScore:
    """`clip`, as `played`, scored against its Answer key: its Saved lines, the Transcript, by tcpWER and greedy tcORC-WER
    (ADR 142), however many people said it and however many Temporary voices it is credited to; and by First shown and Final, from what its Phones showed, Live lines included (ADR 143).

    For tcpWER every Temporary voice is paired with the Answer key person it fits best, and a word is wrong when
    misheard, missed, extra, credited to the wrong person, or placed more than 5 seconds from when it was said.
    Greedy tcORC-WER is the same whoever each word is credited to. Both sides are cleaned up by CHiME-8's English text
    clean-up first, each word on its own with its own timing, so a word the clean-up drops, such as "um", is neither
    said nor heard. An extra word is an Overheard copy when someone said the same word over any of the time the
    Transcript says it was said, and the Transcript keeps that word more than once over that time, in any voice, as
    when a second Phone overheard it: a word credited to the wrong person but kept once is not. A right word's First
    shown runs from the end of its saying in the Answer key to the first moment any of the Phones showed it, and its
    Final to the first moment any showed it final, on the session's clock, as `played` shows every Saved line (ADR
    143). A word of a Saved line is shown final in it, and in its Live line once that shows it among its final words;
    it is shown, final or not, wherever it is shown final, and wherever its Live line shows the same word in its place
    among the words that may still change. A turn of `answer_key` lasting a second or less is a short reply, scored only if a word of it is
    left after the clean-up; it is credited to its speaker's voice when every such word is in the Transcript in the
    voice tcpWER pairs with its speaker, right or misheard, so neither missed nor credited to another voice. An Answer
    key with no words left is a bug. Erasure is counted as `_erased` says, and voice changes as `_voice_changes` says,
    from every Phone's showings, corrections from the Saved lines the Correction pass re-credited, and the names words
    were shown under as `_names` says.
    """
    answer_key = clip.answer_key
    # Cleaned word by word, unlike CHiME-8's line by line, since both sides here time every word: each keeps its own
    # timing rather than one spread evenly over a line up to 20 s long. Only clean-ups that join words differ.
    said = _segments(
        _Spoken(line.speaker, word.text, word.start_s, word.end_s, turn=number)
        for number, line in enumerate(answer_key)
        for word in line.words
    )
    # When each word of each Saved line, by the line's id and the word's place in it, was first shown by any Phone,
    # and first shown final.
    shown_at, final_at = _first_showings(played)
    # The Saved lines in the order said, as the Transcript holds them, each known by its id, its place as saved.
    in_order = sorted(enumerate(played.saved), key=lambda numbered: numbered[1].words[0].start)
    heard = _segments(
        _Spoken(
            f"voice {line.voice}",
            word.text,
            word.start,
            word.end,
            (shown_at[number, place], final_at[number, place]),
        )
        for number, line in in_order
        for place, word in enumerate(line.words)
    )
    assert said, "an Answer key always has words"
    # MeetEval takes a session with no segment for a missing one, so a Transcript with no words is one empty segment.
    nothing_heard = {"session_id": SESSION, "speaker": "nobody", "words": "", "start_time": 0.0, "end_time": 0.0}
    scored_heard = heard or [nothing_heard]
    pairs, scored = _tcpwer(said, scored_heard)
    whoever = _greedy_tcorc_wer_errors(said, scored_heard)
    # MeetEval's word-by-word alignment within each pairing of a person and a voice, with tcpWER's collar and word
    # timing, so the one tcpWER counts by. MeetEval passes each word's other values through it, as it promises, so
    # each keeps when it was said and when a Phone first showed it.
    aligned = [
        pair
        for person, voice in pairs
        for pair in align(
            [word for word in said if word["speaker"] == person],
            [word for word in heard if word["speaker"] == voice],
            collar=COLLAR_SECONDS,
            style="seglst",
        )
    ]
    said_words = [word for word, _ in aligned if word is not None]

    def the_same_word_then(one: dict[str, Any], other: dict[str, Any]) -> bool:
        """Whether `one` and `other` are the same word over any of the same time."""
        return bool(
            one["words"] == other["words"] and one["said"][0] < other["said"][1] and other["said"][0] < one["said"][1]
        )

    def an_overheard_copy(extra: dict[str, Any]) -> bool:
        """Whether someone said `extra` over any of its time and the Transcript keeps it more than once then, itself
        one of them."""
        return any(the_same_word_then(extra, said) for said in said_words) and (
            sum(the_same_word_then(extra, other) for other in heard) > 1
        )

    overheard = [extra for nobody, extra in aligned if nobody is None and an_overheard_copy(extra)]

    # Each short reply, by its turn, with whether each of its words is in its speaker's voice, right or misheard.
    short = {number for number, line in enumerate(answer_key) if line.end_s - line.start_s <= SHORT_REPLY_SECONDS}
    in_their_voice: dict[int, list[bool]] = {}
    for person, voice in aligned:
        if person is not None and person["turn"] in short:
            in_their_voice.setdefault(person["turn"], []).append(voice is not None)

    # Each word tcpWER counts as right, as said and as heard.
    right = [
        (person, word)
        for person, word in aligned
        if person is not None and word is not None and person["words"] == word["words"]
    ]

    changes, last_change = _voice_changes(played.shown.values())
    return ClipScore(
        words_said=scored.length,
        wrong_words=scored.errors,
        wrong_words_whoever_said_them=whoever,
        missed_words=scored.deletions,
        extra_words=scored.insertions,
        misheard_words=scored.substitutions,
        overheard_copy_words=len(overheard),
        firsts=tuple(word["shown"][0] - person["said"][1] for person, word in right),
        finals=tuple(word["shown"][1] - person["said"][1] for person, word in right),
        short_replies=len(in_their_voice),
        short_replies_credited=sum(all(words) for words in in_their_voice.values()),
        erased_words=_erased(played.shown.values()),
        saved_words=sum(len(line.words) for line in played.saved),
        voice_changes=changes,
        saved_lines=len(played.saved),
        last_voice_change_s=last_change,
        corrected_lines=len(played.corrected),
        corrected_words=sum(len(correction.line.words) for correction in played.corrected),
        correction_waits=tuple(correction.at - correction.line.words[-1].end for correction in played.corrected),
        names=_names(played, clip),
    )


def _names(played: PlayedTable, clip: TestClip) -> dict[str, NamedWords]:
    """The words of each person of `clip`'s Answer key in the Saved lines it was `played` to, by who said each as
    `TestClip.who_said` finds them, and the names they were shown under, as `NamedWords` counts them: every Phone's
    reader pooled, each line's name at Final being the last any Phone showed it with."""
    last_named: dict[int, str | None] = {}
    named: dict[int, set[str]] = {}
    for shown in sorted((shown for record in played.shown.values() for shown in record), key=lambda shown: shown.at):
        for showing in shown.lines:
            if isinstance(showing, LineSaved):
                name = shown.names.get(showing.voice)
                last_named[showing.id] = name
                named.setdefault(showing.id, set()).update([name] if name is not None else [])
    words = {line.speaker: [0, 0, 0] for line in clip.answer_key}
    for number, line in enumerate(played.saved):
        for person in clip.who_said(line):
            if person is not None:
                counted = words[person]
                counted[0] += 1
                counted[1] += last_named[number] == person
                counted[2] += any(name != person for name in named[number])
    return {person: NamedWords(*counted) for person, counted in words.items()}


def _first_showings(played: PlayedTable) -> tuple[dict[tuple[int, int], float], dict[tuple[int, int], float]]:
    """When each word of each Saved line of `played`, by the line's id and the word's place in it, was first shown by
    any of its Phones, and first shown final, on the session's clock, Live lines included (ADR 143)."""
    # Each Saved line, by its id, by the id of the Live line it replaced.
    saved_of = {line.live_line: number for number, line in enumerate(played.saved)}
    shown_at: dict[tuple[int, int], float] = {}
    final_at: dict[tuple[int, int], float] = {}
    for shown in sorted((shown for record in played.shown.values() for shown in record), key=lambda shown: shown.at):
        for line in shown.lines:
            final: list[tuple[int, int]] = []
            may_change: list[tuple[int, int]] = []
            if isinstance(line, LineSaved):
                final = [(line.id, place) for place in range(len(played.saved[line.id].words))]
            # A Live line that ended with no word final is no Saved line's, so none of its words are kept.
            elif line.id in saved_of:
                number = saved_of[line.id]
                words = [word.text for word in played.saved[number].words]
                finals = len(line.final.split())
                # shortcut: words a Live line showed past the first piece of a line the Correction pass later split
                # count as first shown when their own piece is; track pieces if delays on split lines start to matter.
                final = [(number, place) for place in range(min(finals, len(words)))]
                may_change = [
                    (number, place)
                    for place, word in enumerate(line.provisional.split(), start=finals)
                    if place < len(words) and words[place] == word
                ]
            for word in final:
                final_at.setdefault(word, shown.at)
            for word in (*final, *may_change):
                shown_at.setdefault(word, shown.at)
    assert len(final_at) == sum(len(line.words) for line in played.saved), (
        "playing a table shows every Saved line (ADR 143)"
    )
    return shown_at, final_at


def _erased(shown: Iterable[Sequence[Shown]]) -> int:
    """How many of the words a table's Phones `shown`, each Phone's record of what it showed, were later lost (ADR
    143): the most any one Phone's reader lost, as every Phone is sent each line at once, so a Phone loses fewer only
    by looking less often or joining later. A Phone's reader reads every word it shows, line after line in the order
    shown, Live lines' and Saved lines' alike; each time what it shows changes, the words of what it showed before
    that the most words kept in order in what it shows now leave out are lost. So a word that may still change and is
    replaced by another is lost, and one that only becomes final is not, nor one whose Live line gives way to a Saved
    line with the same words; a Live line that ends with words loses them."""
    return max((_lost_by_a_reader(record, _words_read) for record in shown), default=0)


def _voice_changes(shown: Iterable[Sequence[Shown]]) -> tuple[int, float | None]:
    """How often a Saved line's voice changed as a table's Phones `shown` it, each Phone's record of what it showed,
    and how long after the line was first shown its voice last changed, in seconds, or None if no voice changed (ADR
    143): the most changes any one Phone showed, as every Phone is sent each change at once, and the longest wait any
    one Phone showed. A Phone's reader sees a Saved line's voice change each time it shows the line, by its id, in
    another voice than when it last showed it; a line whose voice changes twice between two looks changes once."""
    most = 0
    longest: float | None = None
    for record in shown:
        first_at: dict[int, float] = {}
        voice_of: dict[int, int] = {}
        changes = 0
        for showing in record:
            for line in showing.lines:
                if not isinstance(line, LineSaved):
                    continue
                first_at.setdefault(line.id, showing.at)
                if voice_of.setdefault(line.id, line.voice) != line.voice:
                    voice_of[line.id] = line.voice
                    changes += 1
                    waited = showing.at - first_at[line.id]
                    longest = waited if longest is None else max(longest, waited)
        most = max(most, changes)
    return most, longest


def _lost_by_a_reader(record: Sequence[Shown], read: Callable[[Shown], tuple[str, ...]]) -> int:
    """How many of the words one Phone showed, as its `record` has them and its reader `read` each showing, were
    later lost, as `_erased` says."""
    lost = 0
    for before, now in itertools.pairwise(read(showing) for showing in record):
        lost += len(before) - _most_kept_in_order(before, now)
    return lost


def _words_read(showing: Shown) -> tuple[str, ...]:
    """Every word a Phone's reader reads in what it was `showing`, line after line in the order shown."""
    return tuple(word for line in showing.lines for word in _words_of(line))


def _words_of(line: LineSaved | LiveLine) -> list[str]:
    """Every word a Phone's reader reads in `line`, as shown."""
    return (f"{line.final} {line.provisional}" if isinstance(line, LiveLine) else line.words).split()


def _most_kept_in_order(one: Sequence[str], other: Sequence[str]) -> int:
    """The most words of `one` that `other` holds in the same order: their longest common subsequence's length. Lines
    alike at either end are counted at once, as most of what a Phone shows is Saved lines that never change."""
    alike_at_the_start = 0
    while alike_at_the_start < min(len(one), len(other)) and one[alike_at_the_start] == other[alike_at_the_start]:
        alike_at_the_start += 1
    one, other = one[alike_at_the_start:], other[alike_at_the_start:]
    alike_at_the_end = 0
    while alike_at_the_end < min(len(one), len(other)) and one[-1 - alike_at_the_end] == other[-1 - alike_at_the_end]:
        alike_at_the_end += 1
    one, other = one[: len(one) - alike_at_the_end], other[: len(other) - alike_at_the_end]
    # The longest common subsequence of what is left, row by row of the usual table.
    row = [0] * (len(other) + 1)
    for this in one:
        diagonal = 0
        for column, that in enumerate(other, start=1):
            diagonal, row[column] = row[column], diagonal + 1 if this == that else max(row[column], row[column - 1])
    return alike_at_the_start + alike_at_the_end + row[-1]


# MeetEval's meeteval.wer.tcpwer and meeteval.wer.greedy_tcorcwer for one session, from its own public parts and
# settings, without its refusal past 20 and 10 speakers, which a split Transcript or the Big table passes (ADR 142).


def _tcpwer(said: list[dict[str, Any]], heard: list[dict[str, Any]]) -> tuple[list[tuple[Any, Any]], ErrorRate]:
    """tcpWER of `heard` against `said`, each a session's segments of one word: the person paired with each voice,
    either None when unpaired, and the errors summed over the pairs."""
    people, voices, _, _ = preprocess(
        SegLST(said),
        SegLST(heard),
        keep_keys=("start_time", "end_time", "words", "speaker"),
        remove_empty_segments=False,
        reference_sort="segment",
        hypothesis_sort="segment",
        collar=COLLAR_SECONDS,
        reference_pseudo_word_level_timing="character_based",
        hypothesis_pseudo_word_level_timing="character_based_points",
        segment_representation="word",
    )
    people, voices = people.groupby("speaker"), voices.groupby("speaker")
    pairs = _paired(people, voices)
    nobody = SegLST([])
    errors = combine_error_rates(
        *(_error_rate(people.get(person, nobody), voices.get(voice, nobody)) for person, voice in pairs)
    )
    return pairs, errors


def _paired(people: dict[Any, SegLST], voices: dict[Any, SegLST]) -> list[tuple[Any, Any]]:
    """Each person paired with a voice so the fewest words are wrong over all the pairs, by the time-constrained
    distance tcpWER counts, as MeetEval pairs them; the person or voice None when there are fewer of one than the
    other."""
    side = max(len(people), len(voices))
    padded_people = [*people, *[None] * (side - len(people))]
    padded_voices = [*voices, *[None] * (side - len(voices))]
    nobody = SegLST([])
    distances = np.array(
        [
            [
                time_constrained_siso_levenshtein_distance(people.get(person, nobody), voices.get(voice, nobody))
                for voice in padded_voices
            ]
            for person in padded_people
        ]
    )
    rows, columns = scipy.optimize.linear_sum_assignment(distances)
    return [(padded_people[row], padded_voices[column]) for row, column in zip(rows, columns, strict=True)]


def _error_rate(said: SegLST, heard: SegLST) -> ErrorRate:
    """The errors in one voice's words, `heard`, against one person's, `said`, by the time-constrained distance
    tcpWER counts, as MeetEval counts them."""
    said, heard = said.filter(lambda word: word["words"]), heard.filter(lambda word: word["words"])
    counted = time_constrained_levenshtein_distance_with_alignment(
        said.T["words"], heard.T["words"], said.T["start_time", "end_time"], heard.T["start_time", "end_time"]
    )
    return ErrorRate(
        counted["total"],
        len(said),
        insertions=counted["insertions"],
        deletions=counted["deletions"],
        substitutions=counted["substitutions"],
        reference_self_overlap=None,
        hypothesis_self_overlap=None,
    )


def _greedy_tcorc_wer_errors(said: list[dict[str, Any]], heard: list[dict[str, Any]]) -> int:
    """The errors greedy tcORC-WER counts in `heard` against `said`, each a session's segments of one word."""
    words, streams, _, _ = preprocess(
        SegLST(said),
        SegLST(heard),
        keep_keys=("words", "segment_index", "speaker", "start_time", "end_time"),
        reference_sort="segment",
        hypothesis_sort="segment",
        segment_representation="segment",
        segment_index="segment",
        remove_empty_segments=False,
        convert_to_int=True,
        reference_pseudo_word_level_timing="character_based",
        hypothesis_pseudo_word_level_timing="character_based_points",
        collar=COLLAR_SECONDS,
    )
    streams = streams.groupby("speaker")
    # Zipped as MeetEval zips them, not strictly: an empty segment's words and times can differ in length.
    errors, _ = greedy_time_constrained_combination_matching(
        [list(zip(*word, strict=False)) for word in words.T["words", "start_time", "end_time"]],
        [
            [
                timed
                for timed_words in stream.T["words", "start_time", "end_time"]
                for timed in zip(*timed_words, strict=False)
            ]
            for stream in streams.values()
        ],
        initial_assignment=initialize_assignment(words, streams, initialization="tcp"),
    )
    return int(errors)


class _Spoken(NamedTuple):
    """One word as said or as heard: who said it, or the voice credited with it, its text and when it was said; when a
    Phone first showed it and first showed it final, if any did; and the Answer key's turn it is of, by its place, if it was said."""

    speaker: str
    text: str
    start: float
    end: float
    shown: tuple[float, float] | None = None
    turn: int | None = None


def _segments(words: Iterable[_Spoken]) -> list[dict[str, Any]]:
    """Each word, cleaned up, as one of MeetEval's segments of one session, which MeetEval takes as a dict, with when
    it was said kept beside the timing MeetEval works on, when a Phone first showed it and first showed it final,
    if it was heard, and the Answer key's turn it is of, if it was said; leaving out words cleaned up to
    nothing."""
    segments = []
    for word in words:
        if cleaned := _clean_up(word.text):
            segments.append(
                {
                    "session_id": SESSION,
                    "speaker": word.speaker,
                    "words": cleaned,
                    "start_time": word.start,
                    "end_time": word.end,
                    "said": (word.start, word.end),
                    "shown": word.shown,
                    "turn": word.turn,
                }
            )
    return segments
