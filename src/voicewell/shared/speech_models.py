import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Literal, NamedTuple, get_args

from voicewell.shared.machines import GpuMaker

__all__ = [
    "CTC",
    "LLM",
    "PRECISIONS",
    "Download",
    "Downloads",
    "ModelSize",
    "NvidiaPrecision",
    "Precision",
    "SpeechModel",
    "SpeechModels",
    "half_size_name",
]

type ModelSize = Literal["300M", "1B", "3B", "7B"]
type NvidiaPrecision = Literal["half", "8-bit"]
type Precision = Literal["half", "8-bit", "4-bit"]

PRECISIONS: Mapping[GpuMaker, Sequence[Precision]] = {
    "NVIDIA": get_args(NvidiaPrecision.__value__),
    "Apple": get_args(Precision.__value__),
}


@dataclass(frozen=True)
class SpeechModel:
    name: str
    revision: str
    memory_gb: int
    download_gb: float
    half_size_revision: str

    def download_for(self, maker: GpuMaker) -> "Download":
        match maker:
            case "NVIDIA":
                return Download(half_size_name(self.name), self.half_size_revision, self.download_gb / 2)
            case "Apple":
                return Download(self.name, self.revision, self.download_gb)


@dataclass(frozen=True)
class Download:
    name: str
    revision: str
    gb: float


class Downloads(NamedTuple):
    ctc: Download
    llm: Download


def half_size_name(original: str) -> str:
    return f"voicewell/{original.partition('/')[2]}-bfloat16"


CTC: Mapping[ModelSize, SpeechModel] = {
    "300M": SpeechModel(
        "hf-audio/omniasr-ctc-300m-v2",
        "fb9c4942543c9f3dbfa09df7d448618dd47cd1b5",
        2,
        1.3,
        "b020a842e153d7152d1189e74ad82317bf049f39",
    ),
    "1B": SpeechModel(
        "hf-audio/omniasr-ctc-1b-v2",
        "9e5b822cfca5bdbb03d8a0d42ff736189e15f5b2",
        3,
        3.9,
        "65677a9461a65ce18a03b232a06af085f96d66c3",
    ),
    "3B": SpeechModel(
        "hf-audio/omniasr-ctc-3b-v2",
        "e7483763385b84177e31d6c211ba6e95b3be1688",
        8,
        12.3,
        "acd09544815abcb6987ed02b93c382d933f2d784",
    ),
    "7B": SpeechModel(
        "hf-audio/omniasr-ctc-7b-v2",
        "c301762661677195556eae00df715d9cd6f73111",
        15,
        26.0,
        "bb8576d1ca94e4e889f016bf1de580d7233f1d1b",
    ),
}
LLM: Mapping[ModelSize, SpeechModel] = {
    "300M": SpeechModel(
        "hf-audio/omniasr-llm-300m-v2",
        "5f8ae505a4872fdea051017b8d15ba35adefe353",
        5,
        6.6,
        "ba53c4437926fe2935da8c6a297c1dea49dc217d",
    ),
    "1B": SpeechModel(
        "hf-audio/omniasr-llm-1b-v2",
        "c1cfc34cf1a37a0e984299d5f079cced85daea57",
        6,
        9.1,
        "aa213289442fa6a7f3adf33bd6070dcf1ab4f648",
    ),
    "3B": SpeechModel(
        "hf-audio/omniasr-llm-3b-v2",
        "ae9ee892e18bcef11e4a67face0e79500ecd55d8",
        10,
        17.6,
        "239183920c9249b5563ebe02a9ade4f14c4ed319",
    ),
    "7B": SpeechModel(
        "hf-audio/omniasr-llm-7b-v2",
        "fb443900ac5b6eb2596459d3499657eb28690801",
        17,
        31.2,
        "489d3fd42c3b1ec4dc26610c401c3f6373b833de",
    ),
}
_OTHER_MODELS_MEMORY_GB = 2
_EVERYTHING_ELSE_DISK_GB = 28


@dataclass(frozen=True)
class SpeechModels:
    ctc: ModelSize = "3B"
    llm: ModelSize = "1B"

    def downloads_for(self, maker: GpuMaker) -> Downloads:
        return Downloads(CTC[self.ctc].download_for(maker), LLM[self.llm].download_for(maker))

    def download_gb(self, maker: GpuMaker) -> float:
        return sum(each.gb for each in self.downloads_for(maker))

    @property
    def memory_gb(self) -> int:
        return CTC[self.ctc].memory_gb + LLM[self.llm].memory_gb + _OTHER_MODELS_MEMORY_GB

    @property
    def rented_download_gb(self) -> float:
        return self.download_gb("NVIDIA")

    @property
    def rented_disk_gb(self) -> int:
        return math.ceil(self.rented_download_gb) + _EVERYTHING_ELSE_DISK_GB
