from typing import Protocol

__all__ = ["Terminal"]


class Terminal(Protocol):
    def say(self, text: str) -> None: ...

    def ask(self, question: str) -> str: ...

    def ask_unseen(self, question: str) -> str: ...
