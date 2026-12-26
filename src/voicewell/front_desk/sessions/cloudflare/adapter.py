import logging
from collections.abc import Callable
from dataclasses import dataclass

import httpx2

from voicewell.gpus import SESSIONS
from voicewell.shared.desk_link import SESSION_PORT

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
            tunnel = _result(made, dict)["id"]
            ingress = [
                {"hostname": host, "service": f"http://localhost:{SESSION_PORT}"},
                {"service": "http_status:404"},
            ]
            configured = await client.put(
                f"/accounts/{zone.account}/cfd_tunnel/{tunnel}/configurations", json={"config": {"ingress": ingress}}
            )
            _result(configured, object)
            record = {"type": "CNAME", "name": host, "content": f"{tunnel}.cfargotunnel.com", "proxied": True}
            _result(await client.post(f"/zones/{zone.id}/dns_records", json=record), object)
            return _result(await client.get(f"/accounts/{zone.account}/cfd_tunnel/{tunnel}/token"), str)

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
                _result(await client.delete(f"/zones/{zone.id}/dns_records/{record}"), object)
            tunnel = (await _tunnels(client, zone)).get(name)
            if tunnel is not None:
                _result(await client.delete(f"/accounts/{zone.account}/cfd_tunnel/{tunnel}/connections"), object)
                _result(await client.delete(f"/accounts/{zone.account}/cfd_tunnel/{tunnel}"), object)


def _result[Kind](response: httpx2.Response, kind: type[Kind]) -> Kind:
    result = response.raise_for_status().json()["result"]
    assert isinstance(result, kind), f"Cloudflare answers {response.url} with a {kind.__name__}"
    return result


async def _zone(client: httpx2.AsyncClient, domain: str) -> _Zone:
    (zone,) = _result(await client.get("/zones", params={"name": domain}), list)
    return _Zone(domain, zone["id"], zone["account"]["id"])


async def _tunnels(client: httpx2.AsyncClient, zone: _Zone) -> dict[str, str]:
    listed = await client.get(f"/accounts/{zone.account}/cfd_tunnel", params={"is_deleted": "false", "per_page": 1000})
    found = _result(listed, list)
    return {tunnel["name"]: tunnel["id"] for tunnel in found if tunnel["name"].startswith(SESSIONS)}


async def _records(client: httpx2.AsyncClient, zone: _Zone) -> dict[str, str]:
    listed = await client.get(f"/zones/{zone.id}/dns_records", params={"type": "CNAME", "per_page": 5000})
    found = _result(listed, list)
    suffix = f".{zone.domain}"
    return {
        record["name"].removesuffix(suffix): record["id"]
        for record in found
        if record["name"].startswith(SESSIONS) and record["name"].endswith(suffix)
    }
