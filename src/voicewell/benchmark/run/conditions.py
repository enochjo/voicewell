"""One benchmark's Clips across the four Conditions of the 2×2, each played by this checkout's code and scored as the benchmark
scores it."""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Any

from voicewell.benchmark.mac import Mac
from voicewell.benchmark.mac.players import played_in_parallel
from voicewell.benchmark.parts.metric import counted
from voicewell.benchmark.parts.part import Benchmark, Figures, ToPlay
from voicewell.benchmark.scoring import score
from voicewell.benchmark.stored_outputs.on_shelf import StoredModelOutputsOnShelf
from voicewell.benchmark.stored_outputs.transcripts import Transcripts
from voicewell.benchmark.test_set import Clip, KeptTestSets
from voicewell.benchmark.viewer.kept import ViewerClip, ViewerFile, viewed
from voicewell.session.bubbles.translator import Translator
from voicewell.session.config import Config

# A clip player's seconds per second of audio once warm, 3 at a time on the owner's Mac with Haiku answering: measured
# 0.027 playing the Test set's 10 Clips in their 4 Conditions, 2,339 s of audio, in 21 s (#958).
_SECONDS_A_PLAYED_SECOND = 0.027
# A run expected past this many seconds is warned of; past 30 s by a little more than a clip player's share. Guessed.
_ABOUT_30_S = 33


@dataclass(frozen=True)
class _ClipPlay:
    """A Clip as one Condition plays it, `clip` being heard by that Condition's Phones alone, under a name alike in every run and
    unlike any other's."""

    condition: str
    name: str
    clip: Clip


@dataclass(frozen=True)
class Prepared:
    """A run of `benchmark` ready to play each of `plays`."""

    benchmark: Benchmark[Any]
    run: ToPlay
    plays: tuple[_ClipPlay, ...]

    def expected(self) -> str:
        """How long playing it should take, in a line, and in a second one if that is long."""
        audio = [play.clip.seconds() for play in self.plays]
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

    def played(self) -> tuple[dict[str, Any], ViewerFile]:
        """Every Clip played and scored in each Condition: the run's results, and its Viewer file. Raises Stopped if a Clip
        won't replay."""
        config, benchmark, how = self.run.config, self.benchmark, self.run.config.how_a_run_plays
        playing = benchmark.playing(self.run)
        plays = {play.name: play for play in self.plays}

        async def played(name: str, translator: Translator) -> tuple[Figures, ViewerClip]:
            play = plays[name]
            clip = play.clip
            told = await playing.play(clip, translator)
            scored = score(told, clip)
            figures: Figures = benchmark.figures(clip, told, scored)
            time_limit = config.translation.time_limit_seconds
            return figures, viewed(clip, play.condition, name, told, scored, time_limit)

        every = played_in_parallel(
            list(plays), how.players, how.clips_a_player_plays_at_once, playing.translator, played
        )
        # The benchmark's own work once all have played is done here, outside the forked players.
        figures, kept_besides = playing.finished([theirs for theirs, _ in every])
        by_condition: dict[str, list[Figures]] = {}
        for play, theirs in zip(self.plays, figures, strict=True):
            by_condition.setdefault(play.condition, []).append(theirs)
        results = {
            "conditions": [
                {"condition": name, "clips": [clip.written() for clip in clips], **benchmark.condition(clips)}
                for name, clips in by_condition.items()
            ],
            **kept_besides,
        }
        return results, ViewerFile(
            tuple(self._with_figures(clip, theirs) for (_, clip), theirs in zip(every, figures, strict=True))
        )

    def _with_figures(self, clip: ViewerClip, figures: Figures) -> ViewerClip:
        written = figures.written()
        shown = (metric.shown(written) for metric in self.benchmark.metrics.every)
        return replace(clip, metrics=tuple(each for each in shown if each is not None), clauses=figures.clauses)


def prepared(mac: Mac, test_sets: KeptTestSets, benchmark: Benchmark[Any], config: Config) -> Prepared:
    """`benchmark` ready to play `config`, its Clips and their Stored model outputs copied onto `mac`. Raises Stopped for no
    Test set, or a Clip with no Stored model outputs heard with today's models."""
    clips = test_sets.clips(benchmark.metrics.identity.source)
    stored_outputs = StoredModelOutputsOnShelf(mac)
    stored_outputs.copy_every(clips)
    run = ToPlay(mac, clips, stored_outputs, Transcripts(mac, stored_outputs), config)
    return Prepared(benchmark, run, _in_every_condition(clips))


def _in_every_condition(clips: Sequence[Clip]) -> tuple[_ClipPlay, ...]:
    """Each of `clips` in each of its Conditions, by its Speakers and then how many Phones hear it, its first alone or all of
    them."""
    plays = []
    for clip in clips:
        speakers = len({turn.speaker for turn in clip.reference})
        for heard in (clip.heard_by_first_phone_alone(), clip):
            phones = counted(len(heard.phones), "phone")
            condition = f"{counted(speakers, 'speaker')} heard by {phones}"
            plays.append((speakers, len(heard.phones), _ClipPlay(condition, f"{clip.name}, {phones}", heard)))
    return tuple(play for _, _, play in sorted(plays, key=lambda each: each[:2]))
