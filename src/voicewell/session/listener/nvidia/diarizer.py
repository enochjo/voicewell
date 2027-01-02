from collections.abc import Sequence

import torch
from transformers import AutoModelForAudioFrameClassification
from transformers.models.nemotron3_diarization.modeling_nemotron3_diarization import (
    Nemotron3DiarizationForAudioFrameClassification,
)

__all__ = ["NvidiaDiarizer"]


class NvidiaDiarizer:
    def __init__(self, folder: str, *, device: torch.device) -> None:
        diarizer = AutoModelForAudioFrameClassification.from_pretrained(
            folder, local_files_only=True, dtype=torch.float32
        )
        diarizer.to(device).eval()
        self._model: Nemotron3DiarizationForAudioFrameClassification = diarizer
        self.silence: torch.Tensor = diarizer.silence_embeds

    def frames(self, view: torch.Tensor) -> torch.Tensor:
        frames: torch.Tensor = self._model.model.audio_tower.embedder(view)
        return frames

    def logits(self, frames: torch.Tensor, *, ends: Sequence[int]) -> torch.Tensor:
        places = torch.arange(frames.shape[1], device=frames.device)[None]
        mask = places < torch.tensor(ends, device=frames.device)[:, None]
        encoded = self._model.model.audio_tower(inputs_embeds=frames, attention_mask=mask, position_ids=places)
        projected = self._model.model.proj(encoded.last_hidden_state) * mask[..., None].to(frames.dtype)
        logits: torch.Tensor = self._model.classifier(self._model.model.upsampler(projected))
        return logits
