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
from transformers.models.nemotron3_diarization.configuration_nemotron3_diarization import (
    Nemotron3DiarizationStreamingConfig,
)

from voicewell.session.listener import ModelsDontFit
from voicewell.session.listener.diarizer import AS_MADE, LESS_OF_THE_LAST_MOMENTS, DiarizerNetwork
from voicewell.session.listener.speech_models import Encoder, Llm
from voicewell.shared.machines import NEEDS, GpuMaker, gpu_made_by, this_machine
from voicewell.shared.speech_models import Precision
from voicewell.shared.voiceprints import VoiceprintModel

_SAID_WITHOUT_A_TYPE = ("out of memory", "malloc", "Insufficient Memory")
_CORES_LEAVING_SOME_FOR_OTHERS = 2
_CGROUPS = Path("/sys/fs/cgroup")


class Turns:
    def __init__(self, threads: Executor | None) -> None:
        self._threads = threads
        self.unfinished = _Unfinished()

    async def does[A, B](self, work: Callable[[A], B], on: A) -> B:
        return await asyncio.get_running_loop().run_in_executor(self._threads, torch.inference_mode()(work), on)

    async def lets_others_finish(self) -> None:
        while self._threads is not None and not self.unfinished.none.is_set():
            await self.unfinished.none.wait()


class _Unfinished:
    def __init__(self) -> None:
        self.none = asyncio.Event()
        self.none.set()
        self._count = 0

    @contextmanager
    def one_more(self) -> Generator[None]:
        self._count += 1
        self.none.clear()
        try:
            yield
        finally:
            self._count -= 1
            if not self._count:
                self.none.set()


@dataclass(frozen=True)
class Gpu:
    maker: GpuMaker
    encoder: Callable[[str], Encoder]
    llm: Callable[[str], Llm]
    diarizer: Callable[[str], DiarizerNetwork]
    remembering: Nemotron3DiarizationStreamingConfig
    voiceprint: Callable[[str], Callable[[torch.Tensor], torch.Tensor]]
    cores: int
    turns: Turns


def gpu_here(precision: Precision) -> Gpu:
    match gpu_made_by(this_machine()):
        case "NVIDIA":
            if not torch.cuda.is_available():
                sys.exit(f"{NEEDS}. PyTorch finds no NVIDIA card here, and the models never run on a CPU.")
            assert precision != "4-bit", "an NVIDIA card is offered only its own Precisions"
            from voicewell.session.listener.nvidia import NvidiaDiarizer, NvidiaEncoder, NvidiaLlm

            card = torch.device("cuda")
            return Gpu(
                maker="NVIDIA",
                encoder=partial(NvidiaEncoder, precision=precision, device=card),
                llm=partial(NvidiaLlm, precision=precision, device=card),
                diarizer=partial(NvidiaDiarizer, device=card),
                remembering=AS_MADE,
                voiceprint=partial(VoiceprintModel, device=card),
                cores=_cores_offered(),
                turns=Turns(None),
            )
        case "Apple":
            from voicewell.session.listener.apple import AppleDiarizer, AppleEncoder, AppleLlm, AppleVoiceprint

            return Gpu(
                maker="Apple",
                encoder=partial(AppleEncoder, precision=precision),
                llm=partial(AppleLlm, precision=precision),
                diarizer=AppleDiarizer,
                remembering=LESS_OF_THE_LAST_MOMENTS,
                voiceprint=AppleVoiceprint,
                cores=_CORES_LEAVING_SOME_FOR_OTHERS,
                turns=Turns(ThreadPoolExecutor(max_workers=1)),
            )
        case None:
            sys.exit(f"{NEEDS}.")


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
