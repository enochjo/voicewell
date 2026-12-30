import logging
import os
from collections.abc import AsyncGenerator, AsyncIterator, Callable, Generator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

import httpx2

from voicewell.gpus.runpod import Card, GpuId, GpuState, NoLog, NoneFree, Refused, RentedGpu, RunPodFailed
from voicewell.shared.keys import Key
from voicewell.shared.tasks import OutOfTime, within
from voicewell.shared.web import Json, Site, key_header
from voicewell.shared.wire import Unreadable, read_answer

log = logging.getLogger(__name__)

_API = "https://api.runpod.io/v2"
_TEMPLATE_IMAGE = "runpod/pytorch:1.0.2-cu1281-torch280-ubuntu2404"
_CUDA = "12.8"
_DISK_GB = 50
_DISK_DOLLARS_PER_GB_HOUR = Decimal("0.10") / (28 * 24)
_DISK_DOLLARS_PER_HOUR = _DISK_DOLLARS_PER_GB_HOUR * _DISK_GB
_STATES: Mapping[str, GpuState] = {
    "PROVISIONING": GpuState.WAITING,
    "STARTING": GpuState.STARTING,
    "RUNNING": GpuState.RUNNING,
    "EXITED": GpuState.STOPPED,
    "ERROR": GpuState.STOPPED,
}
_ENDED = "TERMINATED"
_NONE_FREE = "no longer any instances available"
_ANSWERS_WITHIN = timedelta(seconds=40)
_RUNPOD_LOG_LINES = 5000
_RUNPOD_LOG_QUIET_FOR = timedelta(seconds=0.5)
_RUNPOD_LOG_WITHIN = timedelta(seconds=5)


def runpod_with_the_clouds_key() -> "RunPodAdapter":
    return RunPodAdapter(None, lambda: httpx2.AsyncHTTPTransport(proxy=os.environ.get("HTTPS_PROXY")))


@dataclass(frozen=True)
class _Price:
    secure: Decimal | None


@dataclass(frozen=True)
class _Offered:
    id: str
    price: _Price
    memory: int
    manufacturer: str
    secure: bool


@dataclass(frozen=True)
class _Catalog:
    gpus: tuple[_Offered, ...]


@dataclass(frozen=True)
class _PodsGpu:
    id: str


@dataclass(frozen=True)
class _Pod:
    id: GpuId
    name: str
    status: str
    gpu: _PodsGpu | None
    cost: Decimal
    disk: int
    created_at: datetime


@dataclass(frozen=True)
class _Pods:
    pods: tuple[_Pod, ...]


@dataclass(frozen=True)
class _PodMade:
    id: GpuId


@dataclass(frozen=True)
class _Logged:
    source: str
    line: str


class RunPodAdapter:
    def __init__(self, api_key: Key | None, made: Callable[[], httpx2.AsyncBaseTransport]) -> None:
        headers = {} if api_key is None else key_header(api_key)
        self._runpod = Site(_API, made, headers, _ANSWERS_WITHIN)

    async def cards(self) -> list[Card]:
        with _failing_as_the_port_says():
            catalog = read_answer(await self._runpod.get("/catalog/gpus", {}), _Catalog)
        return [
            Card(
                gpu.id,
                gpu.price.secure + _DISK_DOLLARS_PER_HOUR,
                gpu.memory,
                "NVIDIA" if gpu.manufacturer == "NVIDIA" else "another",
            )
            for gpu in catalog.gpus
            if gpu.secure and gpu.price.secure is not None
        ]

    async def rent(
        self, name: str, card: Card, *, start_script: str, settings: Mapping[str, str], stop_at: datetime
    ) -> GpuId | NoneFree:
        pod = {
            "name": name,
            "image": _TEMPLATE_IMAGE,
            "cloud": "SECURE",
            "gpu": {"id": card.name, "count": 1, "minCudaVersion": _CUDA},
            "disk": _DISK_GB,
            "stopAt": stop_at.isoformat(timespec="seconds"),
            "entrypoint": ["bash", "-c"],
            "cmd": [start_script],
            "env": dict(settings),
            "restarts": {"policy": "NEVER", "terminateOnExit": True},
        }
        with _failing_as_the_port_says():
            try:
                made = await self._runpod.post("/pods", Json(pod))
            except httpx2.HTTPStatusError as failed:
                if failed.response.status_code != httpx2.codes.BAD_REQUEST or _NONE_FREE not in failed.response.text:
                    raise
                return NoneFree()
            return read_answer(made, _PodMade).id

    async def rented(self) -> list[RentedGpu]:
        with _failing_as_the_port_says():
            pods = read_answer(await self._runpod.get("/pods", {}), _Pods).pods
            return [
                RentedGpu(
                    pod.id,
                    name=pod.name,
                    state=_state(pod.status),
                    card=pod.gpu.id,
                    dollars_per_hour=pod.cost + _DISK_DOLLARS_PER_GB_HOUR * pod.disk,
                    rented_at=pod.created_at,
                )
                for pod in pods
                if pod.status != _ENDED and pod.gpu is not None
            ]

    async def log(self, gpu: GpuId) -> str | NoLog:
        said = list[str]()

        async def heard() -> None:
            async with self._runpod.lines(f"/pods/{gpu}/logs", {"tail": _RUNPOD_LOG_LINES}) as lines:
                async for line in _lines_until_quiet(lines, gpu):
                    said.append(line)

        with _failing_as_the_port_says():
            try:
                done = await within(heard(), _RUNPOD_LOG_WITHIN)
            except httpx2.HTTPStatusError as failed:
                if failed.response.status_code != httpx2.codes.NOT_FOUND:
                    raise
                return NoLog()
        if isinstance(done, OutOfTime):
            log.info("The RunPod log of %s is read no further than %s of it", gpu, _RUNPOD_LOG_WITHIN)
        return "".join(said) if said else NoLog()

    async def end(self, gpu: GpuId) -> None:
        with _failing_as_the_port_says():
            await self._runpod.take_away(f"/pods/{gpu}")


@contextmanager
def _failing_as_the_port_says() -> Generator[None, None, None]:
    try:
        yield
    except httpx2.HTTPStatusError as failed:
        if failed.response.is_client_error:
            raise Refused(failed.response.text) from failed
        raise RunPodFailed(str(failed)) from failed
    except (httpx2.HTTPError, ValueError) as failed:
        raise RunPodFailed(f"{type(failed).__name__}: {failed}") from failed


def _state(status: str) -> GpuState:
    if status not in _STATES:
        raise ValueError(f"RunPod says that a GPU is {status}")
    return _STATES[status]


async def _lines_until_quiet(lines: AsyncIterator[str], gpu: GpuId) -> AsyncGenerator[str, None]:
    quiet_after: timedelta | None = None
    while True:
        text = await within(anext(lines, None), quiet_after)
        if text is None or isinstance(text, OutOfTime):
            return
        if text.startswith("data:") and not isinstance(
            event := _event_in(text.removeprefix("data:"), gpu=gpu), Unreadable
        ):
            yield f"{event.source.capitalize()}: {event.line}\n"
            quiet_after = _RUNPOD_LOG_QUIET_FOR


def _event_in(text: str, *, gpu: GpuId) -> _Logged | Unreadable:
    try:
        return read_answer(text, _Logged)
    except ValueError as wrong:
        log.warning("Unreadable event in the RunPod log of %s: %s", gpu, wrong)
        return Unreadable()
