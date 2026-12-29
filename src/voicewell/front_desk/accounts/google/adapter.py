import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta

import httpx2
import jwt

from voicewell.front_desk.accounts.google import GoogleAccount, NotFromGoogle
from voicewell.shared.clock import Clock
from voicewell.shared.web import Site
from voicewell.shared.wire import read_by_name

_PUBLISHED_KEYS = "https://www.googleapis.com/oauth2/v3"
_ISSUERS = ("accounts.google.com", "https://accounts.google.com")
_ANSWERS_WITHIN = timedelta(seconds=15)
_KEYS_KEPT_FOR = timedelta(hours=1)
_NEW_KEYS_LOOKED_FOR_EVERY = timedelta(minutes=1)
_CLOCKS_DIFFER_BY = timedelta(minutes=1)


@dataclass(frozen=True)
class _Header:
    kid: str | None


@dataclass(frozen=True)
class _Said:
    sub: str
    name: str | None
    email: str
    email_verified: bool


class GoogleAdapter:
    def __init__(self, client_id: str, clock: Clock, made: Callable[[], httpx2.AsyncBaseTransport]) -> None:
        self.client_id = client_id
        self._clock = clock
        self._google = Site(_PUBLISHED_KEYS, made, {}, _ANSWERS_WITHIN)
        self._keys: dict[str | None, jwt.PyJWK] = {}
        self._fetched_at = clock.now() - _KEYS_KEPT_FOR
        self._fetching = asyncio.Lock()

    async def account(self, id_token: str) -> GoogleAccount | NotFromGoogle:
        try:
            key = await self._key(read_by_name(jwt.get_unverified_header(id_token), _Header).kid)
            if key is None:
                return NotFromGoogle()
            said = read_by_name(
                jwt.decode(
                    id_token,
                    key,
                    algorithms=["RS256"],
                    audience=self.client_id,
                    issuer=_ISSUERS,
                    leeway=_CLOCKS_DIFFER_BY,
                    options={"require": ["aud", "iss", "exp", "sub", "email", "email_verified"]},
                ),
                _Said,
            )
        except jwt.InvalidTokenError:
            return NotFromGoogle()
        if not said.email_verified:
            return NotFromGoogle()
        return GoogleAccount(said.sub, name=said.email if said.name is None else said.name, email=said.email)

    async def _key(self, key_id: str | None) -> jwt.PyJWK | None:
        if self._must_fetch_for(key_id):
            async with self._fetching:
                if self._must_fetch_for(key_id):
                    self._keys = await self._published_keys()
                    self._fetched_at = self._clock.now()
        return self._keys.get(key_id)

    def _must_fetch_for(self, key_id: str | None) -> bool:
        kept_for = _KEYS_KEPT_FOR if key_id in self._keys else _NEW_KEYS_LOOKED_FOR_EVERY
        return self._clock.now() >= self._fetched_at + kept_for

    async def _published_keys(self) -> dict[str | None, jwt.PyJWK]:
        published = await self._google.get("/certs", {})
        return {key.key_id: key for key in jwt.PyJWKSet.from_json(published.as_it_came)}
