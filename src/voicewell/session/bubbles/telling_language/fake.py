from collections.abc import Mapping


class FakeGlotLid:
    def __init__(self, only_in: Mapping[str, str]) -> None:
        self._only_in = only_in

    def likelihoods(self, text: str, /) -> Mapping[str, float]:
        labels = {label for character, label in self._only_in.items() if character in text}
        return {label: 1 / len(labels) for label in labels}
