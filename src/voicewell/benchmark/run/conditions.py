"""One benchmark's Clips across the four Conditions of the 2×2, each played from its Stored model outputs through this
checkout's code and scored as the benchmark scores it."""

import statistics
from contextvars import ContextVar
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Any

from voicewell.benchmark.clips import BenchmarkMaterial, Clip, kept_clips
from voicewell.benchmark.mac import Mac
from voicewell.benchmark.mac.players import played_in_parallel
from voicewell.benchmark.mac.remembered import Remembered
from voicewell.benchmark.parts import Benchmark, Figures, ToPlay
from voicewell.benchmark.parts.metric import counted
from voicewell.benchmark.scoring import ClipScore, score
from voicewell.benchmark.stored_outputs import StoredModelOutputsOnShelf
from voicewell.benchmark.stored_outputs.hand_offs import HAND_OFFS
from voicewell.benchmark.viewer_file import ScoredRow, ShownLine, ViewerClip, ViewerFile, ViewerPhone
from voicewell.played_table import PlayedTable, answered_after
from voicewell.session.bubbles.translator import Translator
from voicewell.session.config import Config
from voicewell.session.transcript import remembering_decoding

# A clip player's seconds per second of audio once warm, 3 at a time on the owner's Mac with Haiku answering: measured
# 0.027 playing the Test set's 10 Clips in their 4 Conditions, 2,339 s of audio, in 21 s (#958).
_SECONDS_A_PLAYED_SECOND = 0.027
# A run expected past this many seconds is warned of; past 30 s by a little more than a clip player's share. Guessed.
_ABOUT_30_S = 33
# How many windows a run decoded fresh and how many it took from those the Mac remembers, as its results.json keeps
# them: counts, not figures, so never compared as figures.
_DECODING = "Decoding"


@dataclass(frozen=True)
class Conditions:
    """The four Conditions of the 2×2 any benchmark is played in, with: the material holding each Source language's
    Test set; the builds of today's models its Stored model outputs must be heard with; and the checkout whose code
    plays it, which labels who-spoke-when's hand-offs it caches."""

    material: BenchmarkMaterial
    builds: tuple[str, ...]
    code: Path

    def prepared(self, mac: Mac, benchmark: Benchmark[Any], config: Config) -> "Prepared":
        """`benchmark` ready to play `config`, its Clips and their Stored model outputs copied onto `mac`. Raises Stopped
        for no Test set, or a Clip with no Stored model outputs heard with today's models."""
        clips = kept_clips(self.material.test_set(benchmark.metrics.identity.source), mac.shelf, mac.local_copies)
        stored_outputs = StoredModelOutputsOnShelf(mac, self.builds)
        stored_outputs.copied_every(clips)
        played = _conditions(clips)
        plays = {name: clip for name, (_, clip) in played.items()}
        named = {name: condition for name, (condition, _) in played.items()}
        return Prepared(benchmark, ToPlay(mac, clips, plays, stored_outputs, self.code, config), named)


