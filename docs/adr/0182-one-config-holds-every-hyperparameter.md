# 182. One Config holds every Hyperparameter

Every Hyperparameter, a value the owner tries others of on the Benchmark, lives in one file, `src/voicewell/session/config.toml`. `scripts/bench play --config <file>` plays rooms by another such file, whole, so nothing is merged. This is a deliberate exception to keeping each design decision inside its module, because the owner tunes these values as a set. A value the owner doesn't try others of stays in the code that uses it.
