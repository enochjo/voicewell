"""A run's Flags: what each side kept that a reader would notice went wrong, each marked against the other side as new,
still there or fixed. Every rule that makes a Flag is here alone."""

import itertools
from collections import Counter
from collections.abc import Callable, Hashable, Iterator, Sequence
from dataclasses import dataclass

import regex

from voicewell import languages
from voicewell.bench.hearing.wrong_language import given_languages
from voicewell.bench.plan import Languages, clip_said_in
from voicewell.bench.watching_file import (
    Flag,
    FlagKind,
    FlagStatus,
    WatchedClause,
    WatchedClip,
    WatchedReading,
    WatchedHearingSide,
    WatchedTranslationSide,
    WatchingFile,
    WrongWord,
)

# Each kind of word shown wrong, as its Flags are named, in the order Flags at one moment are listed.
_HEARING_KINDS: dict[str, FlagKind] = {"missed": "Missed words", "misheard": "Misheard", "wrong person": "Wrong person"}
_KINDS: list[FlagKind] = [*_HEARING_KINDS.values(), "Voice split", "Wrong language"]

# A reading past this many times its pair's normal length, and past the fewest visible characters, is Haiku explaining.
# The first prototype's 3× and 30 letters for English → Korean: alike on every such Clause kept by 2026-12-15.
_EXPLAINED_PAST_NORMAL = 6
_EXPLAINED_FEWEST_CHARACTERS = 23
# The English Haiku writes for a stretch of speech it didn't hear, never explained however long its reading.
_UNHEARD = "…"
# A Clause whose reading has more than this share of its letters in words copied from its source was left
# untranslated. Guessed as a majority.
_LEFT_UNTRANSLATED_COPIED_SHARE = 0.5
# The Lag, in seconds, past which a Clause was slow to appear. Guessed, as about twice a typical Lag.
_SLOW_TO_APPEAR_PAST_S = 5.0
# The Flags' limits the Watching page colours by, by the name it knows each by.
LIMITS: dict[str, float] = {"SLOW_TO_APPEAR_PAST_S": _SLOW_TO_APPEAR_PAST_S}


# A Translation rule: whether a Clause, as one reader read it, breaks it.
type _Rule = Callable[[WatchedClause, WatchedReading], bool]


def _explained(spoken: str, reading: str) -> _Rule:
    """Whether a Clause said in `spoken` and read in `reading` is Haiku explaining: its reading far longer than that
    pair usually takes, never while the pair's normal length ratio isn't measured yet."""
    normal = languages.normal_length_ratio(spoken, reading)

    def explained(clause: WatchedClause, read: WatchedReading) -> bool:
        source = clause.said.strip()
        return (
            normal is not None
            and source != _UNHEARD
            and languages.visible_characters(read.text)
            > max(_EXPLAINED_PAST_NORMAL * normal * languages.visible_characters(source), _EXPLAINED_FEWEST_CHARACTERS)
        )

    return explained


# The scripts a word of which Flags keep whole while its letters stay in it; a letter of any other is a word alone.
_WORD_SCRIPTS = (
    "Latin",
    "Hangul",
    "Han",
    "Hiragana",
    "Katakana",
    "Cyrillic",
    "Arabic",
    "Devanagari",
    "Bengali",
    "Khmer",
)
# A word as Flags cut it, in any language: a run of letters in one script, marks on them included, so "budget은" is two.
_WORD = regex.compile(
    "|".join(rf"\p{{sc={script}}}[\p{{sc={script}}}\p{{M}}]*" for script in _WORD_SCRIPTS) + r"|\p{L}\p{M}*"
)


def _words(text: str) -> list[str]:
    """`text` cut into its words, folded to one case."""
    return [word.casefold() for word in _WORD.findall(text)]


def _left_untranslated(clause: WatchedClause, reading: WatchedReading) -> bool:
    """Whether most of a Clause's reading's letters lie in words copied from its source, in whatever script: a word
    spelled out letter by letter in the source, as Test meetings write "T_V_", copied whole as "TV"."""
    said = _words(clause.said)
    spelled = ["".join(run) for single, run in itertools.groupby(said, key=lambda word: len(word) == 1) if single]
    source = {*said, *spelled}
    read = _words(reading.text)
    letters = sum(languages.visible_characters(word) for word in read)
    copied = sum(languages.visible_characters(word) for word in read if word in source)
    return copied > _LEFT_UNTRANSLATED_COPIED_SHARE * letters


def _translation_rules(pair: Languages, meaning_strayed_past: float | None) -> dict[FlagKind, _Rule]:
    """Each Translation kind of Flag and its rule for a Clause of `pair`, in the order listed, none on Hearing: Meaning
    strayed past `meaning_strayed_past`, its pair's limit, never while it has none. A Clause may break several."""
    if pair.reading is None:
        return {}
    return {
        "Haiku explained instead of translating": _explained(pair.spoken, pair.reading),
        "Left untranslated": _left_untranslated,
        "Meaning strayed": lambda _, read: (
            meaning_strayed_past is not None and read.meaning_score > meaning_strayed_past
        ),
        "Slow to appear": lambda _, read: read.lag_s > _SLOW_TO_APPEAR_PAST_S,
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


def flagged(
    before: WatchingFile, after: WatchingFile, pair: Languages, meaning_strayed_past: float | None = None
) -> tuple[Flag, ...]:
    """Every Flag of a reading of `pair` whose sides kept `before` and `after`, in the order they happened, matched
    across sides by kind and Answer key turn or Clause; a Translation reading's by that pair's limit."""
    rules = _translation_rules(pair, meaning_strayed_past)
    befores, afters = dict(_found(before, pair, rules)), dict(_found(after, pair, rules))
    showed_before, showed_after = _showed(before, pair), _showed(after, pair)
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
                pair.spoken,
                pair.reading,
                place,
                found.from_s,
                found.to_s,
                found.said,
                showed_before.get((place, where)) if was is None else was.shown,
                showed_after.get((place, where)) if now is None else now.shown,
            )
        )
    kinds = [*_KINDS, *rules]
    return tuple(sorted(flags, key=lambda flag: (places.index(flag.place), flag.from_s, kinds.index(flag.kind))))


