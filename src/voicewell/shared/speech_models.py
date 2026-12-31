import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

__all__ = ["CTC", "LLM", "ModelSize", "Precision", "SpeechModel", "SpeechModels"]

type ModelSize = Literal["300M", "1B", "3B", "7B"]
type Precision = Literal["half", "8-bit", "4-bit"]


@dataclass(frozen=True)
class SpeechModel:
    name: str
    revision: str
    memory_gb: int
    download_gb: float


@dataclass(frozen=True)
class _Saved:
    of_download: float
    besides_gb: float


CTC: Mapping[ModelSize, SpeechModel] = {
    "300M": SpeechModel("hf-audio/omniasr-ctc-300m-v2", "fb9c4942543c9f3dbfa09df7d448618dd47cd1b5", 2, 1.3),
    "1B": SpeechModel("hf-audio/omniasr-ctc-1b-v2", "9e5b822cfca5bdbb03d8a0d42ff736189e15f5b2", 3, 3.9),
    "3B": SpeechModel("hf-audio/omniasr-ctc-3b-v2", "e7483763385b84177e31d6c211ba6e95b3be1688", 8, 12.3),
    "7B": SpeechModel("hf-audio/omniasr-ctc-7b-v2", "c301762661677195556eae00df715d9cd6f73111", 15, 26.0),
}
LLM: Mapping[ModelSize, SpeechModel] = {
    "300M": SpeechModel("hf-audio/omniasr-llm-300m-v2", "5f8ae505a4872fdea051017b8d15ba35adefe353", 5, 6.6),
    "1B": SpeechModel("hf-audio/omniasr-llm-1b-v2", "c1cfc34cf1a37a0e984299d5f079cced85daea57", 6, 9.1),
    "3B": SpeechModel("hf-audio/omniasr-llm-3b-v2", "ae9ee892e18bcef11e4a67face0e79500ecd55d8", 10, 17.6),
    "7B": SpeechModel("hf-audio/omniasr-llm-7b-v2", "fb443900ac5b6eb2596459d3499657eb28690801", 17, 31.2),
}
_SAVED: Mapping[Precision, _Saved] = {
    "half": _Saved(of_download=0, besides_gb=0),
    "8-bit": _Saved(of_download=0.24, besides_gb=0),
    "4-bit": _Saved(of_download=0.24, besides_gb=0.6),
}
_OTHER_MODELS_MEMORY_GB = 2
_EVERYTHING_ELSE_DISK_GB = 28


@dataclass(frozen=True)
class SpeechModels:
    ctc: ModelSize = "3B"
    llm: ModelSize = "1B"

    @property
    def download_gb(self) -> float:
        return CTC[self.ctc].download_gb + LLM[self.llm].download_gb

    @property
    def memory_gb_by_precision(self) -> Mapping[Precision, int]:
        at_half = CTC[self.ctc].memory_gb + LLM[self.llm].memory_gb + _OTHER_MODELS_MEMORY_GB
        return {
            precision: math.ceil(at_half - self.download_gb * saved.of_download - saved.besides_gb)
            for precision, saved in _SAVED.items()
        }

    @property
    def disk_gb(self) -> int:
        return math.ceil(self.download_gb) + _EVERYTHING_ELSE_DISK_GB
