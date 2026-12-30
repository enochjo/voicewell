from collections.abc import Sequence


class FakeTerminal:
    def __init__(self, answers: Sequence[str]) -> None:
        self.shown = ""
        self.asked_unseen: list[str] = []
        self._answers = list(answers)

    def say(self, text: str) -> None:
        self.shown += f"{text}\n"

    def ask(self, question: str) -> str:
        if not self._answers:
            raise EOFError
        answer = self._answers.pop(0)
        self.shown += f"{question}{answer}\n"
        return answer

    def ask_unseen(self, question: str) -> str:
        if not self._answers:
            raise EOFError
        self.shown += f"{question}\n"
        self.asked_unseen.append(self._answers.pop(0))
        return self.asked_unseen[-1]
