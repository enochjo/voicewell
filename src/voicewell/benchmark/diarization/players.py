"""Clip players: Clips played a few at a time, each player starting at once with nothing to load. Players can't
reach the network on the Mac, so every guess they need is asked of the guesser by this process."""

import asyncio
import itertools
import multiprocessing
import warnings
from collections.abc import Callable, Sequence
from multiprocessing.connection import Connection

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
    names: Sequence[str], at_a_time: int, guesser: Translator, play: Callable[[str, Translator], T]
) -> list[T]:
    """What `play` gives for each of `names`, in order, each played by one of `at_a_time` players asking `guesser`
    through the translator it is handed. Whatever `play` raises is raised here."""
    context = multiprocessing.get_context("fork")
    ends = [context.Pipe() for _ in range(min(at_a_time, len(names)))]
    # The models' idle worker threads hold no lock a player needs, so copying past them is safe.
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", "This process .* is multi-threaded, use of fork", DeprecationWarning)
        players = [context.Process(target=_player, args=(child, play), daemon=True) for _, child in ends]
        for player in players:
            player.start()
    try:
        return asyncio.run(_served(names, [mine for mine, _ in ends], guesser))
    finally:
        for player in players:
            player.kill()
            player.join()


async def _served[T](names: Sequence[str], players: Sequence[Connection], guesser: Translator) -> list[T]:
    """Hands each player its next name, and answers each guess it asks, until every name is played."""
    loop = asyncio.get_running_loop()
    waiting = list(reversed(names))
    played: dict[str, T] = {}
    playing: dict[Connection, str] = {}
    finished = loop.create_future()
    asking: set[asyncio.Task[None]] = set()

    def next_name(player: Connection) -> None:
        if waiting:
            playing[player] = waiting.pop()
            player.send(playing[player])

    async def guessed(player: Connection, number: int, asked: ToGuess) -> None:
        player.send((number, await guesser.guess(asked)))

    def heard_from(player: Connection) -> None:
        try:
            said = player.recv()
        except EOFError:
            said = ("failed", RuntimeError(f"The player of {playing.get(player)} stopped without a word."))
        match said:
            case ("guess", int() as number, ToGuess() as asked):
                task = loop.create_task(guessed(player, number, asked))
                asking.add(task)
                task.add_done_callback(asking.discard)
            case ("played", value):
                played[playing.pop(player)] = value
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
        next_name(player)
    try:
        await finished
    finally:
        for player in players:
            loop.remove_reader(player.fileno())
    return [played[name] for name in names]


def _player[T](mac: Connection, play: Callable[[str, Translator], T]) -> None:
    """In a player: plays each name it is handed, saying what came of it, until killed."""
    asking = _AskingTheMac(mac)
    while True:
        name = mac.recv()
        try:
            mac.send(("played", play(name, asking)))
        except Exception as failure:  # noqa: BLE001 - handed to the Benchmark's own process, which raises it
            mac.send(("failed", failure))


class _AskingTheMac:
    """A Translator in a player: each guess is asked of the guesser by the Benchmark's own process."""

    def __init__(self, mac: Connection) -> None:
        self._mac = mac
        self._numbers = itertools.count()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._waiting: dict[int, asyncio.Future[Guess | None]] = {}

    async def translate(self, asked: ToTranslate) -> Translation | None:
        raise AssertionError(f'Read as heard, a translation of "{asked.speech}" was asked for.')

    async def guess(self, asked: ToGuess) -> Guess | None:
        loop = asyncio.get_running_loop()
        # Each clip plays on a loop of its own, so answers are read on the loop asking.
        if self._loop is not loop:
            self._loop = loop
            loop.add_reader(self._mac.fileno(), self._answered)
        number = next(self._numbers)
        self._waiting[number] = loop.create_future()
        self._mac.send(("guess", number, asked))
        return await self._waiting[number]

    async def translate_guess(self, asked: GuessToTranslate) -> TranslatedGuess | None:
        raise AssertionError(f'Read as heard, a guess in "{asked.speech}" was asked to be put into a Reading language.')

    def _answered(self) -> None:
        number, answer = self._mac.recv()
        self._waiting.pop(number).set_result(answer)
