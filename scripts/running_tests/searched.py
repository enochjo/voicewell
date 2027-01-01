import os

_FIRST_SEED = os.environ.get("VOICEWELL_NIGHTLY")


def tries(few: int, *, nightly: int) -> int:
    return few if _FIRST_SEED is None else nightly


def seeds(few: int, *, nightly: int) -> range:
    first = 0 if _FIRST_SEED is None else int(_FIRST_SEED)
    return range(first, first + tries(few, nightly=nightly))
