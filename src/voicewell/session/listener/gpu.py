import asyncio
import sys
from collections.abc import Callable
from concurrent.futures import Executor, ThreadPoolExecutor
from dataclasses import dataclass
from typing import Literal

import torch

from voicewell.shared.machines import NEEDS, gpu_made_by, this_machine


@dataclass(frozen=True)
class Gpu:
    device: torch.device
    scores_ctc: torch.device
    attention: Literal["sdpa", "eager"]
    threads: Executor | None

    async def does[A, B](self, work: Callable[[A], B], on: A) -> B:
        return await asyncio.get_running_loop().run_in_executor(self.threads, work, on)


def gpu_here() -> Gpu:
    match gpu_made_by(this_machine()):
        case "NVIDIA" if torch.cuda.is_available():
            nvidia = torch.device("cuda")
            return Gpu(nvidia, scores_ctc=nvidia, attention="sdpa", threads=None)
        case "Apple" if torch.backends.mps.is_available():
            return Gpu(
                torch.device("mps"),
                scores_ctc=torch.device("cpu"),
                attention="eager",
                threads=ThreadPoolExecutor(max_workers=1),
            )
        case _:
            sys.exit(f"{NEEDS}. PyTorch finds neither here, and the models never run on a CPU.")
