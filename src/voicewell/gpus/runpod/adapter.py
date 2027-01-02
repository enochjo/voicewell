import asyncio
import logging
import os
from collections.abc import Callable, Collection, Generator, Mapping, MutableSequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation

import httpx2

from voicewell.gpus.runpod import (
    Card,
    CardAndDisk,
    GpuId,
    GpuState,
    MachineId,
    PlacedGpu,
    Refused,
    RentedGpu,
    RunPodFailed,
)
from voicewell.shared.wire import read_others

log = logging.getLogger(__name__)

_API = "https://api.runpod.io/v2"
_GRAPHQL = "https://api.runpod.io/graphql"
_PLACED = "{ myself { pods { id name machineId createdAt machine { gpuTypeId dataCenterId } } } }"
_TEMPLATE_IMAGE = "runpod/pytorch:1.0.2-cu1281-torch280-ubuntu2404"
_CUDA = "12.8"
_STATES: Mapping[str, GpuState] = {
    "PROVISIONING": GpuState.WAITING,
    "STARTING": GpuState.STARTING,
    "RUNNING": GpuState.RUNNING,
    "EXITED": GpuState.STOPPED,
    "ERROR": GpuState.STOPPED,
}
_ENDED = "TERMINATED"
_NONE_FREE = "no longer any instances available"
_DISK_DOLLARS_PER_GB_HOUR = Decimal("0.10") / (28 * 24)
_WAIT_SECONDS = 40
_RUNPOD_LOG_LINES = 5000
_RUNPOD_LOG_QUIET_SECONDS = 0.5
_RUNPOD_LOG_SECONDS = 5


@dataclass(frozen=True)
class _Price:
    secure: float


@dataclass(frozen=True)
class _GpuOffered:
    id: str
    price: _Price
    memory: int
    manufacturer: str
    secure: bool


@dataclass(frozen=True)
class _Catalog:
    gpus: tuple[_GpuOffered, ...]


@dataclass(frozen=True)
class _PodMade:
    id: GpuId


@dataclass(frozen=True)
class _PodsGpu:
    id: str


@dataclass(frozen=True)
class _Pod:
    id: GpuId
    name: str
    status: str
    gpu: _PodsGpu | None
    cost: float
    disk: int | None
    created_at: datetime


@dataclass(frozen=True)
class _Pods:
    pods: tuple[_Pod, ...]


@dataclass(frozen=True)
class _PodsMachine:
    gpu_type_id: str | None
    data_center_id: str | None


@dataclass(frozen=True)
class _PlacedPod:
    id: GpuId
    name: str
    machine_id: MachineId | None
    created_at: datetime
    machine: _PodsMachine | None


@dataclass(frozen=True)
class _Account:
    pods: tuple[_PlacedPod, ...]


@dataclass(frozen=True)
class _Asked:
    myself: _Account


@dataclass(frozen=True)
class _GraphqlError:
    message: str


@dataclass(frozen=True)
class _GraphqlRefusal:
    errors: tuple[_GraphqlError, ...] | None


@dataclass(frozen=True)
class _GraphqlAnswer:
    data: _Asked


@dataclass(frozen=True)
class _Logged:
    source: str
    line: str


def runpod_with_the_clouds_key() -> "RunPodAdapter":
    return RunPodAdapter(None, lambda: httpx2.AsyncHTTPTransport(proxy=os.environ.get("HTTPS_PROXY")))


