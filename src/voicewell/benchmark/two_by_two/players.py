"""Clip players: Clips played a few players at a time, each player starting at once with nothing to load and playing a
few Clips at once, each on a thread and loop of its own, so a Clip waiting on Haiku holds none of the others up.
Players can't reach the network on the Mac, so every Translation request and guess they need is asked of the translator
by this process. A Translation request or guess the translator fails stops every player at once, its failure raised."""

import asyncio
import itertools
import multiprocessing
import threading
import warnings
from collections.abc import Awaitable, Callable, Coroutine, Sequence
from concurrent.futures import ThreadPoolExecutor
from multiprocessing.connection import Connection
from typing import Any

from voicewell.bubbles.translator import (
    Guess,
    GuessToTranslate,
    ToGuess,
    ToTranslate,
    TranslatedGuess,
    Translation,
    Translator,
)


def played_side_by_side[T](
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