def _found(side: WatchingFile, pair: Languages, rules: dict[FlagKind, _Rule]) -> Iterator[tuple[_Key, _Found]]:
    """A side's Flags of `pair` by their keys, a Translation side's by `rules`."""
    match side:
        case WatchedHearingSide():
            yield from _hearing(side, pair)
            yield from _wrong_language(side)
        case WatchedTranslationSide():
            yield from _translation(side, pair, rules)


def _showed(side: WatchingFile, pair: Languages) -> dict[tuple[str, Hashable], str]:
    """What a side of `pair` showed in each place a Flag may be, flagged or not, by its Test clip or stretch and where in
    it: in each Answer key turn, the lines heard over it; for each Clause, its reading."""
    match side:
        case WatchedHearingSide():
            return {
                (clip.name, turn): _lines_over(clip, said.start_s, said.end_s)
                for clip in side.clips
                for turn, said in enumerate(clip.answer_key)
            }
        case WatchedTranslationSide():
            return {place: read.text for place, _, read in _clauses(side, pair)}


def _lines_over(clip: WatchedClip, start_s: float, end_s: float) -> str:
    """Each line `clip` showed heard from `start_s` to `end_s` after its voice; nothing for none."""
    return " · ".join(
        f"{line.voice}: {line.words}" for line in clip.lines if line.start_s < end_s and start_s < line.end_s
    )


def _hearing(side: WatchedHearingSide, played: Languages) -> Iterator[tuple[_Key, _Found]]:
    """A Hearing side's Flags, each by its Test clip, kind and Answer key turn: one for each kind of word shown wrong in
    a turn, a word shown as another person's counted a Voice split when that voice is one of its speaker's two or more."""
    for clip in side.clips:
        # Words of a language scored in characters are its characters, written with no space between; a mixed
        # table's clip is scored in its own language.
        scored_in = languages.scoring_unit(clip_said_in(clip.name, played))
        apart = "" if scored_in is languages.ScoredIn.CHARACTERS else " "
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
                    f"{clip.answer_key[turn].speaker}: {apart.join(word.said for word in said)}",
                    _shown(said, apart),
                ),
            )


def _wrong_language(side: WatchedHearingSide) -> Iterator[tuple[_Key, _Found]]:
    """A Hearing side's Wrong language Flags, each by its Test clip and Answer key turn: one for each turn a Bubble said
    in was given a language other than its speaker's, by the Answer key."""
    for clip in side.clips:
        wrong = {
            given.turn: given.language for given in given_languages(clip.answer_key, clip.intestines) if given.wrong
        }
        for number, language in sorted(wrong.items()):
            turn = clip.answer_key[number]
            yield (
                (clip.name, "Wrong language", number),
                _Found(
                    turn.start_s,
                    turn.end_s,
                    f"{turn.speaker}, in {_language_said(turn.language)}: {turn.said}",
                    f"in {_language_said(language)}: {_lines_over(clip, turn.start_s, turn.end_s)}",
                ),
            )


def _language_said(code: str | None) -> str:
    """A language as a Flag names it: its English name, or "no language spoken here" for a language no Phone spoke."""
    return "no language spoken here" if code is None else languages.english_name(code)


def _shown(words: Sequence[WrongWord], apart: str) -> str:
    """What was shown in place of `words`, each voice's run of them after its name, `apart` between them; nothing for
    words missed."""
    return " · ".join(
        f"{voice}: {apart.join(word.shown for word in run)}"
        for voice, run in itertools.groupby(words, key=lambda word: word.voice)
        if voice is not None
    )


def _translation(
    side: WatchedTranslationSide, pair: Languages, rules: dict[FlagKind, _Rule]
) -> Iterator[tuple[_Key, _Found]]:
    """A Translation side's Flags of `pair`, each by its stretch, kind and Clause: one for each of `rules` a Clause, as
    read in `pair`'s Reading language, breaks."""
    for (place, where), clause, read in _clauses(side, pair):
        for kind, broken in rules.items():
            if broken(clause, read):
                yield (place, kind, where), _Found(clause.said_s, read.shown_s, clause.said, read.text)


def _clauses(
    side: WatchedTranslationSide, pair: Languages
) -> Iterator[tuple[tuple[str, Hashable], WatchedClause, WatchedReading]]:
    """Each Clause of `pair` on a Translation side, and its reading, by its stretch's picker value and where in it, alike
    on both sides: its stretch's place, its words as said, and how many times they were said before in the stretch."""
    for stretch in side.stretches:
        said_before: Counter[str] = Counter()
        for clause in stretch.clauses:
            if clause.spoken != pair.spoken:
                continue
            for read in clause.readings:
                if read.language == pair.reading:
                    yield (
                        (stretch.place, (stretch.to_s, stretch.moments, clause.said, said_before[clause.said])),
                        clause,
                        read,
                    )
            said_before[clause.said] += 1
