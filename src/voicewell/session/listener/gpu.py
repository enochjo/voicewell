import asyncio
import sys
from collections.abc import Callable
from concurrent.futures import Executor, ThreadPoolExecutor
from dataclasses import dataclass
from typing import Literal

import torch


@dataclass(frozen=True)
class Gpu:
    device: torch.device
    scores_ctc: torch.device
    attention: Literal["sdpa", "eager"]
    threads: Executor | None

    async def does[A, B](self, work: Callable[[A], B], on: A) -> B:
        return await asyncio.get_running_loop().run_in_executor(self.threads, work, on)


def gpu_here() -> Gpu:
    if torch.cuda.is_available():
        nvidia = torch.device("cuda")
        return Gpu(nvidia, scores_ctc=nvidia, attention="sdpa", threads=None)
    if torch.backends.mps.is_available() and torch.backends.mps.is_macos_or_newer(14, 0):
        return Gpu(
            torch.device("mps"),
            scores_ctc=torch.device("cpu"),
            attention="eager",
            threads=ThreadPoolExecutor(max_workers=1),
        )
    sys.exit(
        "The listener can't start: it needs an NVIDIA GPU with a working driver, or a Mac with Apple silicon and "
        "macOS 14 or later, and PyTorch finds neither here. The models never run on a CPU."
    )
