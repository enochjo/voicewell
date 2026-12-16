"""The Diarization benchmark: every Clip of English's Test set played whole from its Stored model outputs through this
checkout's code, in each of its Conditions, heard by all its Phones and by its first Phone alone, and scored by
Coverage, Purity and Speaker count error. It takes no plan: every run plays the same."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import ClassVar

from voicewell.benchmark.diarization.guessing import GUESS_SECONDS, guesses_results
from voicewell.benchmark.diarization.kept_clips import Clip, kept_clips
from voicewell.benchmark.diarization.metrics import ClipFigures, clip_figures, condition_figures
from voicewell.benchmark.diarization.players import played_side_by_side
from voicewell.benchmark.diarization.scoring import score
from voicewell.benchmark.diarization.stored_outputs import StoredModelOutputsOnShelf
from voicewell.benchmark.diarization.viewer import viewed_clip, viewed_row
from voicewell.benchmark.language_material import BenchmarkMaterial
from voicewell.benchmark.mac import Mac
from voicewell.benchmark.metric import counted
from voicewell.benchmark.planned_benchmark import Expected, PlayedSide, playing_seconds
from voicewell.benchmark.remembered import Remembered, kept_replies
from voicewell.benchmark.stopped import Stopped
from voicewell.benchmark.viewer_file import VIEWER_FILE, ViewerClip, ViewerDiarizationSide, written
from voicewell.bubbles.translator import Ask, Translator
from voicewell.bubbles.translator.replay import Replay
from voicewell.played_table import answered_after
from voicewell.transcript import remembering_decoding

# The one spoken language it plays: English alone, until one speaker kept as one Voice works there (ADR 0178).
SPOKEN = "eng_Latn"
# Measured on the owner's 8 GB Mac: 3 at a time took 41 s for 12 clips, 4 at a time 36 s, without more swap (#785).
_AT_A_TIME = 3
# A clip player's seconds per second of audio once warm, 3 at a time on the owner's Mac with Haiku guessing: measured
# 0.027 playing the Test set's 10 Clips in their 4 Conditions, 2,339 s of audio, in 21 s (#958).
_SECONDS_A_PLAYED_SECOND = 0.027
# A side expected past this many seconds is warned of; past 30 s by a little more than a clip player's share. Guessed.
_ABOUT_30_S = 33
# How many windows a side decoded fresh and how many it took from those the Mac remembers, as its results.json keeps
# them: counts, not figures, so never compared as figures.
DECODING = "Decoding"


@dataclass(frozen=True)
class _Played:
    """One Clip as one Condition plays it: the Condition's name, and the Clip as heard there."""

    condition: str
    clip: Clip

    @property
    def name(self) -> str:
        """Its name in the Viewer, alike on both sides and unlike any other's: the Clip's, and how many Phones heard it."""
        return f"{self.clip.name}, {counted(len(self.clip.phones), 'phone')}"


@dataclass(frozen=True)
class _ClipPlayed:
    """One Clip as one Condition played it: its figures, as the Viewer shows it, and how many windows were decoded
    fresh and taken from those the Mac remembers."""

    figures: ClipFigures
    viewed: ViewerClip
    fresh: int
    remembered: int


