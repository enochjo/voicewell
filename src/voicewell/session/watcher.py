from typing import Protocol


class Watcher[Event](Protocol):
    @property
    def keeps(self) -> bool: ...

    def saw(self, event: Event, /) -> None: ...


class _Nobody:
    keeps = False

    def saw(self, event: object) -> None:
        pass


NOBODY: Watcher[object] = _Nobody()
