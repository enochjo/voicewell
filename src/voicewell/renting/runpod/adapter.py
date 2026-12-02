"""The RunPod port's adapter: RunPod's REST API, version 2."""

import asyncio
import base64
import io
import json
import logging
import shlex
import tarfile
from collections.abc import Mapping
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

import httpx2

from voicewell.clock import Clock
from voicewell.card import Card
from voicewell.renting.runpod import SESSION, BenchJob, Ran, RentedFor, Session

log = logging.getLogger(__name__)

API = "https://api.runpod.io/v2"
# RunPod's own template, whose Python and PyTorch match ADR 62's pins exactly, so a GPU keeps its PyTorch (ADR 35).
TEMPLATE_IMAGE = "runpod/pytorch:1.0.2-cu1281-torch280-ubuntu2404"
# The oldest CUDA that runs RunPod's Blackwell Cards (ADR 35).
CUDA = "12.8"
# RunPod's template is 9.7 GB compressed and the largest speech model tried 12.3 GB (docs/research/gpu-start-times.md),
# so this leaves room for the app's software too (ADR 35).
DISK_GB = 50
# What RunPod charges for a running GPU's disk, $0.10 a GB a month, by the second (docs.runpod.io/pods/pricing), as an
# hourly price over the shortest month, 28 days, so it is never under; unmeasured on the bill.
DISK_DOLLARS_PER_HOUR = Decimal("0.10") * DISK_GB / (28 * 24)
# Whom a GPU is rented for is marked in the name it is rented with, as every version of the app has marked it: the name
# every session's GPU is rented with, so the account's other GPUs, if any, are never taken for the app's; and the start
# of the name every Bench job's GPU is rented with, followed by its job's, so none is ever taken for a session's.
SESSION_GPU_NAME = "voicewell"
BENCH_JOB_GPU_NAME = "voicewell-bench"
# RunPod's states of a GPU that is still the app's, starting or running; an ended or stopped one is no longer rented.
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
# RunPod's logs request streams a GPU's Runpod log without end, after backfilling at most 5000 of its last lines
# (docs.runpod.io/api-reference-v2/pods/stream-pod-logs), so it is read until no line has come for a moment, the
# backfill done, or for a few seconds at most, checked a few times a second: unmeasured starting values (ADR 61), for
# about a second per GPU (spec #191, story 13).
RUNPOD_LOG_LINES = 5000
RUNPOD_LOG_QUIET_SECONDS = 0.5
RUNPOD_LOG_SECONDS = 5
RUNPOD_LOG_CHECK_EVERY = 0.1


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
        # A GPU is rented with its disk, so its Card's price is the GPU's and the disk's.
        return [
            Card(gpu["id"], Decimal(str(gpu["price"]["secure"])) + DISK_DOLLARS_PER_HOUR)
            for gpu in response.json()["gpus"]
            if gpu["secure"]
        ]

    async def rent(self, card: Card, rented_for: RentedFor) -> str | None:
        pod = {
            "name": _named_for(rented_for),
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

    async def run(
        self, gpu: str, files: Mapping[str, bytes], command: str, secrets: Mapping[str, str], for_at_most: float
    ) -> Ran | None:
        until = self._clock.now() + timedelta(seconds=for_at_most)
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
            started = await self._command(client, gpu, ["bash", "-c", start], {**parts, **secrets}, until)
            if started is None:
                return None
            if started["exitCode"] != 0:
                return Ran(started["exitCode"], started["stdout"] + started["stderr"])
            while True:
                ended = await self._command(client, gpu, ["cat", f"{FOLDER}/exit_code"], {}, until)
                if ended is not None and ended["exitCode"] == 0:
                    break
                if self._clock.now() >= until:
                    return None
                await self._clock.sleep(CHECK_EVERY)
            output = await self._command(client, gpu, ["tail", "-c", str(OUTPUT_BYTES), f"{FOLDER}/output"], {}, until)
        # A container that has answered stays up until its GPU is ended.
        assert output is not None
        return Ran(int(ended["stdout"]), output["stdout"])

    async def _command(
        self, client: httpx2.AsyncClient, gpu: str, command: list[str], environment: Mapping[str, str], until: datetime
    ) -> dict[str, Any] | None:
        """Runs `command` once on `gpu`, waiting first for its container to be up, and returns RunPod's answer; or
        None, the command not run, when the container isn't up by `until`."""
        ask = {"command": command, "timeoutSeconds": WAIT_SECONDS, "env": dict(environment)}
        # RunPod answers 409 while the container is starting and 503 while its machine can't take commands yet;
        # either way the command didn't start.
        while (response := await client.post(f"/pods/{gpu}/exec", json=ask)).status_code in (
            httpx2.codes.CONFLICT,
            httpx2.codes.SERVICE_UNAVAILABLE,
        ):
            if self._clock.now() >= until:
                return None
            await self._clock.sleep(int(response.headers.get("Retry-After", CHECK_EVERY)))
        answer: dict[str, Any] = response.raise_for_status().json()
        return answer

    async def rented(self) -> dict[str, RentedFor]:
        # One page holds up to 1000 GPUs, far more than the app ever has at once.
        async with self._client() as client:
            response = (await client.get("/pods")).raise_for_status()
        return {
            pod["id"]: rented_for
            for pod in response.json()["pods"]
            if pod["status"] in LIVE_STATES and (rented_for := _rented_for(pod["name"])) is not None
        }

    async def runpod_log(self, gpu: str) -> str | None:
        lines: list[str] = []
        started = heard = self._clock.now()

        async def read() -> None:
            nonlocal heard
            # Without a `source`, RunPod streams both parts, each event's data one line as {source, line, ts}.
            ask = {"tail": RUNPOD_LOG_LINES}
            async with self._client() as client, client.stream("GET", f"/pods/{gpu}/logs", params=ask) as response:
                response.raise_for_status()
                async for text in response.aiter_lines():
                    if text.startswith("data:"):
                        try:
                            event = json.loads(text.removeprefix("data:"))
                            # "system" or "container", marked "System" or "Container".
                            lines.append(f"{str(event['source']).capitalize()}: {event['line']}\n")
                        except (ValueError, KeyError, TypeError):
                            # An event not as RunPod's docs say loses only its own line; the failure is recorded.
                            log.warning("Unreadable event in the Runpod log of %s: %s", gpu, text, exc_info=True)
                        heard = self._clock.now()

        def read_enough() -> bool:
            now = self._clock.now()
            backfilled = bool(lines) and (now - heard).total_seconds() >= RUNPOD_LOG_QUIET_SECONDS
            return backfilled or (now - started).total_seconds() >= RUNPOD_LOG_SECONDS

        try:
            async with asyncio.TaskGroup() as group:
                reading = group.create_task(read())
                while not reading.done() and not read_enough():
                    await self._clock.sleep(RUNPOD_LOG_CHECK_EVERY)
                reading.cancel()
        except* httpx2.HTTPError as unreadable:
            # RunPod refusing the request or the network failing never stops the GPU being ended nor the work it was
            # part of (spec #191, story 7); the failure is recorded.
            log.warning("Couldn't read the Runpod log of %s", gpu, exc_info=unreadable)
            lines.clear()
        # No line read in time, as when the request never opened, counts as not kept (spec #191).
        return "".join(lines) or None

    async def end(self, gpu: str) -> None:
        async with self._client() as client:
            response = await client.delete(f"/pods/{gpu}")
        # RunPod no longer knows a GPU that has already ended.
        if response.status_code != httpx2.codes.NOT_FOUND:
            response.raise_for_status()

    async def spent(self, gpu: str) -> Decimal:
        # Today's and yesterday's billing days hold every GPU rented within the last day.
        ask: dict[str, str | int] = {"podId": gpu, "bucketSize": "day", "lastN": 2}
        async with self._client() as client:
            response = (await client.get("/billing/pods", params=ask)).raise_for_status()
        return sum((Decimal(str(record["totalAmount"])) for record in response.json()["records"]), Decimal(0))

    async def charged_today(self) -> Decimal:
        # The last day-long bucket is RunPod's billing day so far, across everything the account is billed for.
        ask: dict[str, str | int] = {"bucketSize": "day", "lastN": 1}
        async with self._client() as client:
            response = (await client.get("/billing", params=ask)).raise_for_status()
        return Decimal(str(response.json()["metadata"]["totals"]["totalAmount"]))


def _named_for(rented_for: RentedFor) -> str:
    """The name a GPU is rented with on RunPod, marking whom it is for."""
    match rented_for:
        case Session():
            return SESSION_GPU_NAME
        case BenchJob(job):
            return f"{BENCH_JOB_GPU_NAME}-{job}"


def _rented_for(name: str) -> RentedFor | None:
    """Whom the GPU rented with the name `name` is for, by the mark `_named_for` gives, or None when it isn't the app's.

    Every name the app has ever rented with is still read, so no GPU of an earlier version is left running unseen.
    """
    if name == SESSION_GPU_NAME:
        return SESSION
    # A GPU named without a job, by a Bench run before jobs were named, belongs to a job no run holds.
    if name.startswith(BENCH_JOB_GPU_NAME):
        return BenchJob(name.removeprefix(BENCH_JOB_GPU_NAME).removeprefix("-"))
    return None


def _tar(files: Mapping[str, bytes]) -> bytes:
    """`files`, each at its relative path, as one gzipped tar archive."""
    archive = io.BytesIO()
    with tarfile.open(fileobj=archive, mode="w:gz") as tar:
        for path, content in files.items():
            entry = tarfile.TarInfo(path)
            entry.size = len(content)
            tar.addfile(entry, io.BytesIO(content))
    return archive.getvalue()
