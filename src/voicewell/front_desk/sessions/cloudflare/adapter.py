import logging
from collections.abc import Callable
from dataclasses import dataclass

import httpx2

from voicewell.gpus import SESSIONS
from voicewell.shared.desk_link import SESSION_PORT
from voicewell.shared.wire import read_others

log = logging.getLogger(__name__)

_API = "https://api.cloudflare.com/client/v4"
_CLOUDFLARE_ANSWERS_WITHIN_SECONDS = 30
_NOT_REACHED = (530, 502)
_REACHED_SECONDS = 5


@dataclass(frozen=True)
class _Zone:
    domain: str
    id: str
    account: str


@dataclass(frozen=True)
class _Account:
    id: str


@dataclass(frozen=True)
class _ZoneListed:
    id: str
    account: _Account


@dataclass(frozen=True)
class _ZonesListed:
    result: tuple[_ZoneListed, ...]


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
    result: str


class CloudflareAdapter:
    def __init__(self, api_token: str, made: Callable[[], httpx2.AsyncBaseTransport], *, domain: str) -> None:
        self._headers = {"Authorization": f"Bearer {api_token}"}
        self._made = made
        self._domain = domain

    def _client(self) -> httpx2.AsyncClient:
        return httpx2.AsyncClient(
            base_url=_API, headers=self._headers, transport=self._made(), timeout=_CLOUDFLARE_ANSWERS_WITHIN_SECONDS
        )

    def address(self, name: str) -> str:
        return f"https://{name}.{self._domain}"

    async def reaches(self, name: str) -> bool:
        async with httpx2.AsyncClient(transport=self._made(), timeout=_REACHED_SECONDS) as client:
            try:
                return (await client.get(self.address(name))).status_code not in _NOT_REACHED
            except httpx2.TransportError:
                return False

    async def make_tunnel(self, name: str) -> str:
        host = f"{name}.{self._domain}"
        async with self._client() as client:
            zone = await _zone(client, self._domain)
            made = await client.post(
                f"/accounts/{zone.account}/cfd_tunnel", json={"name": name, "config_src": "cloudflare"}
            )
            tunnel = read_others(made.raise_for_status().text, _Made).result.id
            ingress = [
                {"hostname": host, "service": f"http://localhost:{SESSION_PORT}"},
                {"service": "http_status:404"},
            ]
            configured = await client.put(
                f"/accounts/{zone.account}/cfd_tunnel/{tunnel}/configurations", json={"config": {"ingress": ingress}}
            )
            configured.raise_for_status()
            record = {"type": "CNAME", "name": host, "content": f"{tunnel}.cfargotunnel.com", "proxied": True}
            (await client.post(f"/zones/{zone.id}/dns_records", json=record)).raise_for_status()
            token = await client.get(f"/accounts/{zone.account}/cfd_tunnel/{tunnel}/token")
            return read_others(token.raise_for_status().text, _Token).result

    async def tunnel_names(self) -> list[str]:
        async with self._client() as client:
            zone = await _zone(client, self._domain)
            tunnels = await _tunnels(client, zone)
            records = await _records(client, zone)
        return sorted({*tunnels, *records})

    async def remove_tunnel(self, name: str) -> None:
        try:
            await self._remove(name)
        except Exception:
            log.exception("Cloudflare didn't remove the tunnel %s and its address", name)

    async def _remove(self, name: str) -> None:
        async with self._client() as client:
            zone = await _zone(client, self._domain)
            record = (await _records(client, zone)).get(name)
            if record is not None:
                (await client.delete(f"/zones/{zone.id}/dns_records/{record}")).raise_for_status()
            tunnel = (await _tunnels(client, zone)).get(name)
            if tunnel is not None:
                (await client.delete(f"/accounts/{zone.account}/cfd_tunnel/{tunnel}/connections")).raise_for_status()
                (await client.delete(f"/accounts/{zone.account}/cfd_tunnel/{tunnel}")).raise_for_status()


async def _zone(client: httpx2.AsyncClient, domain: str) -> _Zone:
    listed = await client.get("/zones", params={"name": domain})
    (zone,) = read_others(listed.raise_for_status().text, _ZonesListed).result
    return _Zone(domain, zone.id, zone.account.id)


async def _tunnels(client: httpx2.AsyncClient, zone: _Zone) -> dict[str, str]:
    listed = await client.get(f"/accounts/{zone.account}/cfd_tunnel", params={"is_deleted": "false", "per_page": 1000})
    found = read_others(listed.raise_for_status().text, _Listed).result
    return {tunnel.name: tunnel.id for tunnel in found if tunnel.name.startswith(SESSIONS)}


async def _records(client: httpx2.AsyncClient, zone: _Zone) -> dict[str, str]:
    listed = await client.get(f"/zones/{zone.id}/dns_records", params={"type": "CNAME", "per_page": 5000})
    found = read_others(listed.raise_for_status().text, _Listed).result
    suffix = f".{zone.domain}"
    return {
        record.name.removesuffix(suffix): record.id
        for record in found
        if record.name.startswith(SESSIONS) and record.name.endswith(suffix)
    }
