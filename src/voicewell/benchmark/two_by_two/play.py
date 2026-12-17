"""The 2×2, played as one of the Benchmark's two parts (ADR 179): every Clip of the Source language's Test set played from
its Stored model outputs through this checkout's code, in each Condition; scored by Coverage, Purity and Speaker count
error for the Diarization benchmark, which never translates, or read by a reader Phone in one Translation direction and
scored by Latency, Normalized erasure and the Quality estimate for the Translation benchmark."""

from collections.abc import Callable
from contextvars import ContextVar
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Any, ClassVar

from voicewell.benchmark.two_by_two.hand_offs import HAND_OFFS, HandOffs
from voicewell.benchmark.two_by_two.guessing import GUESS_SECONDS, HaikuRequests, requests_results
from voicewell.benchmark.two_by_two.kept_clips import Clip, kept_clips
from voicewell.benchmark.two_by_two.metrics import (
    DIARIZATION,
    TRANSLATION,
    DiarizationFigures,
    TranslationFigures,
    clip_figures,
    condition_figures,
)
from voicewell.benchmark.two_by_two.players import played_side_by_side
from voicewell.benchmark.two_by_two.quality_estimator import QualityEstimator
from voicewell.benchmark.two_by_two.remembered_estimates import RememberedEstimates
from voicewell.benchmark.two_by_two.scoring import score
from voicewell.benchmark.two_by_two.stored_outputs import NEVER_ASKED, PlayedBack, StoredModelOutputsOnShelf
from voicewell.benchmark.two_by_two.translating import (
    READER,
    TranslationDirection,
    latencies,
    normalized_erasure,
    shown_clauses,
)
from voicewell.benchmark.two_by_two.viewer import viewed_clauses, viewed_clip, viewed_row
from voicewell.benchmark.language_material import BenchmarkMaterial
from voicewell.benchmark.mac import Mac
from voicewell.benchmark.metric import counted
from voicewell.benchmark.played_side import Expected, PlayedSide, playing_seconds
from voicewell.benchmark.remembered import Remembered, kept_replies
from voicewell.benchmark.stopped import Stopped
from voicewell.benchmark.viewer_file import VIEWER_FILE, ViewerClip, ViewerDiarizationSide, written
from voicewell.bubbles.translator import TranslatorRequest, Translator
from voicewell.played_table import answered_after
from voicewell.transcript import remembering_decoding

# The one Source language the Diarization benchmark plays: English alone, until one speaker kept as one Voice works
# there (ADR 0178).
SOURCE_LANGUAGE = "eng_Latn"
# Measured on the owner's 8 GB Mac: 3 at a time took 41 s for 12 clips, 4 at a time 36 s, without more swap (#785).
_AT_A_TIME = 3
# Clips a player plays at once, so the Test set's 20 Clip plays wait on fresh Haiku together: with all fresh on the
# owner's Mac, after played in 472 s taking turns, about 90 s all at once, its longest Clip's Haiku waits (#963).
_EACH_AT_ONCE = 7
# A clip player's seconds per second of audio once warm, 3 at a time on the owner's Mac with Haiku guessing: measured
# 0.027 playing the Test set's 10 Clips in their 4 Conditions, 2,339 s of audio, in 21 s (#958).
_SECONDS_A_PLAYED_SECOND = 0.027
# A side expected past this many seconds is warned of; past 30 s by a little more than a clip player's share. Guessed.
_ABOUT_30_S = 33
# How many windows a side decoded fresh and how many it took from those the Mac remembers, as its results.json keeps
# them: counts, not figures, so never compared as figures.
DECODING = "Decoding"
# How many of the Clauses' forms shown a side estimated fresh and took from those the Mac remembers, as its results.json
# keeps them: counts, not figures.
QUALITY_ESTIMATES = "Quality estimates"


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
class DiarizationBenchmark:
    """The Diarization benchmark's part of the 2×2, in English alone, which never translates, so "…" stay unguessed."""

    name: ClassVar[str] = DIARIZATION
    source: ClassVar[str] = SOURCE_LANGUAGE
    # It measures who-spoke-when itself, so always plays it, never taking a cached hand-off.
    reuses_hand_offs: ClassVar[bool] = False

    @property
    def kept(self) -> dict[str, str]:
        """What a side's results keep of the part it played."""
        return {"part": self.name, "languages": self.source}

    def figures(self, clip: Clip, back: PlayedBack) -> DiarizationFigures:
        """`clip`'s figures as `back` played it."""
        return clip_figures(clip.name, clip.reference, back.table.saved, back.heard)


