"""Fitting the Voice decisions on Clips: their training examples, made by the app's replay and kept on the Mac, and one
fitting module turning Clips' examples into numbers; and scripts/fit-scorers, which fits on every Clip of English's Test
set and writes the numbers the app ships."""

from voicewell.benchmark.fitting.shipped import fit_scorers

__all__ = ["fit_scorers"]
