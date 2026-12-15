"""The Hearing route: picking whole Test clips said in the plan's language for its Moments, playing each from its Recorded hearing through
this checkout's code, and scoring the picked Moments and the plain turns of the same clips as two rows."""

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
from voicewell.bench.language_material import HEARD_BEFORE_NAMED, BenchMaterial
from voicewell.bench.mac import Mac
from voicewell.bench.remembered import Remembered, kept_replies
from voicewell.bench.plan import PLAIN, PLAIN_ROW, BenchPlan, Picked, PickedFrom
from voicewell.bench.route import Expected, PlayedSide, playing_seconds
from voicewell.bench.stopped import Stopped
from voicewell.bench.watching_file import WATCHING_FILE, WatchedClip, WatchedHearingSide, written
from voicewell.bubbles.translator import Ask, Translator
from voicewell.bubbles.translator.replay import Replay
from voicewell.group_voices import GroupVoices
from voicewell.played_table import answered_after
from voicewell.transcript import remembering_decoding

# Measured on the owner's 8 GB Mac: 3 at a time took 41 s for 12 clips, 4 at a time 36 s, without more swap (#785).
_AT_A_TIME = 3
# A clip player's seconds per second of audio once warm, 3 at a time on the owner's Mac with Haiku guessing: measured
# 0.13 to 0.19 on plans of 6 to 10 Test clips, 0.10 with no guessing (#813).
_SECONDS_A_PLAYED_SECOND = 0.16
# A side expected past this many seconds is warned of; past 30 s by a little more than a clip player's share. Guessed.
_ABOUT_30_S = 33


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
        """The plan's own pick when it still fits; else whole Test clips with a Recorded hearing, most matching Moments
        first, until they number its `moments`. Raises Stopped when its language has no Test clips or Stock is short."""
        clips = self._clips(plan, mac).values()
        matching = {clip.name: plan.carried_by(labels_of(clip)) for clip in clips}
        if (again := plan.picked_again(matching)) is not None:
            return again
        heard = RecordedHearings(mac.shelf, self.builds).kept_of(clips)
        densest = sorted(clips, key=lambda clip: -len(matching[clip.name]))
        chosen: list[Picked] = []
        for clip in (clip for clip in densest if clip.name in heard and matching[clip.name]):
            if sum(len(each.turns) for each in chosen) >= plan.moments:
                break
            chosen.append(Picked(clip.name, matching[clip.name]))
        found = sum(len(each.turns) for each in chosen)
        if found < plan.moments:
            raise Stopped(_short(plan, found, [len(matching[clip.name]) for clip in densest if clip.name not in heard]))
        return tuple(chosen)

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
        hearings = RecordedHearings(mac.shelf, self.builds)
        decoding = Remembered[bytes](mac.remembered_decoding, "decoded", "key", "words")
        # Kept beside Translation's replies, so before and after share them and the same ask gets the same answer.
        asking = Replay(self.guesser, self.sent, kept_replies(mac.remembered_replies))

        def played(name: str, guesser: Translator) -> tuple[ClipScore, WatchedClip]:
            clip = clips[name]
            voices = GroupVoices.kept_in_memory()
            with remembering_decoding(_DecodedAs(decoding, clip.spoken_languages)):
                played = hearings.played_back(
                    clip, mac.recorded_hearings, voices, answered_after(GUESS_SECONDS, guesser)
                )
            if played is None:
                raise Stopped(
                    f"{name} has no Recorded hearing that replays for today's models; it needs hearing again."
                )
            scored = score(played, clip, plan.languages.spoken)
            return scored, watched_clip(clip, played, scored.firsts_by_line, plan.measures, OFFERED)

        both = played_side_by_side([each.name for each in chosen], _AT_A_TIME, asking, played)
        scored = [
            (clips[each.name], score, frozenset(each.turns)) for each, (score, _) in zip(chosen, both, strict=True)
        ]
        rows = [_row(plan.picked_row, [[score.turns[turn] for turn in turns] for _, score, turns in scored], plan)]
        watched = []
        for (clip, clip_score, turns), (_, shown) in zip(scored, both, strict=True):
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
        if plan.plain_beside:
            rows.append(_row(PLAIN_ROW, [_plain(clip, score) for clip, score, _ in scored], plan))
        results = {
            "test_clips": [
                {
                    "name": clip.name,
                    "turns": len(clip.answer_key),
                    "words_said": score.words_said,
                    "wrong_words": score.wrong_words,
                }
                for clip, score, _ in scored
            ],
            "rows": rows,
            **guesses_results(asking),
        }
        watching = WatchedHearingSide(plan.name, started.isoformat(), tuple(watched))
        return PlayedSide(results, {WATCHING_FILE: written(watching)})

    def _clips(self, plan: BenchPlan, mac: Mac) -> dict[str, TestClip]:
        test_clip_set = self.material.test_clip_set(plan.languages.spoken)
        return {clip.name: clip for clip in kept_test_clips(test_clip_set, mac.shelf, mac.local_copies)}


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


@dataclass(frozen=True)
class _DecodedAs:
    """Decoding remembered in `kept` by its key and the spoken languages the words were heard as, so a window heard as
    another language is decoded again. Keys of what was heard before languages were named are kept as they were, so
    what was remembered then is still found."""

    kept: Remembered[bytes]
    spoken_languages: tuple[str, ...]

    def recall(self, key: str) -> bytes | None:
        return self.kept.recall(self._key(key))

    def keep(self, key: str, words: bytes) -> None:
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
