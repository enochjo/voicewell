"""The Hearing route: picking whole Test clips said in the plan's language for its Moments, playing each from its Recorded hearing through
this checkout's code, and scoring the picked Moments and the plain turns of the same clips as two rows. A mixed table
plays each of its languages' own Test clips with all of them its Spoken languages, its rows kept apart by language."""

import hashlib
import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Any, ClassVar

from voicewell.bench.hearing.guessing import GUESS_SECONDS, guesses_results
from voicewell.bench.hearing.labels import labels_of
from voicewell.bench.hearing.measures import OFFERED
from voicewell.bench.hearing.players import played_side_by_side
from voicewell.bench.hearing.recorded_hearings import RecordedHearings
from voicewell.bench.hearing.scoring import ClipScore, TurnScore, score
from voicewell.bench.hearing.clip_set import TestClip, kept_test_clips
from voicewell.bench.hearing.watching import watched_clip, watched_row
from voicewell.bench.hearing.wrong_language import given_languages, wrong_language_results
from voicewell.bench.language_material import HEARD_BEFORE_NAMED, BenchMaterial
from voicewell.bench.mac import Mac
from voicewell.bench.remembered import Remembered, kept_replies
from voicewell.bench.plan import (
    PLAIN,
    PLAIN_ROW,
    BenchPlan,
    Picked,
    PickedFrom,
    clip_said_in,
    table_clip_named,
)
from voicewell.bench.route import Expected, PlayedSide, playing_seconds
from voicewell.bench.stopped import Stopped
from voicewell.bench.watching_file import WATCHING_FILE, WatchedClip, WatchedHearingSide, written
from voicewell.bubbles.translator import Ask, Translator
from voicewell.bubbles.translator.replay import Replay
from voicewell.played_table import answered_after
from voicewell.transcript import remembering_decoding

# Measured on the owner's 8 GB Mac: 3 at a time took 41 s for 12 clips, 4 at a time 36 s, without more swap (#785).
_AT_A_TIME = 3
# A clip player's seconds per second of audio once warm, 3 at a time on the owner's Mac with Haiku guessing: measured
# 0.13 to 0.19 on plans of 6 to 10 Test clips, 0.10 with no guessing (#813).
_SECONDS_A_PLAYED_SECOND = 0.16
# A side expected past this many seconds is warned of; past 30 s by a little more than a clip player's share. Guessed.
_ABOUT_30_S = 33
# How many windows a side decoded fresh and how many it took from those the Mac remembers, as its results.json keeps
# them: counts, not figures, so never compared as figures.
DECODING = "Decoding"


