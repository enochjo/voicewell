"""The Quality estimator's adapter: gives each Clause's translation its Quality estimate against the Final words it came
from alone, with no reference translation, on the Mac's graphics chip, its model read once from the Model mirror."""

from collections.abc import Sequence
from typing import Any

import httpx2
import torch
from transformers import AutoTokenizer, MT5ForConditionalGeneration

from voicewell import model_mirror
from voicewell.benchmark.stopped import Stopped

# MetricX-24 Hybrid Large in bfloat16, Google's own weights only, its converted copy loading in 6 s rather than 1 s:
# the best tried at Korean with no reference on the Mac (docs/research/korean-translation-scores-on-the-mac.md).
_MODEL = model_mirror.PinnedModel(
    fetched_from="google/metricx-24-hybrid-large-v2p6-bfloat16 at febb720e29a059df2e8af3ffd71dcdc9e0a24910",
    licence="Apache 2.0",
    files={
        "config.json": "cdd5f7a2c8a9b3221ba0cb6a9c04ddcf335fcf8b110218e8c57b122dd79cb258",
        "pytorch_model.bin": "b1f2c03ab5ec5318a55b90b42eefa22431daa7b1a8e28a97a6aef23d18a24278",
        "README.md": "c9b46a3b61bd6c17c168a1bece69b3fb9f2bd47b6429b370bde0a5ec1fb38e27",
        "LICENSE": "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30",
    },
)
# MetricX-24 Large's word pieces are mT5 Large's, as Google's own instructions name.
_WORD_PIECES = model_mirror.PinnedModel(
    fetched_from="google/mt5-large at 50b7223e98fcd124b0cabb1ec81bc6324c7df107",
    licence="Apache 2.0",
    files={
        "config.json": "8658be26e4a56c58268d60d7fb3ac6f62bcbbd6ee01cbc4153bceed257c3c869",
        "spiece.model": "ef78f86560d809067d12bac6c09f19a462cb3af3f54d2b8acbba26e1433125d6",
        "special_tokens_map.json": "09059cedc26bc46bc09a52f05b92d4922e11917e87f3b92059bb1a63a59ab2c4",
        "tokenizer_config.json": "3be4bbd24c65845b1dc86186f3c7d1d61ac2e29154cb0d71133753562f8d1959",
        "README.md": "066ba977a0ef0a06525ed49c0e72e7216b8a18f30c890b4c873fc61e8ba04f2d",
        "LICENSE": "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30",
    },
)
# MetricX reads its score from this word piece's place at the first decoder step, <extra_id_10>, then clips it.
_SCORE_PIECE = 250089
_WORST = 25.0
# The longest input MetricX-24 was trained on, in word pieces; a Clause is far shorter.
_LONGEST = 1536
# Clauses scored at once; 32 took about 14 s per 400 on the owner's M1, measured.
_BATCH = 32


class MetricX:
    """The Quality estimator, read from the Model mirror the first time it estimates and kept on the Mac, then loaded
    onto the graphics chip on each first estimating, never before."""

    def __init__(self) -> None:
        self._loaded: tuple[Any, Any] | None = None

    @property
    def model(self) -> str:
        # Named as the estimates remembered before the Model mirror were, so they still count.
        return _MODEL.fetched_from.replace(" at ", "@")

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
                word_pieces = AutoTokenizer.from_pretrained(model_mirror.folder(_WORD_PIECES))
                model: Any = MT5ForConditionalGeneration.from_pretrained(model_mirror.folder(_MODEL), dtype="auto")
            except (OSError, ValueError, RuntimeError, httpx2.HTTPError) as failed:
                raise Stopped(
                    f"The Quality estimate model couldn't be downloaded or loaded ({type(failed).__name__}): check the "
                    "Mac is online and has 3 GB free, then run scripts/bench translation again."
                ) from failed
            self._loaded = (word_pieces, model.to(torch.device("mps")).eval())
        return self._loaded
