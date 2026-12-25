import bisect
import itertools
from collections.abc import Mapping

import torch
from transformers import AutoModelForTokenClassification, AutoTokenizer, PreTrainedModel, PreTrainedTokenizerBase

from voicewell.session.bubbles.punctuator import Case, Mark, Written, each_sentence_capitalised

_MODEL = "Horizon-Labs/multilingual-punctuation-truecase-small"
_MODEL_REVISION = "7659418dcd2c0e44ecc6da3ea92e8443e3cf0f85"
_CASES: Mapping[str, Case] = {"lower": "lower", "Cap": "capitalised", "UPPER": "upper"}
_MARKS: Mapping[str, Mark] = {"0": "", ".": ".", ",": ",", "?": "?", "-": "", ":": ""}


class GpuPunctuator:
    def __init__(self) -> None:
        self._device = torch.device("cuda")
        tokenizer: PreTrainedTokenizerBase = AutoTokenizer.from_pretrained(_MODEL, revision=_MODEL_REVISION)
        self._tokenizer = tokenizer
        model = AutoModelForTokenClassification.from_pretrained(_MODEL, revision=_MODEL_REVISION, dtype=torch.float32)
        model.to(self._device).eval()
        self._model: PreTrainedModel = model
        labels: Mapping[int, str] = model.config.id2label
        self._meant = {number: _meant(label) for number, label in labels.items()}

    def written(self, words: tuple[str, ...]) -> tuple[Written, ...]:
        read = self._tokenizer(" ".join(words), return_offsets_mapping=True)
        with torch.inference_mode():
            logits = self._model(input_ids=torch.tensor([read["input_ids"]], device=self._device)).logits
        labels: list[int] = logits[0].argmax(dim=-1).tolist()
        real = [(end, label) for (start, end), label in zip(read["offset_mapping"], labels, strict=True) if end > start]
        after_each = itertools.accumulate(len(word) + 1 for word in words)
        return each_sentence_capitalised(
            [
                self._meant[real[bisect.bisect_left(real, after, key=lambda token: token[0]) - 1][1]]
                for after in after_each
            ]
        )


def _meant(label: str) -> Written:
    mark, _, case = label.partition("|")
    return Written(_CASES[case], _MARKS[mark])
