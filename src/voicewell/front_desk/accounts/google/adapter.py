from collections.abc import Callable
from datetime import timedelta

import httpx2
import jwt

from voicewell.front_desk.accounts.google import GoogleAccount
from voicewell.shared.clock import Clock

_PUBLISHED_KEYS = "https://www.googleapis.com/oauth2/v3/certs"
_ISSUERS = ("accounts.google.com", "https://accounts.google.com")
_WAIT_SECONDS = 15
_KEYS_KEPT_FOR = timedelta(hours=1)
_CLOCKS_DIFFER_BY = timedelta(minutes=1)


class GoogleAdapter:
    def __init__(self, client_id: str, clock: Clock, made: Callable[[], httpx2.AsyncBaseTransport]) -> None:
        self.client_id = client_id
        self._clock = clock
        self._made = made
        self._keys: dict[str | None, jwt.PyJWK] = {}
        self._keys_go_stale_at = clock.now()

    async def account(self, id_token: str) -> GoogleAccount | None:
        try:
            key = await self._key(jwt.get_unverified_header(id_token).get("kid"))
            if key is None:
                return None
            said = jwt.decode(
                id_token,
                key,
                algorithms=["RS256"],
                audience=self.client_id,
                issuer=_ISSUERS,
                leeway=_CLOCKS_DIFFER_BY,
                options={"require": ["aud", "iss", "exp", "sub"]},
            )
        except jwt.InvalidTokenError:
            return None
        if said.get("email_verified") is not True:
            return None
        return GoogleAccount(said["sub"], said.get("name", said["email"]), said["email"])

    async def _key(self, key_id: str | None) -> jwt.PyJWK | None:
        if key_id not in self._keys or self._clock.now() >= self._keys_go_stale_at:
            self._keys = await _published_keys(self._made())
            self._keys_go_stale_at = self._clock.now() + _KEYS_KEPT_FOR
        return self._keys.get(key_id)


async def _published_keys(transport: httpx2.AsyncBaseTransport) -> dict[str | None, jwt.PyJWK]:
    async with httpx2.AsyncClient(transport=transport, timeout=_WAIT_SECONDS) as client:
        try:
            response = (await client.get(_PUBLISHED_KEYS)).raise_for_status()
        except httpx2.HTTPError as failed:
            raise ConnectionError("Google didn't give the keys it signs with") from failed
    return {key.key_id: key for key in jwt.PyJWKSet.from_dict(response.json())}
