"""Players: processes forked on the Mac, playing several names at once. A player can't reach the network, so what it asks
of the translator is asked by the Benchmark's own process; whatever fails in either stops every player."""

import asyncio
import itertools
import multiprocessing
import threading
import warnings
from collections.abc import Awaitable, Callable, Coroutine, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from multiprocessing.connection import Connection
from typing import Any

from voicewell.session.bubbles.translator import ToTranslate, Translation, Translator


def played_in_parallel[T](
    names: Sequence[str],
    at_a_time: int,
    each_at_once: int,
    translator: Translator,
    play: Callable[[str, Translator], Coroutine[Any, Any, T]],
) -> list[T]:
    """What `play` gives for each of `names`, in order, on `at_a_time` players each playing up to `each_at_once` at once
    and asking `translator` through the one it is handed. Whatever `play` or `translator` raises is raised at once."""
    context = multiprocessing.get_context("fork")
    ends = [context.Pipe() for _ in range(min(at_a_time, len(names)))]
    # The models' idle worker threads hold no lock a player needs, so copying past them is safe.
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", "This process .* is multi-threaded, use of fork", DeprecationWarning)
        players = [context.Process(target=_player, args=(child, each_at_once, play), daemon=True) for _, child in ends]
        for player in players:
            player.start()
    try:
        played: list[T] = asyncio.run(
            _served(
                names,
                {mine: each.sentinel for (mine, _), each in zip(ends, players, strict=True)},
                each_at_once,
                translator,
            )
        )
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
    names: Sequence[str], players: Mapping[Connection, int], each_at_once: int, translator: Translator
) -> list[T]:
    """Has `players`, each with what can be read once its process is over, play every name, `each_at_once` at most, their
    Translation requests answered. Raises what a player or the translator did, or that a player died."""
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
        match said := player.recv():
            case ("translate", int() as number, ToTranslate() as request):
                asks(player, number, translator.translate(request))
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

    # Seen by its process, as its connection stays open: a player the Mac killed for want of memory would be waited on for good.
    def died(player: Connection) -> None:
        loop.remove_reader(players[player])
        if not finished.done():
            stopped = ", ".join(sorted(playing[player]))
            finished.set_exception(RuntimeError(f"The player of {stopped} stopped without a word."))

    for player, over in players.items():
        loop.add_reader(player.fileno(), heard_from, player)
        loop.add_reader(over, died, player)
    # Shared out a name at a time, so the players' loads stay even.
    for _ in range(each_at_once):
        for player in players:
            next_name(player)
    try:
        await finished
    finally:
        for player, over in players.items():
            loop.remove_reader(player.fileno())
            loop.remove_reader(over)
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
    """A Translator in a player, for every name it plays at once: each Translation request is asked of the translator
    by the Benchmark's own process."""

    def __init__(self, mac: Connection) -> None:
        self._mac = mac
        self._numbers = itertools.count()
        # Each request still waited on, by its number: the loop that asked, and what its answer is set on.
        self._waiting: dict[int, tuple[asyncio.AbstractEventLoop, asyncio.Future[Any]]] = {}
        self._saying = threading.Lock()
        # Held while one is answered or given up. Not the lock above, as whoever says something long waits for the Mac to
        # hear it, and the Mac may be waiting to be heard itself.
        self._answering = threading.Lock()

    async def translate(self, request: ToTranslate) -> Translation | None:
        loop = asyncio.get_running_loop()
        answered = loop.create_future()
        with self._saying:
            number = next(self._numbers)
            self._waiting[number] = (loop, answered)
            self._mac.send(("translate", number, request))
        try:
            answer: Translation | None = await answered
        finally:
            # Given up, as past its time limit, it may be answered once its loop is closed.
            with self._answering:
                del self._waiting[number]
        return answer

    def said(self, saying: object) -> None:
        """Says `saying` to the Benchmark's own process, whole, whichever name's thread says it."""
        with self._saying:
            self._mac.send(saying)

    def answered(self, number: int, answer: object) -> None:
        """The answer to the request numbered `number`, as the Benchmark's own process sends it, handed to its loop; nothing for
        one given up."""
        with self._answering:
            if (asked := self._waiting.get(number)) is not None:
                loop, waiting = asked
                loop.call_soon_threadsafe(_told, waiting, answer)


def _told(waiting: asyncio.Future[Any], answer: object) -> None:
    # It may have been given up a moment ago.
    if not waiting.done():
        waiting.set_result(answer)
