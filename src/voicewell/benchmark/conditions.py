"""One benchmark's Clips across the four Conditions of the 2×2, each played from its Stored model outputs
through this checkout's code and scored as the benchmark scores it, by a few players at once, each playing a few Clips at
once. Players can't reach the network, so this process asks the translator for them; a request the translator fails
stops every player, its failure raised."""

import asyncio
import itertools
import multiprocessing
import threading
import warnings
from collections.abc import Awaitable, Callable, Coroutine, Sequence
from concurrent.futures import ThreadPoolExecutor
from contextvars import ContextVar
from dataclasses import dataclass, replace
from datetime import datetime
from multiprocessing.connection import Connection
from pathlib import Path
from typing import Any

from voicewell.benchmark.clips import BenchmarkMaterial, Clip, kept_clips
from voicewell.benchmark.comparison import counted
from voicewell.benchmark.fitting.cross_validation import HeldOutFit, cross_validated, kept_in_results
from voicewell.benchmark.fitting.examples import KeptTrainingExamples
from voicewell.benchmark.fitting.fit import TrainingExamples
from voicewell.benchmark.mac import Mac
from voicewell.benchmark.part import Benchmark, Figures
from voicewell.benchmark.remembered import Remembered
from voicewell.benchmark.scoring import score
from voicewell.benchmark.stopped import Stopped
from voicewell.benchmark.stored_outputs.hand_offs import HAND_OFFS, HandOffs
from voicewell.benchmark.stored_outputs.on_shelf import NEVER_ASKED, StoredModelOutputsOnShelf
from voicewell.benchmark.viewer.clip import viewed_clip, viewed_row
from voicewell.benchmark.viewer.file import VIEWER_FILE, ViewerClip, ViewerFile, written
from voicewell.bubbles.translator import (
    Guess,
    GuessToTranslate,
    ToGuess,
    ToTranslate,
    TranslatedGuess,
    Translation,
    Translator,
)
from voicewell.played_table import Dials, answered_after
from voicewell.settings import Config
from voicewell.transcript import remembering_decoding

# A clip player's seconds per second of audio once warm, 3 at a time on the owner's Mac with Haiku guessing: measured
# 0.027 playing the Test set's 10 Clips in their 4 Conditions, 2,339 s of audio, in 21 s (#958).
_SECONDS_A_PLAYED_SECOND = 0.027
# A run expected past this many seconds is warned of; past 30 s by a little more than a clip player's share. Guessed.
_ABOUT_30_S = 33
# How many windows a run decoded fresh and how many it took from those the Mac remembers, as its results.json keeps
# them: counts, not figures, so never compared as figures.
DECODING = "Decoding"


@dataclass(frozen=True)
class Expected:
    """What playing a run is expected to take: `said`, such as how long it should take, None when it foretells
    nothing, and `warning`, a line to show before it plays when something about it needs saying, such as its being
    slow."""

    said: str | None
    warning: str | None


@dataclass(frozen=True)
class PlayedRun:
    """A run as played: its results, and the files kept beside them, each text by its file's name."""

    results: dict[str, Any]
    beside: dict[str, str]


@dataclass(frozen=True)
class _Played:
    """One Clip as one Condition plays it: the Condition's name, and the Clip as heard there."""

    condition: str
    clip: Clip

    @property
    def name(self) -> str:
        """Its name in the Viewer, alike in every run and unlike any other's: the Clip's, and how many Phones heard it."""
        return f"{self.clip.name}, {counted(len(self.clip.phones), 'phone')}"


@dataclass(frozen=True)
class _ClipPlayed:
    """One Clip as one Condition played it: its figures, as the Viewer shows it, and how many windows were decoded
    fresh and taken from those the Mac remembers, and whether who-spoke-when's hand-off was reused."""

    figures: Figures
    viewed: ViewerClip
    fresh: int
    remembered: int
    reused: bool


