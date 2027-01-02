import math
import os
import subprocess
from collections.abc import Callable, Generator, MutableSequence, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, fields
from functools import partial
from pathlib import Path
from typing import Protocol, Self, override

import torch

from voicewell.benchmark.timing import Gauges, Step
from voicewell.session.listener.adapter import load_listener
from voicewell.session.listener.gpu import Gpu, gpu_here
from voicewell.session.listener.model_files import speech_model_folder
from voicewell.shared.clock import Clock, MachineClock
from voicewell.shared.speech_models import SpeechModels

_LOOKED_AT_EVERY_MS = 100
_CGROUPS = Path("/sys/fs/cgroup")

_steps = ContextVar[list[Callable[[], Step]]]("_steps")


class _TwoClocks(Clock, MachineClock, Protocol): ...


class CudaTimed:
    def __init__(self, speech_models: SpeechModels, clock: _TwoClocks) -> None:
        self._clock = clock
        for model in speech_models.downloads_for("NVIDIA"):
            began = self._clock.machine_seconds()
            speech_model_folder(model)
            print(f"{model.name} downloaded in {self._clock.machine_seconds() - began:.1f} s", flush=True)
        began, gpu = self._clock.machine_seconds(), gpu_here("half")
        self.listener = load_listener(
            speech_models, _Stepped(**{each.name: getattr(gpu, each.name) for each in fields(gpu)}, clock=clock), clock
        )
        print(f"The models are loaded in {self._clock.machine_seconds() - began:.1f} s", flush=True)
        self.machine = f"{torch.cuda.get_device_name()}, {_cores_offered()} cores"

    @contextmanager
    def steps(self) -> Generator[Callable[[], Sequence[Step]]]:
        taken: list[Callable[[], Step]] = []
        before = _steps.set(taken)
        try:
            yield lambda: [step() for step in taken]
        finally:
            _steps.reset(before)

    @contextmanager
    def gauges(self) -> Generator[Callable[[], Gauges]]:
        began, cpu_began = self._clock.machine_seconds(), _cpu_seconds()
        read: list[Gauges] = []
        with subprocess.Popen(
            [
                "nvidia-smi",
                "--query-gpu=utilization.gpu",
                "--format=csv,noheader,nounits",
                f"--loop-ms={_LOOKED_AT_EVERY_MS}",
            ],
            stdout=subprocess.PIPE,
            text=True,
        ) as looking:
            try:
                yield lambda: read[0]
            finally:
                cores_used = (_cpu_seconds() - cpu_began) / (self._clock.machine_seconds() - began)
                looking.terminate()
                seen, _ = looking.communicate()
                whole = seen[: seen.rfind("\n") + 1].split()
                read.append(Gauges(tuple(map(float, whole)), cores_used))


@dataclass(frozen=True)
class _Stepped(Gpu):
    clock: MachineClock

    @override
    async def does[A, B](self, work: Callable[[A], B], on: A) -> B:
        taken = _steps.get(None)
        return await super().does(work if taken is None else partial(self._stepped, work, taken), on)

    def _stepped[A, B](self, work: Callable[[A], B], taken: MutableSequence[Callable[[], Step]], on: A) -> B:
        start, end = _mark(), _mark()
        began = self.clock.machine_seconds()
        start.record()
        done = work(on)
        end.record()
        seconds = self.clock.machine_seconds() - began
        named = work.func if isinstance(work, partial) else work
        name: str = getattr(named, "__name__", type(named).__name__)

        def step() -> Step:
            end.synchronize()
            return Step(name, seconds, start.elapsed_time(end) / 1000)

        taken.append(step)
        return done


class _Mark(Protocol):
    def record(self) -> None: ...

    def synchronize(self) -> None: ...

    def elapsed_time(self, until: Self) -> float: ...


_mark: Callable[[], _Mark] = partial(torch.cuda.Event, enable_timing=True)


def _cpu_seconds() -> float:
    used = os.times()
    return used.user + used.system


def _cores_offered() -> int:
    limits = [len(os.sched_getaffinity(0))]
    for v2 in _CGROUPS.glob("cpu.max"):
        quota, period = v2.read_text().split()
        if quota != "max":
            limits.append(math.floor(int(quota) / int(period)))
    for v1 in _CGROUPS.glob("*/cpu.cfs_quota_us"):
        microseconds = int(v1.read_text())
        if microseconds > 0:
            limits.append(math.floor(microseconds / int((v1.parent / "cpu.cfs_period_us").read_text())))
    return min(limits)
