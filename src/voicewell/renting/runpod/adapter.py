"""The RunPod port's adapter: RunPod's REST API, version 2."""

from collections.abc import Callable, Mapping
from datetime import datetime
from decimal import Decimal
from typing import Any

import httpx2

from voicewell.renting.card import Card
from voicewell.renting.runpod import (
    PODS_ADDRESS,
    BenchJob,
    InLine,
    LineStatus,
    Refused,
    RentedFor,
    is_a_sessions,
    rental_name,
)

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
DISK_DOLLARS_PER_HOUR = Decimal("0.10") * DISK_GB / (28 * 24)
# RunPod's states of a GPU that is still the app's, starting or running; an ended or stopped one is no longer rented.
LIVE_STATES = {"PROVISIONING", "STARTING", "RUNNING"}
# How RunPod says no GPU of a Card is free: in words alone, in an answer it also gives to a wrong request.
NONE_FREE = "no longer any instances available"
# How long RunPod is given to answer a request, in seconds.
WAIT_SECONDS = 40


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
            Card(gpu["id"], Decimal(str(gpu["price"]["secure"])) + DISK_DOLLARS_PER_HOUR, gpu["memory"])
            for gpu in response.json()["gpus"]
            if gpu["secure"]
        ]

    async def rent(self, card: Card, rented_for: RentedFor) -> str | None:
        async with self._client() as client:
            response = await client.post("/pods", json=_pod(card, rented_for, {}))
        if response.status_code == httpx2.codes.BAD_REQUEST and NONE_FREE in response.text:
            return None
        gpu: str = response.raise_for_status().json()["id"]
        return gpu

    async def queue_to_run(
        self,
        card: Card,
        job: BenchJob,
        command: str,
        environment: Mapping[str, str],
        expires_at: datetime,
        notify_email: str,
        show: Callable[[Mapping[str, Any]], None],
    ) -> bool:
        # The command replaces the template's own start-up, so the GPU runs it, and only it, as it boots. With `queue`,
        # RunPod still rents at once when it can (201), and only otherwise keeps the request waiting (202).
        pod = _pod(
            card,
            job,
            {
                "entrypoint": ["bash", "-c"],
                "cmd": [command],
                "env": {**environment, PODS_ADDRESS: f"{API}/pods"},
                "queue": {"expiresAt": expires_at.isoformat(timespec="seconds"), "notifyEmail": notify_email},
            },
        )
        show(pod)
        async with self._client() as client:
            response = await client.post("/pods", json=pod)
        if response.is_client_error:
            raise Refused(response.text)
        return response.raise_for_status().status_code == httpx2.codes.ACCEPTED

    async def in_line(self, job: BenchJob) -> list[InLine]:
        # One page holds up to 1000 requests, far more than the Bench ever sends.
        async with self._client() as client:
            response = (await client.get("/queued-pods")).raise_for_status()
        # Sorted by when each was sent, newest first, as the port promises, whatever order RunPod lists them in.
        requests = sorted(
            (request for request in response.json()["queuedPods"] if request["name"] == rental_name(job)),
            key=lambda request: datetime.fromisoformat(request["createdAt"]),
            reverse=True,
        )
        return [
            InLine(
                request["id"],
                request["gpu"]["id"],
                LineStatus(request["status"]),
                datetime.fromisoformat(request["queue"]["expiresAt"]),
            )
            for request in requests
        ]

    async def cancel(self, request: str) -> None:
        async with self._client() as client:
            (await client.delete(f"/queued-pods/{request}")).raise_for_status()

    async def rented_for_sessions(self) -> set[str]:
        # One page holds up to 1000 GPUs, far more than the app ever has at once.
        async with self._client() as client:
            response = (await client.get("/pods")).raise_for_status()
        return {
            pod["id"] for pod in response.json()["pods"] if pod["status"] in LIVE_STATES and is_a_sessions(pod["name"])
        }

    async def end(self, gpu: str) -> None:
        async with self._client() as client:
            response = await client.delete(f"/pods/{gpu}")
        # RunPod no longer knows a GPU that has already ended.
        if response.status_code != httpx2.codes.NOT_FOUND:
            response.raise_for_status()


def _pod(card: Card, rented_for: RentedFor, fields: Mapping[str, Any]) -> dict[str, Any]:
    """RunPod's create-pod request for one GPU on `card` for `rented_for`, sessions' and the Bench's alike, with the
    create-pod fields `fields` added."""
    return {
        "name": rental_name(rented_for),
        "image": TEMPLATE_IMAGE,
        "cloud": "SECURE",
        "gpu": {"id": card.name, "count": 1, "minCudaVersion": CUDA},
        "disk": DISK_GB,
        **fields,
    }
