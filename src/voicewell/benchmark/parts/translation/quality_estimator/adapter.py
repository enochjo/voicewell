from collections.abc import Callable, Generator, Iterator, Sequence
from contextlib import contextmanager

import torch
from huggingface_hub import snapshot_download
from transformers import AutoTokenizer, MT5ForConditionalGeneration

from voicewell.benchmark.machine import Stopped
from voicewell.shared.clock import MachineClock
from voicewell.shared.machine_memory import a_run

_MODEL = "google/metricx-24-hybrid-large-v2p6-bfloat16"
_MODEL_REVISION = "febb720e29a059df2e8af3ffd71dcdc9e0a24910"
_MODEL_FILES = ("config.json", "pytorch_model.bin")
_WORD_PIECES = "google/mt5-large"
_WORD_PIECES_REVISION = "50b7223e98fcd124b0cabb1ec81bc6324c7df107"
_SCORE_PIECE = 250089
_WORST = 25.0
_LONGEST = 1536
_BATCH = 32
_MEMORY_MB = 5_700


type _Estimate = Callable[[Sequence[tuple[str, str]]], list[float]]


class MetricX:
    def __init__(self, clock: MachineClock) -> None:
        self._clock = clock

    @property
    def model(self) -> str:
        return f"{_MODEL}@{_MODEL_REVISION}"

    def estimates(self, shown: Sequence[tuple[str, str]]) -> Iterator[list[float]]:
        with _stopped_if_unloaded():
            kept = snapshot_download(_MODEL, revision=_MODEL_REVISION, allow_patterns=[*_MODEL_FILES])
        with a_run("the Benchmark's judging", self._clock, megabytes=_MEMORY_MB):
            yield from _judged(shown, kept)
            torch.mps.empty_cache()


def _judged(shown: Sequence[tuple[str, str]], kept: str) -> Iterator[list[float]]:
    with _stopped_if_unloaded():
        estimated = _load(kept)
    for start in range(0, len(shown), _BATCH):
        yield estimated(shown[start : start + _BATCH])


@contextmanager
def _stopped_if_unloaded() -> Generator[None, None, None]:
    try:
        yield
    except (OSError, ValueError, RuntimeError) as failed:
        raise Stopped(
            f"The Quality estimate model couldn't be downloaded or loaded ({type(failed).__name__}): check the "
            "machine is online and has 3 GB free, then run scripts/bench translation again."
        ) from failed


def _load(kept: str) -> _Estimate:
    word_pieces = AutoTokenizer.from_pretrained(_WORD_PIECES, revision=_WORD_PIECES_REVISION)
    model: torch.nn.Module = MT5ForConditionalGeneration.from_pretrained(kept, local_files_only=True, dtype="auto")
    device = torch.device("mps")
    model.to(device).eval()

    def estimated(batch: Sequence[tuple[str, str]]) -> list[float]:
        given = word_pieces(
            [f"source: {said} candidate: {translation}" for said, translation in batch],
            add_special_tokens=False,
            max_length=_LONGEST,
            truncation=True,
            padding=True,
            return_tensors="pt",
        ).to(device)
        first_step = torch.zeros((len(batch), 1), dtype=torch.long, device=device)
        with torch.inference_mode():
            read = model(input_ids=given.input_ids, attention_mask=given.attention_mask, decoder_input_ids=first_step)
        estimates: list[float] = torch.clamp(read.logits[:, 0, _SCORE_PIECE], 0, _WORST).float().tolist()
        return estimates

    return estimated