@dataclass(frozen=True)
class Conditions:
    """The four Conditions of the 2×2 any benchmark is played in, with: the material holding each Source language's
    Test set; the builds of today's models its Stored model outputs must be heard with; and the checkout whose code
    plays it, which labels who-spoke-when's hand-offs it caches."""

    material: BenchmarkMaterial
    builds: tuple[str, ...]
    code: Path

    def prepared(self, mac: Mac, benchmark: Benchmark[Any], config: Config) -> Expected:
        """Copies `benchmark`'s Clips and their Stored model outputs onto the Mac, and says how long playing `config`
        should take. Raises Stopped for no Test set, or a Clip with no Stored model outputs heard with today's models."""
        clips = self._clips(mac, benchmark)
        StoredModelOutputsOnShelf(mac.shelf, self.builds).copied_every(clips, mac.stored_outputs)
        audio = [played.clip.seconds() for played in _conditions(clips)]
        expected_s = round(playing_seconds(audio, config.how_a_run_plays.players, _SECONDS_A_PLAYED_SECOND))
        said = (
            f"Expected: {round(sum(audio))} s of audio from {counted(len(clips), 'Clip')} in their Conditions, "
            f"about {expected_s} s once warm."
        )
        if expected_s <= _ABOUT_30_S:
            return Expected(said, None)
        return Expected(said, f"This run is expected to take about {expected_s} s, over about 30 s: it plays anyway.")

    def played(self, mac: Mac, benchmark: Benchmark[Any], started: datetime, config: Config) -> PlayedRun:
        """The run of `benchmark` begun at `started`, playing `config`: every Clip played and scored in each Condition,
        with its Viewer file beside. Raises Stopped if one won't replay; if not cross-validated, as Dials.of does."""
        shipped_dials = None if benchmark.cross_validates else Dials.of(config)
        clips = self._clips(mac, benchmark)
        playing = {played.name: played for played in _conditions(clips)}
        stored_outputs = StoredModelOutputsOnShelf(mac.shelf, self.builds)
        fits: dict[str, HeldOutFit] = {}
        cross_validation: dict[str, Any] = {}
        if benchmark.cross_validates:
            examples = self._training_examples(mac, clips, stored_outputs, config)
            fits = cross_validated([each for each, _ in examples], config)
            made = sum(made_now for _, made_now in examples)
            by_play = {name: fits[each.clip.name] for name, each in playing.items()}
            cross_validation = kept_in_results(by_play, made, len(examples) - made)
        decoding = _Decoding(Remembered[bytes](mac.remembered_decoding, "decoded", "key", "words"))
        source = benchmark.source
        benchmark_playing = benchmark.playing(mac)
        # A run of a part not cross-validated keeps each of who-spoke-when's hand-offs as it plays, for the next to reuse.
        hand_offs = HandOffs(mac.hand_offs, self.code, config, reuses=not benchmark.cross_validates)

        async def played(name: str, guesser: Translator) -> _ClipPlayed:
            each = playing[name]
            clip = each.clip
            dials = shipped_dials or Dials.fitted(config, fits[clip.name].decisions.speaker_scorer)
            decoded = _Decoded()
            _DECODED.set(decoded)
            back = await stored_outputs.replayed(
                clip,
                mac.stored_outputs,
                answered_after(benchmark_playing.answered_after_s, guesser),
                (source,),
                benchmark_playing.reader,
                hand_offs,
                dials,
                config.translation,
            )
            if back is None:
                raise Stopped(
                    f"{clip.name} has no Stored model outputs that replay for today's models; it needs hearing again."
                )
            figures = benchmark.figures(clip, back)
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
                () if benchmark_playing.reader is None else back.table.received.get(benchmark_playing.reader[0], ()),
                figures.clauses,
            )
            return _ClipPlayed(figures, viewed, decoded.fresh, decoded.remembered, back.reused)

        # Set before the players are forked, so each plays all its Clips within them.
        with remembering_decoding(decoding), stored_outputs.replaying():
            played_all = played_in_parallel(list(playing), *_workers(config), benchmark_playing.asked, played)
        # Its part's work once all have played, here, as the players are forked; each Clip's scores in the Viewer
        # follow its figures after it.
        figures_after, counts = benchmark_playing.finished([clip_played.figures for clip_played in played_all])
        played_all = [
            _followed(clip_played, figures) for clip_played, figures in zip(played_all, figures_after, strict=True)
        ]
        by_condition: dict[str, list[Any]] = {}
        for each, clip_played in zip(playing.values(), played_all, strict=True):
            by_condition.setdefault(each.condition, []).append(clip_played.figures)
        results = {
            "conditions": [benchmark.condition(condition, clips) for condition, clips in by_condition.items()],
            **counts,
            **cross_validation,
            DECODING: {
                "fresh": sum(clip_played.fresh for clip_played in played_all),
                "remembered": sum(clip_played.remembered for clip_played in played_all),
            },
            HAND_OFFS: {
                "played": sum(not clip_played.reused for clip_played in played_all),
                "reused": sum(clip_played.reused for clip_played in played_all),
            },
        }
        viewer_file = ViewerFile(started.isoformat(), tuple(clip_played.viewed for clip_played in played_all))
        return PlayedRun(results, {VIEWER_FILE: written(viewer_file)})

    def _training_examples(
        self, mac: Mac, clips: tuple[Clip, ...], stored_outputs: StoredModelOutputsOnShelf, config: Config
    ) -> list[tuple[TrainingExamples, bool]]:
        """Each of `clips`' training examples playing `config`, and whether made now rather than reused, made by players
        at once. Raises Stopped, naming it, for a Clip whose Stored model outputs don't replay."""
        kept = KeptTrainingExamples(stored_outputs, mac.stored_outputs, self.code, config)
        by_name = {clip.name: clip for clip in clips}

        async def made(name: str, _: Translator) -> tuple[TrainingExamples, bool]:
            # On a thread of its own, as replaying runs a loop of its own.
            return await asyncio.to_thread(kept.of, by_name[name])

        return played_in_parallel(list(by_name), config.how_a_run_plays.players, 1, NEVER_ASKED, made)

    def _clips(self, mac: Mac, benchmark: Benchmark[Any]) -> tuple[Clip, ...]:
        """Every Clip of `benchmark`'s Source language's Test set. Raises Stopped when it has none."""
        return kept_clips(self.material.test_set(benchmark.source), mac.shelf, mac.local_copies)