class RunPodAdapter:
    def __init__(self, api_key: str | None, made: Callable[[], httpx2.AsyncBaseTransport]) -> None:
        self._made = made
        self._headers = {} if api_key is None else {"Authorization": f"Bearer {api_key}"}

    def _client(self) -> httpx2.AsyncClient:
        return httpx2.AsyncClient(base_url=_API, headers=self._headers, transport=self._made(), timeout=_WAIT_SECONDS)

    async def cards(self, disks_gb: Collection[int]) -> Mapping[int, list[Card]]:
        with _failing_as_the_port_says():
            async with self._client() as client:
                response = await _accepted(await client.get("/catalog/gpus"))
            offered = [gpu for gpu in read_others(response.text, _Catalog).gpus if gpu.secure]
            return {
                disk_gb: [
                    Card(gpu.id, _with_disk(gpu.price.secure, disk_gb), gpu.memory, gpu.manufacturer) for gpu in offered
                ]
                for disk_gb in disks_gb
            }

    async def rent(
        self, name: str, wanted: CardAndDisk, *, start_script: str, settings: Mapping[str, str], stop_at: datetime
    ) -> GpuId | None:
        pod = {
            "name": name,
            "image": _TEMPLATE_IMAGE,
            "cloud": "SECURE",
            "gpu": {"id": wanted.card.name, "count": 1, "minCudaVersion": _CUDA},
            "disk": wanted.disk_gb,
            "stopAt": stop_at.isoformat(timespec="seconds"),
            "entrypoint": ["bash", "-c"],
            "cmd": [start_script],
            "env": dict(settings),
            "restarts": {"policy": "NEVER", "terminateOnExit": True},
        }
        with _failing_as_the_port_says():
            async with self._client() as client:
                response = await client.post("/pods", json=pod)
            if response.status_code == httpx2.codes.BAD_REQUEST and _NONE_FREE in response.text:
                return None
            return read_others((await _accepted(response)).text, _PodMade).id

    async def rented(self) -> list[RentedGpu]:
        with _failing_as_the_port_says():
            async with self._client() as client:
                pods = read_others((await _accepted(await client.get("/pods"))).text, _Pods).pods
            return [_as_rented(pod, pod.gpu) for pod in pods if pod.status != _ENDED and pod.gpu is not None]

    async def placed(self) -> list[PlacedGpu]:
        with _failing_as_the_port_says():
            async with self._client() as client:
                response = await _accepted(await client.post(_GRAPHQL, json={"query": _PLACED}))
            if read_others(response.text, _GraphqlRefusal).errors:
                raise ValueError(response.text)
            return [
                PlacedGpu(
                    pod.id,
                    pod.name,
                    pod.machine_id,
                    pod.machine.data_center_id,
                    pod.machine.gpu_type_id,
                    pod.created_at,
                )
                for pod in read_others(response.text, _GraphqlAnswer).data.myself.pods
                if pod.machine_id and pod.machine and pod.machine.gpu_type_id
            ]

    async def log(self, gpu: GpuId) -> str | None:
        lines: list[str] = []
        ask = {"tail": _RUNPOD_LOG_LINES}
        with _failing_as_the_port_says():
            try:
                async with (
                    asyncio.timeout(_RUNPOD_LOG_SECONDS),
                    self._client() as client,
                    client.stream("GET", f"/pods/{gpu}/logs", params=ask) as response,
                ):
                    if response.status_code == httpx2.codes.NOT_FOUND:
                        return None
                    await _accepted(response)
                    await _read_until_quiet(response, lines, gpu=gpu)
            except TimeoutError:
                log.info("The RunPod log of %s is read no further than %s seconds of it", gpu, _RUNPOD_LOG_SECONDS)
        return "".join(lines) or None

    async def end(self, gpu: GpuId) -> None:
        with _failing_as_the_port_says():
            async with self._client() as client:
                response = await client.delete(f"/pods/{gpu}")
            if response.status_code != httpx2.codes.NOT_FOUND:
                await _accepted(response)


def _as_rented(pod: _Pod, gpu: _PodsGpu) -> RentedGpu:
    if pod.disk is None:
        raise ValueError(f"{pod.name} has no disk")
    dollars_per_hour = _with_disk(pod.cost, pod.disk)
    return RentedGpu(pod.id, pod.name, _STATES[pod.status], gpu.id, dollars_per_hour, pod.created_at)


def _with_disk(dollars_per_hour: float, disk_gb: int) -> Decimal:
    return Decimal(str(dollars_per_hour)) + _DISK_DOLLARS_PER_GB_HOUR * disk_gb


@contextmanager
def _failing_as_the_port_says() -> Generator[None, None, None]:
    try:
        yield
    except (httpx2.HTTPError, ValueError, KeyError, InvalidOperation) as failed:
        raise RunPodFailed(f"{type(failed).__name__}: {failed}") from failed


async def _read_until_quiet(response: httpx2.Response, lines: MutableSequence[str], *, gpu: GpuId) -> None:
    texts = response.aiter_lines()
    while True:
        try:
            async with asyncio.timeout(_RUNPOD_LOG_QUIET_SECONDS if lines else None):
                text = await anext(texts)
        except (TimeoutError, StopAsyncIteration):
            return
        if not text.startswith("data:"):
            continue
        try:
            event = read_others(text.removeprefix("data:"), _Logged)
            lines.append(f"{event.source.capitalize()}: {event.line}\n")
        except ValueError:
            log.warning("Unreadable event in the RunPod log of %s: %s", gpu, text, exc_info=True)


async def _accepted(response: httpx2.Response) -> httpx2.Response:
    if response.is_client_error:
        await response.aread()
        raise Refused(response.text)
    return response.raise_for_status()
