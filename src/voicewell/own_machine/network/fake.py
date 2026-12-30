from collections.abc import Sequence


class FakeNetwork:
    def __init__(self, *addresses: str) -> None:
        self.now: Sequence[str] = addresses

    def addresses(self) -> Sequence[str]:
        return self.now
