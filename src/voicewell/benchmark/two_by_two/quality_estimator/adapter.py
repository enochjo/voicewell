"""The Quality estimator's adapter: gives each Clause's translation its Quality estimate against the Final words it came
from alone, with no reference translation, on the Mac's graphics chip, its model downloaded once and kept on the Mac."""

from collections.abc import Sequence
from typing import Any

import torch
from huggingface_hub import snapshot_download
from transformers import AutoTokenizer, MT5ForConditionalGeneration

from voicewell.benchmark.stopped import Stopped

# MetricX-24 Hybrid Large in bfloat16, Apache 2.0: the best of those tried at Korean with no reference that fits the
# owner's Mac (docs/research/korean-translation-scores-on-the-mac.md, on branch research/korean-mt-metrics).
_MODEL = "google/metricx-24-hybrid-large-v2p6-bfloat16"
_MODEL_REVISION = "febb720e29a059df2e8af3ffd71dcdc9e0a24910"
# Google's own weights only: asked for the model by name, transformers also fetches a converted copy, doubling the
# download to 4.6 GB, and that copy loads in 6 s rather than 1 s, measured.
_MODEL_FILES = ["config.json", "pytorch_model.bin"]
# MetricX-24 Large's word pieces are mT5 Large's, as Google's own instructions name.
_WORD_PIECES = "google/mt5-large"
_WORD_PIECES_REVISION = "50b7223e98fcd124b0cabb1ec81bc6324c7df107"
# MetricX reads its score from this word piece's place at the first decoder step, <extra_id_10>, then clips it.
_SCORE_PIECE = 250089
_WORST = 25.0
# The longest input MetricX-24 was trained on, in word pieces; a Clause is far shorter.
_LONGEST = 1536
# Clauses scored at once; 32 took about 14 s per 400 on the owner's M1, measured.
_BATCH = 32


class MetricX:
    """The Quality estimator, downloaded from Hugging Face the first time it estimates and kept on the Mac, then loaded
    onto the graphics chip on each first estimating, never before."""

    def __init__(self) -> None:
        self._loaded: tuple[Any, Any] | None = None

    @property
    def model(self) -> str:
        return f"{_MODEL}@{_MODEL_REVISION}"

    def estimates(self, shown: Sequence[tuple[str, str]]) -> list[float]:
        """The Quality estimate of each of `shown`, a Clause's Final words and its translation, in order, 0 to 25, lower
        being better. Raises Stopped, in one line naming what to do, when the model can't be loaded."""
        word_pieces, model = self._load()
        scored: list[float] = []
        for start in range(0, len(shown), _BATCH):
            batch = shown[start : start + _BATCH]
            # Google's predict.py drops the end-of-text marker mT5's word pieces add, so none is added.
            given = word_pieces(
                [f"source: {said} candidate: {translation}" for said, translation in batch],
                add_special_tokens=False,
                max_length=_LONGEST,
                truncation=True,
                padding=True,
                return_tensors="pt",
            ).to(model.device)
            first_step = torch.zeros((len(batch), 1), dtype=torch.long, device=model.device)
            with torch.inference_mode():
                read = model(
                    input_ids=given.input_ids, attention_mask=given.attention_mask, decoder_input_ids=first_step
                )
            scored += torch.clamp(read.logits[:, 0, _SCORE_PIECE], 0, _WORST).float().tolist()
        return scored

    def _load(self) -> tuple[Any, Any]:
        if self._loaded is None:
            try:
                word_pieces = AutoTokenizer.from_pretrained(_WORD_PIECES, revision=_WORD_PIECES_REVISION)
                kept = snapshot_download(_MODEL, revision=_MODEL_REVISION, allow_patterns=_MODEL_FILES)
                model: Any = MT5ForConditionalGeneration.from_pretrained(kept, dtype="auto")
            except (OSError, ValueError, RuntimeError) as failed:
                raise Stopped(
                    f"The Quality estimate model couldn't be downloaded or loaded ({type(failed).__name__}): check the "
                    "Mac is online and has 3 GB free, then run scripts/bench translation again."
                ) from failed
            self._loaded = (word_pieces, model.to(torch.device("mps")).eval())
        return self._loaded