@dataclass(frozen=True)
class TranslationBenchmark:
    """The Translation benchmark's part of the 2×2: its one Translation direction; the translator, guessing and
    translating as the app does, its replies remembered by each request whole as `sent` says it; and the Quality
    estimator."""

    name: ClassVar[str] = TRANSLATION
    reuses_hand_offs: ClassVar[bool] = True

    direction: TranslationDirection
    translator: Translator
    sent: Callable[[TranslatorRequest], str]
    quality_estimator: QualityEstimator

    @property
    def source(self) -> str:
        """The Source language whose Clips it plays."""
        return self.direction.source

    @property
    def kept(self) -> dict[str, str]:
        """What a side's results keep of the part it played."""
        return {"part": self.name, "languages": self.source, "direction": str(self.direction)}

    def figures(self, clip: Clip, back: PlayedBack) -> TranslationFigures:
        """`clip`'s figures as `back` played it, before Quality estimates."""
        target = self.direction.target
        return TranslationFigures(
            clip.name,
            latencies(back.table, target, GUESS_SECONDS),
            normalized_erasure(back.table, target),
            shown_clauses(back.table, target, GUESS_SECONDS),
        )


@dataclass(frozen=True)
class _ClipPlayed:
    """One Clip as one Condition played it: its figures, as the Viewer shows it, and how many windows were decoded
    fresh and taken from those the Mac remembers, and whether who-spoke-when's hand-off was reused."""

    figures: DiarizationFigures | TranslationFigures
    viewed: ViewerClip
    fresh: int
    remembered: int
    reused: bool


@dataclass(frozen=True)
class TwoByTwo:
    """The 2×2, with: the material holding the Source language's Test set; the builds of today's models its Stored
    model outputs must be heard with; the part of the Benchmark it plays; and the checkout whose code plays it, which
    labels who-spoke-when's hand-offs it caches."""

    # Its name in results and the side command, as every kept side and before code know it.
    name: ClassVar[str] = "diarization"

    material: BenchmarkMaterial
    builds: tuple[str, ...]
    part: DiarizationBenchmark | TranslationBenchmark
    code: Path

    @property
    def kept(self) -> dict[str, str]:
        """What a side's results keep of what it played: its part, its Source language, and any direction."""
        return {"benchmark": self.name, **self.part.kept}

    def prepared(self, mac: Mac) -> Expected:
        """Copies each Clip's audio and Stored model outputs onto the Mac, and says how long playing should take. Raises
        Stopped when English has no Test set, or a Clip has no Stored model outputs heard with today's models."""
        clips = self._clips(mac)
        copied = StoredModelOutputsOnShelf(mac.shelf, self.builds).copied(clips, mac.stored_outputs)
        if unheard := [clip.name for clip in clips if clip.name not in copied]:
            raise Stopped(
                f"{counted(len(unheard), 'Clip')} of the Test set {'have' if len(unheard) > 1 else 'has'} no Stored "
                f"model outputs heard with today's models, so nothing played: make them first with scripts/bench "
                f"make-stored-model-outputs {self.part.source}."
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
        decoding = _Decoding(Remembered[bytes](mac.remembered_decoding, "decoded", "key", "words"))
        part = self.part
        source = part.source
        requests: HaikuRequests | None = None
        reader: tuple[str, str] | None = None
        # Every side keeps who-spoke-when's hand-off as it plays, for the next to reuse if its part may.
        hand_offs = HandOffs(mac.hand_offs, self.code, reuses=part.reuses_hand_offs)
        if isinstance(part, TranslationBenchmark):
            # Kept beside Translation's replies, so before and after share them and the same request gets the same
            # answer.
            requests = HaikuRequests(part.translator, part.sent, kept_replies(mac.remembered_replies))
            # Its Target language is no Source language, unlike in a session, so the reader leaves hearing, and
            # English's word list, as they would be without it.
            reader = (READER, part.direction.target)

        async def played(name: str, guesser: Translator) -> _ClipPlayed:
            each = playing[name]
            clip = each.clip
            decoded = _Decoded()
            _DECODED.set(decoded)
            back = await stored_outputs.replayed(
                clip, mac.stored_outputs, answered_after(GUESS_SECONDS, guesser), (source,), reader, hand_offs
            )
            if back is None:
                raise Stopped(
                    f"{clip.name} has no Stored model outputs that replay for today's models; it needs hearing again."
                )
            figures = part.figures(clip, back)
            scored = score(back.table, clip, source)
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
                back.table.received.get(READER, ()),
                figures.clauses if isinstance(figures, TranslationFigures) else (),
            )
            return _ClipPlayed(figures, viewed, decoded.fresh, decoded.remembered, back.reused)

        # Set before the players are forked, so each plays all its Clips within them. Estimated here, once all have
        # played, as the players are forked and the estimator runs on the graphics chip.
        with remembering_decoding(decoding), stored_outputs.replaying():
            played_all = played_side_by_side(
                list(playing), _AT_A_TIME, _EACH_AT_ONCE, NEVER_ASKED if requests is None else requests, played
            )
        counts: dict[str, Any] = {}
        if isinstance(part, TranslationBenchmark):
            assert requests is not None
            estimating = RememberedEstimates(part.quality_estimator, mac.remembered_estimates)
            played_all = _estimated(played_all, estimating)
            counts = {
                **requests_results(requests),
                QUALITY_ESTIMATES: {"fresh": estimating.fresh, "remembered": estimating.remembered},
            }
        by_condition: dict[str, list[Any]] = {}
        for each, clip_played in zip(playing.values(), played_all, strict=True):
            by_condition.setdefault(each.condition, []).append(clip_played.figures)
        results = {
            "conditions": [condition_figures(condition, clips) for condition, clips in by_condition.items()],
            **counts,
            DECODING: {
                "fresh": sum(clip_played.fresh for clip_played in played_all),
                "remembered": sum(clip_played.remembered for clip_played in played_all),
            },
            HAND_OFFS: {
                "played": sum(not clip_played.reused for clip_played in played_all),
                "reused": sum(clip_played.reused for clip_played in played_all),
            },
        }
        side = ViewerDiarizationSide(run, started.isoformat(), tuple(clip_played.viewed for clip_played in played_all))
        return PlayedSide(results, {VIEWER_FILE: written(side)})

    def _clips(self, mac: Mac) -> tuple[Clip, ...]:
        """Every Clip of the Source language's Test set. Raises Stopped when it has none."""
        return kept_clips(self.material.test_set(self.part.source), mac.shelf, mac.local_copies)


