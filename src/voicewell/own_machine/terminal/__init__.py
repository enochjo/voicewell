from collections.abc import Sequence
from typing import Protocol

__all__ = ["Terminal", "one_of"]


class Terminal(Protocol):
    def say(self, text: str) -> None: ...

    def ask(self, question: str) -> str: ...

    def ask_unseen(self, question: str) -> str: ...


def one_of[Choice: str](terminal: Terminal, question: str, choices: Sequence[Choice], *, before: Choice) -> Choice:
    named = {choice.lower(): choice for choice in choices}
    while True:
        answer = terminal.ask(f"{question} [{before}]: ").strip().lower()
        if not answer:
            return before
        if answer in named:
            return named[answer]
        terminal.say(f"Answer with one of {', '.join(choices)}.")
