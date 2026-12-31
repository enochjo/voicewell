import asyncio
import sys
from collections.abc import Callable, Generator
from concurrent.futures import Executor, ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Literal

import torch

from voicewell.session.listener import ModelsDontFit
from voicewell.shared.machines import NEEDS, gpu_made_by, this_machine

_SAID_WITHOUT_A_TYPE = "out of memory"


@dataclass(frozen=True)
class Gpu:
    device: torch.device
    scores_ctc: torch.device
    attention: Literal["sdpa", "eager"]
    threads: Executor | None
    falls_behind: bool
    gives_back_memory: Callable[[], None] | None

    async def does[A, B](self, work: Callable[[A], B], on: A) -> B:
        return await asyncio.get_running_loop().run_in_executor(self.threads, self._done, work, on)

    def _done[A, B](self, work: Callable[[A], B], on: A) -> B:
        try:
            return work(on)
        finally:
            if self.gives_back_memory is not None:
                self.gives_back_memory()


def _empty_both_caches() -> None:
    import mlx.core as mx

    torch.mps.empty_cache()
    mx.clear_cache()


def gpu_here() -> Gpu:
    match gpu_made_by(this_machine()):
        case "NVIDIA" if torch.cuda.is_available():
            nvidia = torch.device("cuda")
            return Gpu(
                nvidia, scores_ctc=nvidia, attention="sdpa", threads=None, falls_behind=False, gives_back_memory=None
            )
        case "Apple" if torch.backends.mps.is_available():
            return Gpu(
                torch.device("mps"),
                scores_ctc=torch.device("cpu"),
                attention="eager",
                threads=ThreadPoolExecutor(max_workers=1),
                falls_behind=True,
                gives_back_memory=_empty_both_caches,
            )
        case _:
            sys.exit(f"{NEEDS}. PyTorch finds neither here, and the models never run on a CPU.")


@contextmanager
def has_to_fit() -> Generator[None]:
    try:
        yield
    except RuntimeError as failed:
        if isinstance(failed, torch.OutOfMemoryError) or _SAID_WITHOUT_A_TYPE in str(failed):
            raise ModelsDontFit from failed
        raise
