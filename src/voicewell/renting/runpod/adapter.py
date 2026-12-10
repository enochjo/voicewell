"""The RunPod port's adapter: RunPod's REST API, version 2."""

import asyncio
import json
import logging
from contextlib import suppress
from collections.abc import Callable, Mapping
from datetime import datetime
from decimal import Decimal
from typing import Any

import httpx2

from voicewell.renting.card import Card
from voicewell.renting.runpod import (
    BenchJob,
    GpuState,
    Refused,
    RentedFor,
    RentedGpu,
    rental_name,
    rented_for,
)

log = logging.getLogger(__name__)

API = "https://api.runpod.io/v2"
# RunPod's own template, whose Python and PyTorch match ADR 130's pins exactly, so a GPU keeps its PyTorch.
TEMPLATE_IMAGE = "runpod/pytorch:1.0.2-cu1281-torch280-ubuntu2404"
# The oldest CUDA that runs RunPod's Blackwell Cards (ADR 130).
CUDA = "12.8"
# RunPod's template is 9.7 GB compressed and the largest speech model tried 12.3 GB (docs/research/gpu-start-times.md),
# so this leaves room for the app's software too (ADR 130).
DISK_GB = 50
# What RunPod charges for a running GPU's disk, $0.10 a GB a month, by the second (docs.runpod.io/pods/pricing), as an
# hourly price over the shortest month, 28 days, so it is never under; unmeasured on the bill.
DISK_DOLLARS_PER_GB_HOUR = Decimal("0.10") / (28 * 24)
DISK_DOLLARS_PER_HOUR = DISK_DOLLARS_PER_GB_HOUR * DISK_GB
# RunPod's states of a GPU still rented, by the port's names; a stopped one (EXITED) still bills for its disk, and an
# ended one is no longer rented.
STATES = {
    "PROVISIONING": GpuState.WAITING,
    "STARTING": GpuState.STARTING,
    "RUNNING": GpuState.RUNNING,
    "EXITED": GpuState.STOPPED,
}
# How RunPod says no GPU of a Card is free: in words alone, in an answer it also gives to a wrong request.
NONE_FREE = "no longer any instances available"
# How long RunPod is given to answer a request, in seconds.
WAIT_SECONDS = 40
# RunPod's logs request streams a GPU's Runpod log without end, after backfilling at most 5000 of its last lines
# (docs.runpod.io/api-reference-v2/pods/stream-pod-logs), so it is read until no line has come for a moment, the
# backfill done, or for a few seconds at most: unmeasured starting values, proven in #191 and #196.
RUNPOD_LOG_LINES = 5000
RUNPOD_LOG_QUIET_SECONDS = 0.5
RUNPOD_LOG_SECONDS = 5


