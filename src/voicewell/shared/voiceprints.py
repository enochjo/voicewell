from collections.abc import Mapping, Sequence
from typing import override

import numpy as np
import numpy.typing as npt
import torch
import torchaudio.compliance.kaldi
from huggingface_hub import hf_hub_download

__all__ = [
    "ONE_PERSON",
    "RATE",
    "SPREAD_GUARD",
    "VoiceprintModel",
    "direction",
    "filter_banks",
    "likeness",
    "voiceprint_file",
    "weights_in",
]

RATE = 16_000
ONE_PERSON = 0.5
_MODEL = "Wespeaker/wespeaker-voxceleb-resnet34-LM"
_MODEL_REVISION = "f0c48c298fd835726c27956a5d617bad7115627e"
_ONLY_FOR_TRAINING = "projection.weight"
_BANDS = 80
_FRAME_MS = 25
_SHIFT_MS = 10
_WINDOW = "hamming"
_SCALE = 32768
SPREAD_GUARD = 1e-7
_NO_LENGTH = 1e-9

type _Vector = npt.NDArray[np.float64]


def likeness(one: Sequence[float] | _Vector, other: Sequence[float] | _Vector) -> float:
    return float(direction(np.asarray(one)) @ direction(np.asarray(other)))


def direction(vector: _Vector) -> _Vector:
    towards: _Vector = vector / max(float(np.linalg.norm(vector)), _NO_LENGTH)
    return towards


def voiceprint_file() -> str:
    return hf_hub_download(_MODEL, "avg_model", revision=_MODEL_REVISION)


def weights_in(file: str) -> Mapping[str, torch.Tensor]:
    weights: dict[str, torch.Tensor] = torch.load(file, map_location="cpu", weights_only=True)
    return {name: weight for name, weight in weights.items() if name != _ONLY_FOR_TRAINING}


def filter_banks(speech: torch.Tensor) -> torch.Tensor:
    banks: torch.Tensor = torchaudio.compliance.kaldi.fbank(
        speech[None] * _SCALE,
        num_mel_bins=_BANDS,
        frame_length=_FRAME_MS,
        frame_shift=_SHIFT_MS,
        dither=0.0,
        sample_frequency=RATE,
        window_type=_WINDOW,
        use_energy=False,
    )
    return banks - banks.mean(dim=0)


class VoiceprintModel:
    def __init__(self, file: str, *, device: torch.device) -> None:
        self._network = _ResNet34()
        self._network.load_state_dict(weights_in(file))
        self._network.to(device).eval()
        self._device = device

    def __call__(self, speech: torch.Tensor) -> torch.Tensor:
        return self._network.forward(filter_banks(speech.to(self._device))[None])[0]


class _ResNet34(torch.nn.Module):
    def __init__(self) -> None:
        super().__init__()
        self.conv1 = torch.nn.Conv2d(1, 32, 3, padding=1, bias=False)
        self.bn1 = torch.nn.BatchNorm2d(32)
        channels_in = 32
        for number, (width, blocks) in enumerate(((32, 3), (64, 4), (128, 6), (256, 3)), start=1):
            layer = []
            for block in range(blocks):
                layer.append(_Block(channels_in, width=width, stride=2 if number > 1 and block == 0 else 1))
                channels_in = width
            setattr(self, f"layer{number}", torch.nn.Sequential(*layer))
        self.seg_1 = torch.nn.Linear(2 * (_BANDS // 8) * 256, 256)

    @override
    def forward(self, banks: torch.Tensor) -> torch.Tensor:
        heard = torch.relu(self.bn1(self.conv1(banks.transpose(1, 2)[:, None])))
        for number in range(1, 5):
            heard = getattr(self, f"layer{number}")(heard)
        mean = heard.mean(dim=-1).flatten(start_dim=1)
        spread = torch.sqrt(torch.var(heard, dim=-1) + SPREAD_GUARD).flatten(start_dim=1)
        voiceprint: torch.Tensor = self.seg_1(torch.cat((mean, spread), dim=1))
        return voiceprint


class _Block(torch.nn.Module):
    def __init__(self, channels_in: int, *, width: int, stride: int) -> None:
        super().__init__()
        self.conv1 = torch.nn.Conv2d(channels_in, width, 3, stride=stride, padding=1, bias=False)
        self.bn1 = torch.nn.BatchNorm2d(width)
        self.conv2 = torch.nn.Conv2d(width, width, 3, padding=1, bias=False)
        self.bn2 = torch.nn.BatchNorm2d(width)
        self.shortcut = torch.nn.Sequential()
        if stride != 1 or channels_in != width:
            self.shortcut = torch.nn.Sequential(
                torch.nn.Conv2d(channels_in, width, 1, stride=stride, bias=False), torch.nn.BatchNorm2d(width)
            )

    @override
    def forward(self, heard: torch.Tensor) -> torch.Tensor:
        out = self.bn2(self.conv2(torch.relu(self.bn1(self.conv1(heard)))))
        return torch.relu(out + self.shortcut(heard))
