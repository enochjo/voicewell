from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace

from voicewell.benchmark.machine import Machine
from voicewell.benchmark.machine.players import played_in_parallel
from voicewell.benchmark.parts.part import Benchmark, Figures, Metrics, ToPlay
from voicewell.benchmark.run.results import KeptClip, KeptCondition
from voicewell.benchmark.said import counted
from voicewell.benchmark.scoring import score
from voicewell.benchmark.stored_outputs.transcripts import every_copied
from voicewell.benchmark.test_set import Clip, KeptTestSets
from voicewell.benchmark.viewer.kept import ClipPlay, ViewerClip, ViewerFile, viewed
from voicewell.session.bubbles.translator import Translator
from voicewell.session.config import Config

_SECONDS_A_PLAYED_SECOND = 0.027


@dataclass(frozen=True)
class PlayedRun:
    metrics: Metrics
    conditions: tuple[KeptCondition, ...]
    kept_besides: Mapping[str, object]
    viewer_file: ViewerFile
    said: tuple[str, ...]


@dataclass(frozen=True)
class _PlayedClip[Unfinished]:
    figures: Unfinished
    viewed: ViewerClip


@dataclass(frozen=True)
class Prepared[Unfinished, F: Figures]:
    benchmark: Benchmark[Unfinished, F]
    run: ToPlay
    plays: tuple[ClipPlay, ...]

    def expected(self) -> str:
        audio = [play.clip.seconds() for play in self.plays]
        busiest = max(sum(audio) / self.run.config.how_a_run_plays.players, *audio)
        expected_s = round(_SECONDS_A_PLAYED_SECOND * busiest)
        return (
            f"Expected: {round(sum(audio))} s of audio from {counted(len(self.run.clips), 'Clip')} in their Conditions, "
            f"about {expected_s} s once warm."
        )

    def played(self) -> PlayedRun:
        benchmark, how = self.benchmark, self.run.config.how_a_run_plays
        playing = benchmark.playing(self.run)
        plays = {play.name: play for play in self.plays}

        async def played(name: str, translator: Translator) -> _PlayedClip[Unfinished]:
            play = plays[name]
            told = await playing.play(play.clip, translator)
            scored = score(told, play.clip)
            return _PlayedClip(benchmark.figures(play.clip, told, scored), viewed(play, told, scored))

        every = played_in_parallel(
            list(plays),
            how.players,
            each_at_once=how.clips_a_player_plays_at_once,
            translator=playing.translator,
            play=played,
        )
        finished = playing.finished([clip.figures for clip in every])
        by_condition: dict[str, list[F]] = {}
        for play, theirs in zip(self.plays, finished.figures, strict=True):
            by_condition.setdefault(play.condition, []).append(theirs)
        conditions = tuple(
            KeptCondition(name, benchmark.condition(clips), tuple(KeptClip(clip.name, clip.scores) for clip in clips))
            for name, clips in by_condition.items()
        )
        clips = (self._with_figures(clip.viewed, theirs) for clip, theirs in zip(every, finished.figures, strict=True))
        return PlayedRun(benchmark.metrics, conditions, finished.kept_besides, ViewerFile(tuple(clips)), finished.said)

    def _with_figures(self, clip: ViewerClip, figures: F) -> ViewerClip:
        shown = (metric.shown(figures.scores) for metric in self.benchmark.metrics.every)
        return replace(clip, metrics=tuple(each for each in shown if each is not None), clauses=figures.clauses)


def prepared[Unfinished, F: Figures](
    machine: Machine, test_sets: KeptTestSets, benchmark: Benchmark[Unfinished, F], *, config: Config
) -> Prepared[Unfinished, F]:
    clips = test_sets.clips(benchmark.metrics.identity.source)
    transcripts = every_copied(machine, clips)
    run = ToPlay(machine, clips, transcripts.stored_outputs, transcripts, config)
    return Prepared(benchmark, run, _in_every_condition(clips))


def _in_every_condition(clips: Sequence[Clip]) -> tuple[ClipPlay, ...]:
    plays = []
    for clip in clips:
        speakers = len({turn.speaker for turn in clip.reference})
        for heard in (clip.heard_by_first_phone_alone(), clip):
            phones = counted(len(heard.phones), "phone")
            condition = f"{counted(speakers, 'speaker')} heard by {phones}"
            plays.append((speakers, len(heard.phones), ClipPlay(condition, f"{clip.name}, {phones}", heard)))
    return tuple(play for _, _, play in sorted(plays, key=lambda each: each[:2]))
