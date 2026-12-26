from collections.abc import Callable, Sequence

import torch
from huggingface_hub import snapshot_download
from transformers import AutoTokenizer, MT5ForConditionalGeneration

from voicewell.benchmark.machine import Stopped

_MODEL = "google/metricx-24-hybrid-large-v2p6-bfloat16"
_MODEL_REVISION = "febb720e29a059df2e8af3ffd71dcdc9e0a24910"
_MODEL_FILES = ("config.json", "pytorch_model.bin")
_WORD_PIECES = "google/mt5-large"
_WORD_PIECES_REVISION = "50b7223e98fcd124b0cabb1ec81bc6324c7df107"
_SCORE_PIECE = 250089
_WORST = 25.0
_LONGEST = 1536
_BATCH = 32


type _Estimate = Callable[[Sequence[tuple[str, str]]], list[float]]


class MetricX:
    def __init__(self) -> None:
        self._loaded: _Estimate | None = None

    @property
    def model(self) -> str:
        return f"{_MODEL}@{_MODEL_REVISION}"

    def estimates(self, shown: Sequence[tuple[str, str]]) -> list[float]:
        if self._loaded is None:
            self._loaded = _load()
        scored: list[float] = []
        for start in range(0, len(shown), _BATCH):
            scored += self._loaded(shown[start : start + _BATCH])
        return scored


def _load() -> _Estimate:
    try:
        word_pieces = AutoTokenizer.from_pretrained(_WORD_PIECES, revision=_WORD_PIECES_REVISION)
        kept = snapshot_download(_MODEL, revision=_MODEL_REVISION, allow_patterns=[*_MODEL_FILES])
        model: torch.nn.Module = MT5ForConditionalGeneration.from_pretrained(kept, local_files_only=True, dtype="auto")
    except (OSError, ValueError, RuntimeError) as failed:
        raise Stopped(
            f"The Quality estimate model couldn't be downloaded or loaded ({type(failed).__name__}): check the "
            "machine is online and has 3 GB free, then run scripts/bench translation again."
        ) from failed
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
