import os
from collections.abc import Callable, Iterable

_FIRST_SEED = os.environ.get("VOICEWELL_NIGHTLY")


def tries(few: int, *, nightly: int) -> int:
    return few if _FIRST_SEED is None else nightly


def seeds(few: int, *, nightly: int) -> range:
    first = 0 if _FIRST_SEED is None else int(_FIRST_SEED)
    return range(first, first + tries(few, nightly=nightly))


def met_in[Situation](played: Iterable[int], play: Callable[[int], Iterable[Situation]]) -> set[Situation]:
    met = set[Situation]()
    for seed in played:
        try:
            met.update(play(seed))
        except Exception as broken:
            broken.add_note(f"The seed was {seed}")
            raise
    return met
