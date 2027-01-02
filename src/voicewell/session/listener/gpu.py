import asyncio
import sys
from collections.abc import Callable, Generator
from concurrent.futures import Executor, ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass
from functools import partial

import torch

from voicewell.session.listener import ModelsDontFit
from voicewell.session.listener.diarizer import AS_MADE, FOR_A_CPU, DiarizerSettings
from voicewell.session.listener.speech_models import Encoder, Llm
from voicewell.shared.machines import NEEDS, GpuMaker, gpu_made_by, this_machine
from voicewell.shared.speech_models import Precision

_SAID_WITHOUT_A_TYPE = ("out of memory", "malloc", "Insufficient Memory")
_CORES_LEAVING_SOME_FOR_OTHERS = 2
_THREADS_THAT_ONLY_LAUNCH = 1
_ONE_SO_THAT_LIVE_WORDS_GET_IN_BETWEEN = 1


@dataclass(frozen=True)
class Gpu:
    maker: GpuMaker
    encoder: Callable[[str], Encoder]
    llm: Callable[[str], Llm]
    voices_on: torch.device
    diarizer: DiarizerSettings
    cpu_threads: int
    at_once: int
    threads: Executor | None

    async def does[A, B](self, work: Callable[[A], B], on: A) -> B:
        return await asyncio.get_running_loop().run_in_executor(self.threads, torch.inference_mode()(work), on)


def gpu_here(precision: Precision) -> Gpu:
    match gpu_made_by(this_machine()):
        case "NVIDIA":
            if not torch.cuda.is_available():
                sys.exit(f"{NEEDS}. PyTorch finds no NVIDIA card here, and the models never run on a CPU.")
            assert precision != "4-bit", "an NVIDIA card is offered only its own Precisions"
            from voicewell.session.listener.speech_models.nvidia import SIDE_BY_SIDE, NvidiaEncoder, NvidiaLlm

            card = torch.device("cuda")
            return Gpu(
                maker="NVIDIA",
                encoder=partial(NvidiaEncoder, precision=precision, device=card),
                llm=partial(NvidiaLlm, precision=precision, device=card),
                voices_on=card,
                diarizer=AS_MADE,
                cpu_threads=_THREADS_THAT_ONLY_LAUNCH,
                at_once=SIDE_BY_SIDE,
                threads=None,
            )
        case "Apple":
            from voicewell.session.listener.speech_models.apple import AppleEncoder, AppleLlm

            return Gpu(
                maker="Apple",
                encoder=partial(AppleEncoder, precision=precision),
                llm=partial(AppleLlm, precision=precision),
                voices_on=torch.device("cpu"),
                diarizer=FOR_A_CPU,
                cpu_threads=_CORES_LEAVING_SOME_FOR_OTHERS,
                at_once=_ONE_SO_THAT_LIVE_WORDS_GET_IN_BETWEEN,
                threads=ThreadPoolExecutor(max_workers=1),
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
