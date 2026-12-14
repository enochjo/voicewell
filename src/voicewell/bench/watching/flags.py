"""A run's Flags: what each side kept that a reader would notice went wrong, each marked against the other side as new,
still there or fixed. Every rule that makes a Flag is here alone."""

import itertools
from collections import Counter
from collections.abc import Callable, Hashable, Iterator, Sequence
from dataclasses import dataclass

from voicewell.bench.watching_file import (
    Flag,
    FlagKind,
    FlagStatus,
    WatchedClause,
    WatchedClip,
    WatchedHearingSide,
    WatchedTranslationSide,
    WatchingFile,
    WrongWord,
)

# Each kind of word shown wrong, as its Flags are named, in the order Flags at one moment are listed.
_HEARING_KINDS: dict[str, FlagKind] = {"missed": "Missed words", "misheard": "Misheard", "wrong person": "Wrong person"}
_KINDS: list[FlagKind] = [*_HEARING_KINDS.values(), "Voice split"]

# A Clause whose Korean runs past this many times its English, and past the fewest letters below, is Haiku explaining
# instead of translating. Both from the first Watching prototype; they catch 3 Clauses of the names-as-spelled run.
_EXPLAINED_LENGTH_RATIO = 3
_EXPLAINED_FEWEST_LETTERS = 30
# The English Haiku writes for a stretch of speech it didn't hear, never explained however long the Korean.
_UNHEARD = "…"
# A Clause whose Korean has more than this share of its letters Latin was left in English. Guessed as a majority.
_LEFT_IN_ENGLISH_LATIN_SHARE = 0.5
# The Meaning score past which a Clause's Korean says something else. Guessed from the names-as-spelled run, where a
# score past 5 read as a different meaning.
_MEANING_STRAYED_PAST = 5.0
# The Lag, in seconds, past which a Clause was slow to appear. Guessed, as about twice a typical Lag.
_SLOW_TO_APPEAR_PAST_S = 5.0
# The Flags' limits the Watching page colours by, by the name it knows each by.
LIMITS: dict[str, float] = {
    "MEANING_STRAYED_PAST": _MEANING_STRAYED_PAST,
    "SLOW_TO_APPEAR_PAST_S": _SLOW_TO_APPEAR_PAST_S,
}


def _explained(clause: WatchedClause) -> bool:
    english = clause.english.strip()
    return english != _UNHEARD and len(clause.korean) > max(
        _EXPLAINED_LENGTH_RATIO * len(english), _EXPLAINED_FEWEST_LETTERS
    )


def _left_in_english(clause: WatchedClause) -> bool:
    letters = [letter for letter in clause.korean if letter.isalpha()]
    latin = [letter for letter in letters if letter.isascii()]
    return len(latin) > _LEFT_IN_ENGLISH_LATIN_SHARE * len(letters)


# Each Translation kind of Flag and its rule, in the order Flags of one Clause are listed. A Clause may break several.
_TRANSLATION_RULES: dict[FlagKind, Callable[[WatchedClause], bool]] = {
    "Haiku explained instead of translating": _explained,
    "Left in English": _left_in_english,
    "Meaning strayed": lambda clause: clause.meaning_score > _MEANING_STRAYED_PAST,
    "Slow to appear": lambda clause: clause.lag_s > _SLOW_TO_APPEAR_PAST_S,
}


@dataclass(frozen=True)
class _Found:
    """One side's Flag before it is matched with the other side's: when, what was said, and what was shown instead."""

    from_s: float
    to_s: float
    said: str
    shown: str


# A Flag's key, alike on both sides when it is the same Flag: its place's picker value, its kind, and where in it.
type _Key = tuple[str, FlagKind, Hashable]


def flagged(before: WatchingFile, after: WatchingFile) -> tuple[Flag, ...]:
    """Every Flag of a run whose sides kept `before` and `after`, in the order they happened, one side's matched to
    the other's when of one kind in the same Test clip's same Answer key turn, or the same stretch's same Clause."""
    befores, afters = dict(_found(before)), dict(_found(after))
    showed_before, showed_after = _showed(before), _showed(after)
    places = list(dict.fromkeys(place for place, _ in (*showed_after, *showed_before)))
    flags = []
    for key in dict.fromkeys([*afters, *befores]):
        place, kind, where = key
        was, now = befores.get(key), afters.get(key)
        found = now or was
        assert found is not None, "a Flag is found on one side at least"
        status: FlagStatus = "still there" if was and now else "new" if now else "fixed"
        flags.append(
            Flag(
                kind,
                status,
                place,
                found.from_s,
                found.to_s,
                found.said,
                showed_before.get((place, where)) if was is None else was.shown,
                showed_after.get((place, where)) if now is None else now.shown,
            )
        )
    kinds = [*_KINDS, *_TRANSLATION_RULES]
    return tuple(sorted(flags, key=lambda flag: (places.index(flag.place), flag.from_s, kinds.index(flag.kind))))