@dataclass(frozen=True)
class Hearing:
    """The Hearing route, playing with: the Bench material, holding the Test clip set of each spoken language it
    picks from, the builds of today's models a Recorded
    hearing must have been heard with to be played, and the translator guessing each "…" as the app does, its replies
    remembered on the Mac by each ask whole as `sent` says it."""

    name: ClassVar[str] = "hearing"
    picked_from: ClassVar[PickedFrom] = PickedFrom("Test clip", "Answer key order")
    # A side replays its Test clips' Recorded hearings.
    replays_recordings: ClassVar[bool] = True

    material: BenchMaterial
    builds: tuple[str, ...]
    guesser: Translator
    sent: Callable[[Ask], str]

    def picked(self, plan: BenchPlan, mac: Mac) -> tuple[Picked, ...]:
        """The plan's own pick when it still fits; else whole Test clips with a Recorded hearing, densest first, to its
        `moments` in each language of its table. Raises Stopped when a language has no Test clips or Stock is short."""
        clips = self._clips(plan, mac)
        matching = {clip.name: plan.carried_by(labels_of(clip)) for clip in clips.values()}
        if (again := plan.picked_again(matching)) is not None:
            return again
        heard = RecordedHearings(mac.shelf, self.builds).kept_of(clips.values())
        return tuple(
            each
            for code in self.material.test_clip_sets(plan.languages)
            for each in _densest(
                plan, [clip for clip in clips.values() if _said_in(clip, plan) == code], matching, heard
            )
        )

    def prepared(self, plan: BenchPlan, chosen: Sequence[Picked], mac: Mac) -> Expected:
        """Copies onto the Mac each picked Test clip's audio and every Recorded hearing of it it lacks, so playing them
        fetches nothing; and what playing them is expected to take, warning when over about 30 s."""
        clips = self._clips(plan, mac)
        playing = [clips[each.name] for each in chosen]
        RecordedHearings(mac.shelf, self.builds).copied(playing, mac.recorded_hearings)
        audio = [clip.seconds() for clip in playing]
        side = round(playing_seconds(audio, _AT_A_TIME, _SECONDS_A_PLAYED_SECOND))
        said = (
            f"Expected: {round(sum(audio))} s of audio from {len(audio)} Test clip{'s' * (len(audio) != 1)} played "
            f"whole, about {side} s a side once warm."
        )
        if side <= _ABOUT_30_S:
            return Expected(said, None)
        return Expected(
            said,
            f"This side is expected to take about {side} s, over about 30 s: it plays anyway. Fewer Test clips play "
            "quicker.",
        )

    def repeats(self, plan: BenchPlan) -> int:
        """Once: replayed Recorded hearings, with Haiku's guesses remembered and each given one fixed wait, read the
        same each time."""
        return 1

    def lacked_by(self, material: BenchMaterial, plan: BenchPlan, chosen: Sequence[Picked], mac: Mac) -> bool:
        """Whether a Test clip set `material` names lacks a picked Test clip, as one made before a situation was added
        does."""
        held = replace(self, material=material)._clips(plan, mac)
        return any(each.name not in held for each in chosen)

    def unheard(self, plan: BenchPlan, chosen: Sequence[Picked], mac: Mac) -> list[str]:
        """Each picked Test clip with no Recorded hearing heard with this code's models, kept or copied onto the Mac;
        those kept but not yet copied are copied."""
        clips = self._clips(plan, mac)
        playing = [clips[each.name] for each in chosen]
        copied = RecordedHearings(mac.shelf, self.builds).copied(playing, mac.recorded_hearings)
        return [clip.name for clip in playing if clip.name not in copied]

    def played(self, plan: BenchPlan, chosen: Sequence[Picked], mac: Mac, started: datetime) -> PlayedSide:
        """Each picked Test clip played whole from its Recorded hearing, Haiku's guesses remembered, and scored whole:
        results by clip and row, how Haiku was asked, and its Watching file beside. Raises Stopped if one won't replay."""
        clips = self._clips(plan, mac)
        spoken = tuple(plan.languages.codes)
        hearings = RecordedHearings(mac.shelf, self.builds)
        decoding = Remembered[bytes](mac.remembered_decoding, "decoded", "key", "words")
        # Kept beside Translation's replies, so before and after share them and the same ask gets the same answer.
        asking = Replay(self.guesser, self.sent, kept_replies(mac.remembered_replies))

        def played(name: str, guesser: Translator) -> tuple[ClipScore, WatchedClip, tuple[int, int]]:
            clip = clips[name]
            # Guesses are turned into words with the plan's Spoken languages, remembered apart from those of any other.
            decoded = _DecodedAs(decoding, spoken)
            with remembering_decoding(decoded):
                played = hearings.played_back(
                    clip, mac.recorded_hearings, answered_after(GUESS_SECONDS, guesser), spoken
                )
            if played is None:
                raise Stopped(
                    f"{name} has no Recorded hearing that replays for today's models; it needs hearing again."
                )
            scored = score(played, clip, _said_in(clip, plan))
            return (
                scored,
                watched_clip(clip, played, scored.firsts_by_line, plan.measures, OFFERED),
                (
                    decoded.fresh,
                    decoded.remembered,
                ),
            )

        both = played_side_by_side([each.name for each in chosen], _AT_A_TIME, asking, played)
        scored = [
            (clips[each.name], score, frozenset(each.turns)) for each, (score, _, _) in zip(chosen, both, strict=True)
        ]
        # A mixed table's rows are each language's own, as words and characters are never counted together.
        mixed = plan.languages.mixed
        rows = []
        # A language of the table with no Test clips yet is heard as spoken, but has no clips of its own to score.
        for code in [code for code in spoken if any(_said_in(clip, plan) == code for clip, _, _ in scored)]:
            of = [each for each in scored if _said_in(each[0], plan) == code]
            said_in = {"language": code} if mixed else {}
            rows.append(
                _row(plan.picked_row, [[score.turns[turn] for turn in turns] for _, score, turns in of], plan) | said_in
            )
            if plan.plain_beside:
                rows.append(_row(PLAIN_ROW, [_plain(clip, score) for clip, score, _ in of], plan) | said_in)
        watched = []
        for (clip, clip_score, turns), (_, shown, _) in zip(scored, both, strict=True):
            own = [_row(plan.picked_row, [[clip_score.turns[turn] for turn in sorted(turns)]], plan)]
            if plan.plain_beside:
                own.append(_row(PLAIN_ROW, [_plain(clip, clip_score)], plan))
            watched.append(
                replace(
                    shown,
                    scores=tuple(watched_row(row, plan.measures, OFFERED) for row in own),
                    wrong_words=clip_score.said_wrong,
                    who_is_who=clip_score.who_is_who,
                )
            )
        results = {
            "test_clips": [
                {
                    "name": clip.name,
                    "turns": len(clip.answer_key),
                    "words_said": score.words_said,
                    "wrong_words": score.wrong_words,
                }
                | ({"language": _said_in(clip, plan)} if mixed else {})
                for clip, score, _ in scored
            ],
            "rows": rows,
            **guesses_results(asking),
            DECODING: {
                "fresh": sum(fresh for _, _, (fresh, _) in both),
                "remembered": sum(remembered for _, _, (_, remembered) in both),
            },
            **wrong_language_results(
                [given for clip in watched for given in given_languages(clip.answer_key, clip.intestines)]
            ),
        }
        watching = WatchedHearingSide(plan.name, started.isoformat(), tuple(watched))
        return PlayedSide(results, {WATCHING_FILE: written(watching)})

    def _clips(self, plan: BenchPlan, mac: Mac) -> dict[str, TestClip]:
        """Every Test clip the plan's table may play, by its name: a mixed table's named after their language too, as
        two languages' sets may name a clip alike."""
        sets = self.material.test_clip_sets(plan.languages)
        return {
            clip.name: clip
            for code, fingerprint in sets.items()
            for kept in kept_test_clips(fingerprint, mac.shelf, mac.local_copies)
            for clip in [replace(kept, name=table_clip_named(code, kept.name)) if plan.languages.mixed else kept]
        }


