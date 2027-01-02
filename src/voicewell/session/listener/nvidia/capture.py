from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Protocol

import torch

__all__ = ["Captures", "CudaCaptures", "Pass", "Size"]


@dataclass(frozen=True)
class Size:
    rows: int
    length: int


type Pass = Callable[[], torch.Tensor]
type Captures = Callable[[Mapping[Size, Pass]], Mapping[Size, Pass]]


class _Graph(Protocol):
    def capture_begin(self, pool: object) -> None: ...

    def capture_end(self) -> None: ...

    def replay(self) -> None: ...


_new_graph: Callable[[], _Graph] = torch.cuda.CUDAGraph
_new_stream: Callable[[], torch.cuda.Stream] = torch.cuda.Stream
_new_memory: Callable[[], object] = torch.cuda.graph_pool_handle


class CudaCaptures:
    def __init__(self) -> None:
        self._stream = _new_stream()
        self._memory = _new_memory()

    @torch.inference_mode()
    def __call__(self, passes: Mapping[Size, Pass]) -> Mapping[Size, Pass]:
        largest_first = sorted(passes, key=lambda size: (size.rows, size.length), reverse=True)
        largest = passes[largest_first[0]]()
        torch.cuda.synchronize()
        with torch.cuda.stream(self._stream):
            captured = {size: self._as_one_launch(passes[size], into=largest) for size in largest_first}
        torch.cuda.empty_cache()
        return captured

    def _as_one_launch(self, run: Pass, *, into: torch.Tensor) -> Pass:
        graph = _new_graph()
        graph.capture_begin(self._memory)
        made = run()
        kept = into[: made.shape[0], ..., : made.shape[-2], :]
        kept.copy_(made)
        graph.capture_end()

        def again() -> torch.Tensor:
            graph.replay()
            return kept

        return again