@dataclass(frozen=True)
class Diarization:
    """The Diarization benchmark, playing with: the Benchmark's material, holding English's Test set; the builds of
    today's models Stored model outputs must have been heard with to be played; and the translator guessing each "…"
    as the app does, its replies remembered on the Mac by each ask whole as `sent` says it."""

    name: ClassVar[str] = "diarization"

    material: BenchmarkMaterial
    builds: tuple[str, ...]
    guesser: Translator
    sent: Callable[[Ask], str]

    def prepared(self, mac: Mac) -> Expected:
        """Copies each Clip's audio and Stored model outputs onto the Mac, and says how long playing should take. Raises
        Stopped when English has no Test set, or a Clip has no Stored model outputs heard with today's models."""
        clips = self._clips(mac)
        copied = StoredModelOutputsOnShelf(mac.shelf, self.builds).copied(clips, mac.stored_outputs)
        if unheard := [clip.name for clip in clips if clip.name not in copied]:
            raise Stopped(
                f"{counted(len(unheard), 'Clip')} of the Test set {'have' if len(unheard) > 1 else 'has'} no Stored "
                f"model outputs heard with today's models, so nothing played: make them first with scripts/bench "
                f"make-stored-model-outputs {SPOKEN}."
            )
        audio = [played.clip.seconds() for played in _conditions(clips)]
        side = round(playing_seconds(audio, _AT_A_TIME, _SECONDS_A_PLAYED_SECOND))
        said = (
            f"Expected: {round(sum(audio))} s of audio from {counted(len(clips), 'Clip')} in their Conditions, "
            f"about {side} s a side once warm."
        )
        if side <= _ABOUT_30_S:
            return Expected(said, None)
        return Expected(said, f"This side is expected to take about {side} s, over about 30 s: it plays anyway.")

    def played(self, mac: Mac, run: str, started: datetime) -> PlayedSide:
        """A side of the run `run`, begun at `started`: every Clip played and scored in each Condition, with its Viewer
        file beside. Raises Stopped if one won't replay."""
        playing = {played.name: played for played in _conditions(self._clips(mac))}
        stored_outputs = StoredModelOutputsOnShelf(mac.shelf, self.builds)
        decoding = Remembered[bytes](mac.remembered_decoding, "decoded", "key", "words")
        # Kept beside Translation's replies, so before and after share them and the same ask gets the same answer.
        asking = Replay(self.guesser, self.sent, kept_replies(mac.remembered_replies))

        def played(name: str, guesser: Translator) -> _ClipPlayed:
            each = playing[name]
            clip = each.clip
            decoded = _Decoding(decoding)
            with remembering_decoding(decoded):
                back = stored_outputs.played_back(
                    clip, mac.stored_outputs, answered_after(GUESS_SECONDS, guesser), (SPOKEN,)
                )
            if back is None:
                raise Stopped(
                    f"{clip.name} has no Stored model outputs that replay for today's models; it needs hearing again."
                )
            figures = clip_figures(clip.name, clip.reference, back.table.saved, back.heard)
            scored = score(back.table, clip, SPOKEN)
            row = viewed_row(figures, len(clip.reference), scored.words_said, scored.wrong_words)
            viewed = viewed_clip(
                clip,
                name,
                each.condition,
                back.table,
                row,
                scored.said_wrong,
                scored.firsts_by_line,
                scored.who_is_who,
            )
            return _ClipPlayed(figures, viewed, decoded.fresh, decoded.remembered)

        both = played_side_by_side(list(playing), _AT_A_TIME, asking, played)
        by_condition: dict[str, list[ClipFigures]] = {}
        for each, clip_played in zip(playing.values(), both, strict=True):
            by_condition.setdefault(each.condition, []).append(clip_played.figures)
        results = {
            "conditions": [condition_figures(condition, clips) for condition, clips in by_condition.items()],
            **guesses_results(asking),
            DECODING: {
                "fresh": sum(clip_played.fresh for clip_played in both),
                "remembered": sum(clip_played.remembered for clip_played in both),
            },
        }
        side = ViewerDiarizationSide(run, started.isoformat(), tuple(clip_played.viewed for clip_played in both))
        return PlayedSide(results, {VIEWER_FILE: written(side)})

    def _clips(self, mac: Mac) -> tuple[Clip, ...]:
        """Every Clip of English's Test set. Raises Stopped when it has none."""
        return kept_clips(self.material.test_set(SPOKEN), mac.shelf, mac.local_copies)


def _conditions(clips: tuple[Clip, ...]) -> list[_Played]:
    """Each Clip in each of its Conditions, by its Speakers and then how many Phones hear it: by its first Phone
    alone, then by all of them."""
    played = []
    for clip in clips:
        speakers = len({turn.speaker for turn in clip.reference})
        for heard in (clip.heard_by_first_phone_alone(), clip):
            condition = f"{counted(speakers, 'speaker')} heard by {counted(len(heard.phones), 'phone')}"
            played.append((speakers, len(heard.phones), _Played(condition, heard)))
    return [each for _, _, each in sorted(played, key=lambda played: played[:2])]


@dataclass
class _Decoding:
    """Decoding remembered in `kept` by its key, English being the one spoken language played. `fresh` and
    `remembered` count the windows decoded each way."""

    kept: Remembered[bytes]
    fresh: int = 0
    remembered: int = 0

    def recall(self, key: str) -> bytes | None:
        found = self.kept.recall(key)
        self.remembered += found is not None
        return found

    def keep(self, key: str, words: bytes) -> None:
        self.fresh += 1
        self.kept.keep(key, words)
