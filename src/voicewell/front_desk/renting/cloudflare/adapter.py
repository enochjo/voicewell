"""The Cloudflare port's adapter: Cloudflare's API, version 4, with a token that may edit only tunnels and the domain's
DNS."""

import logging
import secrets
from typing import Any

import httpx2

from voicewell.front_desk.renting.cloudflare import Tunnel

log = logging.getLogger(__name__)

API = "https://api.cloudflare.com/client/v4"
# How long Cloudflare is given to answer a request, in seconds. An unmeasured starting value.
WAIT_SECONDS = 30
# What every session's tunnel and address is named starting with, so a sweep never touches anything else on the domain.
NAMED = "session-"
# Where, on a session's GPU, the tunnel sends the Session address: the Session app's port.
SESSION_APP = "http://localhost:8080"


class CloudflareAdapter:
    """Keeps the Cloudflare port's promises with Cloudflare's API, using `api_token`, each address under `domain`, such
    as voicewell.stream, and each tunnel in the account that holds it."""

    def __init__(self, api_token: str, domain: str) -> None:
        self._headers = {"Authorization": f"Bearer {api_token}"}
        self._domain = domain

    def _client(self) -> httpx2.AsyncClient:
        return httpx2.AsyncClient(base_url=API, headers=self._headers, timeout=WAIT_SECONDS)

    async def make_tunnel(self) -> Tunnel:
        name = NAMED + secrets.token_hex(8)
        host = f"{name}.{self._domain}"
        async with self._client() as client:
            zone, account = await _zone_and_account(client, self._domain)
            tunnel = await _result(
                client, "POST", f"/accounts/{account}/cfd_tunnel", json={"name": name, "config_src": "cloudflare"}
            )
            ingress = [{"hostname": host, "service": SESSION_APP}, {"service": "http_status:404"}]
            await _result(
                client,
                "PUT",
                f"/accounts/{account}/cfd_tunnel/{tunnel['id']}/configurations",
                json={"config": {"ingress": ingress}},
            )
            await _result(
                client,
                "POST",
                f"/zones/{zone}/dns_records",
                json={"type": "CNAME", "name": host, "content": f"{tunnel['id']}.cfargotunnel.com", "proxied": True},
            )
            token = await _result(client, "GET", f"/accounts/{account}/cfd_tunnel/{tunnel['id']}/token")
        return Tunnel(name, f"https://{host}", token)

    async def tunnel_names(self) -> list[str]:
        async with self._client() as client:
            zone, account = await _zone_and_account(client, self._domain)
            tunnels = await _tunnels(client, account)
            records = await _records(client, zone, self._domain)
        return sorted({*tunnels, *records})

    async def remove_tunnel(self, name: str) -> None:
        try:
            await self._remove(name)
        except Exception:
            log.exception("Cloudflare didn't remove the tunnel %s and its address", name)

    async def _remove(self, name: str) -> None:
        async with self._client() as client:
            zone, account = await _zone_and_account(client, self._domain)
            record = (await _records(client, zone, self._domain)).get(name)
            if record is not None:
                await _result(client, "DELETE", f"/zones/{zone}/dns_records/{record}")
            tunnel = (await _tunnels(client, account)).get(name)
            if tunnel is not None:
                # A tunnel is removed only once no GPU is connected, so any connection its ended GPU left goes first.
                await _result(client, "DELETE", f"/accounts/{account}/cfd_tunnel/{tunnel}/connections")
                await _result(client, "DELETE", f"/accounts/{account}/cfd_tunnel/{tunnel}")


async def _result(client: httpx2.AsyncClient, method: str, path: str, **sent: Any) -> Any:
    """What Cloudflare answers `method` at `path`, sending `sent`; raises if it answers with a failure."""
    response = (await client.request(method, path, **sent)).raise_for_status()
    return response.json()["result"]


async def _zone_and_account(client: httpx2.AsyncClient, domain: str) -> tuple[str, str]:
    """Cloudflare's ids of `domain`'s zone and of the account that holds it."""
    (zone,) = await _result(client, "GET", "/zones", params={"name": domain})
    return zone["id"], zone["account"]["id"]


async def _tunnels(client: httpx2.AsyncClient, account: str) -> dict[str, str]:
    """Cloudflare's id of each session's tunnel not yet removed, by its name."""
    found = await _result(
        client, "GET", f"/accounts/{account}/cfd_tunnel", params={"is_deleted": "false", "per_page": 1000}
    )
    return {tunnel["name"]: tunnel["id"] for tunnel in found if tunnel["name"].startswith(NAMED)}


async def _records(client: httpx2.AsyncClient, zone: str, domain: str) -> dict[str, str]:
    """Cloudflare's id of each session's address in `domain`'s DNS, by its name."""
    found = await _result(client, "GET", f"/zones/{zone}/dns_records", params={"type": "CNAME", "per_page": 5000})
    suffix = f".{domain}"
    return {
        record["name"].removesuffix(suffix): record["id"]
        for record in found
        if record["name"].startswith(NAMED) and record["name"].endswith(suffix)
    }
