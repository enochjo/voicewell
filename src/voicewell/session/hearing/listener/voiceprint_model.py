"""The voiceprint model: WeSpeaker's, at its pinned build, and how it is fed a stretch of speech."""

import torch
import torchaudio.compliance.kaldi
from huggingface_hub import hf_hub_download

from voicewell.session.hearing.listener import RATE

# The voiceprint model's pinned build, WeSpeaker's ResNet34-LM trained on VoxCeleb, at full precision: its weights
# alone, CC BY 4.0, the same as pyannote's copy measured in docs/research/voiceprint-models-on-test-clips.md.
MODEL = "Wespeaker/wespeaker-voxceleb-resnet34-LM"
REVISION = "f0c48c298fd835726c27956a5d617bad7115627e"
MODEL_PRECISION = torch.float32
# How the voiceprint model hears a stretch, as WeSpeaker and pyannote feed it: Kaldi filter banks over frames this long
# and this far apart, through this window, with no dither or energy, of sound scaled as 16-bit samples.
BANDS = 80
FRAME_MS = 25
SHIFT_MS = 10
WINDOW = "hamming"
SCALE = 32768
# What keeps the voiceprint model's spread of each band from a square root of zero, as its pinned build has it.
SPREAD_GUARD = 1e-7


class VoiceprintModel:
    """The voiceprint model on `device`, downloaded first with HF_TOKEN's key if missing."""

    # Everything that changes what it puts out, in words, MODEL_PRECISION too.
    BUILD = (
        f"WeSpeaker ResNet34-LM, {MODEL} at {REVISION}, "
        f"full precision, hearing {BANDS} Kaldi filter banks over "
        f"{FRAME_MS} ms {WINDOW} frames {SHIFT_MS} ms apart, no dither, no energy, "
        f"of sound scaled by {SCALE}, its spread guarded by {SPREAD_GUARD}"
    )

    def __init__(self, device: torch.device) -> None:
        weights = torch.load(
            hf_hub_download(MODEL, "avg_model", revision=REVISION), map_location="cpu", weights_only=True
        )
        # The head that named VoxCeleb's speakers in training is left out; the voiceprint comes before it.
        del weights["projection.weight"]
        self._network = _ResNet34()
        self._network.load_state_dict(weights)
        self._network.to(device, MODEL_PRECISION).eval()

    def __call__(self, speech: torch.Tensor) -> torch.Tensor:
        """The voiceprint of one person's `speech`, at RATE on the device, at least SHORTEST_VOICEPRINT samples, as a
        vector there, heard alone so that what else a trip carries never changes it."""
        # The model hears the filter banks less their mean over the stretch.
        banks = torchaudio.compliance.kaldi.fbank(
            (speech[None] * SCALE).to(MODEL_PRECISION),
            num_mel_bins=BANDS,
            frame_length=FRAME_MS,
            frame_shift=SHIFT_MS,
            dither=0.0,
            sample_frequency=RATE,
            window_type=WINDOW,
            use_energy=False,
        )
        voiceprint: torch.Tensor = self._network((banks - banks.mean(dim=0))[None])[0]
        return voiceprint


class _ResNet34(torch.nn.Module):
    """WeSpeaker's ResNet34 laid out as its pinned build is, its weights' names matching, up to the voiceprint: one
    stretch's filter banks in and its 256-number voiceprint out (wenet-e2e/wespeaker, wespeaker/models/resnet.py,
    Apache 2.0)."""

    def __init__(self) -> None:
        super().__init__()
        self.conv1 = torch.nn.Conv2d(1, 32, 3, padding=1, bias=False)
        self.bn1 = torch.nn.BatchNorm2d(32)
        channels_in = 32
        for number, (width, blocks) in enumerate(((32, 3), (64, 4), (128, 6), (256, 3)), start=1):
            layer = []
            for block in range(blocks):
                layer.append(_Block(channels_in, width, 2 if number > 1 and block == 0 else 1))
                channels_in = width
            setattr(self, f"layer{number}", torch.nn.Sequential(*layer))
        # The bands are halved three times, by 256 channels, for the mean and the spread.
        self.seg_1 = torch.nn.Linear(2 * (BANDS // 8) * 256, 256)

    def forward(self, banks: torch.Tensor) -> torch.Tensor:
        heard = torch.relu(self.bn1(self.conv1(banks.transpose(1, 2)[:, None])))
        for number in range(1, 5):
            heard = getattr(self, f"layer{number}")(heard)
        mean = heard.mean(dim=-1).flatten(start_dim=1)
        spread = torch.sqrt(torch.var(heard, dim=-1) + SPREAD_GUARD).flatten(start_dim=1)
        voiceprint: torch.Tensor = self.seg_1(torch.cat((mean, spread), dim=1))
        return voiceprint


class _Block(torch.nn.Module):
    """One of the ResNet's basic blocks: two 3 by 3 convolutions beside a shortcut, which reshapes where the block
    halves its input or widens it."""

    def __init__(self, channels_in: int, width: int, stride: int) -> None:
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

    def forward(self, heard: torch.Tensor) -> torch.Tensor:
        out = self.bn2(self.conv2(torch.relu(self.bn1(self.conv1(heard)))))
        return torch.relu(out + self.shortcut(heard))
