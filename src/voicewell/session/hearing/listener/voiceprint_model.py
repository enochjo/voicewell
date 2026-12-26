from typing import override

import torch
import torchaudio.compliance.kaldi
from huggingface_hub import hf_hub_download

from voicewell.session.hearing.build import (
    RATE,
    VOICEPRINT_BANDS,
    VOICEPRINT_FRAME_MS,
    VOICEPRINT_MODEL,
    VOICEPRINT_MODEL_REVISION,
    VOICEPRINT_SCALE,
    VOICEPRINT_SHIFT_MS,
    VOICEPRINT_SPREAD_GUARD,
    VOICEPRINT_WINDOW,
)


class VoiceprintModel:
    def __init__(self, device: torch.device, precision: torch.dtype) -> None:
        self._precision = precision
        weights = torch.load(
            hf_hub_download(VOICEPRINT_MODEL, "avg_model", revision=VOICEPRINT_MODEL_REVISION),
            map_location="cpu",
            weights_only=True,
        )
        del weights["projection.weight"]
        self._network = _ResNet34()
        self._network.load_state_dict(weights)
        self._network.to(device, precision).eval()

    def __call__(self, speech: torch.Tensor) -> torch.Tensor:
        banks = torchaudio.compliance.kaldi.fbank(
            (speech[None] * VOICEPRINT_SCALE).to(self._precision),
            num_mel_bins=VOICEPRINT_BANDS,
            frame_length=VOICEPRINT_FRAME_MS,
            frame_shift=VOICEPRINT_SHIFT_MS,
            dither=0.0,
            sample_frequency=RATE,
            window_type=VOICEPRINT_WINDOW,
            use_energy=False,
        )
        return self._network.forward((banks - banks.mean(dim=0))[None])[0]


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
        self.seg_1 = torch.nn.Linear(2 * (VOICEPRINT_BANDS // 8) * 256, 256)

    @override
    def forward(self, banks: torch.Tensor) -> torch.Tensor:
        heard = torch.relu(self.bn1(self.conv1(banks.transpose(1, 2)[:, None])))
        for number in range(1, 5):
            heard = getattr(self, f"layer{number}")(heard)
        mean = heard.mean(dim=-1).flatten(start_dim=1)
        spread = torch.sqrt(torch.var(heard, dim=-1) + VOICEPRINT_SPREAD_GUARD).flatten(start_dim=1)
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