@dataclass(frozen=True)
class Prepared:
    """A run of `benchmark` ready to play, `run`; each Clip play's Condition is named by `conditions`."""

    benchmark: Benchmark[Any]
    run: ToPlay
    conditions: dict[str, str]

    def expected(self) -> str:
        """How long playing it should take, in a line, and in a second one if that is long."""
        audio = [clip.seconds() for clip in self.run.plays.values()]
        # As long as the busiest player, each playing its share or one whole.
        busiest = max(sum(audio) / self.run.config.how_a_run_plays.players, max(audio))
        expected_s = round(_SECONDS_A_PLAYED_SECOND * busiest)
        said = (
            f"Expected: {round(sum(audio))} s of audio from {counted(len(self.run.clips), 'Clip')} in their Conditions, "
            f"about {expected_s} s once warm."
        )
        if expected_s <= _ABOUT_30_S:
            return said
        return f"{said}\nThis run is expected to take about {expected_s} s, over about 30 s: it plays anyway."

    def played(self, started: datetime) -> tuple[dict[str, Any], ViewerFile]:
        """The run begun at `started`, every Clip played and scored in each Condition: its results, and its Viewer file.
        Raises Stopped if a Clip won't replay."""
        run, benchmark, how = self.run, self.benchmark, self.run.config.how_a_run_plays
        playing = benchmark.playing(run)

        async def played(name: str, translator: Translator) -> _ClipPlayed:
            clip = run.plays[name]
            decoded = _Decoded()
            _DECODED.set(decoded)
            back = await run.stored_outputs.replayed(
                clip,
                answered_after(playing.answered_after_s, translator),
                playing.reader,
                playing.dials(clip.name),
                run.config.translation,
                playing.hand_offs,
            )
            scored = score(back.table, clip)
            reader = None if playing.reader is None else playing.reader[0]
            viewed = _viewed(clip, name, self.conditions[name], back.table, scored, reader)
            return _ClipPlayed(benchmark.figures(clip, back, scored), scored, viewed, decoded, back.reused)

        # Set before the players are forked, so each plays all its Clips within them.
        with remembering_decoding(_Decoding(Remembered[bytes](run.mac.remembered_decoding, "decoded", "key", "words"))):
            every = played_in_parallel(
                list(run.plays), how.players, how.clips_a_player_plays_at_once, playing.translator, played
            )
        # The benchmark's own work once all have played is done here, outside the forked players.
        figures, kept_besides = playing.finished([clip_play.figures for clip_play in every])
        by_condition: dict[str, list[Figures]] = {}
        for condition, theirs in zip(self.conditions.values(), figures, strict=True):
            by_condition.setdefault(condition, []).append(theirs)
        reused = sum(clip_play.reused for clip_play in every)
        results = {
            "conditions": [
                {"condition": name, "clips": [clip.written() for clip in clips], **benchmark.condition(clips)}
                for name, clips in by_condition.items()
            ],
            **kept_besides,
            _DECODING: {
                "fresh": sum(clip_play.decoded.fresh for clip_play in every),
                "remembered": sum(clip_play.decoded.remembered for clip_play in every),
            },
            HAND_OFFS: {"played": len(every) - reused, "reused": reused},
        }
        viewed = tuple(
            replace(clip_play.viewed, scores=(self._row(clip_play, theirs),), clauses=theirs.clauses)
            for clip_play, theirs in zip(every, figures, strict=True)
        )
        return results, ViewerFile(started.isoformat(), viewed)

    def _row(self, clip_play: "_ClipPlayed", figures: Figures) -> ScoredRow:
        """A Clip's `figures` as the Viewer shows them, beside its Reference turns and its words said and shown wrong."""
        written = figures.written()
        shown = (metric.shown(written) for metric in self.benchmark.metrics.every)
        return ScoredRow(
            written["name"],
            len(clip_play.viewed.reference),
            clip_play.scored.words_said,
            clip_play.scored.wrong_words,
            tuple(metric for metric in shown if metric is not None),
        )


def _conditions(clips: tuple[Clip, ...]) -> dict[str, tuple[str, Clip]]:
    """Each Clip in each of its Conditions, that named first, by its Speakers and then how many Phones hear it, its first
    alone or all of them; by a name alike in every run and unlike any other's."""
    played = []
    for clip in clips:
        speakers = len({turn.speaker for turn in clip.reference})
        for heard in (clip.heard_by_first_phone_alone(), clip):
            phones = counted(len(heard.phones), "phone")
            condition = f"{counted(speakers, 'speaker')} heard by {phones}"
            played.append((speakers, len(heard.phones), f"{clip.name}, {phones}", condition, heard))
    played.sort(key=lambda each: each[:2])
    return {name: (condition, heard) for _, _, name, condition, heard in played}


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


@dataclass(frozen=True)
class _ClipPlayed:
    """One Clip as one Condition played it: its figures; its words as scored; as the Viewer shows it, before its figures;
    what was decoded; and whether who-spoke-when's hand-off was reused."""

    figures: Figures
    scored: ClipScore
    viewed: ViewerClip
    decoded: _Decoded
    reused: bool


def _viewed(
    clip: Clip, name: str, condition: str, played: PlayedTable, scored: ClipScore, reader: str | None
) -> ViewerClip:
    """`clip`, `played` in `condition`, as the Viewer shows it under `name`, with what the Phone named `reader` received,
    None for no such Phone; its scores and Clauses aren't there yet."""
    lines = [
        ShownLine(
            f"voice {line.voice}",
            " ".join(word.text for word in line.words),
            line.words[0].start,
            line.words[-1].end,
            round(statistics.median(firsts), 3) if firsts else None,
        )
        for line, firsts in zip(played.saved, scored.firsts_by_line, strict=True)
    ]
    phones = tuple(
        ViewerPhone(
            phone.clock_offset - phone.taps_at_own_clock,
            1 + phone.drift_ppm / 1e6,
            phone.name,
            str(clip.recording_of(phone)),
            played.received[phone.name],
        )
        for phone in clip.phones
    )
    return ViewerClip(
        condition,
        name,
        phones,
        clip.reference,
        (),
        scored.said_wrong,
        tuple(sorted(lines, key=lambda line: line.start_s)),
        scored.who_is_who,
        played.trace,
        () if reader is None else played.received.get(reader, ()),
        (),
    )
