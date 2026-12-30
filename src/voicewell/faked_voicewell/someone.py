import secrets
from base64 import b64encode
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import timedelta

import httpx2

from voicewell.front_desk.groups import Group
from voicewell.front_desk.sessions import OnItsWay, Ready, YourSession
from voicewell.front_desk.website import asks
from voicewell.front_desk.website.asks import Ask, Record
from voicewell.played_phone import Phone, arrives, over_the_web
from voicewell.shared.clock import Clock
from voicewell.shared.desk_link import GuestKey, HostKey, PageKey
from voicewell.shared.languages import Language
from voicewell.shared.wire import Unreadable, read_exactly, written

PHONE_COOKIE = "phone"
ID_TOKEN_PATH = "/faked/id_token"
_WITHIN_SECONDS = 20
_ASKS_AGAIN_AFTER = timedelta(seconds=0.2)


@dataclass(frozen=True)
class Started:
    host_key: HostKey
    guest_key: GuestKey


class Someone:
    def __init__(self, address: str, *, name: str, clock: Clock) -> None:
        self._clock = clock
        self._cookie = {"cookie": f"{PHONE_COOKIE}={name}"}
        self._web = httpx2.AsyncClient(base_url=address, headers=self._cookie, timeout=_WITHIN_SECONDS)
        self._shown: asks.AccountShown | None = None

    async def signs_in(self) -> None:
        token = (await self._web.get(ID_TOKEN_PATH)).text
        shown = await self._asks(asks.SIGN_IN, asks.SignIn(token))
        assert isinstance(shown, asks.AccountShown)
        self._shown = shown

    @property
    def _account(self) -> asks.AccountShown:
        assert self._shown is not None, "nobody has signed in"
        return self._shown

    async def makes(self, group: str) -> Group:
        made = await self._asks(asks.MAKE_GROUP, asks.MakeGroup(self._account.sign_in, group))
        assert isinstance(made, asks.GroupMade)
        return made.group

    async def starts(self, group: Group) -> Started:
        key = HostKey(b64encode(secrets.token_bytes(asks.KEY_BYTES)).decode())
        started = await self._asks(asks.START_SESSION, asks.StartSession(self._account.sign_in, group.id, key))
        assert isinstance(started, YourSession)
        return Started(key, started.guest_key)

    async def becomes_a_member(self, guest_key: GuestKey) -> None:
        joined = await self._asks(asks.BECOME_A_MEMBER, asks.BecomeAMember(self._account.sign_in, guest_key))
        assert isinstance(joined, asks.BecameAMember)

    @asynccontextmanager
    async def joins(self, key: PageKey, *, language: Language) -> AsyncGenerator[Phone, None]:
        while isinstance(on := await self._asks(asks.FOLLOW_START, asks.FollowStart(key)), OnItsWay):
            await self._clock.sleep(_ASKS_AGAIN_AFTER)
        assert isinstance(on, Ready), f"the session can't be joined: {on}"
        async with arrives(over_the_web(on.address, self._cookie), key=key, language=language) as phone:
            yield phone

    async def _asks[Asked: Record, Answer: Record](self, ask: Ask[Asked, Answer], asked: Asked) -> Answer:
        answer = await self._web.post(ask.path, content=written(asked))
        read = read_exactly(answer.text, ask.answers)
        assert not isinstance(read, Unreadable), f"{ask.path} was answered {answer.status_code} {answer.text}"
        return read