def _workers(config: Config) -> tuple[int, int]:
    """How many players `config` plays a run's Clips on, and how many Clips each plays at once."""
    return config.how_a_run_plays.players, config.how_a_run_plays.clips_a_player_plays_at_once


def _followed(played: _ClipPlayed, figures: Figures) -> _ClipPlayed:
    """`played` given `figures`, its scores and Clauses in the Viewer with them."""
    [row] = played.viewed.scores
    viewed = replace(
        played.viewed,
        scores=(viewed_row(figures, row.turns, row.words_said, row.wrong_words),),
        clauses=figures.clauses,
    )
    return replace(played, figures=figures, viewed=viewed)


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


def playing_seconds(lengths: Sequence[float], at_a_time: int, seconds_a_played_second: float) -> float:
    """About how long playing `lengths`, in seconds said, `at_a_time`, takes at `seconds_a_played_second`: as long as
    the busiest player, each playing its share or one whole."""
    return seconds_a_played_second * max(sum(lengths) / at_a_time, max(lengths))


def played_in_parallel[T](
    names: Sequence[str],
    at_a_time: int,
    each_at_once: int,
    guesser: Translator,
    play: Callable[[str, Translator], Coroutine[Any, Any, T]],
) -> list[T]:
    """What `play` gives for each of `names`, in order, on `at_a_time` players each playing up to `each_at_once` at once
    and asking `guesser` through the translator it is handed. Whatever `play` or `guesser` raises is raised at once."""
    context = multiprocessing.get_context("fork")
    ends = [context.Pipe() for _ in range(min(at_a_time, len(names)))]
    # The models' idle worker threads hold no lock a player needs, so copying past them is safe.
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", "This process .* is multi-threaded, use of fork", DeprecationWarning)
        players = [context.Process(target=_player, args=(child, each_at_once, play), daemon=True) for _, child in ends]
        for player in players:
            player.start()
    try:
        played: list[T] = asyncio.run(_served(names, [mine for mine, _ in ends], each_at_once, guesser))
    except BaseException:
        # A player may be waiting on an answer that will never come.
        for player in players:
            player.kill()
        raise
    finally:
        for player in players:
            player.join()
    return played


