"""The RunPod port's adapter: RunPod's REST API, version 2."""

import base64
import io
import shlex
import tarfile
from collections.abc import Mapping
from decimal import Decimal
from typing import Any

import httpx2

from voicewell.clock import Clock
from voicewell.renting.runpod import Card, Ran

API = "https://api.runpod.io/v2"
# RunPod's own template, whose Python and PyTorch match ADR 62's pins exactly, so a GPU keeps its PyTorch (ADR 35).
TEMPLATE_IMAGE = "runpod/pytorch:1.0.2-cu1281-torch280-ubuntu2404"
# The oldest CUDA that runs RunPod's Blackwell Cards (ADR 35).
CUDA = "12.8"
# RunPod's template is 9.7 GB compressed and the largest speech model tried 12.3 GB (docs/research/gpu-start-times.md),
# so this leaves room for the app's software too (ADR 35).
DISK_GB = 50
# The name every GPU is rented with, so the account's other GPUs, if any, are never taken for the app's.
GPU_NAME = "voicewell"
# RunPod's states of a GPU that is still a session's, starting or running; an ended or stopped one is no session.
LIVE_STATES = {"PROVISIONING", "STARTING", "RUNNING"}
# How RunPod says no GPU of a Card is free: in words alone, in an answer it also gives to a wrong request.
NONE_FREE = "no longer any instances available"
# Where `run` puts a command's files on the GPU, with the command's output and exit code beside them.
FOLDER = "/voicewell-run"
# RunPod's command call waits at most 25 s for a command and takes at most 64 environment values of 16384 characters,
# so a longer command runs on its own, and its files travel packed, split across those values.
WAIT_SECONDS = 20
PART_LENGTH = 16_000
MOST_VALUES = 64
# How often a running command is asked whether it has ended, in seconds.
CHECK_EVERY = 5
# RunPod's command call returns at most 1 MiB of output.
OUTPUT_BYTES = 1_000_000


class RunPodAdapter:
    """Keeps the RunPod port's promises with RunPod's REST API, using the account's API key, waiting on `clock`."""

    def __init__(self, api_key: str, clock: Clock) -> None:
        self._headers = {"Authorization": f"Bearer {api_key}"}
        self._clock = clock

    def _client(self) -> httpx2.AsyncClient:
        return httpx2.AsyncClient(base_url=API, headers=self._headers, timeout=WAIT_SECONDS + 10)

    async def cards(self) -> list[Card]:
        async with self._client() as client:
            response = (await client.get("/catalog/gpus")).raise_for_status()
        return [
            Card(gpu["id"], Decimal(str(gpu["price"]["secure"]))) for gpu in response.json()["gpus"] if gpu["secure"]
        ]

    async def rent(self, card: Card) -> str | None:
        pod = {
            "name": GPU_NAME,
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

    async def run(self, gpu: str, files: Mapping[str, bytes], command: str, secrets: Mapping[str, str]) -> Ran:
        packed = base64.b64encode(_tar(files)).decode()
        parts = {
            f"VOICEWELL_FILES_{number}": packed[start : start + PART_LENGTH]
            for number, start in enumerate(range(0, len(packed), PART_LENGTH))
        }
        assert len(parts) + len(secrets) <= MOST_VALUES, "a command's files are too big to send in one call"
        unpack = "".join(f"${{{name}}}" for name in parts)
        then_record = (
            f"bash -c {shlex.quote(command)} > output 2>&1; echo $? > exit_code.new; mv exit_code.new exit_code"
        )
        # The command runs in a session of its own, so it outlives the call that starts it.
        start = (
            f'rm -rf {FOLDER} && mkdir -p {FOLDER} && cd {FOLDER} && printf %s "{unpack}" | base64 -d | tar xz && '
            f"setsid nohup bash -c {shlex.quote(then_record)} > /dev/null 2>&1 < /dev/null &"
        )
        async with self._client() as client:
            started = await self._command(client, gpu, ["bash", "-c", start], {**parts, **secrets})
            if started["exitCode"] != 0:
                return Ran(started["exitCode"], started["stdout"] + started["stderr"])
            while (ended := await self._command(client, gpu, ["cat", f"{FOLDER}/exit_code"], {}))["exitCode"] != 0:
                await self._clock.sleep(CHECK_EVERY)
            output = await self._command(client, gpu, ["tail", "-c", str(OUTPUT_BYTES), f"{FOLDER}/output"], {})
        return Ran(int(ended["stdout"]), output["stdout"])

    async def _command(
        self, client: httpx2.AsyncClient, gpu: str, command: list[str], environment: Mapping[str, str]
    ) -> dict[str, Any]:
        """Runs `command` once on `gpu`, waiting first for its container to be up, and returns RunPod's answer."""
        ask = {"command": command, "timeoutSeconds": WAIT_SECONDS, "env": dict(environment)}
        # RunPod answers 409 while the container is starting and 503 while its machine can't take commands yet;
        # either way the command didn't start.
        while (response := await client.post(f"/pods/{gpu}/exec", json=ask)).status_code in (
            httpx2.codes.CONFLICT,
            httpx2.codes.SERVICE_UNAVAILABLE,
        ):
            await self._clock.sleep(int(response.headers.get("Retry-After", CHECK_EVERY)))
        answer: dict[str, Any] = response.raise_for_status().json()
        return answer

    async def rented(self) -> list[str]:
        # One page holds up to 1000 GPUs, far more than the app ever has at once.
        async with self._client() as client:
            response = (await client.get("/pods")).raise_for_status()
        return [
            pod["id"] for pod in response.json()["pods"] if pod["name"] == GPU_NAME and pod["status"] in LIVE_STATES
        ]

    async def end(self, gpu: str) -> None:
        async with self._client() as client:
            response = await client.delete(f"/pods/{gpu}")
        # RunPod no longer knows a GPU that has already ended.
        if response.status_code != httpx2.codes.NOT_FOUND:
            response.raise_for_status()


def _tar(files: Mapping[str, bytes]) -> bytes:
    """`files`, each at its relative path, as one gzipped tar archive."""
    archive = io.BytesIO()
    with tarfile.open(fileobj=archive, mode="w:gz") as tar:
        for path, content in files.items():
            entry = tarfile.TarInfo(path)
            entry.size = len(content)
            tar.addfile(entry, io.BytesIO(content))
    return archive.getvalue()
