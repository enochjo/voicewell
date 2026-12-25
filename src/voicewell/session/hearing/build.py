RATE = 16_000

SPEECH_MODEL = "hf-audio/omniasr-ctc-3b-v2"
SPEECH_MODEL_REVISION = "e7483763385b84177e31d6c211ba6e95b3be1688"
SPEECH_MODEL_PRECISION = "half precision"
SPEECH_NORM_PRECISION = "full precision"
SPEECH_NORM_GUARD = 1e-5
SHORTEST_WINDOW = 400
GUESSES = 16

DIARIZER = "nvidia/Nemotron-3-Diarization"
DIARIZER_REVISION = "52a432672732425e4c19765b9fec9b5810e6f4ba"
DIARIZER_PRECISION = "full precision"
DIARIZER_MODE = "low_latency"
DIARIZER_FRAME_SAMPLES = 160
DIARIZER_LOG_GUARD = 2**-24
TALKING = 0.5

VOICEPRINT_MODEL = "Wespeaker/wespeaker-voxceleb-resnet34-LM"
VOICEPRINT_MODEL_REVISION = "f0c48c298fd835726c27956a5d617bad7115627e"
VOICEPRINT_MODEL_PRECISION = "full precision"
VOICEPRINT_BANDS = 80
VOICEPRINT_FRAME_MS = 25
VOICEPRINT_SHIFT_MS = 10
VOICEPRINT_WINDOW = "hamming"
VOICEPRINT_SCALE = 32768
VOICEPRINT_SPREAD_GUARD = 1e-7
SHORTEST_VOICEPRINT = 4000

BUILDS: tuple[str, ...] = (
    (
        f"Omnilingual CTC 3B, {SPEECH_MODEL} at {SPEECH_MODEL_REVISION}, {SPEECH_MODEL_PRECISION}, "
        f"{GUESSES} guesses with log scores, each window at least {SHORTEST_WINDOW} samples at {RATE} a second, "
        f"brought to zero mean and unit variance at {SPEECH_NORM_PRECISION}, guarded by {SPEECH_NORM_GUARD}"
    ),
    (
        f"Nemotron 3 Diarization, {DIARIZER} at {DIARIZER_REVISION}, {DIARIZER_PRECISION}, "
        f"{DIARIZER_MODE} mode, its view of the sound made on the GPU, its log guarded by {DIARIZER_LOG_GUARD}, "
        f"frames of {DIARIZER_FRAME_SAMPLES} samples"
    ),
    (
        f"WeSpeaker ResNet34-LM, {VOICEPRINT_MODEL} at {VOICEPRINT_MODEL_REVISION}, "
        f"{VOICEPRINT_MODEL_PRECISION}, hearing {VOICEPRINT_BANDS} Kaldi filter banks over "
        f"{VOICEPRINT_FRAME_MS} ms {VOICEPRINT_WINDOW} frames {VOICEPRINT_SHIFT_MS} ms apart, no dither, no energy, "
        f"of sound scaled by {VOICEPRINT_SCALE}, its spread guarded by {VOICEPRINT_SPREAD_GUARD}"
    ),
)