def _densest(
    plan: BenchPlan, clips: Sequence[TestClip], matching: dict[str, tuple[int, ...]], heard: frozenset[str]
) -> list[Picked]:
    """Whole Test clips of `clips` with a Recorded hearing, most `matching` Moments first, until they number the plan's
    `moments`. Raises Stopped when the Stock is short."""
    densest = sorted(clips, key=lambda clip: -len(matching[clip.name]))
    chosen: list[Picked] = []
    for clip in (clip for clip in densest if clip.name in heard and matching[clip.name]):
        if sum(len(each.turns) for each in chosen) >= plan.moments:
            break
        chosen.append(Picked(clip.name, matching[clip.name]))
    found = sum(len(each.turns) for each in chosen)
    if found < plan.moments:
        raise Stopped(_short(plan, found, [len(matching[clip.name]) for clip in densest if clip.name not in heard]))
    return chosen


def _said_in(clip: TestClip, plan: BenchPlan) -> str:
    """The language `clip`, played by `plan`'s table, was said in: that whose Test clip set it is from."""
    return clip_said_in(clip.name, plan.languages)


def _plain(clip: TestClip, score: ClipScore) -> list[TurnScore]:
    return [score.turns[number] for number, labels in enumerate(labels_of(clip)) if PLAIN in labels]


def _row(name: str, by_clip: Sequence[Sequence[TurnScore]], plan: BenchPlan) -> dict[str, Any]:
    """Every figure is the row's turns, `by_clip`, pooled across its clips; limits sit beside them as facts."""
    turns = [turn for clip in by_clip for turn in clip]
    row: dict[str, Any] = {
        "row": name,
        "turns": len(turns),
        "words_said": sum(turn.words_said for turn in turns),
        "wrong_words": sum(turn.wrong_words for turn in turns),
        "saved_lines": sum(turn.saved_lines for turn in turns),
        "saved_words": sum(turn.saved_words for turn in turns),
        "saved_characters": sum(turn.saved_characters for turn in turns),
    }
    return row | plan.measures_shown(OFFERED, by_clip)


@dataclass
class _DecodedAs:
    """Decoding remembered in `kept` by its key and the spoken languages the words were heard as, so a window heard as
    another language is decoded again. Keys of what was heard before languages were named are kept as they were, so
    what was remembered then is still found. `fresh` and `remembered` count the windows decoded each way."""

    kept: Remembered[bytes]
    spoken_languages: tuple[str, ...]
    fresh: int = 0
    remembered: int = 0

    def recall(self, key: str) -> bytes | None:
        found = self.kept.recall(self._key(key))
        self.remembered += found is not None
        return found

    def keep(self, key: str, words: bytes) -> None:
        self.fresh += 1
        self.kept.keep(self._key(key), words)

    def _key(self, key: str) -> str:
        if self.spoken_languages == HEARD_BEFORE_NAMED:
            return key
        return hashlib.sha256(json.dumps([key, sorted(self.spoken_languages)]).encode()).hexdigest()


def _short(plan: BenchPlan, found: int, unheard: list[int]) -> str:
    """One line: how many Moments the Stock holds, and how many unheard Test clips, densest first, would make up."""
    carrying = f"Only {found} Moments in the Stock carry {' + '.join(plan.labels)}, short of {plan.moments}"
    more = found
    for count, moments in enumerate(unheard, start=1):
        more += moments
        if more >= plan.moments:
            return f"{carrying}; hearing {count} more Test clips would make {plan.moments}."
    return f"{carrying}; even hearing every Test clip would give only {more}."
