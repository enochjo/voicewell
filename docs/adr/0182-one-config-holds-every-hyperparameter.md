# 182. One Config holds every Hyperparameter

Every Hyperparameter, a value the owner tries others of on the Benchmark, lives in one file, `src/voicewell/session/config.toml`, and each Benchmark run keeps a copy of the one it played. This is a deliberate exception to keeping each design decision inside its module, because the owner tunes these values as a set and needs to see which values a run used.

A value the owner doesn't try others of stays in the code that uses it. That goes for all that the GPU hears with, as no replay of Stored model outputs can try another value. The Config listed 33 such values as "switched off", each with the real one in a comment, so each had to be kept equal in two places.
