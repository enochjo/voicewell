import secrets
from base64 import b64encode
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass

import httpx2

from voicewell.front_desk.faked import buy_form
from voicewell.front_desk.website import asks
from voicewell.hosting import page_asks
from voicewell.hosting.groups import Group
from voicewell.hosting.page_asks import HOST_LINK_MARK, Ask, Hosting, OnItsWay, Ready, Record, SignInMark
from voicewell.played_phone import Phone, arrives, over_the_web
from voicewell.shared.clock import Clock
from voicewell.shared.desk_link import GuestKey, HostKey, SessionKey
from voicewell.shared.languages import LanguageCode
from voicewell.shared.wire import read_exactly, written

PHONE_COOKIE = "phone"
ID_TOKEN_PATH = "/faked/id_token"
_WITHIN_SECONDS = 20
_ASKS_AGAIN_AFTER_SECONDS = 0.2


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
        self._sign_in = SignInMark("")

    async def signs_in(self) -> None:
        token = (await self._web.get(ID_TOKEN_PATH)).text
        shown = await self._asks(asks.SIGN_IN, asks.SignIn(token))
        assert isinstance(shown, page_asks.AccountShown)
        self._sign_in = shown.sign_in

    def opens_the_host_link(self, link: str) -> None:
        self._sign_in = SignInMark(link.partition(f"#{HOST_LINK_MARK}=")[2])

    async def makes(self, group: str) -> Group:
        made = await self._asks(page_asks.MAKE_GROUP, page_asks.MakeGroup(self._sign_in, group))
        assert isinstance(made, page_asks.GroupMade)
        return made.group

    async def starts(self, group: Group) -> Started:
        key = HostKey(b64encode(secrets.token_bytes(page_asks.KEY_BYTES)).decode())
        started = await self._asks(page_asks.START_SESSION, page_asks.StartSession(self._sign_in, group.id, key, None))
        assert isinstance(started, Hosting)
        return Started(key, started.guest_key)

    async def becomes_a_member(self, guest_key: GuestKey) -> None:
        joined = await self._asks(asks.BECOME_A_MEMBER, asks.BecomeAMember(self._sign_in, guest_key))
        assert isinstance(joined, asks.BecameAMember)

    @asynccontextmanager
    async def joins(self, key: SessionKey, *, language: LanguageCode) -> AsyncGenerator[Phone, None]:
        while isinstance(on := await self._asks(page_asks.FOLLOW_START, page_asks.FollowStart(key)), OnItsWay):
            await self._clock.sleep(_ASKS_AGAIN_AFTER_SECONDS)
        assert isinstance(on, Ready), f"the session can't be joined: {on}"
        async with arrives(over_the_web(on.address, self._cookie), key=key, language=language) as phone:
            yield phone

    async def ends(self, started: Started) -> None:
        await self._asks(page_asks.END_OR_CANCEL, page_asks.EndOrCancel(started.host_key))
        while await self._asks(asks.SEE_RECEIPT, asks.SeeReceipt(started.host_key)) == asks.NoReceiptYet():
            await self._clock.sleep(_ASKS_AGAIN_AFTER_SECONDS)

    async def opens_checkout(self, offer: int) -> str:
        opened = await self._web.post(asks.BUY_PATH, content=buy_form(self._sign_in, offer))
        return opened.headers["location"]

    async def _asks[Asked: Record, Answer: Record](self, ask: Ask[Asked, Answer], asked: Asked) -> Answer:
        answer = await self._web.post(ask.path, content=written(asked))
        read = read_exactly(answer.text, ask.answers)
        assert read is not None, f"{ask.path} was answered {answer.status_code} {answer.text}"
        return read
