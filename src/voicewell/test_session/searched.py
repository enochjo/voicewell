import os

_FIRST_SEED = os.environ.get("VOICEWELL_NIGHTLY")

STEPS_FURTHER = 0 if _FIRST_SEED is None else 1


def seeds(few: int, *, nightly: int) -> range:
    return range(few) if _FIRST_SEED is None else range(int(_FIRST_SEED), int(_FIRST_SEED) + nightly)