def _estimated(played: list[_ClipPlayed], estimating: RememberedEstimates) -> list[_ClipPlayed]:
    """`played`, each Clause's forms shown given their Quality estimate against its Final words, all at once, and each
    Clip's scores in the Viewer with them."""
    translated: list[tuple[_ClipPlayed, TranslationFigures]] = []
    for clip in played:
        assert isinstance(clip.figures, TranslationFigures), "only the Translation benchmark's Clips are estimated"
        translated.append((clip, clip.figures))
    pairs = [
        pair
        for _, figures in translated
        for clause in figures.clauses
        for pair in ((clause.said, clause.first), (clause.said, clause.final))
    ]
    estimates = iter(estimating.estimates(pairs))
    estimated = []
    for clip, figures in translated:
        clauses = tuple(
            replace(clause, first_estimate=next(estimates), final_estimate=next(estimates))
            for clause in figures.clauses
        )
        figures = replace(figures, clauses=clauses)
        [row] = clip.viewed.scores
        viewed = replace(
            clip.viewed,
            scores=(viewed_row(figures, row.turns, row.words_said, row.wrong_words),),
            clauses=viewed_clauses(clauses),
        )
        estimated.append(replace(clip, figures=figures, viewed=viewed))
    return estimated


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
class _Decoded:
    """How many windows one Clip play decoded fresh, and took from those the Mac remembers."""

    fresh: int = 0
    remembered: int = 0


# The Clip play the running task belongs to, each played in a task of its own: what it has decoded.
_DECODED: ContextVar[_Decoded] = ContextVar("_DECODED")


@dataclass
class _Decoding:
    """Decoding remembered in `kept` by its key, English being the one Source language played, each window counted as
    decoded fresh or remembered by the Clip play decoding it."""

    kept: Remembered[bytes]

    def recall(self, key: str) -> bytes | None:
        found = self.kept.recall(key)
        _DECODED.get().remembered += found is not None
        return found

    def keep(self, key: str, words: bytes) -> None:
        _DECODED.get().fresh += 1
        self.kept.keep(key, words)
