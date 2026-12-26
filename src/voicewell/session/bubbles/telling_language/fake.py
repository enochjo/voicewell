from collections.abc import Mapping, Sequence


class FakeGlotLid:
    def __init__(self, only_in: Mapping[str, str]) -> None:
        self._only_in = only_in

    def predict(self, text: str, _most: int, /) -> tuple[Sequence[str], Sequence[float]]:
        labels = {label for character, label in self._only_in.items() if character in text}
        return tuple(labels), (1 / len(labels),) * len(labels) if labels else ()