class RunPodAdapter:
    """Keeps the RunPod port's promises with RunPod's REST API, using the account's API key."""

    def __init__(self, api_key: str) -> None:
        self._headers = {"Authorization": f"Bearer {api_key}"}

    def _client(self) -> httpx2.AsyncClient:
        return httpx2.AsyncClient(base_url=API, headers=self._headers, timeout=WAIT_SECONDS)

    async def cards(self) -> list[Card]:
        async with self._client() as client:
            response = (await client.get("/catalog/gpus")).raise_for_status()
        # A GPU is rented with its disk, so its Card's price is the GPU's and the disk's.
        return [
            Card(
                gpu["id"],
                Decimal(str(gpu["price"]["secure"])) + DISK_DOLLARS_PER_HOUR,
                gpu["memory"],
                gpu["manufacturer"],
            )
            for gpu in response.json()["gpus"]
            if gpu["secure"]
        ]

    async def rent(self, card: Card, rented_for: RentedFor, stop_at: datetime) -> str | None:
        async with self._client() as client:
            response = await client.post("/pods", json=_pod(card, rented_for, stop_at, {}))
        if _none_free(response):
            return None
        gpu: str = response.raise_for_status().json()["id"]
        return gpu

    async def rent_to_run(
        self,
        card: Card,
        job: BenchJob,
        command: str,
        environment: Mapping[str, str],
        stop_at: datetime,
        show: Callable[[Mapping[str, Any]], None],
    ) -> str | None:
        # The command replaces the template's own start-up, so the GPU runs it, and only it, as it boots; once it ends,
        # RunPod deletes the GPU rather than run it again (live check of 10 December 2026, spec #684).
        pod = _pod(
            card,
            job,
            stop_at,
            {
                "entrypoint": ["bash", "-c"],
                "cmd": [command],
                "env": dict(environment),
                "restarts": {"policy": "NEVER", "terminateOnExit": True},
            },
        )
        show(pod)
        async with self._client() as client:
            response = await client.post("/pods", json=pod)
        if _none_free(response):
            return None
        gpu: str = (await _accepted(response)).json()["id"]
        return gpu

    async def rented(self) -> list[RentedGpu]:
        # One page holds up to 1000 GPUs, far more than the account ever has at once.
        async with self._client() as client:
            pods = (await _accepted(await client.get("/pods"))).json()["pods"]
            # A pod names its Card but not its GPU's memory or maker, which the catalog gives.
            catalog = (await client.get("/catalog/gpus")).raise_for_status().json()["gpus"]
        offered = {gpu["id"]: gpu for gpu in catalog}
        # shortcut: a pod without a GPU (a CPU pod) is left out, as the app rents none; list it if the account ever does.
        return [_rented_gpu(pod, offered[pod["gpu"]["id"]]) for pod in pods if pod["status"] in STATES and "gpu" in pod]

    async def log(self, gpu: str) -> str | None:
        lines: list[str] = []
        # Without a `source`, RunPod streams both parts, each event's data one line as {source, line, ts}.
        ask = {"tail": RUNPOD_LOG_LINES}
        try:
            # Once the few seconds at most are up, what was read by then is the log.
            with suppress(TimeoutError):
                async with (
                    asyncio.timeout(RUNPOD_LOG_SECONDS),
                    self._client() as client,
                    client.stream("GET", f"/pods/{gpu}/logs", params=ask) as response,
                ):
                    # RunPod no longer knows an ended GPU, nor ever knew one never rented: no log, nothing failed.
                    if response.status_code == httpx2.codes.NOT_FOUND:
                        return None
                    await _accepted(response)
                    texts = response.aiter_lines()
                    while True:
                        try:
                            # Once some lines have come, one not coming for a moment means the backfill is done.
                            async with asyncio.timeout(RUNPOD_LOG_QUIET_SECONDS if lines else None):
                                text = await anext(texts)
                        except (TimeoutError, StopAsyncIteration):
                            break
                        if text.startswith("data:"):
                            try:
                                event = json.loads(text.removeprefix("data:"))
                                # "system" or "container", marked "System" or "Container".
                                lines.append(f"{str(event['source']).capitalize()}: {event['line']}\n")
                            except (ValueError, KeyError, TypeError):
                                # An event not as RunPod's docs say loses only its own line; the failure is recorded.
                                log.warning("Unreadable event in the Runpod log of %s: %s", gpu, text, exc_info=True)
        except httpx2.HTTPError:
            # RunPod failing the request or the network failing; the failure is recorded.
            log.warning("Couldn't read the Runpod log of %s", gpu, exc_info=True)
            return None
        # No line read in time, as when the request never opened, counts as no log.
        return "".join(lines) or None

    async def end(self, gpu: str) -> None:
        async with self._client() as client:
            response = await client.delete(f"/pods/{gpu}")
        # RunPod no longer knows a GPU that has already ended.
        if response.status_code != httpx2.codes.NOT_FOUND:
            response.raise_for_status()


def _none_free(response: httpx2.Response) -> bool:
    """Whether `response` is RunPod saying the Card asked for has no GPU free."""
    return response.status_code == httpx2.codes.BAD_REQUEST and NONE_FREE in response.text


async def _accepted(response: httpx2.Response) -> httpx2.Response:
    """`response`, unless RunPod refused the request outright, as it refuses a wrong key, which raises Refused with
    RunPod's reason, or failed it, which raises httpx2.HTTPStatusError."""
    if response.is_client_error:
        # A streamed answer is read first, so its reason can be given.
        await response.aread()
        raise Refused(response.text)
    return response.raise_for_status()


def _rented_gpu(pod: Mapping[str, Any], offered: Mapping[str, Any]) -> RentedGpu:
    """The rented GPU RunPod's `pod` is, its Card's memory and maker read from `offered`, its Card's catalog entry."""
    return RentedGpu(
        pod["id"],
        rented_for(pod["name"]),
        STATES[pod["status"]],
        # The pod's own hourly price for its GPU, and its disk's, as `cards` prices a Card.
        Card(
            pod["gpu"]["id"],
            Decimal(str(pod["cost"])) + DISK_DOLLARS_PER_GB_HOUR * pod["disk"],
            offered["memory"],
            offered["manufacturer"],
        ),
        datetime.fromisoformat(pod["createdAt"]),
    )


def _pod(card: Card, rented_for: RentedFor, stop_at: datetime, fields: Mapping[str, Any]) -> dict[str, Any]:
    """RunPod's create-pod request for one GPU on `card` for `rented_for`, sessions' and the Bench's alike, stopped by
    RunPod at `stop_at`, with the create-pod fields `fields` added."""
    return {
        "name": rental_name(rented_for),
        "image": TEMPLATE_IMAGE,
        "cloud": "SECURE",
        "gpu": {"id": card.name, "count": 1, "minCudaVersion": CUDA},
        "disk": DISK_GB,
        # RunPod's scheduled stop takes only a timestamp with its offset, RFC 3339, refusing a duration or a time past
        # (docs.runpod.io/api-reference-v2/pods/create-a-pod).
        "stopAt": stop_at.isoformat(timespec="seconds"),
        **fields,
    }
