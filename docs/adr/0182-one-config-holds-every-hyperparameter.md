# 182. One Config holds every Hyperparameter

Every Hyperparameter lives in one file, `src/voicewell/session/config.toml`, and each Benchmark run keeps a copy of the one it played. This is a deliberate exception to keeping each design decision inside its module, because the owner tunes these values as a set and needs to see which values a run used.
