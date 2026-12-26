from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace

from voicewell.benchmark.machine import Machine
from voicewell.benchmark.machine.players import played_in_parallel
from voicewell.benchmark.parts.metric import counted, scores_of
from voicewell.benchmark.parts.part import Benchmark, Figures, ToPlay
from voicewell.benchmark.scoring import score
from voicewell.benchmark.stored_outputs.on_shelf import StoredModelOutputsOnShelf
from voicewell.benchmark.stored_outputs.transcripts import Transcripts
from voicewell.benchmark.test_set import Clip, KeptTestSets
from voicewell.benchmark.viewer.kept import ClipPlay, ViewerClip, ViewerFile, viewed
from voicewell.session.bubbles.translator import Translator
from voicewell.session.config import Config

_SECONDS_A_PLAYED_SECOND = 0.027
_ABOUT_30_S = 33


@dataclass(frozen=True)
class PlayedRun:
    results: Mapping[str, object]
    viewer_file: ViewerFile
    said: tuple[str, ...]


@dataclass(frozen=True)
class Prepared[F: Figures]:
    benchmark: Benchmark[F]
    run: ToPlay
    plays: tuple[ClipPlay, ...]

    def expected(self) -> str:
        audio = [play.clip.seconds() for play in self.plays]
        busiest = max(sum(audio) / self.run.config.how_a_run_plays.players, max(audio))
        expected_s = round(_SECONDS_A_PLAYED_SECOND * busiest)
        said = (
            f"Expected: {round(sum(audio))} s of audio from {counted(len(self.run.clips), 'Clip')} in their Conditions, "
            f"about {expected_s} s once warm."
        )
        if expected_s <= _ABOUT_30_S:
            return said
        return f"{said}\nThis run is expected to take about {expected_s} s, over about 30 s: it plays anyway."

    def played(self) -> PlayedRun:
        config, benchmark, how = self.run.config, self.benchmark, self.run.config.how_a_run_plays
        playing = benchmark.playing(self.run)
        plays = {play.name: play for play in self.plays}

        async def played(name: str, translator: Translator) -> tuple[F, ViewerClip]:
            play = plays[name]
            told = await playing.play(play.clip, translator)
            scored = score(told, play.clip)
            figures = benchmark.figures(play.clip, told, scored)
            return figures, viewed(play, told, scored, config.translation.time_limit_seconds)

        every = played_in_parallel(
            list(plays),
            how.players,
            each_at_once=how.clips_a_player_plays_at_once,
            translator=playing.translator,
            play=played,
        )
        finished = playing.finished([theirs for theirs, _ in every])
        by_condition: dict[str, list[F]] = {}
        for play, theirs in zip(self.plays, finished.figures, strict=True):
            by_condition.setdefault(play.condition, []).append(theirs)
        results = {
            "conditions": [
                {"condition": name, "clips": [clip.written() for clip in clips], **benchmark.condition(clips)}
                for name, clips in by_condition.items()
            ],
            **finished.kept_besides,
        }
        clips = (self._with_figures(clip, theirs) for (_, clip), theirs in zip(every, finished.figures, strict=True))
        return PlayedRun(results, ViewerFile(tuple(clips)), finished.said)

    def _with_figures(self, clip: ViewerClip, figures: F) -> ViewerClip:
        scores = scores_of(figures.written())
        shown = (metric.shown(scores) for metric in self.benchmark.metrics.every)
        return replace(clip, metrics=tuple(each for each in shown if each is not None), clauses=figures.clauses)


def prepared[F: Figures](
    machine: Machine, test_sets: KeptTestSets, benchmark: Benchmark[F], config: Config
) -> Prepared[F]:
    clips = test_sets.clips(benchmark.metrics.identity.source)
    stored_outputs = StoredModelOutputsOnShelf(machine)
    stored_outputs.copy_every(clips)
    run = ToPlay(machine, clips, stored_outputs, Transcripts(machine, stored_outputs), config)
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