def _found(side: WatchingFile) -> Iterator[tuple[_Key, _Found]]:
    """A side's Flags by their keys."""
    match side:
        case WatchedHearingSide():
            yield from _hearing(side)
        case WatchedTranslationSide():
            yield from _translation(side)


def _showed(side: WatchingFile) -> dict[tuple[str, Hashable], str]:
    """What a side showed in each place a Flag may be, flagged or not, by its Test clip or stretch and where in it: in
    each Answer key turn, the lines heard over it; for each Clause, its Korean."""
    match side:
        case WatchedHearingSide():
            return {
                (clip.name, turn): _lines_over(clip, said.start_s, said.end_s)
                for clip in side.clips
                for turn, said in enumerate(clip.answer_key)
            }
        case WatchedTranslationSide():
            return {place: clause.korean for place, clause in _clauses(side)}


def _lines_over(clip: WatchedClip, start_s: float, end_s: float) -> str:
    """Each line `clip` showed heard from `start_s` to `end_s` after its voice; nothing for none."""
    return " · ".join(
        f"{line.voice}: {line.words}" for line in clip.lines if line.start_s < end_s and start_s < line.end_s
    )


def _hearing(side: WatchedHearingSide) -> Iterator[tuple[_Key, _Found]]:
    """A Hearing side's Flags, each by its Test clip, kind and Answer key turn: one for each kind of word shown wrong in
    a turn, a word shown as another person's counted a Voice split when that voice is one of its speaker's two or more."""
    for clip in side.clips:
        split = {(whose.speaker, voice) for whose in clip.who_is_who if len(whose.voices) > 1 for voice in whose.voices}
        found: dict[tuple[int, FlagKind], list[WrongWord]] = {}
        for word in clip.wrong_words:
            split_off = word.kind == "wrong person" and (clip.answer_key[word.turn].speaker, word.voice) in split
            found.setdefault((word.turn, "Voice split" if split_off else _HEARING_KINDS[word.kind]), []).append(word)
        for (turn, kind), said in sorted(found.items(), key=lambda each: (each[0][0], _KINDS.index(each[0][1]))):
            yield (
                (clip.name, kind, turn),
                _Found(
                    said[0].start_s,
                    said[-1].end_s,
                    f"{clip.answer_key[turn].speaker}: {' '.join(word.said for word in said)}",
                    _shown(said),
                ),
            )


def _shown(words: Sequence[WrongWord]) -> str:
    """What was shown in place of `words`, each voice's run of them after its name; nothing for words missed."""
    return " · ".join(
        f"{voice}: {' '.join(word.shown for word in run)}"
        for voice, run in itertools.groupby(words, key=lambda word: word.voice)
        if voice is not None
    )


def _translation(side: WatchedTranslationSide) -> Iterator[tuple[_Key, _Found]]:
    """A Translation side's Flags, each by its stretch, kind and Clause: one for each rule a Clause breaks."""
    for (place, where), clause in _clauses(side):
        for kind, broken in _TRANSLATION_RULES.items():
            if broken(clause):
                yield (
                    (place, kind, where),
                    _Found(clause.said_s, clause.shown_s, clause.english, clause.korean),
                )


def _clauses(side: WatchedTranslationSide) -> Iterator[tuple[tuple[str, Hashable], WatchedClause]]:
    """Each Clause of a Translation side by its stretch's picker value and where in it, alike on both sides: its
    stretch's place, its English, and how many times that English was said before it in the stretch."""
    for stretch in side.stretches:
        said_before: Counter[str] = Counter()
        for clause in stretch.clauses:
            yield (stretch.place, (stretch.to_s, stretch.moments, clause.english, said_before[clause.english])), clause
            said_before[clause.english] += 1
