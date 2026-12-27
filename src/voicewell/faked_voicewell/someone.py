import asyncio
import secrets
from array import array
from base64 import b64encode
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass

import httpx2
import websockets

from voicewell.faked_voicewell.bubbles import follow_bubbles
from voicewell.front_desk.groups import Group
from voicewell.front_desk.sessions import OnItsWay, Ready, YourSession
from voicewell.front_desk.website import asks
from voicewell.front_desk.website.asks import Ask, Record
from voicewell.session.hearing.build import RATE
from voicewell.session.phones.messages import (
    AUDIO_PATH,
    TEXT_PATH,
    Arrived,
    Bubble,
    EndSession,
    FromPhone,
    LanguageChosen,
    LetIn,
    SessionEnded,
    TappedToRecord,
    ToPhone,
    sound_sent,
)
from voicewell.shared.clock import Clock
from voicewell.shared.desk_link import GuestKey, HostKey
from voicewell.shared.wire import read_exactly, written

PHONE_COOKIE = "phone"
ID_TOKEN_PATH = "/faked/id_token"
_WITHIN_SECONDS = 20
_ASKS_AGAIN_AFTER_SECONDS = 0.2
_SOUND = 3000


@dataclass(frozen=True)
class Started:
    host_key: HostKey
    guest_key: GuestKey


class Someone:
    def __init__(self, address: str, *, name: str, clock: Clock) -> None:
        self._address = address
        self._clock = clock
        self._cookie = {"cookie": f"{PHONE_COOKIE}={name}"}
        self._web = httpx2.AsyncClient(base_url=address, headers=self._cookie, timeout=_WITHIN_SECONDS)
        self._sign_in = ""

    async def signs_in(self) -> None:
        token = (await self._web.get(ID_TOKEN_PATH)).text
        shown = await self._asks(asks.SIGN_IN, asks.SignIn(token))
        assert isinstance(shown, asks.AccountShown)
        self._sign_in = shown.sign_in

    async def makes(self, group: str) -> Group:
        made = await self._asks(asks.MAKE_GROUP, asks.MakeGroup(self._sign_in, group))
        assert isinstance(made, asks.GroupMade)
        return made.group

    async def starts(self, group: Group) -> Started:
        key = HostKey(b64encode(secrets.token_bytes(asks.KEY_BYTES)).decode())
        started = await self._asks(asks.START_SESSION, asks.StartSession(self._sign_in, group.id, key))
        assert isinstance(started, YourSession)
        return Started(key, started.guest_key)

    async def becomes_a_member(self, guest_key: GuestKey) -> None:
        joined = await self._asks(asks.BECOME_A_MEMBER, asks.BecomeAMember(self._sign_in, guest_key))
        assert isinstance(joined, asks.BecameAMember)

    @asynccontextmanager
    async def joins(self, key: str, *, language: str) -> AsyncGenerator["InSession", None]:
        while isinstance(on := await self._asks(asks.FOLLOW_START, asks.FollowStart(key)), OnItsWay):
            await self._clock.sleep(_ASKS_AGAIN_AFTER_SECONDS)
        assert isinstance(on, Ready), f"the session can't be joined: {on}"
        address = on.address.replace("http", "ws", 1)
        async with websockets.connect(address + TEXT_PATH, additional_headers=self._cookie) as connection:
            await connection.send(written(Arrived(key)))
            let_in = read_exactly(str(await connection.recv()), ToPhone)
            assert isinstance(let_in, LetIn), f"the session told a Phone {let_in} before letting it in"
            audio = websockets.connect(address + AUDIO_PATH, additional_headers=self._cookie)
            inside = InSession(connection, audio, let_in.audio_key)
            await inside.says(LanguageChosen(language))
            yield inside

    async def _asks[Asked: Record, Answer: Record](self, ask: Ask[Asked, Answer], asked: Asked) -> Answer:
        answer = await self._web.post(ask.path, content=written(asked))
        read = read_exactly(answer.text, ask.answers)
        assert read is not None, f"{ask.path} was answered {answer.status_code} {answer.text}"
        return read


class InSession:
    def __init__(self, connection: websockets.ClientConnection, audio: websockets.connect, audio_key: str) -> None:
        self._connection = connection
        self._audio = audio
        self._audio_key = audio_key
        self._bubbles: dict[int, Bubble] = {}
        self.ended = False

    @property
    def bubbles(self) -> tuple[str, ...]:
        return tuple(" ".join((*bubble.final, *bubble.partial)) for bubble in self._bubbles.values())

    async def says(self, message: FromPhone) -> None:
        await self._connection.send(written(message))

    async def hears_at_once(self, seconds: float) -> None:
        async with self._audio as recording:
            await recording.send(written(TappedToRecord(self._audio_key, RATE, 0.0, None)))
            await recording.send(sound_sent(array("h", [_SOUND]) * round(seconds * RATE)))

    async def ends_it(self) -> None:
        await self.says(EndSession())

    async def reads(self, words: str) -> None:
        async with asyncio.timeout(_WITHIN_SECONDS):
            while not any(words in said for said in self.bubbles):
                await self._told()

    async def sees_it_end(self) -> None:
        async with asyncio.timeout(_WITHIN_SECONDS):
            while not self.ended:
                await self._told()

    async def _told(self) -> None:
        message = read_exactly(str(await self._connection.recv()), ToPhone)
        assert message is not None, "the session said what no Phone page can read"
        self.ended = self.ended or isinstance(message, SessionEnded)
        follow_bubbles(self._bubbles, message)