async def _served[T](
    names: Sequence[str], players: Sequence[Connection], each_at_once: int, guesser: Translator
) -> list[T]:
    """Hands the players names in turn until each plays `each_at_once`, answering each Translation request and guess
    they ask, until every name is played, then tells them they are done. Raises what a player or the translator did."""
    loop = asyncio.get_running_loop()
    waiting = list(reversed(names))
    played: dict[str, T] = {}
    playing: dict[Connection, set[str]] = {player: set() for player in players}
    finished = loop.create_future()
    asking: set[asyncio.Task[None]] = set()

    def next_name(player: Connection) -> None:
        if waiting and len(playing[player]) < each_at_once:
            playing[player].add(waiting[-1])
            player.send(waiting.pop())

    async def answered(player: Connection, number: int, answer: Awaitable[object]) -> None:
        player.send((number, await answer))

    def asks(player: Connection, number: int, answer: Awaitable[object]) -> None:
        task = loop.create_task(answered(player, number, answer))
        asking.add(task)
        task.add_done_callback(settled)

    def settled(task: asyncio.Task[None]) -> None:
        asking.discard(task)
        if not task.cancelled() and (failure := task.exception()) is not None and not finished.done():
            finished.set_exception(failure)

    def heard_from(player: Connection) -> None:
        try:
            said = player.recv()
        except EOFError:
            stopped = ", ".join(sorted(playing[player]))
            said = ("failed", RuntimeError(f"The player of {stopped} stopped without a word."))
        match said:
            case ("translate", int() as number, ToTranslate() as request):
                asks(player, number, guesser.translate(request))
            case ("guess", int() as number, ToGuess() as request):
                asks(player, number, guesser.guess(request))
            case ("translate_guess", int() as number, GuessToTranslate() as request):
                asks(player, number, guesser.translate_guess(request))
            case ("played", str() as name, value):
                playing[player].discard(name)
                played[name] = value
                next_name(player)
                if len(played) == len(names) and not finished.done():
                    finished.set_result(None)
            case ("failed", BaseException() as failure):
                loop.remove_reader(player.fileno())
                if not finished.done():
                    finished.set_exception(failure)
            case _:
                raise AssertionError(f"A player said {said!r}.")

    for player in players:
        loop.add_reader(player.fileno(), heard_from, player)
    # Shared out a name at a time, so the players' loads stay even.
    for _ in range(each_at_once):
        for player in players:
            next_name(player)
    try:
        await finished
    finally:
        for player in players:
            loop.remove_reader(player.fileno())
        for task in asking:
            task.cancel()
        await asyncio.gather(*asking, return_exceptions=True)
    for player in players:
        player.send(None)
    return [played[name] for name in names]


def _player[T](mac: Connection, each_at_once: int, play: Callable[[str, Translator], Coroutine[Any, Any, T]]) -> None:
    """In a player: plays each name it is handed on a thread and loop of its own, up to `each_at_once` at once, saying
    what came of each, and hands each answer the Mac sends to the name that asked, until told it is done."""
    asking = _AskingTheMac(mac)

    def played(name: str) -> None:
        try:
            asking.said(("played", name, asyncio.run(play(name, asking))))
        except BaseException as failure:  # noqa: BLE001 - handed to the Benchmark's own process, which raises it
            asking.said(("failed", failure))

    with ThreadPoolExecutor(each_at_once) as names:
        while (said := mac.recv()) is not None:
            if isinstance(said, str):
                names.submit(played, said)
            else:
                asking.answered(*said)


class _AskingTheMac:
    """A Translator in a player, for every name it plays at once: each Translation request and guess is asked of the
    translator by the Benchmark's own process."""

    def __init__(self, mac: Connection) -> None:
        self._mac = mac
        self._numbers = itertools.count()
        # Each request still unanswered, by its number: the loop that asked, and what its answer is set on.
        self._waiting: dict[int, tuple[asyncio.AbstractEventLoop, asyncio.Future[Any]]] = {}
        self._saying = threading.Lock()

    async def translate(self, request: ToTranslate) -> Translation | None:
        answer: Translation | None = await self._asked("translate", request)
        return answer

    async def guess(self, request: ToGuess) -> Guess | None:
        answer: Guess | None = await self._asked("guess", request)
        return answer

    async def translate_guess(self, request: GuessToTranslate) -> TranslatedGuess | None:
        answer: TranslatedGuess | None = await self._asked("translate_guess", request)
        return answer

    def said(self, saying: object) -> None:
        """Says `saying` to the Benchmark's own process, whole, whichever name's thread says it."""
        with self._saying:
            self._mac.send(saying)

    def answered(self, number: int, answer: object) -> None:
        """The answer to the request numbered `number`, as the Benchmark's own process sends it, handed to its loop."""
        loop, waiting = self._waiting.pop(number)
        loop.call_soon_threadsafe(waiting.set_result, answer)

    async def _asked(self, kind: str, request: object) -> Any:
        loop = asyncio.get_running_loop()
        waiting = loop.create_future()
        with self._saying:
            number = next(self._numbers)
            self._waiting[number] = (loop, waiting)
            self._mac.send((kind, number, request))
        return await waiting
