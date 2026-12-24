"""What a session hears with: the rate and pinned build of each model, how each is fed, and the thresholds what they put
out is read by. It loads no model, so whoever only needs to know can read it anywhere."""

# The rate every Phone's audio is converted to, in samples a second, which every model hears.
RATE = 16_000

# The speech model, at half precision, which fits a 16 GB Card (measured).
SPEECH_MODEL = "hf-audio/omniasr-ctc-3b-v2"
SPEECH_MODEL_REVISION = "e7483763385b84177e31d6c211ba6e95b3be1688"
SPEECH_MODEL_PRECISION = "half precision"
# Each window is brought to zero mean and unit variance at this precision, before the speech model hears it at its own.
SPEECH_NORM_PRECISION = "full precision"
# What keeps a silent window's spread from a division by zero, as the speech model's own processor has it.
SPEECH_NORM_GUARD = 1e-5
# The shortest window, in samples, the speech model can hear at all: 25 ms, its first layers' reach, from the kernels
# and strides in its pinned build's config.
SHORTEST_WINDOW = 400
# The most guesses kept of the speech model's at each stretch, and so the most Stored model outputs hold.
GUESSES = 16

# The Diarizer, at full precision in its low_latency streaming mode.
DIARIZER = "nvidia/Nemotron-3-Diarization"
DIARIZER_REVISION = "52a432672732425e4c19765b9fec9b5810e6f4ba"
DIARIZER_PRECISION = "full precision"
DIARIZER_MODE = "low_latency"
# The audio, in samples, behind each of its frames: 10 ms.
DIARIZER_FRAME_SAMPLES = 160
# What keeps a silent band's power from a log of zero in its view, as the pinned library's processor has it.
DIARIZER_LOG_GUARD = 2**-24
# One of its speakers is talking in a frame whose chance of it passes this, the Diarizer's own default.
TALKING = 0.5

# The voiceprint model, WeSpeaker's ResNet34-LM trained on VoxCeleb, at full precision: its weights alone, CC BY 4.0,
# the same as pyannote's copy, measured on the Test set's Clips.
VOICEPRINT_MODEL = "Wespeaker/wespeaker-voxceleb-resnet34-LM"
VOICEPRINT_MODEL_REVISION = "f0c48c298fd835726c27956a5d617bad7115627e"
VOICEPRINT_MODEL_PRECISION = "full precision"
# How it hears a stretch, as WeSpeaker and pyannote feed it: Kaldi filter banks over frames this long and this far apart,
# through this window, with no dither or energy, of sound scaled as 16-bit samples.
VOICEPRINT_BANDS = 80
VOICEPRINT_FRAME_MS = 25
VOICEPRINT_SHIFT_MS = 10
VOICEPRINT_WINDOW = "hamming"
VOICEPRINT_SCALE = 32768
# What keeps its spread of each band from a square root of zero, as its pinned build has it.
VOICEPRINT_SPREAD_GUARD = 1e-7
# The shortest stretch, in samples, a voiceprint is taken over: 0.25 s. Unmeasured, above the 0.11 s the voiceprint
# model needs to pool over at all.
SHORTEST_VOICEPRINT = 4000

# Everything that changes what the models put out, in words: the speech model's, the Diarizer's, then the voiceprint
# model's. Stored model outputs are filed by these very words, so rewording one makes them all stale.
BUILDS: tuple[str, ...] = (
    f"Omnilingual CTC 3B, {SPEECH_MODEL} at {SPEECH_MODEL_REVISION}, {SPEECH_MODEL_PRECISION}, "
    f"{GUESSES} guesses with log scores, each window at least {SHORTEST_WINDOW} samples at {RATE} a second, "
    f"brought to zero mean and unit variance at {SPEECH_NORM_PRECISION}, guarded by {SPEECH_NORM_GUARD}",
    f"Nemotron 3 Diarization, {DIARIZER} at {DIARIZER_REVISION}, {DIARIZER_PRECISION}, "
    f"{DIARIZER_MODE} mode, its view of the sound made on the GPU, its log guarded by {DIARIZER_LOG_GUARD}, "
    f"frames of {DIARIZER_FRAME_SAMPLES} samples",
    f"WeSpeaker ResNet34-LM, {VOICEPRINT_MODEL} at {VOICEPRINT_MODEL_REVISION}, "
    f"{VOICEPRINT_MODEL_PRECISION}, hearing {VOICEPRINT_BANDS} Kaldi filter banks over "
    f"{VOICEPRINT_FRAME_MS} ms {VOICEPRINT_WINDOW} frames {VOICEPRINT_SHIFT_MS} ms apart, no dither, no energy, "
    f"of sound scaled by {VOICEPRINT_SCALE}, its spread guarded by {VOICEPRINT_SPREAD_GUARD}",
)
