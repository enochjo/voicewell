import asyncio
import itertools
import multiprocessing
import threading
import warnings
from collections.abc import Callable, Coroutine, Mapping, Sequence
from concurrent.futures import Future, ThreadPoolExecutor
from multiprocessing.connection import Connection
from typing import Literal

from voicewell.session.bubbles.translator import ToTranslate, Translation, Translator
from voicewell.shared.clock.stepped import SettlingLoop

type _Play[T] = Callable[[str, Translator], Coroutine[object, None, T]]
type _ToPlayer = str | tuple[int, Translation | None] | None
type _FromPlayer[T] = (
    tuple[Literal["translate"], int, ToTranslate]
    | tuple[Literal["played"], str, T]
    | tuple[Literal["failed"], BaseException]
)
type _Player[T] = Connection[_ToPlayer, _FromPlayer[T]]
type _Parent[T] = Connection[_FromPlayer[T], _ToPlayer]


def played_in_parallel[T](
    names: Sequence[str], at_a_time: int, each_at_once: int, translator: Translator, play: _Play[T]
) -> list[T]:
    context = multiprocessing.get_context("fork")
    ends = [context.Pipe() for _ in range(min(at_a_time, len(names)))]
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", "This process .* is multi-threaded, use of fork", DeprecationWarning)
        players = [context.Process(target=_player, args=(child, each_at_once, play), daemon=True) for _, child in ends]
        for player in players:
            player.start()
    sentinels = {mine: each.sentinel for (mine, _), each in zip(ends, players, strict=True)}

    async def served() -> list[T]:
        return await _Serving[T](names, sentinels, each_at_once, translator).every_played()

    try:
        return asyncio.run(served())
    except BaseException:
        for player in players:
            player.kill()
        raise
    finally:
        for player in players:
            player.join()


class _Serving[T]:
    def __init__(
        self, names: Sequence[str], players: Mapping[_Player[T], int], each_at_once: int, translator: Translator
    ) -> None:
        self._names = names
        self._players = players
        self._each_at_once = each_at_once
        self._translator = translator
        self._loop = asyncio.get_running_loop()
        self._waiting = list(reversed(names))
        self._played: dict[str, T] = {}
        self._playing: dict[_Player[T], set[str]] = {player: set() for player in players}
        self._finished: asyncio.Future[None] = self._loop.create_future()
        self._asking: set[asyncio.Task[None]] = set()

    async def every_played(self) -> list[T]:
        for player, over in self._players.items():
            self._loop.add_reader(player.fileno(), self._heard_from, player)
            self._loop.add_reader(over, self._died, player)
        for _ in range(self._each_at_once):
            for player in self._players:
                self._hand_next_name(player)
        try:
            await self._finished
        finally:
            for player, over in self._players.items():
                self._loop.remove_reader(player.fileno())
                self._loop.remove_reader(over)
            for task in self._asking:
                task.cancel()
            await asyncio.gather(*self._asking, return_exceptions=True)
        for player in self._players:
            player.send(None)
        return [self._played[name] for name in self._names]

    def _hand_next_name(self, player: _Player[T]) -> None:
        if self._waiting and len(self._playing[player]) < self._each_at_once:
            self._playing[player].add(self._waiting[-1])
            player.send(self._waiting.pop())

    def _heard_from(self, player: _Player[T]) -> None:
        match player.recv():
            case ("translate", number, request):
                task = self._loop.create_task(self._answer(player, number, request))
                self._asking.add(task)
                task.add_done_callback(self._settled)
            case ("played", name, value):
                self._playing[player].discard(name)
                self._played[name] = value
                self._hand_next_name(player)
                if len(self._played) == len(self._names) and not self._finished.done():
                    self._finished.set_result(None)
            case ("failed", failure):
                self._loop.remove_reader(player.fileno())
                self._fail(failure)

    async def _answer(self, player: _Player[T], number: int, request: ToTranslate) -> None:
        player.send((number, await self._translator.translate(request)))

    def _settled(self, task: asyncio.Task[None]) -> None:
        self._asking.discard(task)
        if not task.cancelled() and (failure := task.exception()) is not None:
            self._fail(failure)

    def _died(self, player: _Player[T]) -> None:
        self._loop.remove_reader(self._players[player])
        stopped = ", ".join(sorted(self._playing[player]))
        self._fail(RuntimeError(f"The player of {stopped} stopped without a word."))

    def _fail(self, failure: BaseException) -> None:
        if not self._finished.done():
            self._finished.set_exception(failure)


def _player[T](parent: _Parent[T], each_at_once: int, play: _Play[T]) -> None:
    asking = _AskingTheParent(parent)

    def played(name: str) -> None:
        asking.said(("played", name, asyncio.run(play(name, asking), loop_factory=SettlingLoop)))

    def tell_if_failed(playing: Future[None]) -> None:
        if (failure := playing.exception()) is not None:
            asking.said(("failed", failure))

    with ThreadPoolExecutor(each_at_once) as names:
        while (said := parent.recv()) is not None:
            if isinstance(said, str):
                names.submit(played, said).add_done_callback(tell_if_failed)
            else:
                asking.answered(*said)


class _AskingTheParent[T]:
    def __init__(self, parent: _Parent[T]) -> None:
        self._parent = parent
        self._numbers = itertools.count()
        self._waiting: dict[int, Future[Translation | None]] = {}
        self._saying = threading.Lock()

    async def translate(self, request: ToTranslate) -> Translation | None:
        answered: Future[Translation | None] = Future()
        with self._saying:
            number = next(self._numbers)
            self._waiting[number] = answered
            self._parent.send(("translate", number, request))
        return await asyncio.wrap_future(answered)

    def said(self, saying: _FromPlayer[T]) -> None:
        with self._saying:
            self._parent.send(saying)

    def answered(self, number: int, answer: Translation | None) -> None:
        asked = self._waiting.pop(number)
        if asked.set_running_or_notify_cancel():
            asked.set_result(answer)
