from collections import Counter
from collections.abc import Sequence

from voicewell.benchmark import Caption, Spoken

__all__ = ["overlap", "people"]


def overlap(spoken: Spoken, caption: Caption) -> float:
    return min(spoken.end, caption.end) - max(spoken.start, caption.start)


def people(spoken: Sequence[Spoken], captions: Sequence[Caption]) -> dict[int, str]:
    together: Counter[tuple[int, str]] = Counter()
    for said in spoken:
        for caption in captions:
            together[caption.voice, said.person] += round(1000 * max(0.0, overlap(said, caption)))
    credited: dict[int, str] = {}
    for (voice, person), _ in together.most_common():
        if voice not in credited and person not in credited.values():
            credited[voice] = person
    return credited
