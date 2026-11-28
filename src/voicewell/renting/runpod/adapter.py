"""The RunPod port's adapter: RunPod's REST API, version 2."""

from decimal import Decimal

import httpx2

from voicewell.renting.runpod import Card

API = "https://api.runpod.io/v2"
# RunPod's own template with the Python and PyTorch that ADR 57 pins (ADR 35).
TEMPLATE_IMAGE = "runpod/pytorch:1.0.2-cu1281-torch280-ubuntu2404"
# The oldest CUDA that runs RunPod's Blackwell Cards (ADR 35).
CUDA = "12.8"
# RunPod's template is 9.7 GB compressed and the largest speech model tried 12.3 GB (docs/research/gpu-start-times.md),
# so this leaves room for the app's software too (ADR 35).
DISK_GB = 50
# How RunPod says no GPU of a Card is free: in words alone, in an answer it also gives to a wrong request.
NONE_FREE = "no longer any instances available"


class RunPodAdapter:
    """Keeps the RunPod port's promises with RunPod's REST API, using the account's API key."""

    def __init__(self, api_key: str) -> None:
        self._headers = {"Authorization": f"Bearer {api_key}"}

    def _client(self) -> httpx2.AsyncClient:
        return httpx2.AsyncClient(base_url=API, headers=self._headers, timeout=30)

    async def cards(self) -> list[Card]:
        async with self._client() as client:
            response = (await client.get("/catalog/gpus")).raise_for_status()
        return [
            Card(gpu["id"], Decimal(str(gpu["price"]["secure"]))) for gpu in response.json()["gpus"] if gpu["secure"]
        ]

    async def rent(self, card: Card) -> str | None:
        pod = {
            "name": "voicewell",
            "image": TEMPLATE_IMAGE,
            "cloud": "SECURE",
            "gpu": {"id": card.name, "count": 1, "minCudaVersion": CUDA},
            "disk": DISK_GB,
        }
        async with self._client() as client:
            response = await client.post("/pods", json=pod)
        if response.status_code == httpx2.codes.BAD_REQUEST and NONE_FREE in response.text:
            return None
        gpu: str = response.raise_for_status().json()["id"]
        return gpu

    async def end(self, gpu: str) -> None:
        async with self._client() as client:
            response = await client.delete(f"/pods/{gpu}")
        # RunPod no longer knows a GPU that has already ended.
        if response.status_code != httpx2.codes.NOT_FOUND:
            response.raise_for_status()
