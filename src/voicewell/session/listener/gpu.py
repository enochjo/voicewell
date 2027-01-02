import asyncio
import sys
from collections.abc import Callable, Generator
from concurrent.futures import Executor, ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass
from functools import partial

import torch
from transformers.models.nemotron3_diarization.configuration_nemotron3_diarization import (
    Nemotron3DiarizationStreamingConfig,
)

from voicewell.session.listener import ModelsDontFit
from voicewell.session.listener.diarizer import DiarizerNetwork
from voicewell.session.listener.speech_models import Does, Encoder, Llm
from voicewell.shared.machines import NEEDS, GpuMaker, gpu_made_by, this_machine
from voicewell.shared.speech_models import Precision
from voicewell.shared.voiceprints import VoiceprintModel

_SAID_WITHOUT_A_TYPE = ("out of memory", "malloc", "Insufficient Memory")
_CORES_LEAVING_SOME_FOR_OTHERS = 2
_THREADS_THAT_ONLY_LAUNCH = 1
_ONE_AS_MORE_IS_UNTRIED_ON_A_MAC = 1
_LESS_OF_THE_LAST_MOMENTS = Nemotron3DiarizationStreamingConfig(fifo_length=40, speaker_cache_update_period=40)


@dataclass(frozen=True)
class Gpu:
    maker: GpuMaker
    encoder: Callable[[str], Encoder]
    llm: Callable[[str], Llm]
    diarizer: Callable[[str], DiarizerNetwork]
    remembering: Nemotron3DiarizationStreamingConfig
    voiceprint: Callable[[str], Callable[[torch.Tensor], torch.Tensor]]
    cpu_threads: int
    at_once: int
    does_one_thing_at_a_time: bool
    does: Does


@dataclass(frozen=True)
class _InThreads:
    threads: Executor | None

    async def __call__[A, B](self, work: Callable[[A], B], on: A) -> B:
        return await asyncio.get_running_loop().run_in_executor(self.threads, torch.inference_mode()(work), on)


def gpu_here(precision: Precision) -> Gpu:
    match gpu_made_by(this_machine()):
        case "NVIDIA":
            if not torch.cuda.is_available():
                sys.exit(f"{NEEDS}. PyTorch finds no NVIDIA card here, and the models never run on a CPU.")
            assert precision != "4-bit", "an NVIDIA card is offered only its own Precisions"
            from voicewell.session.listener.nvidia import (
                SIDE_BY_SIDE,
                CudaCaptures,
                NvidiaDiarizer,
                NvidiaEncoder,
                NvidiaLlm,
            )

            card, captures = torch.device("cuda"), CudaCaptures()
            return Gpu(
                maker="NVIDIA",
                encoder=partial(NvidiaEncoder, precision=precision, device=card, captures=captures),
                llm=partial(NvidiaLlm, precision=precision, device=card, captures=captures),
                diarizer=partial(NvidiaDiarizer, device=card),
                remembering=Nemotron3DiarizationStreamingConfig(),
                voiceprint=partial(VoiceprintModel, device=card),
                cpu_threads=_THREADS_THAT_ONLY_LAUNCH,
                at_once=SIDE_BY_SIDE,
                does_one_thing_at_a_time=False,
                does=_InThreads(None),
            )
        case "Apple":
            from voicewell.session.listener.apple import AppleDiarizer, AppleEncoder, AppleLlm, AppleVoiceprint

            return Gpu(
                maker="Apple",
                encoder=partial(AppleEncoder, precision=precision),
                llm=partial(AppleLlm, precision=precision),
                diarizer=AppleDiarizer,
                remembering=_LESS_OF_THE_LAST_MOMENTS,
                voiceprint=AppleVoiceprint,
                cpu_threads=_CORES_LEAVING_SOME_FOR_OTHERS,
                at_once=_ONE_AS_MORE_IS_UNTRIED_ON_A_MAC,
                does_one_thing_at_a_time=True,
                does=_InThreads(ThreadPoolExecutor(max_workers=1)),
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
