"""The install trial's model check on a rented GPU: loads both of the GPU listener's models and hears silence once.

Run on the GPU with a Python holding the GPU's group of libraries, and HF_TOKEN set. It prints the Python and
PyTorch it ran on, where that PyTorch came from, and how long downloading and loading took, then exits 0, or
stops with the failure's traceback.
"""

import sys
import time

import numpy as np
import torch
from transformers import AutoModelForAudioFrameClassification, AutoModelForCTC, AutoProcessor

# The speech model's pinned build, run at half precision (ADR 37).
SPEECH_MODEL = "hf-audio/omniasr-ctc-3b-v2"
SPEECH_MODEL_REVISION = "e7483763385b84177e31d6c211ba6e95b3be1688"
# The Diarizer's pinned build, at full precision in its low_latency streaming mode (ADR 18).
DIARIZER = "nvidia/Nemotron-3-Diarization"
DIARIZER_REVISION = "52a432672732425e4c19765b9fec9b5810e6f4ba"
SAMPLE_RATE = 16_000


def main() -> None:
    print(f"python {sys.version.split()[0]} at {sys.executable}")
    print(f"torch {torch.__version__} (CUDA {torch.version.cuda}) from {torch.__file__}")
    assert torch.cuda.is_available(), "PyTorch sees no GPU"
    began = time.monotonic()

    speech_model = AutoModelForCTC.from_pretrained(SPEECH_MODEL, revision=SPEECH_MODEL_REVISION, dtype=torch.float16)
    speech_model = speech_model.to("cuda").eval()
    # transformers leaves AutoProcessor.from_pretrained unannotated.
    speech_processor = AutoProcessor.from_pretrained(SPEECH_MODEL, revision=SPEECH_MODEL_REVISION)  # type: ignore[no-untyped-call]
    diarizer = AutoModelForAudioFrameClassification.from_pretrained(
        DIARIZER, revision=DIARIZER_REVISION, dtype=torch.float32
    )
    diarizer = diarizer.to("cuda").eval()
    diarizer_processor = AutoProcessor.from_pretrained(DIARIZER, revision=DIARIZER_REVISION)  # type: ignore[no-untyped-call]
    diarizer_processor.set_streaming_mode("low_latency")
    print(f"both models loaded in {time.monotonic() - began:.0f} s")

    silence = np.zeros(2 * SAMPLE_RATE, dtype=np.float32)
    with torch.inference_mode():
        heard = speech_processor(silence, sampling_rate=SAMPLE_RATE, return_tensors="pt")
        letters = speech_model(**heard.to("cuda", dtype=speech_model.dtype)).logits
        spoken = diarizer_processor(silence, sampling_rate=SAMPLE_RATE, return_tensors="pt")
        speakers = diarizer(**spoken.to("cuda", dtype=diarizer.dtype)).logits
    print(f"heard 2 s of silence: speech model {tuple(letters.shape)}, Diarizer {tuple(speakers.shape)}")
    print(f"GPU memory in use: {torch.cuda.max_memory_allocated() / 2**30:.1f} GiB at most")


if __name__ == "__main__":
    main()
