import asyncio
import math
import os
import sys
from collections.abc import Callable, Generator
from concurrent.futures import Executor, ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass
from functools import partial
from pathlib import Path

import torch

from voicewell.session.listener import ModelsDontFit
from voicewell.session.listener.diarizer import AS_MADE, FOR_A_CPU, DiarizerSettings
from voicewell.session.listener.speech_models import Encoder, Llm
from voicewell.shared.machines import NEEDS, gpu_made_by, this_machine
from voicewell.shared.speech_models import Precision

_SAID_WITHOUT_A_TYPE = ("out of memory", "malloc", "Insufficient Memory")
_CORES_LEAVING_SOME_FOR_OTHERS = 2
_CGROUPS = Path("/sys/fs/cgroup")


@dataclass(frozen=True)
class Gpu:
    encoder: Callable[[str], Encoder]
    llm: Callable[[str], Llm]
    voices_on: torch.device
    diarizer: DiarizerSettings
    cores: int
    threads: Executor | None

    async def does[A, B](self, work: Callable[[A], B], on: A) -> B:
        return await asyncio.get_running_loop().run_in_executor(self.threads, torch.inference_mode()(work), on)


def gpu_here(precision: Precision) -> Gpu:
    match gpu_made_by(this_machine()), precision:
        case "NVIDIA", "half" | "8-bit" as offered if torch.cuda.is_available():
            from voicewell.session.listener.speech_models.nvidia import NvidiaEncoder, NvidiaLlm

            card = torch.device("cuda")
            return Gpu(
                encoder=partial(NvidiaEncoder, precision=offered, device=card),
                llm=partial(NvidiaLlm, precision=offered, device=card),
                voices_on=card,
                diarizer=AS_MADE,
                cores=_cores_offered(),
                threads=None,
            )
        case "Apple", _:
            from voicewell.session.listener.speech_models.apple import AppleEncoder, AppleLlm

            return Gpu(
                encoder=partial(AppleEncoder, precision=precision),
                llm=partial(AppleLlm, precision=precision),
                voices_on=torch.device("cpu"),
                diarizer=FOR_A_CPU,
                cores=_CORES_LEAVING_SOME_FOR_OTHERS,
                threads=ThreadPoolExecutor(max_workers=1),
            )
        case _:
            sys.exit(f"{NEEDS}. PyTorch finds no NVIDIA card here, and the models never run on a CPU.")


@contextmanager
def has_to_fit() -> Generator[None]:
    try:
        yield
    except RuntimeError as failed:
        if isinstance(failed, torch.OutOfMemoryError) or any(said in str(failed) for said in _SAID_WITHOUT_A_TYPE):
            raise ModelsDontFit from failed
        raise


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
