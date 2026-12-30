from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta

import httpx2

from voicewell.gpus import SESSIONS
from voicewell.shared.desk_link import SESSION_PORT
from voicewell.shared.keys import Key
from voicewell.shared.web import Json, NoAnswer, Site, key_header
from voicewell.shared.wire import read_answer

_API = "https://api.cloudflare.com/client/v4"
_CLOUDFLARE_ANSWERS_WITHIN = timedelta(seconds=30)
_NOT_REACHED = (530, 502)
_REACHED_WITHIN = timedelta(seconds=5)


@dataclass(frozen=True)
class _Account:
    id: str


@dataclass(frozen=True)
class _Zone:
    id: str
    account: _Account


@dataclass(frozen=True)
class _Zones:
    result: tuple[_Zone, ...]


@dataclass(frozen=True)
class _Named:
    id: str
    name: str


@dataclass(frozen=True)
class _Made:
    result: _Named


@dataclass(frozen=True)
class _Listed:
    result: tuple[_Named, ...]


@dataclass(frozen=True)
class _Token:
    result: Key


class CloudflareAdapter:
    def __init__(self, api_token: Key, made: Callable[[], httpx2.AsyncBaseTransport], *, domain: str) -> None:
        self._made = made
        self._cloudflare = Site(_API, made, key_header(api_token), _CLOUDFLARE_ANSWERS_WITHIN)
        self._domain = domain

    def address(self, name: str) -> str:
        return f"https://{name}.{self._domain}"

    async def reaches(self, name: str) -> bool:
        status = await Site(self.address(name), self._made, {}, _REACHED_WITHIN).status()
        return not isinstance(status, NoAnswer) and status not in _NOT_REACHED

    async def make_tunnel(self, name: str) -> Key:
        host = f"{name}.{self._domain}"
        zone = await self._zone()
        made = await self._cloudflare.post(
            f"/accounts/{zone.account.id}/cfd_tunnel", Json({"name": name, "config_src": "cloudflare"})
        )
        tunnel = read_answer(made, _Made).result.id
        ingress = [
            {"hostname": host, "service": f"http://localhost:{SESSION_PORT}"},
            {"service": "http_status:404"},
        ]
        await self._cloudflare.put(
            f"/accounts/{zone.account.id}/cfd_tunnel/{tunnel}/configurations", Json({"config": {"ingress": ingress}})
        )
        record = {"type": "CNAME", "name": host, "content": f"{tunnel}.cfargotunnel.com", "proxied": True}
        await self._cloudflare.post(f"/zones/{zone.id}/dns_records", Json(record))
        token = await self._cloudflare.get(f"/accounts/{zone.account.id}/cfd_tunnel/{tunnel}/token", {})
        return read_answer(token, _Token).result

    async def tunnel_names(self) -> list[str]:
        zone = await self._zone()
        return sorted({*await self._tunnels(zone), *await self._records(zone)})

    async def remove_tunnel(self, name: str) -> None:
        zone = await self._zone()
        record = (await self._records(zone)).get(name)
        if record is not None:
            await self._cloudflare.take_away(f"/zones/{zone.id}/dns_records/{record}")
        tunnel = (await self._tunnels(zone)).get(name)
        if tunnel is not None:
            await self._cloudflare.take_away(f"/accounts/{zone.account.id}/cfd_tunnel/{tunnel}/connections")
            await self._cloudflare.take_away(f"/accounts/{zone.account.id}/cfd_tunnel/{tunnel}")

    async def _zone(self) -> _Zone:
        (zone,) = read_answer(await self._cloudflare.get("/zones", {"name": self._domain}), _Zones).result
        return zone

    async def _tunnels(self, zone: _Zone) -> dict[str, str]:
        listed = await self._cloudflare.get(
            f"/accounts/{zone.account.id}/cfd_tunnel", {"is_deleted": "false", "per_page": 1000}
        )
        return {made.name: made.id for made in read_answer(listed, _Listed).result if made.name.startswith(SESSIONS)}

    async def _records(self, zone: _Zone) -> dict[str, str]:
        listed = await self._cloudflare.get(f"/zones/{zone.id}/dns_records", {"type": "CNAME", "per_page": 5000})
        suffix = f".{self._domain}"
        return {
            made.name.removesuffix(suffix): made.id
            for made in read_answer(listed, _Listed).result
            if made.name.startswith(SESSIONS) and made.name.endswith(suffix)
        }
