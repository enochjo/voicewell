from collections.abc import Sequence

import torch
from transformers import AutoModelForCTC, AutoModelForMultimodalLM, Cache, OmniASRForConditionalGeneration

from voicewell.session.listener.speech_models.eight_bits import put_in_eight_bits
from voicewell.shared.speech_models import NvidiaPrecision

__all__ = ["NUMBERS", "NvidiaEncoder", "NvidiaLlm"]

NUMBERS = torch.bfloat16


class NvidiaEncoder:
    def __init__(self, folder: str, *, precision: NvidiaPrecision, device: torch.device) -> None:
        self._model = AutoModelForCTC.from_pretrained(folder, local_files_only=True, dtype=NUMBERS)
        _put_on(device, self._model, precision)

    def __call__(self, sounds: Sequence[torch.Tensor]) -> Sequence[torch.Tensor]:
        padded = torch.nn.utils.rnn.pad_sequence([*sounds], batch_first=True)
        is_sound = torch.arange(padded.shape[1])[None] < torch.tensor([len(sound) for sound in sounds])[:, None]
        device = self._model.device
        chances: torch.Tensor = self._model(
            input_values=padded[:, None].to(device, NUMBERS), padding_mask=is_sound.long().to(device)
        ).logits
        return [*chances.float()]


class NvidiaLlm:
    def __init__(self, folder: str, *, precision: NvidiaPrecision, device: torch.device) -> None:
        self._model = AutoModelForMultimodalLM.from_pretrained(folder, local_files_only=True, dtype=NUMBERS)
        _put_on(device, self._model, precision)

    def __call__(self, sound: torch.Tensor) -> "_Cached":
        spoken = self._model.get_audio_features(sound[None, None].to(self._model.device, NUMBERS)).pooler_output
        return _Cached(self._model, self._model(inputs_embeds=spoken[None], use_cache=True, logits_to_keep=1).cache)


class _Cached:
    def __init__(self, model: OmniASRForConditionalGeneration, cache: Cache) -> None:
        self._model = model
        self._cache = cache
        self._sound = cache.get_seq_length()

    def reads(self, tokens: Sequence[int], *, after: int) -> torch.Tensor:
        self._cache.crop(self._sound + after - self._cache.get_seq_length())
        written = self._model(input_ids=torch.tensor([[*tokens]], device=self._model.device), cache=self._cache)
        comes_next: torch.Tensor = written.logits[0].float()
        return comes_next


def _put_on(device: torch.device, model: torch.nn.Module, precision: NvidiaPrecision) -> None:
    if precision == "8-bit":
        put_in_eight_bits(model)
    model.to(device).eval()
