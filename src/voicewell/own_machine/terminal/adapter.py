import getpass

__all__ = ["ThisTerminal"]


class ThisTerminal:
    def say(self, text: str) -> None:
        print(text, flush=True)

    def ask(self, question: str) -> str:
        return input(question)

    def ask_unseen(self, question: str) -> str:
        return getpass.getpass(question)
