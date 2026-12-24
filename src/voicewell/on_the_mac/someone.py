"""Someone else in the faked Voicewell, played by code on a phone of their own, as the simulated iPhone is only one person's.
They reach it over the web as the Phone page does, and say the same."""

import asyncio
import secrets
from base64 import b64encode
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING

import httpx2
import websockets

from voicewell.front_desk.groups import Group
from voicewell.front_desk.sessions import OnItsWay, Ready, YourSession
from voicewell.front_desk.website import asks
from voicewell.front_desk.website.asks import Ask
from voicewell.session.phones.messages import (
    TEXT_PATH,
    Arrived,
    Bubble,
    Corrected,
    EndSession,
    FromPhone,
    LanguageChosen,
    SessionEnded,
    ToPhone,
)
from voicewell.shared.wire import read_exactly, written

if TYPE_CHECKING:
    from _typeshed import DataclassInstance

# How long anything is waited for, and between two asks of how a start goes, in seconds. Guessed.
WITHIN = 20
ASKS_AGAIN_AFTER = 0.2


class Someone:
    """One person and their phone, known to the faked Voicewell at `address` as `name`. Signed in, they are who the iPhone is
    when it is opened as `name` too."""

    def __init__(self, address: str, name: str) -> None:
        self._address = address
        self._cookie = {"cookie": f"phone={name}"}
        self._web = httpx2.AsyncClient(base_url=address, headers=self._cookie, timeout=WITHIN)
        self._sign_in = ""

    async def signs_in(self) -> None:
        token = (await self._web.get("/faked/id_token")).text
        shown = await self._asks(asks.SIGN_IN, asks.SignIn(token))
        assert isinstance(shown, asks.AccountShown)
        self._sign_in = shown.sign_in

    async def makes(self, group: str) -> Group:
        made = await self._asks(asks.MAKE_GROUP, asks.MakeGroup(self._sign_in, group))
        assert isinstance(made, asks.GroupMade)
        return made.group

    async def starts(self, group: Group) -> tuple[str, YourSession]:
        """Starts a session for `group`, and answers with its Host key."""
        key = b64encode(secrets.token_bytes(asks.KEY_BYTES)).decode()
        started = await self._asks(asks.START_SESSION, asks.StartSession(self._sign_in, group.id, key))
        assert isinstance(started, YourSession)
        return key, started

    @asynccontextmanager
    async def joins(self, key: str, language: str) -> AsyncIterator["InSession"]:
        """Gets into the session with `key` once it is ready, reading in `language`, and leaves as this ends."""
        while isinstance(on := await self._asks(asks.FOLLOW_START, asks.FollowStart(key)), OnItsWay):  # noqa: ASYNC110  # as a page asks
            await asyncio.sleep(ASKS_AGAIN_AFTER)
        assert isinstance(on, Ready), f"the session can't be joined: {on}"
        address = on.address.replace("http", "ws", 1) + TEXT_PATH
        async with websockets.connect(address, additional_headers=self._cookie) as connection:
            inside = InSession(connection)
            await inside.says(Arrived(key))
            await inside.says(LanguageChosen(language))
            yield inside

    async def _asks[Asked: "DataclassInstance", Answer](self, ask: Ask[Asked, Answer], asked: Asked) -> Answer:
        answer = await self._web.post(ask.path, content=written(asked))
        read = read_exactly(answer.text, ask.answers)
        assert read is not None, f"{ask.path} was answered {answer.status_code} {answer.text}"
        return read


class InSession:
    """Someone's phone in a session, on its text `connection`."""

    def __init__(self, connection: websockets.ClientConnection) -> None:
        self._connection = connection
        self._bubbles: dict[int, str] = {}

    async def says(self, message: FromPhone) -> None:
        await self._connection.send(written(message))

    async def ends_it(self) -> None:
        await self.says(EndSession())

    async def reads(self, words: str) -> None:
        """Waits until a Bubble on it says `words`. Raises TimeoutError when none does."""
        async with asyncio.timeout(WITHIN):
            while not any(words in said for said in self._bubbles.values()):
                await self._told()

    async def sees_it_end(self) -> None:
        """Waits until it is told that the session has ended. Raises TimeoutError when it isn't."""
        async with asyncio.timeout(WITHIN):
            while not isinstance(await self._told(), SessionEnded):
                pass

    async def _told(self) -> ToPhone:
        message = read_exactly(str(await self._connection.recv()), ToPhone)
        assert message is not None, "the session said what no Phone page can read"
        changed = message.bubbles if isinstance(message, Corrected) else (message,)
        for bubble in changed:
            if isinstance(bubble, Bubble):
                self._bubbles[bubble.id] = " ".join((*bubble.final, *bubble.partial))
        return message
