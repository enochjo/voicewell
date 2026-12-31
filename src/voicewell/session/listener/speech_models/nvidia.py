import copy
from collections.abc import Sequence
from dataclasses import dataclass

import torch
from transformers import AutoModelForCTC, AutoModelForMultimodalLM, Cache, OmniASRForConditionalGeneration

from voicewell.session.listener.speech_models import Read
from voicewell.session.listener.speech_models.eight_bits import put_in_eight_bits
from voicewell.shared.speech_models import Precision

__all__ = ["NvidiaEncoder", "NvidiaLlm"]

_NUMBERS = torch.bfloat16


class NvidiaEncoder:
    def __init__(self, folder: str, *, precision: Precision, device: torch.device) -> None:
        self._model = AutoModelForCTC.from_pretrained(folder, local_files_only=True, dtype=_NUMBERS)
        _put_on(device, self._model, precision)

    def __call__(self, sounds: Sequence[torch.Tensor]) -> Sequence[torch.Tensor]:
        padded = torch.nn.utils.rnn.pad_sequence([*sounds], batch_first=True)
        is_sound = torch.arange(padded.shape[1])[None] < torch.tensor([len(sound) for sound in sounds])[:, None]
        device = self._model.device
        chances: torch.Tensor = self._model(
            input_values=padded[:, None].to(device, _NUMBERS), padding_mask=is_sound.long().to(device)
        ).logits
        return [*chances.float()]


class NvidiaLlm:
    def __init__(self, folder: str, *, precision: Precision, device: torch.device) -> None:
        self._model = AutoModelForMultimodalLM.from_pretrained(folder, local_files_only=True, dtype=_NUMBERS)
        _put_on(device, self._model, precision)

    def __call__(self, sound: torch.Tensor) -> "_Cached":
        spoken = self._model.get_audio_features(sound[None, None].to(self._model.device, _NUMBERS)).pooler_output
        return _Cached(self._model, self._model(inputs_embeds=spoken[None], use_cache=True, logits_to_keep=1).cache)


@dataclass(frozen=True)
class _Cached:
    model: OmniASRForConditionalGeneration
    cache: Cache

    def reads(self, tokens: Sequence[int]) -> Read:
        cache = _of_its_own(self.cache)
        written = self.model(input_ids=torch.tensor([[*tokens]], device=self.model.device), cache=cache)
        return Read(written.logits[0].float(), _Cached(self.model, cache))

    def without(self, *, last: int) -> "_Cached":
        cache = _of_its_own(self.cache)
        cache.crop(-last)
        return _Cached(self.model, cache)


def _of_its_own(cache: Cache) -> Cache:
    another = copy.copy(cache)
    another.layers = [copy.copy(layer) for layer in cache.layers]
    return another


def _put_on(device: torch.device, model: torch.nn.Module, precision: Precision) -> None:
    assert precision != "4-bit", "setting up offers 4 bits only on a Mac"
    if precision == "8-bit":
        put_in_eight_bits(model)
    model.to(device).eval()
